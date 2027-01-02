'use strict';
// Narrow REST adapter for the two-tab English submission pilot. Never follow URLs from cells.
const {letters,baseId,keyNames}=require('./tome_results.cjs');
const {families,libraryTitles,methodColumns,dateColumn,anchor}=require('./tome_master.cjs');
const {sourceHeaders}=require('./tome_sources.cjs');
const {indexTitle,indexId,readIndex}=require('./tome_source_index.cjs');
const {TOME_SUB_NAME,TOME_FX_NAME}=require('./tome_access.cjs');
const {tomeClock_}=require('./tome_clock.cjs');
const {amountRule}=require('./tome_submissions.cjs');
const {tomeNamedRules_,tomeRuleCode_}=require('./tome_challenges.cjs');
const tabNames=['Home','Dull Lowlander','Normal III','Salty Skirt','Salty X','Normal III · Gold',
  'Dull III · Ingredients','Dull III · Gold','Highlander III · Ingredients','Highlander III · Gold',
  ...['Normal','Dull','Highlander'].flatMap(m=>['Ingredients','Gold'].map(v=>'Machine · '+m+' · '+v)),
  null,...libraryTitles,TOME_SUB_NAME,TOME_FX_NAME,indexTitle];
// Offset 16 is retired. Never shift the stable tab IDs after it.
const name=p=>p===24?'Mirror review':tabNames[p];
const ref=(p,range)=>"'"+name(p)+"'!"+range;
const value=c=>c?.userEnteredValue?.numberValue??c?.userEnteredValue?.stringValue??c?.userEnteredValue?.formulaValue??null;
const lines=b=>(b.rowData||[]).map(row=>row.values||[]);
const numbers=(r,a,b)=>{
  const out=[];
  for(let i=a;i<b;i++){
    const v=value(r[i]);
    if(v==null||v===0)continue;
    if(!Number.isSafeInteger(v)||v<0)throw Error('Non-integer master input');
    out.push([i-a,v]);
  }
  return out;
};
function homePrices(rows,herbs) {
  // A47:H70, in seven groups of icon, name and price, then two universals.
  if(herbs.length!==58)throw Error('Check the ingredient list');
  return herbs.map((herb,i)=>{
    const r=i<56?3*(i%7):22, c=i<56?Math.floor(i/7):i-56;
    const price=value(rows[r+1]?.[c]);
    if(!herb || value(rows[r]?.[c])!==herb || !Number.isFinite(price) || price<=0)
      throw Error('Check Home ingredient '+letters(c+1)+(r+47));
    return price;
  });
}
// The compact salt table points to the canonical icon columns. Notes are for people.
function skirtColumns(cells,header) {
  const icons=new Map(header.slice(0,63).map((label,i)=>[letters(i+14),label]));
  const names=cells.map(cell=>{
    const m=/^='Normal III'!\$?([A-Z]+)\$?4$/.exec(cell?.userEnteredValue?.formulaValue||'');
    return m&&icons.get(m[1]);
  });
  if(!names.length||names.some(n=>!n)||new Set(names).size!==names.length)
    throw Error('Check the Salty Skirt icon references');
  return names;
}

// A recipe has exactly one tier vector, so a mode and metric can share their
// current winners between the single-effect and machine tables.
function rankingIds(sheets) {
  const byPage=new Map(sheets.map(s=>[s.properties.sheetId-baseId,s]));
  return Object.fromEntries(keyNames.map((key,k)=>{
    const ids=new Set();
    for(const p of [k===0?2:k+4,10+k]){
      const data=byPage.get(p)?.data?.[0];
      if(!data||data.startColumn!==11||data.startRow!==4)throw Error('Missing ranking IDs');
      for(const [cell] of lines(data)){
        const uid=cell?.userEnteredValue?.stringValue;
        if(/^PT-\d+$/.test(uid))ids.add(uid);
      }
    }
    return [key,[...ids].sort()];
  }));
}

// Keep slot order, including repeated uses of a recipe. Headers and subtotal
// rows between batches must never shift the remaining choices.
function saltSlots(sheets) {
  return [3,4].map(p=>{
    const data=sheets.find(s=>s.properties.sheetId===baseId+p)?.data?.[0];
    if(data?.startRow!==10 || data.startColumn!==11)throw Error('Missing salt recipe slots');
    const rows=lines(data);
    let offset=0;
    return [10,23,32,47,59].map(size=>{
      const ids=Array.from({length:size},(_,i)=>value(rows[offset+i]?.[0]));
      if(ids.some(id=>typeof id!=='string'||!/^PT-\d+$/.test(id)))throw Error('Invalid salt recipe slot');
      offset+=size+2;
      return ids;
    });
  });
}

