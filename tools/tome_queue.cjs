// Owner maintenance, kept out of the edit trigger. Supply pilotModel_ built
// from the complete A5:CE105 and A3:BB205 grids, with native protection data.
// The same batch moves the two sets of inputs and their edit permissions.
const {tomeNameFormula_,customName}=require('./tome_names.cjs');
function compactQueue(model, ids, pilotAccess, refill=true) {
  const {sub,fx,tickets} = model;
  const removed = tickets.filter(t=>ids.has(t.id));
  if (!removed.length || removed.length!==ids.size || removed.some(t=>!t.locked || t.open))
    throw Error('Lock the ticket before removal');
  if (pilotAccess(model).length) throw Error('Sync protections before reordering the queue');
  // Use only the actual numbered positions. Sort each grid independently,
  // so a missing pair cannot send the next recipe into an unformatted gap.
  const positions=key=>tickets.map(t=>t[key]).sort((a,b)=>a-b);
  const rows=positions('r'), pairs=positions('er');
  const last=rows.at(-1), final=pairs.at(-1);
  if ((!refill && tickets.length<2) || !sub.cell(last,14).userEnteredValue?.formulaValue ||
      !fx.cell(final,54).userEnteredValue?.formulaValue || !fx.cell(final+1,9).userEnteredValue?.formulaValue)
    throw Error('Read both full grids before retiring a ticket');
  const keep=tickets.filter(t=>!ids.has(t.id));
  const compact=key=>{
    const slots=positions(key);
    return new Map([...keep].sort((a,b)=>a[key]-b[key]).map((t,i)=>[t.id,slots[i]]));
  };
  const r=compact('r'), er=compact('er');
  const next=keep.map(t=>({...t,r:r.get(t.id),er:er.get(t.id)}));
  let serial=Math.max(...tickets.map(t=>Number(t.id.slice(4))));
  if (refill) for (let i=keep.length;i<tickets.length;i++) {
    if (!Number.isSafeInteger(++serial)) throw Error('Ticket number overflow');
    next.push({id:'SUB-'+String(serial).padStart(3,'0'),r:rows[i],er:pairs[i],open:true,locked:false,status:undefined});
  }
  const requests = [];
  function write(tab,r,c,values,fields='userEnteredValue,note') {
    requests.push({updateCells:{range:{sheetId:tab.id,startRowIndex:r-1,endRowIndex:r,
      startColumnIndex:c-1,endColumnIndex:c-1+values.length},rows:[{values}],fields}});
  }
  function input(cell) {
    const {userEnteredValue,note,textFormatRuns,userEnteredFormat}=cell;
    if (userEnteredValue?.formulaValue) throw Error('Review formula in a movable input first');
    const link=userEnteredFormat?.textFormat?.link;
    return {...(userEnteredValue?{userEnteredValue}:{}),...(note?{note}:{}),
      ...(textFormatRuns?.length?{textFormatRuns}:{}),
      ...(link?{userEnteredFormat:{textFormat:{link}}}:{})};
  }
  function moveInputs(tab,from,to,blocks) {
    for (const [lo,hi] of blocks) {
      const values = Array.from({length:hi-lo+1},(_,i)=>from ? input(tab.cell(from,lo+i)) : {});
      if (values.every((v,i)=>JSON.stringify(v)===JSON.stringify(input(tab.cell(to,lo+i))))) continue;
      write(tab,to,lo,values,'userEnteredValue,note,textFormatRuns,userEnteredFormat.textFormat.link');
      // Clearing text runs in the same update can remove a whole-cell link.
      // Restore those links separately, without flattening rich-text spans.
      values.forEach((v,i)=>{
        if (v.userEnteredFormat && !v.textFormatRuns)
          write(tab,to,lo+i,[{userEnteredFormat:v.userEnteredFormat}],'userEnteredFormat.textFormat.link');
      });
    }
  }
  function moveName(from,to) {
    if(!fx.names)return;
    const source=from && fx.cell(from+1,2);
    const name=source && customName(source,from);
    const next=name ? input(source) : {userEnteredValue:{formulaValue:tomeNameFormula_(to)}};
    write(fx,to+1,2,[next],'userEnteredValue,note,textFormatRuns,userEnteredFormat.textFormat.link');
  }
  // Leave calculated cells and the hidden lookup tables anchored in place.
  // The two tabs can have different orders. Never infer one from the other.
  const byId=new Map(tickets.map(t=>[t.id,t]));
  for (const t of next) {
    const old=byId.get(t.id);
    if (old?.r!==t.r) {
      const a = {userEnteredValue:{stringValue:t.id}};
      const status = old && sub.cell(old.r,2);
      if (old && sub.cell(old.r,1).note) a.note=sub.cell(old.r,1).note;
      let b;
      if (!old || status.userEnteredValue?.formulaValue) {
        if (old && status.userEnteredValue.formulaValue!=='=IF(C'+old.r+'="Add effects","","Pending")')
          throw Error('Unknown status formula');
        b={userEnteredValue:{formulaValue:'=IF(C'+t.r+'="Add effects","","Pending")'}};
        if (status?.note) b.note=status.note;
      } else b=input(status);
      write(sub,t.r,1,[a,b]);
      moveInputs(sub,old?.r,t.r,[[4,5],[12,13],[15,83]]);
    }
    if (old?.er!==t.er) {
      const at=fx.cell(t.er,1), previous=fx.display(t.er,1);
      const formula=at.userEnteredValue?.formulaValue;
      if (!formula || formula.split('"'+previous+'"').length!==3) throw Error('Check effect editor link');
      const a={userEnteredValue:{formulaValue:formula.replaceAll('"'+previous+'"','"'+t.id+'"')}};
      if (old && fx.cell(old.er,1).note) a.note=fx.cell(old.er,1).note;
      write(fx,t.er,1,[a]);
      moveInputs(fx,old?.er,t.er,[[2,3],[9,49]]);
      moveName(old?.er,t.er);
    }
  }
  if (!refill) {
    // Retain spare grid capacity, without allocating a new ticket or touching
    // lookup columns to the right of the input grids.
    write(sub,last,1,Array.from({length:83},()=>({})),
      'userEnteredValue,note,textFormatRuns,userEnteredFormat.textFormat.link');
    write(fx,final,1,[{}]);
    moveInputs(fx,null,final,[[2,3],[9,49]]);
    moveName(null,final);
    for (const [sheetId,r,n] of [[sub.id,last,1],[fx.id,final,2]])
      requests.push({updateDimensionProperties:{range:{sheetId,dimension:'ROWS',startIndex:r-1,endIndex:r+n-1},
        properties:{hiddenByUser:true},fields:'hiddenByUser'}});
  }
  requests.push(...pilotAccess({sub,fx,tickets:next}));
  return {remaining:next.length,requests,next};
}

function retireSubmission(model, ticket, pilotAccess) {
  return compactQueue(model,new Set([ticket]),pilotAccess,false);
}

module.exports={retireSubmission,compactQueue};
