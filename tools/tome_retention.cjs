'use strict';
const {isDeepStrictEqual:same}=require('node:util');
const {pilotModel_,pilotAccess_,pilotCell_}=require('./tome_access.cjs');
const {tomeClock_}=require('./tome_clock.cjs');
const {compactQueue}=require('./tome_queue.cjs');
const {customName,tomeNameFormula_}=require('./tome_names.cjs');

// Called just before publication, after the last preflight. The status and
// clock must commit together even if the runner stops before compaction.
function stampReceipts(result,submissions,now) {
  for (const r of result.receipts) {
    if(r.remote){
      result.requests.push(...require('./tome_feishu.cjs').stamp(r,now));
      continue;
    }
    const status=submissions[r.source-6][1];
    if (tomeClock_(r.ticket,'Accepted',status.note,now).unknown) throw Error('Review the existing status note');
    const change=result.requests.map(q=>q.updateCells).find(c=>
      c?.range?.sheetId===722406340 && c.range.startRowIndex===r.source-1 && c.range.startColumnIndex===1);
    if (change?.rows[0].values[0].userEnteredValue?.stringValue!==r.status)
      throw Error('Missing completion status');
    r.stamp=tomeClock_(r.ticket,r.status,null,now).note;
    change.fields='userEnteredValue,note';
    change.rows[0].values[0].note=r.stamp;
  }
}

function checkedQueue(book) {
  const m=pilotModel_(book,book.spreadsheetId);
  if (!m.fx.names || pilotAccess_(m).length) throw Error('Synchronize both pilot protections first');
  return m;
}

// Compare editable values by ticket, including literal dates, manual names,
// whole-cell URLs and individual rich-text links. Calculated labels can change.
function contents({sub,fx},t) {
  const fields=(tab,r,cols)=>cols.flatMap(([lo,hi])=>{
    const items=[];
    for(let k=lo;k<=hi;k++){
      const c=tab.cell(r,k),v=c.userEnteredValue;
      const link=c.userEnteredFormat?.textFormat?.link?.uri;
      if(v||c.note||link||c.textFormatRuns?.length)
        items.push([k,v,c.note,link,c.textFormatRuns]);
    }
    return items;
  });
  return [sub.cell(t.r,1).note,fx.cell(t.er,1).note,customName(fx.cell(t.er+1,2),t.er),
    fields(sub,t.r,[[4,5],[12,13],[15,83]]),fields(fx,t.er,[[2,3],[9,49]])];
}

function queuePlan(m,now) {
  const remove=new Set(), notes=new Map();
  let started=0;
  for (const t of m.tickets) {
    const clock=tomeClock_(t.id,t.status,m.sub.cell(t.r,2).note,now);
    if (!clock.due && clock.note===undefined) continue;
    if (clock.due || clock.note) {
      if (t.open || !t.locked || m.sub.cell(t.r,1).note!=='PyTome · '+t.id+' · Locked on both tabs.')
        throw Error('Missing completion lock receipt');
    }
    if (clock.due) remove.add(t.id);
    else {
      notes.set(t.id,clock.note);
      if (clock.note) started++;
    }
  }
  const {requests,next}=remove.size ? compactQueue(m,remove,pilotAccess_) : {requests:[],next:m.tickets};
  // A newly declined ticket can move during the same run. Stamp its destination.
  // Only surviving drafts carry inputs, lock receipts and clocks forward.
  const previous=new Map(m.tickets.filter(t=>!remove.has(t.id)).map(t=>[t.id,t]));
  const expected=next.map(t=>{
    const old=previous.get(t.id);
    if(notes.has(t.id)) requests.push(pilotCell_(t.r,2,'note',notes.get(t.id)));
    const note=notes.get(t.id)??(old && m.sub.cell(old.r,2).note);
    return {t,note,inputs:old?contents(m,old):[undefined,undefined,'',[],[]]};
  });
  if (Buffer.byteLength(JSON.stringify(requests))>1900000) throw Error('Oversized queue change');
  return {requests,expected,retired:remove.size,started};
}

async function maintainQueue(client,apply,now) {
  const book=await client.readQueue();
  const plan=queuePlan(checkedQueue(book),now);
  const {requests,retired,started}=plan;
  const summary={retired,started,requests:requests.length,applied:false};
  if (!apply || !requests.length) return summary;
  if (!same(book,await client.readQueue())) throw Error('Queue changed before cleanup');
  await client.write(requests);
  const m=checkedQueue(await client.readQueue());
  const actual=new Map(m.tickets.map(t=>[t.id,t]));
  if (actual.size!==plan.expected.length) throw Error('Check queue capacity');
  for (const {t,note,inputs} of plan.expected) {
    const saved=actual.get(t.id);
    if (!same(saved,t)) throw Error('Check moved ticket and protections');
    if ((m.sub.cell(t.r,2).note||'')!==(note||'')) throw Error('Check moved clock');
    if (!same(contents(m,t),inputs)) throw Error('Check moved inputs and links');
    if (!t.status && t.open && !inputs[2] && m.fx.cell(t.er+1,2).userEnteredValue?.formulaValue &&
        m.fx.cell(t.er+1,2).userEnteredValue.formulaValue!==tomeNameFormula_(t.er))
      throw Error('Check the destination name formula');
  }
  return {...summary,applied:true};
}
module.exports={maintainQueue,stampReceipts};