function verifyTargets(checks,actual,after) {
  for(const {p,r,c,oldCol,addedCol,old,next,fields} of checks){
    if(!after&&addedCol)continue;
    const addr=[p,r,after?c:oldCol].join(','), cell=actual.get(addr);
    if(!cell)throw Error('Missing target '+addr);
    const expected=after?next:old;
    const v=value(cell);
    if(fields.includes('userEnteredValue')){
      const want=expected?.v?.formulaValue??expected?.v??null;
      const number=typeof v==='number' && typeof want==='number' && Math.abs(v-want)<1e-6;
      if(v!==want && !number)throw Error('Check '+ref(p,letters(c)+r)+' before continuing');
    }else if(cell.userEnteredValue?.formulaValue)throw Error('Check manual formula '+addr);
    if(!after&&fields.includes('note')&&cell.note&&cell.note!==old?.note)
      throw Error('Preserve manual note at '+addr);
    if(after && expected?.url && fields.includes('userEnteredFormat.textFormat.link') &&
       cell.hyperlink!==expected.url)throw Error('Check published link '+addr);
    if(after&&expected?.runs){
      // Sheets can collapse one link covering the whole value to CellData.hyperlink.
      const single=cell.hyperlink && expected.runs.every(run=>run.format.link.uri===cell.hyperlink);
      if(!single&&expected.runs.some((run,i)=>{
        const saved=cell.textFormatRuns?.[i];
        return (saved?.startIndex??0)!==(run.startIndex??0)||saved?.format?.link?.uri!==run.format.link.uri;
      }))throw Error('Check published matrix links '+addr);
    }
    if(after&&fields.includes('note')&&(cell.note||'')!==(expected?.note||''))
      throw Error('Check published note '+addr);
  }
}

// Sheets can return several GridData blocks on one tab. Match their origins,
// including the implicit zero offsets on the first row and column.
function region(sheets,p,row,col) {
  const sheet=sheets.find(s=>s.properties.sheetId===baseId+p);
  const block=sheet?.data?.find(d=>(d.startRow??0)===row-1 && (d.startColumn??0)===col-1);
  if(!block)throw Error('Missing range at '+ref(p,letters(col)+row));
  return lines(block);
}

// Share the last partial block of one master with the next. Bound the number
// of wide rows per GET even when a master grows.
function* masterBatches(sizes,indexed=false,review=false,precision=false) {
  const limit=320;
  let batch=[],space=limit;
  for(const [k,size] of sizes.entries()){
    for(let start=5;start<=size;){
      const count=Math.min(space,size-start+1);
      batch.push({k,start,range:ref(17+k,'A'+start+(precision?':EB':review?':EA':indexed?':DX':':EC')+(start+count-1))});
      start+=count;
      space-=count;
      if(!space){yield batch;batch=[];space=limit;}
    }
  }
  if(batch.length)yield batch;
}

// The compact M/N/O layout survives retirement of the auxiliary index.
// Never infer retirement from a failed range request or a renamed tab.
function directLayout(metadata,book,jumps) {
  if(metadata?.spreadsheetId!==book || !metadata.sheets?.length)throw Error('Incomplete tab list');
  const pages=metadata.sheets.map(s=>s.properties);
  if(!pages.some(s=>s.sheetId===baseId+17&&s.title===name(17)))throw Error('Missing library');
  const indexes=pages.filter(s=>s.sheetId===indexId||s.title===indexTitle);
  if(indexes.length===1&&indexes[0].sheetId===indexId&&indexes[0].title===indexTitle)return false;
  if(indexes.length||Object.keys(jumps).length)throw Error('Unresolved source index links or tab');
  return true;
}

