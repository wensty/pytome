// Native Sheets plans for the master tables. The caller owns network access.
const families=['Single','Legendary','Other'];
const names=['Single effect Recipes','Legendary Recipes','Custom Recipes'];
// One-based library columns. K belongs to the recipe even when it has no links.
const dateColumn=11;
const {methodColumns,sourceHeaders,sourceSlots,sourceLabels}=require('./tome_sources.cjs');
const sheetId=f=>722406337+families.indexOf(f);
const letters=n=>(n>26?letters(Math.floor((n-1)/26)):'')+String.fromCharCode(65+(n-1)%26);
const anchor=(book,id,a='A1')=>'https://docs.google.com/spreadsheets/d/'+book+'/edit#gid='+id+'&range='+a;
const rgb=h=>({red:parseInt(h.slice(0,2),16)/255,green:parseInt(h.slice(2,4),16)/255,blue:parseInt(h.slice(4),16)/255});
const elements=['Air','Magic','Water','Life','Earth','Death','Fire','Explosion'];
const colors=['CCCCCC','F2C7FF','99BEFF','6AA84F','D2B189','CAD856','DF9A52','E06666'];
const ink='693D2C',gold='F1CC83',paper='DBC4A0',pale='EBD5AE',sand='D9BD94',dark='452519',wine='742E23';

// The amount opens the route and the tier opens the record. Keep both
// targets even when a recipe has no separate Plotter link.
function lowlanderRuns(label,route,record) {
  const tier=label.indexOf(' ')+1;
  if(!tier || !record)throw Error('Check the Lowlander label and recipe link');
  const run=(startIndex,uri,fontSize,color)=>({startIndex,format:{
    fontFamily:'Arial',fontSize,bold:true,underline:false,
    foregroundColorStyle:{rgbColor:rgb(color)},link:{uri}
  }});
  return [run(0,route||record,11,dark),run(tier,record,9,'7D3E25')];
}
const value=v=>typeof v==='number'?{numberValue:v}:typeof v==='string'?{stringValue:v}:v;
const cell=(v,format,note)=>({userEnteredValue:value(v),...(format?{userEnteredFormat:format}:{}),...(note?{note}:{})});
const text=(color=dark,bold=false,size=10,url)=>({fontFamily:'Arial',fontSize:size,bold,foregroundColor:rgb(color),...(url?{link:{uri:url},underline:true}:{})});
const fmt=(bg,fg=dark,bold=false,size=10,url)=>({backgroundColor:rgb(bg),textFormat:text(fg,bold,size,url)});
const numberFormat=pattern=>({type:'NUMBER',pattern});
const border=(color='B18F67',style='SOLID')=>({style,colorStyle:{rgbColor:rgb(color)}});
function ingredientTintRules(sheetId,firstColumn,items,spans){
 const tint=hex=>Object.fromEntries(['red','green','blue'].map((name,j)=>[name,Math.round(parseInt(hex.slice(j*2,j*2+2),16)*.43+parseInt('EBD5AE'.slice(j*2,j*2+2),16)*.57)/255]));
 const changes=[];
 for(const [i,color] of colors.entries()){
   const slots=items.map((k,j)=>Math.floor(k/7)===i?j:-1).filter(j=>j>=0);
   if(!slots.length)continue;
   const ranges=spans.map(([r,last])=>({sheetId,startRowIndex:r-1,endRowIndex:last,startColumnIndex:firstColumn-1+slots[0],endColumnIndex:firstColumn+slots.at(-1)}));
   // Give quantities the same element color on both alternating row backgrounds.
   for(const [condition,backgroundColor] of [
     [{type:'BLANK'},tint(color)],
     [{type:'NUMBER_GREATER',values:[{userEnteredValue:'0'}]},rgb(color)]
   ]){
     const booleanRule={condition,format:{backgroundColor}};
     changes.push({addConditionalFormatRule:{rule:{ranges,booleanRule},index:0}});
   }
 }
 return changes;
}

