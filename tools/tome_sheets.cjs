'use strict';
// Narrow REST adapter for the two-tab English submission pilot. Never follow URLs from cells.
const {letters,baseId,keyNames}=require('./tome_results.cjs');
const {families}=require('./tome_master.cjs');
const {amountRule}=require('./tome_submissions.cjs');
const tabNames=['Home','Dull Lowlander','Normal III','Salty Skirt','Salty X','Normal III · Gold',
  'Dull III · Ingredients','Dull III · Gold','Highlander III · Ingredients','Highlander III · Gold',
  ...['Normal','Dull','Highlander'].flatMap(m=>['Ingredients','Gold'].map(v=>'Machine · '+m+' · '+v)),
  null,'Single Effects','Legendary','Other Recipes','Submission','Custom Effects'];
// Offset 16 is retired. Never shift the stable tab IDs after it.
const name=p=>tabNames[p];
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

function sheetsClient(book,token,fetcher=fetch){
  if(!/^[\w-]{25,100}$/.test(book||'')||!token)throw Error('Set TOME_SHEET_ID and TOME_ACCESS_TOKEN');
  const url='https://sheets.googleapis.com/v4/spreadsheets/'+book;
  const call=async(suffix,body)=>{
    const response=await fetcher(url+suffix,{method:body?'POST':'GET',redirect:'error',
      headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},
      ...(body?{body:JSON.stringify(body)}:{}),signal:AbortSignal.timeout(120000)});
    if(!response.ok)throw Error('Sheets '+(body?'write':'read')+' returned '+response.status+
      (body?'. Check the workbook before retrying.':''));
    return response.json();
  };
  async function get(ranges,fields='userEnteredValue,formattedValue,effectiveValue,hyperlink,note',security=false){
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
  async function read(){
    const pair=await get([ref(20,'A5:CE105'),ref(21,'A5:AW205')],undefined,true);
    const pilotSheets=pair.map(({properties,protectedRanges})=>({properties,protectedRanges}));
    function table(p){
      const sheet=pair.find(s=>s.properties.sheetId===baseId+p);
      const [header,...data]=lines(sheet.data[0]);
      const labels=p===20?{1:'Ticket',2:'Review',4:'Method',5:'Map',12:'Plotter URL',14:'Amount',21:'01',83:'Philo'}:
        {2:'Quick pick',3:'Find effect',9:'01',49:'41'};
      for(const [k,label] of Object.entries(labels))
        if(header[k-1]?.formattedValue!==label)throw Error('Check submission layout');
      return data;
    }
    const submissions=table(20),custom=table(21);
    const ssWidth=(await get([ref(3,'A1')]))[0].properties.gridProperties.columnCount;
    const winnerSheets=await get([...keyNames.flatMap((_,i)=>[
      ref(i?i+4:2,'L5:L45'),ref(10+i,'L5:L117')]),ref(3,'L11:L189'),ref(4,'L11:L189')],'userEnteredValue');
    const incumbents=rankingIds(winnerSheets),publishedSalts=saltSlots(winnerSheets);
    const [home,axesRows,axesCols,ss,order,ranking,priceData]=await Promise.all([
      one(0,'A13:H17'),one(1,'A5:B87'),one(1,'F3:BK3'),one(3,'M2:'+letters(ssWidth)+'2'),
      one(21,'I3:AW3'),one(2,'A5:A45'),one(0,'A47:H70','userEnteredValue')
    ]);
    const names=r=>r.map(c=>c.formattedValue);
    const effects=names(order[0]);
    if(effects.length!==41||ranking.length!==41||ranking.some((r,i)=>r[0].formattedValue!==effects[i]))
      throw Error('Check effect order');
    const entries=[],sizes=[],routes={},headers=[];
    for (const k of families.keys()) {
      const p=k+17;
      const sh=(await get([ref(p,'A1:ED4')]))[0];
      const header=lines(sh.data[0])[3],size=sh.properties.gridProperties.rowCount;
      headers.push(lines(sh.data[0])[2].slice(21,125).map(c=>c.formattedValue));
      if(header[0]?.formattedValue!=='Recipe ID'||header[9]?.formattedValue!=='Base'||
         header[126]?.formattedValue!=='Amount'||size<5||size>20000)throw Error('Check master header or capacity');
      sizes.push(size);
      for(let start=5;start<=size;start+=300) {
        const block=await one(p,'A'+start+':ED'+Math.min(size,start+299),'userEnteredValue,hyperlink,note');
        for(const [j,r] of block.entries()){
          const uid=value(r[0]);
          if(!uid){
            const generated=amountRule(baseId+p,start+j,start+j)[1].repeatCell.cell.userEnteredValue.formulaValue;
            if(r.some((c,i)=>c.note || (value(c)!=null && !(i===126&&value(c)===generated))))
              throw Error('Unregistered master row in '+name(p));
            continue;
          }
          const route=r.slice(10,18).find(c=>c?.hyperlink)?.hyperlink;
          if(route&&/^https?:\/\//i.test(route))routes[uid]=route;
          entries.push([uid,k,start+j,value(r[2]),[],value(r[9]),numbers(r,84,125),
            numbers(r,21,79),numbers(r,79,84),value(r[19]),value(r[18])]);
        }
      }
    }
    const ingredientPrices=homePrices(priceData,headers[0].slice(0,58));
    return {book,submissions,custom,pilotSheets,home,order:effects,entries,routes,sizes,headers,ingredientPrices,
      axes:{rows:axesRows.map(names),cols:names(axesCols[0])},ss:skirtColumns(ss[0],headers[0]),incumbents,publishedSalts};
  }
  async function checkTargets(plan,after=false){
    const checks=plan.delta?.checks||[],actual=new Map();
    const targets=checks.filter(t=>after||!t.addedCol);
    for(let i=0;i<targets.length;i+=55){
      const ranges=targets.slice(i,i+55).map(t=>ref(t.p,letters(after?t.c:t.oldCol)+t.r));
      const sheets=await get(ranges,'userEnteredValue,note,textFormatRuns,hyperlink');
      for(const s of sheets)for(const d of s.data||[]){
        const k=[s.properties.sheetId-baseId,(d.startRow||0)+1,(d.startColumn||0)+1];
        actual.set(k.join(','),d.rowData?.[0]?.values?.[0]||{});
      }
    }
    verifyTargets(checks,actual,after);
  }
  async function write(requests){
    if(!requests.length||Buffer.byteLength(JSON.stringify(requests))>1900000)
      throw Error('Check the batch size before publishing');
    const res=await call(':batchUpdate',{requests});
    if(res.spreadsheetId!==book||res.replies?.length!==requests.length)throw Error('Check the batch receipt');
  }
  async function poll(){
    const tickets=await one(20,'A5:B105','userEnteredValue');
    if(value(tickets[0]?.[0])!=='Ticket'||value(tickets[0]?.[1])!=='Review')throw Error('Check review columns');
    return tickets.some(r=>r[1]?.userEnteredValue?.stringValue==='Accepted');
  }
  return {read,checkTargets,write,poll};
}
module.exports={sheetsClient,verifyTargets,tabNames,homePrices,skirtColumns,rankingIds,saltSlots};
