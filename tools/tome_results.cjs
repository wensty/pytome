// Translate a pair of calculated catalogs to small updates on the existing pilot layouts.
// Coordinates below are one-based. Never move a row, recreate a sheet or write a comment.
'use strict';
const {isDeepStrictEqual:same}=require('node:util');
const {sheetId,anchor,lowlanderRuns}=require('./tome_master.cjs');
const baseId=722406320;
const bases=['Water','Oil','Wine','Unknown'];
const baseColors=['B4CEE6','EAC47F','D8ACAD','F1B077'];
function resultFormat(p,c,v){
  if(p<2||p>15)return;
  const ss=p===3||p===4;
  if(c===(ss?11:9)&&bases.includes(v)){
    const hex=baseColors[bases.indexOf(v)];
    return {backgroundColor:Object.fromEntries(['red','green','blue'].map((k,i)=>
      [k,parseInt(hex.slice(i*2,i*2+2),16)/255]))};
  }
  if(typeof v==='number'&&v>0&&(ss?c>=13:c>=14&&c<=76)){
    const fmt={horizontalAlignment:'CENTER',verticalAlignment:'MIDDLE',textFormat:{bold:true,fontSize:10}};
    if(ss)fmt.numberFormat={type:'NUMBER',pattern:'#,##0'};
    return fmt;
  }
}
const salts=['Void Salt','Moon Salt','Sun Salt','Life Salt',"Philosopher's Salt"];
const roman=['','I','II','III'];
const keyNames=['NormalIng','NormalCost','DullIng','DullCost','HighlanderIng','HighlanderCost'];
const letters=n=>(n>26?letters(Math.floor((n-1)/26)):'')+String.fromCharCode(65+(n-1)%26);
const link=uri=>({link:{uri},underline:true});
const val=v=>v==null?{}:{userEnteredValue:typeof v==='number'?{numberValue:v}:
  typeof v==='string'?{stringValue:v}:v};
const sameValue=(a,b)=>typeof a==='number'&&typeof b==='number'?Math.abs(a-b)<1e-8:a===b;
const grid=(p,r,c)=>({sheetId:baseId+p,startRowIndex:r-1,endRowIndex:r,startColumnIndex:c-1,endColumnIndex:c});
const combined=(h,s)=>h.concat(s.map(([i,v])=>[58+i,v]));
const sparse=a=>a.flatMap((v,i)=>v?[[i,v]]:[]);
const add=(list)=>list.reduce((a,b)=>{
  a.eq+=b.eq;a.gold+=b.gold;
  for(const [i,n] of b.items)a.counts[i]+=n;
  return a;
},{eq:0,gold:0,counts:Array(63).fill(0)});

