// Standalone project, owner only. Enable the Google Sheets advanced service.
// Paste the generated build/TomePilot.gs, then run installTomePilot once.
const TOME_COPY = '__PRIVATE_COPY_ID__';

function pilotRead_(row,effectRow,reviewRow) {
  const ranges = ["'"+TOME_SUB_NAME+"'!A5:CE5", "'"+TOME_SUB_NAME+"'!A6:B105",
    "'"+TOME_FX_NAME+"'!A3", "'"+TOME_FX_NAME+"'!A5:AW5", "'"+TOME_FX_NAME+"'!A6:B205"];
  if (row) ranges.push("'"+TOME_SUB_NAME+"'!U3:CE3", "'"+TOME_SUB_NAME+"'!D"+row+':CE'+row);
  if (effectRow) ranges.push("'"+TOME_FX_NAME+"'!C"+effectRow+':AW'+effectRow);
  if (reviewRow) ranges.push("'"+TOME_SUB_NAME+"'!C"+reviewRow);
  return Sheets.Spreadsheets.get(TOME_COPY, {
    ranges, fields:'spreadsheetId,sheets(properties(sheetId,title),protectedRanges,'+
      'data(startRow,startColumn,rowData(values(formattedValue,userEnteredValue,effectiveValue,hyperlink,note))))'
  });
}

// Only the edited Pending ticket can receive its receipt in the same batch
// as the two locks. A general sync must not approve other open tickets.
function pilotReview_(model,directRow) {
  const {sub,tickets} = model, requests = pilotAccess_(model);
  for (const t of tickets) {
    const prior = sub.cell(t.r,1).note || '', prefix = 'PyTome · '+t.id+' · ';
    if (prior && !prior.startsWith(prefix)) throw Error('Preserve the existing ticket note on '+t.id);
    const reviewed = prefix+'Locked for review on both tabs.';
    const accepted = prefix+'Accepted after locking both tabs.';
    let note = '';
    if (t.status === 'Reviewing') note = reviewed;
    else if (t.status === 'Accepted') {
      const approved = t.r===directRow || (t.locked && [reviewed,accepted].includes(prior));
      note = approved ? accepted :
        prefix+'Locked. Select Reviewing, inspect both tabs, then select Accepted.';
    } else if (!t.open) note = prefix+'Locked on both tabs.';
    if (note !== prior) requests.push(pilotCell_(t.r,1,'note',note));
    const clock=tomeClock_(t.id,t.status,sub.cell(t.r,2).note,new Date());
    if (clock.note!==undefined) requests.push(pilotCell_(t.r,2,'note',clock.note));
  }
  return requests;
}

// Import the map, ingredients and three estimated salts on the pasted row.
// Neither Life nor Philosopher's Salt can be inferred from Plotter.
function pilotImport_(model, row, url) {
  const {sub,fx,tickets} = model;
  const ticket = tickets.find(t=>t.r===row);
  if (!ticket || !ticket.open || !fx.intersects(ticket.er,2,2) ||
      !sub.intersects(row,12,12) || !url || typeof url !== 'string' ||
      (sub.cell(row,12).userEnteredValue || {}).stringValue !== url) return [];
  const current = c => {
    const v = sub.cell(row,c);
    if (v.userEnteredValue && v.userEnteredValue.formulaValue) throw Error('Formula in an input cell.');
    if (!v.userEnteredValue && !v.effectiveValue) return '';
    // A cell with a hidden or empty displayed value is still occupied.
    return v.formattedValue || '[occupied]';
  };
  const state = {url,base:current(5),
    amounts:Array.from({length:61},(_,i)=>current(21+i)),
    names:Array.from({length:63},(_,i)=>sub.display(3,21+i))};
  const {writes,poured} = pyTomePlotterPlan_(state,url,true);
  const wetLabel=tomeNamedRules_(sub.cell(row,14))?tomeRuleName_(3,'W'):'W';
  if (poured && current(17)==='' && !sub.cell(row,17).note) writes.push([17,wetLabel]);
  return writes.map(([col,v])=>{
    const map = col===5 && ['Water','Oil','Wine'].includes(v);
    const quantity = col>=21 && col<=81 && Number.isSafeInteger(v) && v>0;
    const wet = col===17 && v===wetLabel;
    if (!(map || quantity || wet) || !sub.intersects(row,col,col) || current(col)!=='')
      throw Error('Unexpected Plotter target.');
    return pilotCell_(row,col,'userEnteredValue',map||wet ? {stringValue:v} : {numberValue:v});
  });
}

// Store the local calendar day as an ordinary Sheets date. Never fill old
// submissions during sync or assign a moving TODAY() value to an unused row.
function pilotDay_(zone) {
  const day=Utilities.formatDate(new Date(),zone,'yyyy-MM-dd');
  return Date.parse(day+'T00:00:00Z')/86400000+25569;
}