function methodCell(url,label) {
  return cell(label,{textFormat:text(wine,true,label.length>8?9:10,url)});
}
// Run only after checking M–Q and retaining every extra source in the index.
// Native dimension edits move existing formula references and comments.
function compactLayout(book,id){
  const range={sheetId:id,dimension:'COLUMNS',startIndex:12,endIndex:17};
  const put=(row,col,values,fields='userEnteredValue')=>({updateCells:{
    start:{sheetId:id,rowIndex:row-1,columnIndex:col-1},rows:values.map(c=>({values:[c]})),fields}});
  return [
    {deleteDimensionGroup:{range}},
    {unmergeCells:{range:{sheetId:id,startRowIndex:0,endRowIndex:3,startColumnIndex:12,endColumnIndex:17}}},
    {deleteDimension:{range}},
    put(2,9,[cell('Select a count to compare sources.\nSingle links open directly.')]),
    put(2,16,[cell('Quantities are per potion. Row 3 lists ingredient names. CA–DO holds effect tiers.')])
  ];
}
function masterPlan(settings,entries,results,links,tab,methods={},otherNames=new Map()){
  const k=families.indexOf(tab),id=sheetId(tab),title=names[k];
  if(k<0)throw Error('Unknown recipe family');
  const open=(id,a)=>anchor(settings.sheetId,id,a);
  const records=entries.filter(row=>row[1]===tab).sort((a,b)=>a[2]-b[2]);
  const end=Math.max(records.at(-1)?.[2]||4,tab==='Other'?36:5);
  const grid=(a,b,c=a,d=b)=>({sheetId:id,startRowIndex:a-1,endRowIndex:c,startColumnIndex:b-1,endColumnIndex:d});
  const add={addSheet:{properties:{sheetId:id,title,gridProperties:{rowCount:end,columnCount:133,frozenRowCount:4,frozenColumnCount:2,hideGridlines:true,columnGroupControlAfter:true,rowGroupControlAfter:true},tabColorStyle:{rgbColor:rgb(['8A6A38','74617C','829259'][k])}}}};
  const head=Array.from({length:4},()=>({values:Array.from({length:124},()=>({}))}));
  const format=[],groups=[];
  function apply(a,b,c,d,f){format.push({repeatCell:{range:grid(a,b,c,d),cell:{userEnteredFormat:f},fields:Object.keys(f).map(t=>'userEnteredFormat.'+t).join(',')}})}
  function dim(dimension,a,b,pixelSize){format.push({updateDimensionProperties:{range:{sheetId:id,dimension,startIndex:a-1,endIndex:b},properties:{pixelSize},fields:'pixelSize'}})}
  function group(dimension,a,b){
    const range={sheetId:id,dimension,startIndex:a-1,endIndex:b};
    groups.push({addDimensionGroup:{range}},{updateDimensionGroup:{dimensionGroup:{range,depth:1,collapsed:true},fields:'collapsed'}})
  }
  function span(r,a,b,v,f,u){
    head[r-1].values[a-1]=cell(v,u?{...f,textFormat:{...f.textFormat,link:{uri:u},underline:true}}:f);
    if(b>a)format.push({mergeCells:{range:grid(r,a,r,b),mergeType:'MERGE_ALL'}});
  }
  const bar=fmt(ink,gold,true,12),header=fmt(sand,dark,true),hint=fmt(pale,ink);
  span(1,1,1,'‹   Recipe index',bar,open(722406320,'A28'));
  span(1,2,2,'Master library',bar);
  span(1,3,8,names[k],fmt(ink,'F8E5BD',true,14));
  span(1,9,12,records.length.toLocaleString('en-US')+' recipes',bar);
  span(1,13,17,'Additional sources',bar);
  span(1,18,20,'Preset rates',bar,open(722406320,'A12'));
  span(1,21,35,'Ingredients per potion   ·   58 ingredients and 5 salts',bar);
  span(1,36,83,'Back to recipe IDs',bar,open(id,'A4'));
  span(1,84,124,'Effect tiers   ·   Enter 1, 2 or 3 for each effect',bar);
  span(2,1,2,'Right-click a recipe ID to comment.',hint);
  families.forEach((f,j)=>span(2,3+2*j,4+2*j,['Single','Legendary','Custom'][j],fmt(j===k?sand:pale,wine,true,9),open(sheetId(f))));
  span(2,9,12,'Date shows the earliest known record.\nExpand M–Q for more Plotter or media links.',hint);
  span(2,13,17,'Numbers count links of the same type.\nEach link opens a separate source.',hint);
  span(2,18,20,'Use a filter view to explore recipes.',hint);
  span(2,21,36,'Expand row 3 for item names. Expand CF–DT for numeric effect tiers.',hint);
  span(2,37,83,'Salt quantities are in grains. Universal ingredients and salts use plain parchment.',hint);
  span(2,84,124,'A blank tier means the effect is absent.',hint);
  span(3,1,2,tab==='Other'?'Enter new combinations here. Leave the ID blank until registration.':'IDs stay in their original cells. Filter views preserve the shared order.',header);
  span(3,3,8,'One icon per tier',header);span(3,9,12,'Recipe details',header);span(3,13,17,'Additional sources',header);span(3,18,20,'Per potion',header);
  ['Recipe ID','Single'===tab?'Effect / tier':tab==='Legendary'?'Legendary slot':'Label'].forEach((s,i)=>span(4,i+1,i+1,s,header));
  span(4,3,8,'Effects   ·   One icon per tier',header);
  ['Base','Plotter','Date',...sourceHeaders,'Gold','Ing. equiv.','Stress'].forEach((s,j)=>span(4,j+9,j+9,s,header));
  head[3].values[dateColumn-1].note='Earliest known recipe date. New recipes use the date entered on Submission. Blank means unknown.';
  const icon=(a,color)=>cell({formulaValue:"='Normal III'!"+a},{backgroundColor:rgb(color)});
  const effColor=e=>colors[elements.indexOf(settings.elements[e])];
  const pic=e=>'$B$'+(5+settings.order.indexOf(results.effects[e]));
  const inputs=results.herbs.concat(settings.salts);
  for(let j=0;j<104;j++){
    const isItem=j<63,e=j-63,color=isItem?(colors[Math.floor(j/7)]||paper):effColor(e);
    const name=isItem?inputs[j]:results.effects[e];
    head[2].values[j+20]=cell(name,{...fmt(color,dark,true,9),textRotation:{angle:90}});
    head[3].values[j+20]=icon(isItem?'$'+letters(j+14)+'$4':pic(e),color);
  }
  const data=[];
  for(const [uid,,r,legend,refs,b,tiers,h,s,eq,cost] of records){
    const row=Array.from({length:124},()=>({}));
    for(let c=2;c<8;c++)row[c]={userEnteredFormat:{backgroundColor:rgb(paper)}};
    const full=tiers.map(([e,t])=>results.effects[e]+' '+'I'.repeat(t)).join(' · ');
    const label=legend?legend.replace('PhiloStone','Stone').replace('PhiloSalt','Philo Salt').replace(/([a-z])Salt/,'$1 Salt').replace('-',' '):full;
    row[0]=cell(uid);
    row[1]=cell(tab==='Other' ? otherNames.get(uid) || label : label,fmt(sand,ink,true,10));
    const icons=tiers.flatMap(([e,t])=>Array(t).fill(e));
    icons.slice(0,icons.length>6?5:6).forEach((e,j)=>row[2+j]=icon(pic(e),effColor(e)));
    if(icons.length>6)row[7]=cell('+'+(icons.length-5),bar,full);
    row[8]=cell(['Water','Oil','Wine','Unknown'][b],fmt(['B4CEE6','EAC47F','D8ACAD','F1B077'][b],dark,true));
    // Resolve any temporary import keys here. Only the brewing links are published.
    const keys=[uid,...refs],routes=keys.flatMap(k=>links[k]||[]),route=routes[0];
    const slots=sourceSlots([route,...keys.flatMap(k=>methods[k]||[]),...routes.slice(1)],settings.indexed);
    const labels=sourceLabels(slots);
    row[9]=cell('—');
    slots.forEach((url,j)=>{if(url&&(!settings.indexed||j<2))row[methodColumns[j]-1]=methodCell(url,labels[j]);});
    row[17]=cell(cost);row[18]=cell(eq);row[19]=cell(Math.sqrt(h.reduce((n,[,a])=>n+a*a,0)));
    h.forEach(([i,v])=>row[20+i]=cell(v));s.forEach(([i,v])=>row[78+i]=cell(v));tiers.forEach(([i,t])=>row[83+i]=cell(t));
    data.push({r,uid,values:row});
  }
  const setup={updateCells:{range:grid(1,1,4,124),rows:head,fields:'userEnteredValue,userEnteredFormat,note'}};
  const thin=border();
  apply(1,1,end,124,{horizontalAlignment:'CENTER',verticalAlignment:'MIDDLE',wrapStrategy:'CLIP'});
  apply(1,1,4,124,{wrapStrategy:'WRAP'});
  apply(5,1,end,1,fmt('E7CA8D',ink,true));
  apply(5,2,end,2,fmt(sand,ink,true));
  apply(5,3,end,8,{backgroundColor:rgb(paper)});
  apply(5,9,end,20,{backgroundColor:rgb(pale)});
  apply(5,dateColumn,end,dateColumn,{numberFormat:{type:'DATE',pattern:'yyyy-mm-dd'},textFormat:text(ink)});
  apply(5,18,end,18,{numberFormat:numberFormat('#,##0.00')});
  apply(5,19,end,19,{numberFormat:numberFormat('0.00000')});
  apply(5,20,end,20,{numberFormat:numberFormat('0.00')});
  apply(5,21,end,124,{textFormat:text(dark,true),backgroundColor:rgb(paper)});
  for(let j=0;j<8;j++)apply(5,21+j*7,end,27+j*7,{backgroundColor:rgb(colors[j])});
  format.push(...ingredientTintRules(id,21,Array.from({length:56},(_,i)=>i),[[5,end]]));
  format.push({updateBorders:{range:grid(5,1,end,124),top:thin,bottom:thin,left:thin,right:thin,innerHorizontal:thin,innerVertical:thin}});
  for(const c of [2,3,9,10,11,12,18,21,28,35,42,49,56,63,70,77,79,84]){
    format.push({updateBorders:{range:grid(4,c,end,c),left:border('926A46')}});
  }
  for(const [j,d] of data.entries()){
    if(!j||d.values[1].userEnteredValue.stringValue!==data[j-1].values[1].userEnteredValue.stringValue)
      format.push({updateBorders:{range:grid(d.r,1,d.r,124),top:border('825233')}});
  }
  format.push({updateBorders:{range:grid(4,1,4,124),bottom:border(ink,'SOLID_MEDIUM')}});
  dim('ROWS',1,end,40);dim('ROWS',1,1,46);dim('ROWS',2,2,56);dim('ROWS',3,3,164);
  for(const [a,b,w] of [[1,1,120],[2,2,165],[3,8,40],[9,9,82],[10,10,78],[11,17,88],[18,19,99],[20,20,72],[21,78,40],[79,83,65],[84,124,40]])dim('COLUMNS',a,b,w);
  dim('COLUMNS',dateColumn,dateColumn,108);
  group('ROWS',3,3);group('COLUMNS',13,17);group('COLUMNS',84,124);
  format.push({setDataValidation:{range:grid(5,84,end,124),rule:{condition:{type:'ONE_OF_LIST',values:['1','2','3'].map(userEnteredValue=>({userEnteredValue}))},strict:true,showCustomUi:false}}});
  if(k===2)format.push({setDataValidation:{range:grid(5,9,end,9),rule:{condition:{type:'ONE_OF_LIST',values:['Water','Oil','Wine','Unknown'].map(userEnteredValue=>({userEnteredValue}))},strict:true,showCustomUi:true}}});
  if(data.length)groups.push({addFilterView:{filter:{title:'Explore '+names[k],range:grid(4,1,end,124)}}});
  if(settings.indexed){
    // Set up the compact layout before writing rows. The submission publisher
    // only consumes data when appending to an already initialized sheet.
    groups.push(...compactLayout(settings.sheetId,id));
    for(const d of data)d.values.splice(12,5);
  }
  return {id,title,add,setup,data,format,groups,precision:!!settings.precision,review:!!settings.review,indexed:!!settings.indexed,frontChallenges:!!settings.frontChallenges};
}

