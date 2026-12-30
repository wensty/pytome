'use strict';
// Only additional sources live here. Column E mirrors the corresponding primary
// link so a guest can compare routes without expanding a protected group.
const {isPlotter,sourceLabels,routeHints}=require('./tome_sources.cjs');
const {sheetId,anchor,families}=require('./tome_master.cjs');
const indexId=722406342,indexTitle='Source Index',maxRows=20000;
const headings=['Recipe ID','Recipe','Base','Source','First link','Extra link','First difference'];
const ink='693D2C',gold='F9D48B',wine='742E23',sand='D9BD94',pale='F6E6C6',paper='EBD5AE';
const rgb=h=>Object.fromEntries(['red','green','blue'].map((k,i)=>[k,parseInt(h.slice(i*2,i*2+2),16)/255]));
const range=(row,col,end=row,last=col,id=indexId)=>({sheetId:id,startRowIndex:row-1,endRowIndex:end,
  startColumnIndex:col-1,endColumnIndex:last});
function cell(value,bg,link,fg=link?wine:ink,bold=!!link,fontSize=10){
  return {userEnteredValue:{stringValue:value},userEnteredFormat:{
    backgroundColor:rgb(bg),horizontalAlignment:'CENTER',verticalAlignment:'MIDDLE',wrapStrategy:'CLIP',
    textFormat:{fontFamily:'Arial',fontSize,bold,foregroundColor:rgb(fg),...(link?{link:{uri:link},underline:true}:{})}}};
}
const dim=(dimension,a,b,pixelSize)=>({updateDimensionProperties:{
  range:{sheetId:indexId,dimension,startIndex:a-1,endIndex:b},properties:{pixelSize},fields:'pixelSize'}});