function pilotDraft_(model,target,edit,day) {
  const {sub,fx,tickets}=model;
  const t=tickets.find(v=>v.id===target.id);
  if (!t || t.r!==target.r || t.er!==target.er || !t.open || t.locked ||
      !fx.intersects(t.er,2,2) || !sub.intersects(t.r,13,13)) return [];
  const {col,effect,value,importUrl,rename}=edit, r=t.r;
  if(rename && (!effect || !fx.names || col!==2))return [];
  const tab=effect?fx:sub, row=effect?t.er+(rename?1:0):r;
  if (!tab.intersects(row,col,col)) return [];
  const changed=tab.cell(row,col).userEnteredValue||{};
  if (changed.formulaValue || String(changed.stringValue??changed.numberValue??'')!==String(value??'')) return [];
  const requests=importUrl?pilotImport_(model,r,importUrl):[];
  // A delayed clear must never replace a more recent name. The caller
  // validates the same plan on a second read under the project lock.
  if(rename && !value && !tab.cell(row,col).userEnteredValue)
    return [pilotResetName_(t.er)];
  const stamp=sub.cell(r,13);
  if (value && !stamp.userEnteredValue && !stamp.effectiveValue && !stamp.note &&
      Number.isSafeInteger(day)) requests.push(pilotCell_(r,13,'userEnteredValue',{numberValue:day}));
  if (!importUrl && (effect || col<21)) return requests;
  const items=Array.from({length:63},(_,i)=>{
    const input=sub.cell(r,i+21).userEnteredValue;
    if(!input) return 0;
    return input.numberValue??(/^\d+$/.test(input.stringValue||'')?Number(input.stringValue):NaN);
  });
  for (const {updateCells:q} of requests) {
    const i=q.range.startColumnIndex-20;
    if (i>=0) items[i]=q.rows[0].values[0].userEnteredValue.numberValue;
  }
  if (!items.every(n=>Number.isSafeInteger(n)&&n>=0)) return requests;
  const named=tomeNamedRules_(sub.cell(r,14));
  const {type,salt}=tomeChallenges_(items,named);
  for (const [c,raw] of [[15,type],[19,salt]]) {
    const code=named?tomeRuleName_(c-14,raw):raw;
    const cell=sub.cell(r,c), prior=cell.userEnteredValue?.stringValue;
    // Only update an earlier suggestion while it still matches its marker.
    const marker=v=>'Suggested from quantities · '+v;
    if (!sub.intersects(r,c,c) || (cell.note && cell.note!==marker(prior)) ||
        (cell.userEnteredValue && (!prior || cell.note!==marker(prior))) ||
        (prior||'')===code) continue;
    requests.push({updateCells:{range:{sheetId:TOME_SUB,startRowIndex:r-1,endRowIndex:r,
      startColumnIndex:c-1,endColumnIndex:c},fields:'userEnteredValue,note',
      rows:[{values:[code?{userEnteredValue:{stringValue:code},note:marker(code)}:{}]}]}});
  }
  return requests;
}

function pilotApply_(requests) {
  if (requests.length) Sheets.Spreadsheets.batchUpdate({requests},TOME_COPY);
}

function pilotResetName_(er) {
  return {updateCells:{range:{sheetId:TOME_FX,startRowIndex:er,endRowIndex:er+1,
    startColumnIndex:1,endColumnIndex:2},rows:[{values:[{userEnteredValue:{formulaValue:tomeNameFormula_(er)}}]}],
    fields:'userEnteredValue,note,textFormatRuns,userEnteredFormat.textFormat.link'}};
}

// Only clear the inputs already open to contributors. The ticket and review
// decision stay in their protected cells. A controller can retire the ID later.
function pilotWithdrawal_(model,er) {
  const {sub,fx,tickets}=model;
  const t=tickets.find(item=>item.er===er);
  if (!t || !t.open || t.locked || pilotAccess_(model).length ||
      (fx.cell(er,3).userEnteredValue || {}).stringValue!=='Confirm withdrawal') return null;
  const snapshot=[t.id,t.r,t.status], requests=[];
  for (const [tab,row,lo,hi] of [[sub,t.r,4,5],[sub,t.r,12,13],[sub,t.r,15,83],[fx,er,2,3],[fx,er,9,49]]) {
    const values=[];
    for (let col=lo; col<=hi; col++) {
      const c=tab.cell(row,col);
      snapshot.push([c.userEnteredValue,c.hyperlink,c.note]);
      values.push({});
    }
    requests.push({updateCells:{range:{sheetId:tab.id,startRowIndex:row-1,endRowIndex:row,
      startColumnIndex:lo-1,endColumnIndex:hi},rows:[{values}],
      fields:'userEnteredValue,note,textFormatRuns,userEnteredFormat.textFormat.link'}});
  }
  if(fx.names) {
    const name=fx.cell(er+1,2);
    snapshot.push([name.userEnteredValue,name.hyperlink,name.note]);
    requests.push(pilotResetName_(er));
  }
  return {id:t.id,snapshot:JSON.stringify(snapshot),requests};
}