// Only new rows receive IDs. Existing IDs and their discussion threads stay in A.
function publishRows(plan,current,{initialize=false,append=false}={}){
  if(initialize&&current.length)throw Error('Initialization requires a new sheet');
  if(!initialize&&!current.length)throw Error('Read existing recipe IDs before publishing');
  const out=[],rows=plan.data;
  for(let a=0;a<rows.length;){
    let b=a+1;
    while(b<rows.length&&rows[b].r===rows[b-1].r+1)b++;
    const block=rows.slice(a,b),start=rows[a].r-1;
    const write=(r,c,values,fields)=>out.push({updateCells:{start:{sheetId:plan.id,rowIndex:r,columnIndex:c},rows:values,fields}});
    if(initialize)write(start,0,block.map(v=>({values:[v.values[0]]})),'userEnteredValue');
    else for(const [j,v] of block.entries()){
      const present=current[start+j];
      if(present===v.uid)continue;
      if(!append||present!==undefined||current.includes(v.uid)||start+j<current.length)throw Error('Master ID mismatch in '+plan.title+' at '+v.r);
      write(start+j,0,[{values:[v.values[0]]}],'userEnteredValue');
    }
    const batch=(left,right)=>block.map(v=>({values:v.values.slice(left,right)}));
    const shift=plan.precision?4:plan.review?3:0;
    const details='userEnteredValue,userEnteredFormat.backgroundColor,userEnteredFormat.textFormat,note';
    if(plan.review)write(start,1,batch(1,2),details);
    const icons=plan.review?2:1;
    write(start,icons+shift,batch(icons,9),details);
    // Do not clear the recipe date or its notes when rebuilding the links.
    for(const [left,right] of [[9,10],[11,plan.indexed?12:17]])
      write(start,left+shift,batch(left,right),'userEnteredValue,userEnteredFormat.textFormat,note');
    const offset=plan.indexed?5:0;
    if(plan.frontChallenges){
      write(start,12+shift,batch(12,15),'userEnteredValue');
      write(start,23+shift,batch(15,119),'userEnteredValue');
    }else write(start,17-offset,batch(17-offset,124-offset),'userEnteredValue');
    a=b;
  }
  return out;
}