function sheetsClient(book,token,fetcher=fetch,sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms))){
  if(!/^[\w-]{25,100}$/.test(book||'')||!token)throw Error('Set TOME_SHEET_ID and TOME_ACCESS_TOKEN');
  const url='https://sheets.googleapis.com/v4/spreadsheets/'+book;
  const stats={reads:0,writes:0,retries:0};
  const call=async(suffix,body)=>{
    for(let attempt=0;;attempt++){
      stats[body?'writes':'reads']++;
      const response=await fetcher(url+suffix,{method:body?'POST':'GET',redirect:'error',
        headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},
        ...(body?{body:JSON.stringify(body)}:{}),signal:AbortSignal.timeout(120000)});
      if(response.ok)return response.json();
      // Never replay a batchUpdate. A failed response can follow a committed write.
      if(body||attempt>=6||![429,500,502,503,504].includes(response.status))
        throw Error('Sheets '+(body?'write':'read')+' returned '+response.status+
          (body?'. Check the workbook before retrying.':''));
      await response.body?.cancel();
      const retryAfter=Number(response.headers?.get('retry-after'))||0;
      stats.retries++;
      await sleep(Math.min(60,Math.max(2**attempt,retryAfter))*1000+Math.floor(Math.random()*1000));
    }
  };
  async function get(ranges,fields='userEnteredValue,formattedValue,effectiveValue,hyperlink,textFormatRuns,note',security=false){
    const query=new URLSearchParams({fields:'spreadsheetId,sheets(properties(sheetId,title,gridProperties(rowCount,columnCount)),'+
      (security?'protectedRanges,':'')+'data(startRow,startColumn,rowData(values('+fields+'))))'});
    for(const range of ranges)query.append('ranges',range);
    const b=await call('?'+query);
    if(b.spreadsheetId!==book)throw Error('Wrong workbook');
    for(const s of b.sheets){
      const p=s.properties.sheetId-baseId;
      if(!name(p)||s.properties.title!==name(p))throw Error('Unexpected Tome sheet');
    }
    return b.sheets;
  }
  const one=async(p,range,fields)=>lines((await get([ref(p,range)],fields))[0].data[0]);
  async function feishu(){
    if(process.env.TOME_FS_REVIEW!=='1')return [];
    return require('./tome_feishu.cjs').reviews(await get([ref(24,'A4:P104'),ref(20,'A5:B5')],'userEnteredValue',true));
  }
  async function read(){
    const pair=await get([ref(20,'A5:CE105'),ref(21,'A5:AW205')],undefined,true);
    const pilotSheets=pair.map(({properties,protectedRanges})=>({properties,protectedRanges}));
    function table(p){
      const sheet=pair.find(s=>s.properties.sheetId===baseId+p);
      const [header,...data]=lines(sheet.data[0]);
      const labels=p===20?{1:'Ticket',2:'Review',4:'Method',5:'Map',12:'Plotter URL',13:'Date',14:'Amount',21:'01',83:'Philo'}:
        {2:'Quick pick',3:'Find effect',9:'01',49:'41'};
      for(const [k,label] of Object.entries(labels))
        if(header[k-1]?.formattedValue!==label)throw Error('Check submission layout');
      return data;
    }
    const submissions=table(20),custom=table(21);
    const winnerSheets=await get([...keyNames.flatMap((_,i)=>[
      ref(i?i+4:2,'L5:L45'),ref(10+i,'L5:L117')]),ref(3,'L11:L189'),ref(4,'L11:L189')],'userEnteredValue');
    const incumbents=rankingIds(winnerSheets),publishedSalts=saltSlots(winnerSheets);
    const ssWidth=winnerSheets.find(s=>s.properties.sheetId===baseId+3).properties.gridProperties.columnCount;
    const metadata=await get([
      ref(0,'A13:H17'),ref(1,'A5:B87'),ref(1,'F3:BK3'),ref(3,'M2:'+letters(ssWidth)+'2'),
      ref(21,'I3:AW3'),ref(2,'A5:A45'),ref(0,'A47:H70'),...families.map((_,i)=>ref(17+i,'1:4'))
    ],'userEnteredValue,formattedValue');
    const at=(p,row,col)=>region(metadata,p,row,col);
    const home=at(0,13,1),axesRows=at(1,5,1),axesCols=at(1,3,6),ss=at(3,2,13);
    const order=at(21,3,9),ranking=at(2,5,1),priceData=at(0,47,1);
    const names=r=>r.map(c=>c.formattedValue);
    const effects=names(order[0]);
    if(effects.length!==41||ranking.length!==41||ranking.some((r,i)=>r[0].formattedValue!==effects[i]))
      throw Error('Check effect order');
    const entries=[],sizes=[],routes={},methodSlots={},methodCaptions={},recipeDates={},headers=[],jumps={},challenges={};
    const precision=at(17,1,1)[3][19]?.formattedValue==='Amount';
    const review=precision||at(17,1,1)[3][18]?.formattedValue==='Amount';
    const checks=precision?4:review?3:0;
    const frontChallenges=review||at(17,1,1)[3][15]?.formattedValue==='Amount';
    const indexed=at(17,1,1)[3][12+checks]?.formattedValue==='Gold',offset=indexed?5:0;
    const columns=indexed?[10,12]:methodColumns;
    // Normalize P:W or S:Z to the original trailing challenge columns for reads.
    // A response may omit empty trailing cells, including the spacer.
    const normalize=row=>frontChallenges?Array.from({length:128},(_,i)=>
      row[(i>=2?checks:0)+(i<15?i:i<120?i+8:i-105)]??{}):row;
    if(frontChallenges&&!indexed)throw Error('Unknown challenge layout');
    for (const k of families.keys()) {
      const p=k+17;
      const sh=metadata.find(s=>s.properties.sheetId===baseId+p);
      const rows=at(p,1,1),header=normalize(rows[3]),size=sh.properties.gridProperties.rowCount;
      headers.push(normalize(rows[2]).slice(20-offset,124-offset).map(c=>c.formattedValue));
      if(header[0]?.formattedValue!=='Recipe ID'||header[8]?.formattedValue!=='Base'||header[9]?.formattedValue!=='Plotter'||
         header[dateColumn-1]?.formattedValue!=='Date'||
         !(indexed?header[11]?.formattedValue==='Media'&&header[12]?.formattedValue==='Gold'&&
           sh.properties.gridProperties.columnCount===128+checks:
           sourceHeaders.every((title,i)=>header[11+i]?.formattedValue===title)||
           (header[11]?.formattedValue==='Method'&&header[16]?.formattedValue==='Method 6'))||
         header[125-offset]?.formattedValue!=='Amount'||size<5||size>20000)throw Error('Check master header or capacity');
      sizes.push(size);
    }
    let namedChallenges=false;
    for(const batch of masterBatches(sizes,indexed,review,precision)){
      const data=await get(batch.map(b=>b.range),'userEnteredValue,hyperlink,note');
      for(const {k,start} of batch){
        const p=k+17,block=region(data,p,start,1);
        for(const [j,raw] of block.entries()){
          const r=normalize(raw);
          if(review&&k===0&&start+j===5)namedChallenges=tomeNamedRules_(r[125-offset]);
          const uid=value(r[0]);
          if(!uid){
            const generated=amountRule(baseId+p,start+j,start+j,indexed,frontChallenges,review,namedChallenges,precision)[1].repeatCell.cell.userEnteredValue.formulaValue;
            if(r.some((c,i)=>c.note || (value(c)!=null && !(i===125-offset&&value(c)===generated))))
              throw Error('Unregistered master row in '+name(p));
            continue;
          }
          if(!/^PT-\d+$/.test(uid)||Object.hasOwn(methodSlots,uid))throw Error('Invalid or duplicate master ID');
          challenges[uid]=Array.from({length:7},(_,i)=>{
            const code=value(r[126-offset+i])??'';
            return review&&i<6?tomeRuleCode_(i+1,code):code;
          });
          // Null means occupied by a non-link, a note or a formula. Never overwrite it.
          const date=r[dateColumn-1];
          if(date?.userEnteredValue)recipeDates[uid]=date.userEnteredValue;
          methodCaptions[uid]=columns.map(col=>r[col-1]?.userEnteredValue?.stringValue??null);
          const slots=methodSlots[uid]=columns.map(col=>{
            const c=r[col-1];
            return c?.hyperlink || (c?.note || (c?.userEnteredValue&&value(c)!=='—')?null:'');
          });
          if(indexed)slots.forEach((url,p)=>{
            const label=methodCaptions[uid][p];
            if(url?.startsWith(anchor(book,indexId,''))||/^(Plotter|Media) ×\d+$/.test(label))
              jumps[uid+'#'+p]={url,label};
          });
          entries.push([uid,k,start+j,value(r[1]),[],value(r[8]),numbers(r,83-offset,124-offset),
            numbers(r,20-offset,78-offset),numbers(r,78-offset,83-offset),value(r[18-offset]),value(r[17-offset])]);
        }
      }
    }
    let sourceIndex;
    const directSources=indexed && review &&
      directLayout(await call('?fields=spreadsheetId,sheets(properties(sheetId,title))'),book,jumps);
    if(indexed&&!directSources){
      const sheets=await get([ref(22,'A:BP')],'userEnteredValue,hyperlink,note',true);
      sourceIndex=readIndex(sheets[0],region(sheets,22,1,1),methodSlots,jumps,book);
    }
    for(const [uid,slots] of Object.entries(methodSlots)){
      const route=slots.find(Boolean);
      if(route&&/^https?:\/\//i.test(route))routes[uid]=route;
    }
    const ingredientPrices=homePrices(priceData,headers[0].slice(0,58));
    return {book,external:await feishu(),submissions,custom,pilotSheets,home,order:effects,entries,routes,methodSlots,methodCaptions,recipeDates,challenges,frontChallenges,review,namedChallenges,sizes,headers,ingredientPrices,sourceIndex,jumps,
      precision,directSources,axes:{rows:axesRows.map(names),cols:names(axesCols[0])},ss:skirtColumns(ss[0],headers[0]),incumbents,publishedSalts};
  }
  async function checkTargets(plan,after=false){
    const checks=plan.delta?.checks||[],actual=new Map();
    // Use one span per affected row. Only compare the requested cells, never
    // the untouched gaps or columns that have not yet been inserted.
    const rows=new Map();
    for(const {p,r,c,oldCol,addedCol} of checks){
      if(!after&&addedCol)continue;
      const key=p+','+r;
      if(!rows.has(key))rows.set(key,{p,r,cols:[]});
      rows.get(key).cols.push(after?c:oldCol);
    }
    const spans=[...rows.values()];
    for(let i=0;i<spans.length;i+=55){
      const batch=spans.slice(i,i+55);
      const ranges=batch.map(({p,r,cols})=>ref(p,letters(Math.min(...cols))+r+':'+letters(Math.max(...cols))+r));
      const sheets=await get(ranges,'userEnteredValue,note,textFormatRuns,hyperlink');
      for(const {p,r,cols} of batch){
        const start=Math.min(...cols),cells=region(sheets,p,r,start)[0]||[];
        for(const c of cols)actual.set([p,r,c].join(','),cells[c-start]||{});
      }
    }
    verifyTargets(checks,actual,after);
  }
  async function readLinks(){
    const cells=new Map();
    const fields='userEnteredValue,hyperlink,textFormatRuns';
    const targets=[];
    // Recipe IDs, the optional fallback route in the effect/stage column,
    // and both clickable portions of each Lowlander cell.
    for(let p=2;p<=15;p++){
      const salt=p===3||p===4,top=salt?11:5,bottom=salt?189:p>=10?117:45;
      for(const col of [salt?3:1,12])targets.push([p,top,col,bottom,col]);
    }
    async function collect(parts){
      const sheets=await get(parts.map(([p,r,c,end,last])=>
        ref(p,letters(c)+r+':'+letters(last)+end)),fields);
      for(const [p,r,c] of parts){
        const rows=region(sheets,p,r,c);
        rows.forEach((line,i)=>line.forEach((cell,j)=>{
          if(cell.hyperlink||cell.textFormatRuns?.length||
             (p!==1&&c===12&&/^PT-\d+$/.test(value(cell))))
            cells.set([p,r+i,c+j].join(','),cell);
        }));
      }
    }
    await collect(targets);
    for(let r=5;r<=87;r+=28)await collect([[1,r,6,Math.min(r+27,87),63]]);
    return cells;
  }
  async function write(requests){
    if(!requests.length||Buffer.byteLength(JSON.stringify(requests))>1900000)
      throw Error('Check the batch size before publishing');
    const res=await call(':batchUpdate',{requests});
    if(res.spreadsheetId!==book||res.replies?.length!==requests.length)throw Error('Check the batch receipt');
  }
  async function pollQueue(now=new Date()){
    const tickets=await one(20,'A5:B105','userEnteredValue,note');
    if(value(tickets[0]?.[0])!=='Ticket'||value(tickets[0]?.[1])!=='Review')throw Error('Check review columns');
    const accepted=tickets.some(r=>r[1]?.userEnteredValue?.stringValue==='Accepted');
    const maintenance=tickets.slice(1).some(([a,b])=>{
      const id=a?.userEnteredValue?.stringValue;
      if (!id) return false;
      const clock=tomeClock_(id,b?.userEnteredValue?.stringValue,b?.note,now);
      return clock.due || clock.note!==undefined;
    });
    return {accepted:accepted||(await feishu()).some(r=>r.status==='Accepted'),maintenance};
  }
  async function readQueue(){
    const fields='userEnteredValue,formattedValue,note,textFormatRuns,userEnteredFormat(textFormat(link))';
    return {spreadsheetId:book,sheets:await get([ref(20,'A5:CE105'),ref(21,'A3:BB205')],fields,true)};
  }
  return {read,readLinks,checkTargets,write,poll:async()=>(await pollQueue()).accepted,pollQueue,readQueue,stats};
}
module.exports={sheetsClient,verifyTargets,tabNames,homePrices,skirtColumns,rankingIds,saltSlots,masterBatches,directLayout};
