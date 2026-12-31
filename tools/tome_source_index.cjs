'use strict';
// Group by PT ID and source type. Each source gets its own column.
const {isPlotter,sourceLabels,addSource}=require('./tome_sources.cjs');
const {sheetId,anchor,families}=require('./tome_master.cjs');
const indexId=722406342,indexTitle='Source Index',maxRows=20000;
const headings=['Recipe ID','Recipe','Base','Source','Link 1','Link 2'];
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
    gridProperties:{rowCount:5,columnCount:headings.length,frozenRowCount:4,hideGridlines:true},
    tabColorStyle:{rgbColor:rgb('98694A')}}}},
    {addProtectedRange:{protectedRange:{range:{sheetId:indexId},description:'PyTome · Source Index',
      warningOnly:false,editors:{users:[],groups:[],domainUsersCanEdit:false}}}},
    {updateCells:{start:{sheetId:indexId,rowIndex:0,columnIndex:0},fields:'userEnteredValue,userEnteredFormat',rows:[
      {values:[link('‹  Home',722406320,'A1'),cell('Source Index',ink,null,'FFEDC4',true,15),{},
        ...families.map((f,i)=>link(['Single','Legendary','Custom'][i],sheetId(f),'A4'))]},
      {values:[cell('Each row lists one type of source for a recipe. Select any link to open it.',paper)]},
      {values:[cell('Select a recipe ID to return to its library. Scroll right for more links.',pale)]},
      {values:headings.map(h=>cell(h,sand,null,ink,true))}
    ]}},
    ...[[1,2,3],[2,1,headings.length],[3,1,headings.length]].map(([r,c,e])=>({mergeCells:{range:range(r,c,r,e),mergeType:'MERGE_ALL'}})),
    dim('ROWS',1,1,46),dim('ROWS',2,3,32),dim('ROWS',4,4,38),
    ...[122,244,92,112,146,146].map((w,i)=>dim('COLUMNS',i+1,i+1,w))];
  return requests;
}
const simple=c=>c?.userEnteredValue?.stringValue;
function readIndex(sheet,lines,slots,jumps,book){
  const {rowCount:size,columnCount}=sheet.properties.gridProperties;
  if(size>maxRows||columnCount<6||columnCount>68||
    Array.from({length:columnCount},(_,i)=>headings[i]||'Link '+(i-3)).some((s,i)=>simple(lines[3]?.[i])!==s)||
    !sheet.protectedRanges?.some(p=>!p.warningOnly&&p.range?.sheetId===indexId&&
      Object.keys(p.range).length===1&&!p.unprotectedRanges?.length))
    throw Error('Check source index and protection');
  const rows=[],seen=new Set();
  for(const [i,line] of lines.slice(4).entries()){
    const filled=c=>c?.userEnteredValue||c?.note||c?.hyperlink;
    if(!line.some(filled))continue;
    const uid=simple(line[0]),arr=slots[uid],p=['Plotter','Media'].indexOf(simple(line[3])),key=uid+'#'+p;
    const end=line.findLastIndex(filled)+1,urls=line.slice(4,end).map(c=>c?.hyperlink);
    if(i!==rows.length||!/^PT-\d+$/.test(uid)||!arr||p<0||seen.has(key)||end>columnCount||
       urls.length<2||new Set(urls).size!==urls.length||line.some(c=>c?.userEnteredValue?.formulaValue)||
       urls.some(u=>!/^https?:\/\/[^\s/]+(?:[/?#]|$)/i.test(u)||isPlotter(u)!==(p===0)||arr.includes(u))||
       (seen.has(uid)&&rows.at(-1)?.uid!==uid))throw Error('Check source index records');
    if(jumps[key]?.url!==anchor(book,indexId,'A'+(i+5)))throw Error('Check link to source index');
    arr[p]=urls[0];
    for(const url of urls.slice(1))addSource(arr,url,true);
    seen.add(key);
    seen.add(uid);
    rows.push({uid,urls,back:line[0].hyperlink,values:line.slice(0,end).map(simple)});
  }
  for(const [key,c] of Object.entries(jumps)){
    const [uid,p]=key.split('#');
    if(!seen.has(key)||c.label!==jumpLabel(slots[uid],+p))throw Error('Check master source count');
  }
  return {size,width:columnCount,rows};
}
const jumpLabel=(slots,p)=>(p?'Media':'Plotter')+' ×'+slots.filter(u=>u&&isPlotter(u)===(p===0)).length;
function sourceRow(book,{uid,title,base,tab,row},p,urls){
  const labels=sourceLabels(urls);
  return [cell(uid,'E7CA8D',anchor(book,sheetId(tab),'A'+row)),cell(title,sand,null,ink,true),
    cell(base,({Water:'B4CEE6',Wine:'D8ACAD',Oil:'EAC47F'})[base]||paper,null,ink,true),
    cell(p?'Media':'Plotter',pale),...urls.map((url,i)=>cell(labels[i],'F7E4AE',url))];
}
const border={style:'SOLID',colorStyle:{rgbColor:rgb('B18F67')}};
const grid=r=>({updateBorders:{range:r,top:border,bottom:border,left:border,right:border,
  innerHorizontal:border,innerVertical:border}});
// Append columns for new links. Only a new category needs a new row in an existing PT block.
function indexUpdates(book,index,records,review=false){
  const {rows,size,width=6}=index,requests=[],groups=new Map(),expected=[];
  for(const old of rows){
    if(!groups.has(old.uid))groups.set(old.uid,[]);
    groups.get(old.uid).push(old);
  }
  let last=width;
  for(const {uid,slots} of records.values()){
    if(slots.length<=2)continue;
    if(slots.filter(Boolean).length>64)throw Error('Source limit exceeded');
    if(!groups.has(uid))groups.set(uid,[]);
    for(const p of [0,1])last=Math.max(last,4+slots.filter(u=>u&&isPlotter(u)===(p===0)).length);
  }
  if(last>width){
    const columns=Array.from({length:last-width},(_,i)=>width+i+1);
    requests.push({appendDimension:{sheetId:indexId,dimension:'COLUMNS',length:last-width}},
      dim('COLUMNS',width+1,last,146),
      {updateCells:{range:range(1,width+1,4,last),fields:'userEnteredValue,userEnteredFormat',rows:[
        ...[ink,paper,pale].map(bg=>({values:columns.map(()=>cell('',bg))})),
        {values:columns.map(c=>cell('Link '+(c-4),sand,null,ink,true))}]}},grid(range(5,width+1,size,last)));
  }
  let start=5,count=size;
  for(const [uid,existing] of groups){
    const record=records.get(uid);
    if(!record)throw Error('Missing source index record');
    const {slots,tab,row,jumps}=record;
    const lists=[0,1].map(p=>slots.filter(u=>u&&isPlotter(u)===(p===0)));
    const order=existing.map(old=>isPlotter(old.urls[0])?0:1);
    for(const p of [0,1])if(lists[p].length>1&&!order.includes(p))order.push(p);
    const n=order.length;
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
      requests.push(dim('ROWS',at,at+diff-1,42),grid(range(at,1,at+diff-1,last)));
    }
    for(const [j,p] of order.entries()){
      const old=existing[j],urls=lists[p],col=(p?12:10)+(review?3:0);
      if(urls[0]!==slots[p]||old?.urls.some((u,k)=>urls[k]!==u))throw Error('Preserve existing index order');
      const url=anchor(book,indexId,'A'+(start+j)),label=jumpLabel(slots,p);
      const saved=jumps?.[uid+'#'+p];
      if(saved?.url!==url||saved?.label!==label)requests.push({updateCells:{range:range(row,col,row,col,sheetId(tab)),
        fields:'userEnteredValue,userEnteredFormat.textFormat',rows:[{values:[cell(label,paper,url,wine,true,9)]}]}});
      const values=sourceRow(book,record,p,urls),back=values[0].userEnteredFormat.textFormat.link.uri;
      expected.push({uid,urls,back,values:values.map(simple)});
      if(!old||values.some((v,k)=>simple(v)!==old.values[k])){
        requests.push({updateCells:{range:range(start+j,1,start+j,values.length),fields:'userEnteredValue,userEnteredFormat',rows:[{values}]}});
      }else if(old.back!==back){
        requests.push({updateCells:{range:range(start+j,1),fields:'userEnteredFormat.textFormat.link',rows:[{values:[values[0]]}]}});
      }
    }
    start+=n;
  }
  return {requests,expected};
}
module.exports={indexId,indexTitle,headings,setupIndex,readIndex,indexUpdates};