// One-time import of old plans. Consume temporary lookup keys before writing to Sheets.
function attachDiscussionLinks(plans,entries,settings){
  const bySource=new Map();
  for(const [uid,family,r,,refs] of entries)for(const ref of refs){
    if(bySource.has(ref))throw Error('Ambiguous origin '+ref);
    bySource.set(ref,{uid,url:anchor(settings.sheetId,sheetId(family),'A'+r)});
  }
  const requests=[];
  for(const [i,p] of plans.entries()){
    if(!p||i===0||i>=16)continue;
    const id=p.id;
    const lines=p.data.updateCells.rows;
    const range=(r,c,end=r,last=c)=>({sheetId:id,startRowIndex:r-1,endRowIndex:end,startColumnIndex:c-1,endColumnIndex:last});
    const put=(r,c,x,fields)=>requests.push({updateCells:{range:range(r,c),rows:[{values:[x]}],fields}});
    if(i===1){
      const values=[];
      for(let ri=4;ri<lines.length;ri++){
        const cells=[];
        for(let j=5;j<lines[ri].values.length;j++){
          const v=lines[ri].values[j],n=v.note?.match(/Recipe Dump · Row (\d+)/)?.[1];
          if(!n){cells.push({});continue}
          const d=bySource.get('R'+n);
          if(!d)throw Error('Missing master source R'+n);
          const route=v.textFormatRuns?.[0]?.format?.link?.uri;
          if(!v.textFormatRuns){
            const prev=v.userEnteredFormat.textFormat;
            v.userEnteredFormat={...v.userEnteredFormat,textFormat:{...prev,link:undefined}};
          }
          v.textFormatRuns=lowlanderRuns(v.userEnteredValue.stringValue,route,d.url);
          delete v.note;
          cells.push({textFormatRuns:v.textFormatRuns});
        }
        values.push({values:cells});
      }
      requests.push({updateCells:{range:range(5,6,lines.length,63),rows:values,fields:'textFormatRuns,note'}});
      const hint=lines[1].values[5];
      hint.userEnteredValue=value('Select the amount for the route or the tier for the recipe and comments.');
      put(2,6,hint,'userEnteredValue');
      continue;
    }
    const isSalt=i===3||i===4;
    const starts=isSalt?[10,22,47,81,130]:[4];
    const width={updateDimensionProperties:{range:{sheetId:id,dimension:'COLUMNS',startIndex:11,endIndex:12},properties:{pixelSize:96},fields:'pixelSize'}};
    p.setup.push(width);requests.push(width);
    for(const r of starts){
      const head=lines[r-1].values[11];
      head.userEnteredValue=value('Recipe ID');
      delete head.note;
      put(r,12,head,'userEnteredValue,note');
    }
    let start=0,pending=[];
    const flush=()=>{
      if(!pending.length)return;
      requests.push({updateCells:{range:range(start,12,start+pending.length-1),rows:pending,fields:'userEnteredValue,userEnteredFormat.textFormat,textFormatRuns,note'}});
      pending=[];
    };
    for(const [idx,row] of lines.entries()){
      const x=row.values[11],key=x?.userEnteredValue?.stringValue;
      if(!key||!/^[RSX]\d+$/.test(key)){flush();continue}
      const dest=bySource.get(key);
      if(!dest)throw Error('No master entry for '+key);
      x.userEnteredValue=value(dest.uid);
      x.userEnteredFormat={...x.userEnteredFormat,textFormat:text(wine,true)};
      x.textFormatRuns=[{startIndex:0,format:text(ink,true,10,dest.url)}];
      delete x.note;
      if(!pending.length)start=idx+1;
      pending.push({values:[x]});
    }
    flush();
  }
  return requests;
}