function setupIndex(book){
  const link=(title,id,addr)=>cell(title,ink,anchor(book,id,addr),gold);
  const requests=[{addSheet:{properties:{sheetId:indexId,title:indexTitle,index:4,
    gridProperties:{rowCount:5,columnCount:7,frozenRowCount:4,hideGridlines:true},
    tabColorStyle:{rgbColor:rgb('98694A')}}}},
    {addProtectedRange:{protectedRange:{range:{sheetId:indexId},description:'PyTome · Source Index',
      warningOnly:false,editors:{users:[],groups:[],domainUsersCanEdit:false}}}},
    {updateCells:{start:{sheetId:indexId,rowIndex:0,columnIndex:0},fields:'userEnteredValue,userEnteredFormat',rows:[
      {values:[link('‹  Home',722406320,'A1'),cell('Source Index',ink,null,'FFEDC4',true,15),{},{},
        ...families.map((f,i)=>link(['Single','Legendary','Custom'][i],sheetId(f),'A4'))]},
      {values:[cell('Each row pairs an additional source with the first link of the same type. Select a recipe ID to return to its library.',paper)]},
      {values:[cell('Plotter previews compare recorded steps. They do not predict potion effects or confirm a challenge.',pale)]},
      {values:headings.map(h=>cell(h,sand,null,ink,true))}
    ]}},
    ...[[1,2,4],[2,1,7],[3,1,7]].map(([r,c,e])=>({mergeCells:{range:range(r,c,r,e),mergeType:'MERGE_ALL'}})),
    dim('ROWS',1,1,46),dim('ROWS',2,3,32),dim('ROWS',4,4,38),
    ...[116,172,76,86,100,104,238].map((w,i)=>dim('COLUMNS',i+1,i+1,w))];
  return requests;
}
const simple=c=>c?.userEnteredValue?.stringValue;
function readIndex(sheet,lines,slots,jumps,book){
  const {rowCount:size,columnCount}=sheet.properties.gridProperties;
  if(size>maxRows||columnCount!==7||headings.some((s,i)=>simple(lines[3]?.[i])!==s)||
    !sheet.protectedRanges?.some(p=>!p.warningOnly&&p.range?.sheetId===indexId&&
      Object.keys(p.range).length===1&&!p.unprotectedRanges?.length))
    throw Error('Check source index and protection');
  const rows=[],seen=new Set();
  for(const [i,line] of lines.slice(4).entries()){
    if(!line.some(c=>c.userEnteredValue||c.note||c.hyperlink))continue;
    const uid=simple(line[0]),url=line[5]?.hyperlink,arr=slots[uid];
    if(i!==rows.length||!/^PT-\d+$/.test(uid)||!arr||!/^https?:\/\/[^\s/]+(?:[/?#]|$)/i.test(url)||
        arr.includes(url)||line.some(c=>c.userEnteredValue?.formulaValue)||
        (seen.has(uid)&&rows.at(-1)?.uid!==uid))throw Error('Check source index records');
    const p=isPlotter(url)?0:1,primary=line[4]?.hyperlink,key=uid+'#'+p;
    if(!/^https?:\/\/[^\s/]+(?:[/?#]|$)/i.test(primary)||isPlotter(primary)!==(p===0)||primary===url||
       simple(line[3])!==(p?'Media':'Plotter'))throw Error('Check primary source in index');
    if(!seen.has(key)){
      if(jumps[key]?.url!==anchor(book,indexId,'A'+(i+5)))throw Error('Check link to source index');
      arr[p]=primary;
      seen.add(key);
    }
    if(arr[p]!==primary)throw Error('Conflicting primary sources');
    seen.add(uid);
    arr.push(url);
    rows.push({uid,url,back:line[0].hyperlink,values:line.map(simple)});
  }
  for(const [key,c] of Object.entries(jumps)){
    const [uid,p]=key.split('#');
    if(!seen.has(key)||c.label!==jumpLabel(slots[uid],+p))throw Error('Check master source count');
  }
  return {size,rows};
}
const jumpLabel=(slots,p)=>(p?'Media':'Plotter')+' ×'+slots.filter(u=>u&&isPlotter(u)===(p===0)).length;
function extraRow(book,record,slots,labels,i){
  const {uid,title,base,tab,row}=record,plot=isPlotter(slots[i]),p=plot?0:1;
  const {step,hints}=plot?routeHints([slots[p],slots[i]]):{};
  const diff=step?'Step '+step+'   ·   '+hints.join('  →  '):plot?'See routes':'—';
  const route=j=>cell(labels[j].split('\n')[0],j===p?paper:'F7E4AE',slots[j]);
  return [cell(uid,'E7CA8D',anchor(book,sheetId(tab),'A'+row)),cell(title,sand,null,ink,true),
    cell(base,({Water:'B4CEE6',Wine:'D8ACAD',Oil:'EAC47F'})[base]||paper,null,ink,true),
    cell(plot?'Plotter':'Media',pale),route(p),route(i),cell(diff,paper,null,ink,!!step,9)];
}
// Add to the end of each existing PT block using native inserts. Preserve every
// existing row, including its notes and comments. New blocks append in ticket order.
function indexUpdates(book,index,records){
  const {rows,size}=index,requests=[],groups=new Map(),expected=[];
  for(const old of rows){
    if(!groups.has(old.uid))groups.set(old.uid,[]);
    groups.get(old.uid).push(old);
  }
  for(const record of records.values())if(record.slots.length>2&&!groups.has(record.uid))groups.set(record.uid,[]);
  let start=5,count=size;
  for(const [uid,existing] of groups){
    const record=records.get(uid);
    if(!record||existing.some((x,j)=>record.slots[j+2]!==x.url))throw Error('Preserve existing index order');
    const {slots,tab,row,jumps}=record,labels=sourceLabels(slots),n=slots.length-2;
    if(start+n-1>maxRows)throw Error('Source index capacity exceeded');
    const diff=n-existing.length,at=start+existing.length;
    if(diff>0){
      if(at<=rows.length+4+(count-size)){
        requests.push({insertDimension:{range:{sheetId:indexId,dimension:'ROWS',startIndex:at-1,endIndex:at-1+diff},inheritFromBefore:true}});
        count+=diff;
      }else if(at+diff-1>count){
        requests.push({appendDimension:{sheetId:indexId,dimension:'ROWS',length:at+diff-1-count}});
        count=at+diff-1;
      }
      requests.push(dim('ROWS',at,at+diff-1,42));
      const border={style:'SOLID',colorStyle:{rgbColor:rgb('B18F67')}};
      requests.push({updateBorders:{range:range(at,1,at+diff-1,7),top:border,bottom:border,left:border,right:border,
        innerHorizontal:border,innerVertical:border}});
    }
    for(const [p,col] of [10,12].entries()){
      const first=slots.findIndex((u,i)=>i>=2&&isPlotter(u)===(p===0));
      if(first<0)continue;
      const url=anchor(book,indexId,'A'+(start+first-2)),label=jumpLabel(slots,p);
      const saved=jumps?.[uid+'#'+p];
      if(saved?.url!==url||saved?.label!==label)requests.push({updateCells:{range:range(row,col,row,col,sheetId(tab)),
        fields:'userEnteredValue,userEnteredFormat.textFormat',rows:[{values:[cell(label,paper,url,wine,true,9)]}]}});
    }
    for(let j=0;j<n;j++){
      const old=existing[j],values=extraRow(book,record,slots,labels,j+2),back=values[0].userEnteredFormat.textFormat.link.uri;
      expected.push({uid,url:slots[j+2],back,values:values.map(simple)});
      if(!old||values.some((v,k)=>simple(v)!==old.values[k])){
        requests.push({updateCells:{range:range(start+j,1,start+j,7),fields:'userEnteredValue,userEnteredFormat',rows:[{values}]}});
      }else if(old.back!==back){
        requests.push({updateCells:{range:range(start+j,1),fields:'userEnteredFormat.textFormat.link',rows:[{values:[values[0]]}]}});
      }
    }
    start+=n;
  }
  return {requests,expected};
}
module.exports={indexId,indexTitle,headings,setupIndex,readIndex,indexUpdates};