function resultChanges(snapshot,schema,entries,routes,before,after) {
  const {order,axes,ss,book}=snapshot;
  const {effects,herbs}=schema, names=herbs.concat(salts);
  const records=new Map(entries.map(row=>[row[0],row]));
  const source=uid=>{const [,tab,row]=records.get(uid);return anchor(book,sheetId(tab),'A'+row)};
  const describe=tiers=>tiers.map(([i,t])=>effects[i]+' '+roman[t]).join(' · ');
  const route=uid=>routes[uid]||source(uid);
  const rows=new Map(axes.rows.map(([b,e],i)=>[bases.indexOf(b)+','+effects.indexOf(e),i+5]));
  const cols=herbs.map(h=>axes.cols.indexOf(h)+6);
  if(rows.size!==83 || axes.rows.length!==83 || [...rows.keys()].some(k=>k.includes('-')) ||
     cols.length!==58 || cols.some(c=>c<6)) throw Error('Unexpected Lowlander axes');
  const ssIds=ss.map(name=>names.indexOf(name));
  if(new Set(ssIds).size!==ss.length || ssIds.some(i=>i<0))throw Error('Unknown Skirt columns');
  const requests=[],checks=[],counts={},expansions=[];
  const used=solution=>new Set(solution.orders.flatMap(o=>combined(o.herbs,o.salts).map(([i])=>i)));
  // Keep the existing ingredient columns in place. Insert new ingredient types before salts.
  const extra=[...used(after.salts[0])].filter(i=>!ssIds.includes(i)).sort((a,b)=>a-b);
  for(const i of extra){
    const saltAt=ssIds.findIndex(x=>x>=58);
    const j=i>=58||saltAt<0?ssIds.length:saltAt;
    const start=12+j,range={sheetId:baseId+3,dimension:'COLUMNS',startIndex:start,endIndex:start+1};
    requests.push({insertDimension:{range,inheritFromBefore:true}});
    const src=grid(3,1,start);src.endRowIndex=192;
    requests.push({copyPaste:{source:src,destination:{...src,startColumnIndex:start,endColumnIndex:start+1},
      pasteType:'PASTE_FORMAT'}});
    ssIds.splice(j,0,i);expansions.push(i);
  }
  for(const i of used(before.salts[0]))if(!ss.includes(names[i]))throw Error('Skirt layout is out of date');

  function project(calc,isNew){
    const cells=new Map();
    function put(p,r,c,v,detail={}) {
      const key=[p,r,c].join(',');
      if(cells.has(key))throw Error('Duplicate output cell '+key);
      cells.set(key,{p,r,c,v,...detail});
    }
    function inputs(p,r,start,indices,items,zeros=false){
      const byId=new Map(items);
      indices.forEach((i,j)=>{
        if(!isNew&&p===3&&extra.includes(i))return;
        const n=byId.get(i);
        if(n||zeros)put(p,r,start+j,n||0);
      });
    }
    const all=names.map((_,i)=>i);
    const low=Object.entries(calc.low);
    const byBase=[0,0,0];
    for(const [key,[uid,n,t]] of low){
      const [b,e,h]=key.split(',').map(Number),r=rows.get(b+','+e);
      if(!r||!cols[h])throw Error('Missing matrix slot '+key);
      byBase[b]++;
      const label=n+' '+roman[t];
      put(1,r,cols[h],label,{uid,runs:lowlanderRuns(label,route(uid),source(uid))});
    }
    put(0,4,3,low.length+' combinations');
    put(1,3,1,low.length+' combinations\n\nCollect only the effect you want. Other effects along the route are optional. A blank cell means no recipe is on file.');
    byBase.forEach((n,i)=>put(1,1,15+i*3,bases[i]+'  ·  '+n));
    const inputList=items=>items.map(([i,n])=>names[i]+' × '+n).join('  ·  ');
    function quantities(p,r,items,total) {
      const desc=inputList(items),long=desc.length>107&&p!==2;
      if(p!==2||!total)put(p,r,13,long?items.length+' inputs   ·   Hover for full list':desc,
        {note:long?desc:undefined});
      inputs(p,r,14,all,items,p===2&&total);
      put(p,r,77,Math.sqrt(items.filter(([i])=>i<58).reduce((a,[,n])=>a+n*n,0)));
    }
    function choice(p,r,uid) {
      // A permanent ID also works if the original submission later disappears.
      put(p,r,12,uid,{uid,runs:[{startIndex:0,format:link(source(uid))}]});
    }
    function single(p,r,pick){
      const [uid]=pick, rec=records.get(uid),items=combined(rec[7],rec[8]);
      const [eq,gold]=calc.values[uid];
      put(p,r,1,undefined,{url:route(uid)});
      put(p,r,9,bases[rec[5]]);
      put(p,r,10,eq);put(p,r,11,gold);
      choice(p,r,uid);quantities(p,r,items,false);
      return {eq,gold,items};
    }
    function total(p,r,list){
      const {eq,gold,counts}=add(list),items=sparse(counts);
      put(p,r,10,p===2?Number(eq.toFixed(5)):eq);put(p,r,11,p===2?Number(gold.toFixed(6)):gold);
      quantities(p,r,items,true);
      return {eq,gold,items};
    }
    keyNames.forEach((key,k)=>{
      const table=calc.tables[key],page=k===0?2:k+4;
      total(page,46,order.map((name,j)=>single(page,5+j,table.strong[effects.indexOf(name)])));
      const p=10+k,carry=[];
      let r=5;
      for(const [,parent,slots] of table.machine){
        const header=r++;if(parent!=null)r++;
        const valid=[];
        for (const pick of slots) {
          if (pick) valid.push(single(p,r,pick));
          r++; // Impossible slots still occupy one row.
        }
        const own=total(p,header,valid);
        carry.push(parent==null?own:total(p,header+1,[own,carry[parent]]));
      }
      if(r!==118)throw Error('Unexpected machine layout');
      total(p,r,[carry[9],carry[4]]);
    });
    for(const [k,solution] of calc.salts.entries()){
      const p=3+k,ids=k?all:ssIds;
      const active=[...used(solution)];
      put(p,1,13,'Batch inputs    ·    '+active.filter(i=>i<58).length+' ingredients and '+active.filter(i=>i>=58).length+' salts in use');
      let row=9;
      function extraIcons(r) {
        if(p!==3||!isNew)return;
        for(const i of extra)put(p,r,13+ids.indexOf(i),{formulaValue:"='Normal III'!$"+letters(i+14)+'$4'});
      }
      extraIcons(2);
      for (const [i,o] of solution.orders.entries()){
        if(o.slots.length!==[10,23,32,47,59][i])throw Error('Salt orders changed');
        put(0,13+i,7+k,solution.yields[i]);
        const r=i+3,items=combined(o.herbs,o.salts);
        put(p,r,4,o.raw);put(p,r,6,o.total);put(p,r,8,solution.yields[i]);
        put(p,r,10,inputList(o.salts.map(([j,n])=>[j+58,n])));
        inputs(p,r,13,ids,items);
        // The section header sums one potion per slot, including repeated PTs.
        // Only the summary above uses the solver's rounded batch quantities.
        const header=row,perOrder=Array(63).fill(0);
        extraIcons(row+1);row+=2;
        for(const [,uid,required] of o.slots){
          const entry=records.get(uid),tiers=entry[6];
          const icons=tiers.flatMap(([e,t])=>Array(t).fill(e));
          put(p,row,3,undefined,{url:route(uid),note:same(tiers,required)?undefined:'Required · '+describe(required)});
          for(let j=0;j<6;j++){
            const v=icons.length>6&&j===5?'+'+(icons.length-5):j<icons.length?
              {formulaValue:"='Normal III'!$B$"+(5+order.indexOf(effects[icons[j]]))}:null;
            put(p,row,4+j,v);
          }
          put(p,row,10,describe(tiers));put(p,row,11,bases[entry[5]]);
          const perPotion=combined(entry[7],entry[8]);
          choice(p,row,uid);inputs(p,row,13,ids,perPotion);
          for(const [id,n] of perPotion)perOrder[id]+=n;
          row++;
        }
        const ingredients=perOrder.slice(0,58).reduce((a,n)=>a+n,0);
        put(p,header,4,o.slots.length+' slots  ·  '+ingredients+' ingredients');
        inputs(p,header,13,ids,sparse(perOrder),true);
      }
    }
    return cells;
  }
  const left=project(before,false),right=project(after,true);
  for(const key of new Set([...left.keys(),...right.keys()])){
    const old=left.get(key),next=right.get(key);
    if(same(old,next))continue;
    const {p,r,c}=next||old;
    const fields=[],cell={};
    if(!sameValue(old?.v,next?.v)&&!same(old?.v,next?.v)){
      fields.push('userEnteredValue');Object.assign(cell,val(next?.v));
    }
    if(old?.note!==next?.note){
      fields.push('note');if(next?.note)cell.note=next.note;
    }
    if(old?.url!==next?.url){
      fields.push('userEnteredFormat.textFormat.link');
      if(next?.url)cell.userEnteredFormat={textFormat:link(next.url)};
    }
    if(old?.runs||next?.runs){
      fields.push('textFormatRuns');if(next?.runs)cell.textFormatRuns=next.runs;
    }
    if(!fields.length)continue;
    const fmt=resultFormat(p,c,next?.v);
    if(fmt){
      cell.userEnteredFormat=fmt;
      for(const k of Object.keys(fmt))fields.push('userEnteredFormat.'+k);
    }
    const addedCol=p===3&&c>=13&&expansions.includes(ssIds[c-13]);
    const oldCol=p===3&&c>=13?13+ss.indexOf(names[ssIds[c-13]]):c;
    checks.push({p,r,c,oldCol,addedCol,old,next,fields});
    requests.push({updateCells:{range:grid(p,r,c),rows:[{values:[cell]}],fields:fields.join(',')}});
    counts[p]=(counts[p]||0)+1;
  }
  return {counts,requests,checks,expansions};
}
module.exports={resultChanges,letters,baseId,keyNames,resultFormat};