function homeLinks(plans,settings){
  const p=plans[0],r=p.data.updateCells.rows[6],sheetIdHome=p.id;
  const labels=['Master library',...names];
  const updates=[];
  for(let j=0;j<4;j++){
    const g={sheetId:sheetIdHome,startRowIndex:6,endRowIndex:7,startColumnIndex:j*2,endColumnIndex:j*2+2};
    const v=cell(labels[j],j?fmt(sand,wine,true,11,anchor(settings.sheetId,sheetId(families[j-1]))):fmt(ink,gold,true,12));
    r.values[2*j]=v;r.values[2*j+1]={};
    const b=border();
    updates.push({mergeCells:{range:g,mergeType:'MERGE_ALL'}},
       {updateCells:{start:{sheetId:sheetIdHome,rowIndex:6,columnIndex:j*2},rows:[{values:[v]}],fields:'userEnteredValue,userEnteredFormat.textFormat,userEnteredFormat.backgroundColor'}},
       {updateBorders:{range:g,left:b,right:b,top:b,bottom:b}});
  }
  const h={updateDimensionProperties:{range:{sheetId:sheetIdHome,dimension:'ROWS',startIndex:6,endIndex:7},properties:{pixelSize:43},fields:'pixelSize'}};
  updates.push(h);p.setup.push(h);
  return updates;
}
module.exports={attachDiscussionLinks,homeLinks,ingredientTintRules,masterPlan,publishRows,methodCell,methodColumns,dateColumn,anchor,sheetId,families,libraryTitles:names,lowlanderRuns,compactLayout};
