// Offline end-to-end test. Supply a private snapshot and optional [page,row,col,value] samples.
// The mock has no network client. The job can only commit to this in-memory worksheet.
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {simulate,execute,python}=require('../tools/tome_refresh.cjs');
const {verifyTargets}=require('../tools/tome_sheets.cjs');
const {methodColumns,dateColumn}=require('../tools/tome_master.cjs');
const {addSource}=require('../tools/tome_sources.cjs');
const read=path=>JSON.parse(fs.readFileSync(path,'utf8'));
const raw=read(process.argv[2]);
const schema=python();
const ids=raw.submissions.filter(row=>row[1]?.formattedValue==='Pending').map(row=>row[0].formattedValue);
const snapshot=simulate(raw,ids);
const targets=new Map();
const literal=v=>v?.numberValue??v?.stringValue;
const cell=x=>({userEnteredValue:x==null?undefined:typeof x==='object'?x:typeof x==='number'?{numberValue:x}:{stringValue:x}});
if(process.argv[3])for(const [p,r,c,v] of read(process.argv[3]))targets.set([p,r,c].join(','),cell(v));
let writes=0,summary;
const mock={
  read:async()=>structuredClone(snapshot),
  readLinks:async()=>new Map(), // This fixture models values, not the live link surface.
  checkTargets:async(result,after)=>{
    const changes=result.delta?.checks||[];
    if(process.argv[3]||after)verifyTargets(changes,targets,after);
    const {before,after:next}=result.calculation;
    const matrix=Object.keys(next.low);
    summary={duplicates:result.receipts.filter(r=>r.status==='Duplicate').map(r=>r.ticket),
      newSlots:matrix.filter(k=>!before.low[k]).length,
      replacements:matrix.filter(k=>before.low[k]&&before.low[k][0]!==next.low[k][0]).length,
      machines:Object.entries(next.tables).map(([k,t])=>t.machine.reduce((total,s,i)=>total+
        s[2].filter((pick,j)=>pick?.[0]!==before.tables[k].machine[i][2][j]?.[0]).length,0)),
      saltOrders:next.salts.map((s,i)=>s.orders.map((o,j)=>
        o.slots.filter((slot,n)=>slot[1]!==before.salts[i].orders[j].slots[n][1]).length)),
      changedCells:changes.length};
  },
  write:async requests=>{
    writes++;
    const rows=new Map();
    const index=snapshot.sourceIndex,jumps=[];
    const columns=index?[10,12]:methodColumns;
    for(const q of requests){
      // The value map below simulates cell updates. Formatting and protection
      // behaviour are deliberately left to online testing.
      if(index&&q.insertDimension?.range.sheetId===722406342){
        const {startIndex,endIndex}=q.insertDimension.range;
        index.rows.splice(startIndex-4,0,...Array(endIndex-startIndex).fill(null));
        index.size+=endIndex-startIndex;
      }
      if(index&&q.appendDimension?.sheetId===722406342){
        if(q.appendDimension.dimension==='COLUMNS')index.width=(index.width||6)+q.appendDimension.length;
        else index.size+=q.appendDimension.length;
      }
      if(!q.updateCells)continue;
      const {start,range,rows:block,fields}=q.updateCells;
      const page=(range||start).sheetId-722406320;
      const row=(range?.startRowIndex??start?.rowIndex)+1;
      const col=(range?.startColumnIndex??start?.columnIndex)+1;
      if(page===22){
        if(row<5)continue;
        const values=block[0].values,uri=k=>values[k].userEnteredFormat.textFormat.link.uri;
        if(values.length===1)index.rows[row-5].back=uri(0);
        else index.rows[row-5]={uid:literal(values[0].userEnteredValue),urls:values.slice(4).map((_,i)=>uri(4+i)),back:uri(0),
          values:values.map(v=>literal(v.userEnteredValue))};
        continue;
      }
      for(const [j,line] of block.entries())for(const [i,c] of line.values.entries()){
        const r=row+j,k=col+i;
        if(page===20){
          if(k===1 && fields==='note'){
            assert.match(c.note,/Locked on both tabs/);
            snapshot.submissions[r-6][0].note=c.note;
            continue;
          }
          assert.equal(k,2);
          const status=literal(c.userEnteredValue);
          snapshot.submissions[r-6][1]={...c,formattedValue:status};
        } else if(page>=17){
          assert.ok(page<=19);
          if(r===1){assert.equal(k,9);continue;}
          const key=[page-17,r].join(',');
          const old=snapshot.entries.find(e=>e[1]===page-17&&e[2]===r);
          if(k===dateColumn){
            const uid=old?.[0]??rows.get(key)?.[0];
            (snapshot.recipeDates??={})[uid]=c.userEnteredValue;
            continue;
          }
          if(index&&[10,12].includes(k)&&/^(Plotter|Media) ×\d+$/.test(literal(c.userEnteredValue))){
            jumps.push([page-17,r,k,c]);continue;
          }
          const slot=columns.indexOf(k);
          if(slot!==-1&&snapshot.methodSlots){
            const uid=old?.[0]??rows.get(key)?.[0];
            const slots=snapshot.methodSlots[uid]??=Array(columns.length).fill('');
            const url=c.userEnteredFormat?.textFormat?.link?.uri||'';
            if(old&&slots[slot]!=='')assert.equal(slots[slot],url);
            slots[slot]=url;
            if(old)continue;
          }
          assert.ok(!old,'overwriting existing recipe');
          if(!rows.has(key))rows.set(key,[]);
          rows.get(key)[k-1]=literal(c.userEnteredValue);
        } else {
          assert.ok(page>=0&&page<=15);
          const key=[page,r,k].join(',');
          const old=targets.get(key)||{};
          for(const f of fields.split(',')){
            if(f==='userEnteredFormat.textFormat.link')old.hyperlink=c.userEnteredFormat?.textFormat?.link?.uri;
            else old[f]=c[f];
          }
          targets.set(key,old);
        }
      }
    }
    for(const [key,r] of rows){
      const [tab,index]=key.split(',').map(Number);
      if(snapshot.sourceIndex)r.splice(12,0,null,null,null,null,null);
      const pairs=(a,b)=>r.slice(a,b).flatMap((n,i)=>n?[[i,n]]:[]);
      snapshot.entries.push([r[0],tab,index,r[1],[],r[8],pairs(83,124),pairs(20,78),pairs(78,83),r[18],r[17]]);
      if(snapshot.sizes)snapshot.sizes[tab]=Math.max(snapshot.sizes[tab],index);
    }
    for(const {moveDimension:m} of requests)if(m){
      const tab=m.source.sheetId-722406337,from=m.source.startIndex+1,to=m.destinationIndex+1;
      assert.ok(tab===0||tab===1);
      for(const e of snapshot.entries)if(e[1]===tab){
        if(e[2]===from)e[2]=to;
        else if(e[2]>=to&&e[2]<from)e[2]++;
      }
    }
    if(index){
      for(const [tab,r,k,c] of jumps){
        const [uid]=snapshot.entries.find(e=>e[1]===tab&&e[2]===r);
        snapshot.jumps[uid+'#'+columns.indexOf(k)]={url:c.userEnteredFormat.textFormat.link.uri,label:literal(c.userEnteredValue)};
      }
      for(const slots of Object.values(snapshot.methodSlots))slots.length=2;
      for(const {uid,urls} of index.rows)for(const url of urls.slice(1))addSource(snapshot.methodSlots[uid],url,true);
    }
  }
};
(async()=>{
  assert.equal(raw.submissions.filter(r=>r[1]?.formattedValue==='Accepted').length,0);
  const before=await execute({read:async()=>({...raw,pilotSheets:[]})},false,{schema});
  assert.equal(before.requests,0);
  const batch=await execute(mock,true,{schema});
  const repeat=await execute(mock,true,{schema});
  assert.equal(repeat.requests,0);
  assert.equal(batch.accepted,ids.length);
  assert.equal(writes,1);
  console.log(JSON.stringify({mode:'offline',initial:before.requests,simulated:batch.accepted,
    filed:batch.Filed,byLibrary:batch.byLibrary,library:snapshot.entries.length,
    matrix:batch.matrix,requests:batch.requests,...summary,repeated:repeat.requests},null,2));
})().catch(e=>{console.error(e);process.exitCode=1});
