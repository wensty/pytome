// Shared by the private edit trigger and the owner refresh. Keep the checks
// identical before either writer updates the two sets of editable ranges.
const TOME_SUB = 722406340, TOME_FX = 722406341;
const TOME_SUB_NAME = 'Submission', TOME_FX_NAME = 'Submission · Effect Editor';

// Only read the two known tabs. Failing any layout or owner check stops the run.
function pilotTab_(book, id, name) {
  const sheet = book.sheets.find(s => s.properties.sheetId === id);
  if (!sheet || sheet.properties.title !== name) throw Error('Check the pilot tabs.');
  const hard = (sheet.protectedRanges || []).filter(p => !p.warningOnly);
  const p = hard[0], editors = p && p.editors;
  if (hard.length !== 1 || !p.range || p.range.sheetId !== id ||
      Object.keys(p.range).length !== 1 || !p.requestingUserCanEdit ||
      p.description !== 'PyTome pilot · '+name ||
      !editors || (editors.users || []).length !== 1 ||
      (editors.groups || []).length || editors.domainUsersCanEdit)
    throw Error('Check exclusive owner protection on '+name);
  const cells = [];
  for (const block of sheet.data || []) {
    (block.rowData || []).forEach((line, i) => {
      const r = (block.startRow || 0) + i + 1;
      if (!cells[r]) cells[r] = [];
      (line.values || []).forEach((c, j) => { cells[r][(block.startColumn || 0)+j+1] = c; });
    });
  }
  const cell = (r,c) => (cells[r] && cells[r][c]) || {};
  const display = (r,c) => cell(r,c).formattedValue || '';
  const exceptions = p.unprotectedRanges || [];
  const intersects = (r,lo,hi) => exceptions.some(x =>
    (x.startRowIndex || 0) < r && (x.endRowIndex || Infinity) >= r &&
    (x.startColumnIndex || 0) < hi && (x.endColumnIndex || Infinity) >= lo);
  return {id, p, cell, display, exceptions, intersects};
}

function pilotModel_(book, expectedId=TOME_COPY) {
  if (book.spreadsheetId !== expectedId) throw Error('Wrong workbook.');
  const sub = pilotTab_(book,TOME_SUB,TOME_SUB_NAME), fx = pilotTab_(book,TOME_FX,TOME_FX_NAME);
  // Older layouts have a protected formula here. Require the installed
  // layout marker in the protected header before opening any Final cell.
  fx.names = fx.cell(3,1).userEnteredValue?.stringValue===tomeNameHint_();
  for (const [tab, headers] of [
    [sub, {1:'Ticket',2:'Review',4:'Method',5:'Map',12:'Plotter URL',14:'Amount',21:'01',78:'58',79:'Void',83:'Philo'}],
    [fx, {2:'Quick pick',3:'Find effect',9:'01',49:'41'}]
  ]) {
    for (const [c,v] of Object.entries(headers))
      if (tab.display(5,+c) !== v) throw Error('Check the pilot columns.');
    if (tab.exceptions.some(x => x.sheetId !== tab.id || !(x.startRowIndex >= 5) ||
        !x.endRowIndex || !x.endColumnIndex || !(x.startColumnIndex >= (tab === sub ? 3 : 1))))
      throw Error('Ticket IDs, review and headers must be protected.');
  }
  const ids = new Set(), effectRows = new Map();
  for (let r=6; r<=204; r+=2) {
    const id = fx.display(r,1);
    if (!id && !fx.cell(r,1).userEnteredValue) continue;
    if (effectRows.has(id) || fx.display(r+1,1) !== 'Final')
      throw Error('Check effect row pairs.');
    effectRows.set(id,r);
  }
  const tickets = [];
  for (let r=6; r<=105; r++) {
    const id = (sub.cell(r,1).userEnteredValue || {}).stringValue;
    // Blank grid rows may occur anywhere. A withdrawn draft keeps its ID.
    if (!sub.cell(r,1).userEnteredValue) continue;
    if (!/^SUB-(?:[0-9]{3}|[1-9][0-9]{3,})$/.test(id) || id === 'SUB-000' ||
        !Number.isSafeInteger(Number(id.slice(4))) || ids.has(id) || !effectRows.has(id))
      throw Error('Missing or duplicate ticket.');
    ids.add(id);
    const er = effectRows.get(id), status = sub.cell(r,2).userEnteredValue || {};
    const draft = !Object.keys(status).length ||
      status.formulaValue === '=IF(C'+r+'="Add effects","","Pending")';
    const open = draft || ['Pending','Needs edits'].includes(status.stringValue);
    const locked = !sub.intersects(r,1,90) && !fx.intersects(er,1,96) && !fx.intersects(er+1,1,96);
    tickets.push({id,r,er,open,locked,status:status.stringValue});
  }
  if (!tickets.length || tickets.length!==effectRows.size) throw Error('Check paired ticket counts.');
  return {sub, fx, tickets};
}

function pilotCell_(row, col, field, value) {
  const range = {sheetId:TOME_SUB, startRowIndex:row-1, endRowIndex:row,
    startColumnIndex:col-1, endColumnIndex:col};
  return {updateCells:{range,fields:field,rows:[{values:[{[field]:value}]}]}};
}

function pilotAccess_({sub,fx,tickets}) {
  const requests = [];
  for (const tab of [sub,fx]) {
    const ranges = [];
    const columns = tab === sub ? [[4,5],[12,13],[15,83]] : [[2,3],[9,49]];
    if (tab===fx && fx.names) columns.push([2,2,1]);
    for (const [lo,hi,offset=0] of columns) {
      let last;
      const rows = tickets.filter(t=>t.open).map(t=>tab===sub?t.r:t.er+offset).sort((a,b)=>a-b);
      for (const r of rows) {
        if (last && last.endRowIndex === r-1) last.endRowIndex = r;
        else {
          last = {sheetId:tab.id,startRowIndex:r-1,endRowIndex:r,startColumnIndex:lo-1,endColumnIndex:hi};
          ranges.push(last);
        }
      }
    }
    const key = xs => xs.map(x=>[x.startRowIndex,x.endRowIndex,x.startColumnIndex,x.endColumnIndex].join(',')).sort().join('|');
    if (key(ranges) !== key(tab.exceptions))
      requests.push({updateProtectedRange:{fields:'unprotectedRanges',protectedRange:{
        protectedRangeId:tab.p.protectedRangeId,range:{sheetId:tab.id},unprotectedRanges:ranges}}});
  }
  return requests;
}

module.exports={pilotModel_,pilotAccess_,pilotCell_,TOME_SUB_NAME,TOME_FX_NAME};
const {tomeNameHint_}=require('./tome_names.cjs');