function pilotWithdrawEdit_(er) {
  return pilotMutex_(()=>{
    const target=pilotModel_(pilotRead_()).tickets.find(t=>t.er===er);
    if (!target || !target.open || target.locked) return;
    const read=()=>pilotWithdrawal_(pilotModel_(pilotRead_(target.r,er)),er);
    const first=read();
    if (!first || first.id!==target.id) return;
    const final=read();
    if (final && first.snapshot===final.snapshot) pilotApply_(final.requests);
  });
}

function pilotMutex_(fn) {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(15000)) throw Error('Busy. Check the ticket and run syncTomePilot.');
  try { return fn(); } finally { lock.releaseLock(); }
}

function syncTomePilot() {
  return pilotSyncReviews_();
}

function pilotSyncReviews_(row,oldValue) {
  return pilotMutex_(()=>{
    // Recycled tickets use a formula which also represents an empty draft.
    const formula = row && oldValue==='=IF(C'+row+'="Add effects","","Pending")';
    const model = pilotModel_(pilotRead_(null,null,formula ? row : null));
    const recipe = formula && model.sub.display(row,3);
    const pending = oldValue==='Pending' || (recipe && recipe!=='Add effects');
    pilotApply_(pilotReview_(model,pending ? row : undefined));
    const after = pilotModel_(pilotRead_());
    if (pilotReview_(after).length) throw Error('Review state changed. Run syncTomePilot again.');
    const open = after.tickets.filter(t=>t.open).length;
    console.log('Verified both tabs. '+open+' open tickets, '+(after.tickets.length-open)+' locked.');
  });
}

function tomePilotEdit(e) {
  if (!e || !e.source || e.source.getId() !== TOME_COPY || !e.range ||
      e.range.getNumRows() !== 1 || e.range.getNumColumns() !== 1) return;
  const row = e.range.getRow(), col = e.range.getColumn();
  const tab=e.range.getSheet().getSheetId();
  if (tab===TOME_FX && col===3 && row>=6 && row<=204 && row%2===0 &&
      e.oldValue==='Withdraw draft' && e.value==='Confirm withdrawal') return pilotWithdrawEdit_(row);
  const effect=tab===TOME_FX;
  const rename=effect && col===2 && row>=7 && row<=205 && row%2===1;
  const er=rename?row-1:row;
  if (effect) {
    if (!rename && (row<6 || row>204 || row%2 || !(col===2 || (col>=9&&col<=49)) || !e.value)) return;
  } else {
    if (tab!==TOME_SUB || row<6 || row>105) return;
    if (col===2) return e.value==='Accepted' ? pilotSyncReviews_(row,e.oldValue) : syncTomePilot();
    if (![4,5,12].includes(col) && !(col>=21 && col<=83)) return;
    if (col===12 && (e.oldValue || typeof e.value!=='string' ||
        !/^https?:\/\/(?:beta\.)?potionous\.app\/plotter\/?\?/i.test(e.value))) return;
  }
  pilotMutex_(()=>{
    const first=pilotModel_(pilotRead_(effect?null:row));
    const target=first.tickets.find(t=>effect?t.er===er:t.r===row);
    if (!target || !target.open) return;
    const day=pilotDay_(e.source.getSpreadsheetTimeZone());
    const edit={col,effect,rename,value:e.value,importUrl:!effect&&col===12?e.value:null};
    const read=()=>pilotModel_(pilotRead_(target.r,effect?er:null));
    let plan;
    try { plan=pilotDraft_(effect?read():first,target,edit,day); }
    catch (_) { console.log('Unrecognized route or occupied inputs. Use manual entry.'); return; }
    if (!plan.length) return;
    if (JSON.stringify(plan)!==JSON.stringify(pilotDraft_(read(),target,edit,day))) return;
    pilotApply_(plan);
  });
}

function pilotTriggers_() {
  return ScriptApp.getProjectTriggers().filter(t=>t.getHandlerFunction()==='tomePilotEdit' &&
    t.getEventType()===ScriptApp.EventType.ON_EDIT && t.getTriggerSourceId()===TOME_COPY);
}

function installTomePilot() {
  syncTomePilot();
  const triggers = pilotTriggers_();
  if (!triggers.length)
    ScriptApp.newTrigger('tomePilotEdit').forSpreadsheet(TOME_COPY).onEdit().create();
  if (triggers.length>1) throw Error('Duplicate pilot triggers. Run stopTomePilot, then install again.');
  console.log('Tome pilot installed. Test Reviewing on an unused ticket.');
}

function stopTomePilot() {
  pilotTriggers_().forEach(t=>ScriptApp.deleteTrigger(t));
  console.log('Edit trigger removed. Current sheet protections remain in force.');
}
