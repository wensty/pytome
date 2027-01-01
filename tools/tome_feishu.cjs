'use strict';
// Only this protected, owner-only queue can turn an FS transport request into an approval.
const {createHash}=require('node:crypto');
const {tomeRuleName_}=require('./tome_challenges.cjs');
const sheetId=722406344;
const hash=data=>createHash('sha256').update(JSON.stringify(data)).digest('hex');
function check(ok){ if(!ok) throw Error('Check Feishu review queue'); }
function owner(sheet,description){
  const p=sheet.protectedRanges?.find(x=>x.description===description);
  check(p && !p.warningOnly && p.range?.sheetId===sheet.properties.sheetId &&
    Object.keys(p.range).length===1 && p.editors?.users?.length===1 &&
    !p.editors.groups?.length && !p.editors.domainUsersCanEdit);
  return p.editors.users[0];
}
function reviews(sheets){
  const find=id=>sheets.find(s=>s.properties.sheetId===id);
  const q=find(sheetId),sub=find(722406340);
  check(q?.properties.title==='Mirror review' && sub &&
    owner(q,'pyTome / Feishu owner review')===owner(sub,'PyTome pilot · Submission') &&
    !q.protectedRanges.find(p=>p.description==='pyTome / Feishu owner review').unprotectedRanges?.length);
  const block=q.data[0];
  check(block.startRow===3 && !block.startColumn);
  const [header,...rows]=block.rowData;
  check(header.values[0].userEnteredValue.stringValue==='Ticket' &&
    header.values[15].userEnteredValue.stringValue==='Digest');
  return rows.flatMap(({values=[]},i)=>{
    const row=Array.from({length:16},(_,col)=>{
      const v=values[col]?.userEnteredValue;
      check(!v || typeof v.stringValue==='string');
      return v?.stringValue||'';
    });
    if(row.every(v=>!v))return [];
    const [ticket,status,pt]=row;
    const slot=String(i+1).padStart(3,'0');
    check((ticket==='FS-'+slot || ticket==='M-'+slot) &&
      /^[a-f0-9]{16,32}$/.test(row[13]) && hash([ticket,...row.slice(3,12),row[13],row[14]])===row[15]);
    if(status==='Filed'){
      check(/^PT-\d+$/.test(pt) && Number.isFinite(Date.parse(row[12])));
      return [{ticket,status,pt,source:i+5,revision:row[13],time:row[12]}];
    }
    if(status!=='Accepted')return [];
    check(!pt && !row[12]);
    const data=JSON.parse(row[14]);
    check(data.name===row[3] && data.date===row[11] &&
      Array.isArray(data.urls) && JSON.stringify(data.urls)===JSON.stringify(row.slice(9,11).filter(Boolean)));
    return [{ticket,status,source:i+5,revision:row[13],data}];
  });
}

function asInputs(reviews,order){
  const cell=v=>v===''?{}:{userEnteredValue:typeof v==='string'?{stringValue:v}:{numberValue:v},formattedValue:String(v)};
  return reviews.filter(t=>t.status==='Accepted').map(t=>{
    const {base,items,tiers,name,date,actions,urls}=t.data;
    const vector=(a,n,max)=>Array.isArray(a)&&a.length===n&&a.every(x=>Number.isSafeInteger(x)&&x>=0&&x<=max);
    check([0,1,2].includes(base)&&vector(items,63,Number.MAX_SAFE_INTEGER)&&vector(tiers,41,3)&&
      actions.length===4 && name.length<=120 && urls.length<=2);
    const row=Array.from({length:83},()=>({})), detail=Array.from({length:49},()=>({}));
    row[0]=cell(t.ticket);row[1]=cell('Accepted');row[4]=cell(['Water','Oil','Wine'][base]);row[12]=cell(date);
    for(const url of urls){
      const plot=/^https:\/\/(beta\.)?potionous\.app\/plotter[?#]/.test(url);
      check(plot||/^https:\/\/((www\.|m\.)?bilibili\.com|b23\.tv)\//.test(url));
      const index=plot?11:3;
      check(!row[index].userEnteredValue);row[index]=cell(url);
    }
    [2,3,4,6].forEach((field,i)=>row[field+13]=cell(tomeRuleName_(field,actions[i])));
    items.forEach((n,i)=>row[20+i]=cell(n));
    order.forEach((k,i)=>detail[8+i]=cell(tiers[k]));
    const final=detail.slice(); final[1]=cell(name);
    return {row,detail,final,external:t};
  });
}

function stamp(r,now){
  r.stamp=now.toISOString();
  return [[1,'Filed'],[2,r.uid],[12,r.stamp]].map(([columnIndex,stringValue])=>({updateCells:{
    start:{sheetId,rowIndex:r.remote.source-1,columnIndex},fields:'userEnteredValue',
    rows:[{values:[{userEnteredValue:{stringValue}}]}]}}));
}
module.exports={reviews,asInputs,stamp};
