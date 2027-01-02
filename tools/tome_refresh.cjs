// One invocation handles a single workbook. No publication happens without --apply.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {spawnSync} = require('node:child_process');
const {isDeepStrictEqual: same} = require('node:util');
const {families,sheetId} = require('./tome_master.cjs');
const {TOME_SUB_NAME,TOME_FX_NAME}=require('./tome_access.cjs');
const {acceptedUpdate} = require('./tome_submissions.cjs');
const {organize,rebaseLinks,verifyLinks}=require('./tome_organize.cjs');
const {indexUpdates}=require('./tome_source_index.cjs');

const {stampReceipts,maintainQueue}=require('./tome_retention.cjs');
const root=path.resolve(__dirname,'..');
function python(payload) {
  const {TOME_ACCESS_TOKEN, ...env}=process.env;
  // File-backed descriptors also work when Windows restricts named pipes.
  const work=path.join(root,'build');
  fs.mkdirSync(work,{recursive:true});
  const temp=fs.mkdtempSync(path.join(work,'tome-calc-'));
  const input=path.join(temp,'input'),output=path.join(temp,'output'),fds=[];
  try {
    fs.writeFileSync(input,JSON.stringify(payload||{}),{mode:0o600});
    fds.push(fs.openSync(input,'r'));
    fds.push(fs.openSync(output,'wx',0o600));
    const p=spawnSync(env.PYTHON || 'python',['-m','pytome.tome_refresh',...(payload?[]:['--schema'])],{
      cwd:root,env:{...env,PYTHONPATH:path.join(root,'src'),PYTHONUTF8:'1'},
      stdio:[...fds,'inherit'],timeout:360000
    });
    if (p.error) throw p.error;
    if (p.status!==0) throw Error('Calculation stopped');
    return JSON.parse(fs.readFileSync(output,'utf8').trim().split('\n').at(-1));
  } finally {
    for(const fd of fds) fs.closeSync(fd);
    for(const file of [input,output]) if(fs.existsSync(file)) fs.unlinkSync(file);
    fs.rmdirSync(temp);
  }
}

const {register,costInputs}=require('./tome_methods.cjs');
const vector=pairs=>pairs.map(([i,n])=>i+'='+n).join(',');
const maps=['Water','Oil','Wine','Unknown'];
const salts=['Void Salt','Moon Salt','Sun Salt','Life Salt',"Philosopher's Salt"];
const literal=c=>c?.userEnteredValue?.numberValue;
function prepare(snapshot,schema) {
  const {order,ingredientPrices,home,submissions,custom,pilotSheets}=snapshot;
  const elements=('Life Death Water Fire Earth Life Magic Explosion Water Air Earth Water Life Fire '+
    'Magic Earth Death Earth Water Water Death Air Life Fire Water Earth Explosion Fire Magic Life '+
    'Explosion Explosion Air Fire Magic Water Air Air Magic Magic Death').split(' ');
  const settings={order,salts,sheetId:snapshot.book,meta:{},elements,review:!!snapshot.review,
    precision:!!snapshot.precision,namedChallenges:!!snapshot.namedChallenges,frontChallenges:!!snapshot.frontChallenges,
    indexed:!!(snapshot.sourceIndex||snapshot.directSources),directSources:!!snapshot.directSources};
  if(snapshot.headers?.some(row=>!same(row,[...schema.herbs,...salts,...schema.effects]))||
     home.some((row,i)=>row[1]?.formattedValue && row[1].formattedValue!==salts[i]))
    throw Error('Check ingredient, salt and effect headers');
  if(!pilotSheets || !custom.some(r=>r?.[0]?.formattedValue==='Final')) throw Error('Missing review metadata');
  const codes=new Map(schema.legendary.map(([code,v])=>[vector(v),code]));
  const groups=new Map(),ledger={},masters={},entries=[],routes={...snapshot.routes};
  for(const [k,tab] of families.entries()){
    const size=snapshot.sizes?.[k]||Math.max(5,...snapshot.entries.filter(r=>r[1]===k).map(r=>r[2]));
    masters[tab]={ids:Array(4),lastUsedRow:4,rowCount:size};
  }
  for (const [uid,k,row,,,base,tiers,herbs,grains,eq,gold] of snapshot.entries) {
    const tab=families[k], b=maps.indexOf(base), code=codes.get(vector(tiers))||null;
    if (!tab || b<0 || !Number.isInteger(row) || row<5 || row>masters[tab].rowCount ||
        !/^PT-\d+$/.test(uid)) throw Error('Check the master layout');
    const key=[b,vector(tiers),vector(herbs),vector(grains)].join('|');
    register(ledger,groups,key,{uid,tab,row},snapshot.challenges,snapshot.review?snapshot.methodSlots:undefined,
      settings.directSources);
    masters[tab].ids[row-1]=uid;
    masters[tab].lastUsedRow=Math.max(masters[tab].lastUsedRow,row);
    entries.push([uid,tab,row,code,[],b,tiers,herbs,grains,eq,gold]);
  }
  entries.sort((a,b)=>Number(a[0].slice(3))-Number(b[0].slice(3)));
  const archive={settings,results:schema,entries,ledger,submissions,custom,home,ingredientPrices,masters,pilotSheets,
    methodSlots:snapshot.methodSlots,methodCaptions:snapshot.methodCaptions,recipeDates:snapshot.recipeDates,challenges:snapshot.challenges};
  const update=acceptedUpdate({...archive,external:snapshot.external});
  for(const row of update.added) routes[row[0]]=update.expectedLinks.get(row[0])?.[0]||'';
  return {archive,update,routes,rates:home.map(r=>[literal(r[2]),literal(r[4])])};
}

function plan(snapshot,{audit=false,regroup=false,schema=python(),compute=python}={}) {
  const {archive,update,routes,rates}=prepare(snapshot,schema);
  const {requests,added,receipts}=update;
  const counts={};
  for (const r of receipts) counts[r.status]=(counts[r.status]||0)+1;
  const summary={library:archive.entries.length,accepted:receipts.length,...counts,
    byLibrary:families.map(f=>added.filter(r=>r[1]===f).length),recalculated:false};
  if(update.deferredSources)summary.deferredSources=update.deferredSources;
  for (const [i,n] of summary.byLibrary.entries()) if(n) {
    const tab=families[i], size=archive.entries.filter(r=>r[1]===tab).length+n;
    requests.push({updateCells:{range:{sheetId:sheetId(tab),startRowIndex:0,endRowIndex:1,
      startColumnIndex:snapshot.precision?12:snapshot.review?11:8,endColumnIndex:snapshot.precision?13:snapshot.review?12:9},fields:'userEnteredValue',
      rows:[{values:[{userEnteredValue:{stringValue:size.toLocaleString('en-US')+(size===1?' recipe':' recipes')}}]}]}});
  }
  const entries=archive.entries.concat(added);
  if(snapshot.review&&added.length){
    const {comparisonRequests}=require('./tome_comparison.cjs');
    requests.push(...comparisonRequests(archive.entries,added,update.expectedSlots,schema.herbs,snapshot.precision));
  }
  const tabs=new Set(regroup?['Single','Legendary']:added.map(e=>e[1]));
  const layout=organize(entries,schema.effects,snapshot.order,tabs,snapshot.precision?131:snapshot.review?130:snapshot.frontChallenges?127:snapshot.sourceIndex?119:124);
  const relocated=entries.map(e=>{
    const target=layout.positions.get(e[0]);
    if(!target)return e;
    const result=e.slice();result[2]=target;return result;
  });
  for(const receipt of receipts)receipt.target=layout.positions.get(receipt.uid)??receipt.target;
  if(tabs.size)Object.assign(summary,{moved:layout.moves.length,shifted:layout.positions.size});
  requests.push(...layout.requests);
  let expectedIndex;
  if(snapshot.sourceIndex){
    const titles=new Map(snapshot.entries.map(e=>[e[0],e[3]])),records=new Map();
    for(const [uid,tab,row,,,base] of relocated){
      const slots=update.expectedSlots.get(uid)??snapshot.methodSlots[uid];
      if(slots?.length>2)records.set(uid,{uid,tab,row,slots,base:maps[base],
        title:update.newTitles.get(uid)??titles.get(uid),jumps:snapshot.jumps});
    }
    const changes=indexUpdates(snapshot.book,snapshot.sourceIndex,records,snapshot.review);
    requests.push(...changes.requests);
    expectedIndex=changes.expected;
    summary.additionalSources=expectedIndex.reduce((n,r)=>n+r.urls.length-1,0);
  }
  let calculation, delta;
  if (added.length || audit) {
    calculation=compute({...costInputs(archive.entries,added),prices:snapshot.ingredientPrices,rates,
      incumbents:snapshot.incumbents,publishedSalts:snapshot.publishedSalts});
    const {before,after,reranSolver}=calculation;
    const {resultChanges}=require('./tome_results.cjs');
    delta=resultChanges(snapshot,schema,relocated,routes,before,after);
    requests.push(...delta.requests);
    Object.assign(summary,{recalculated:true,reranSolver,changed:delta.counts,
      addedColumns:delta.expansions.length,
      changedSlots:after.salts.map((solution,i)=>solution.orders.reduce((n,order,j)=>
        n+order.slots.filter((slot,k)=>slot[1]!==before.salts[i].orders[j].slots[k][1]).length,0)),
      matrix:[Object.keys(before.low).length,Object.keys(after.low).length],
      yields:after.salts.map((s,i)=>s.yields.map((v,j)=>[before.salts[i].yields[j],v]))});
  }
  summary.requests=requests.length;
  return {requests,receipts,added,summary,calculation,delta,layout,relocated,expectedIndex,
    expectedLinks:update.expectedLinks,expectedSlots:update.expectedSlots,expectedDates:update.expectedDates,otherNames:update.otherNames};
}

// This constructs a local copy of review receipts for testing. It has no Sheets client.
function simulate(snapshot,tickets) {
  const s=structuredClone(snapshot);
  s.book='offline';
  const ids=new Set(tickets);
  if (!ids.size) throw Error('Select at least one test ticket');
  s.pilotSheets=[TOME_SUB_NAME,TOME_FX_NAME].map((name,i)=>({
    properties:{sheetId:722406340+i},
    protectedRanges:[{description:'PyTome pilot · '+name,range:{sheetId:722406340+i},
      editors:{users:['fixture']},unprotectedRanges:[]}]
  }));
  for (const row of s.submissions) {
    const id=row[0]?.userEnteredValue?.stringValue;
    if (!ids.delete(id))continue;
    if (!['Pending','Needs edits'].includes(row[1]?.formattedValue)) throw Error('Expected a pending ticket');
    row[1]={userEnteredValue:{stringValue:'Accepted'},formattedValue:'Accepted'};
    row[0].note='PyTome · '+id+' · Accepted after locking both tabs.';
  }
  if (ids.size)throw Error('Unknown ticket');
  return s;
}

async function execute(client,apply,options) {
  if(options?.inspect && apply)throw Error('Inspection is read-only');
  const now=new Date();
  const flags=client.pollQueue ? await client.pollQueue(now) :
    {accepted:options?.inspect || options?.regroup || !client.poll || await client.poll()};
  const out=flags.accepted || options?.inspect || options?.regroup ?
    await publish(client,apply,options) : {accepted:0,requests:0,applied:false,recalculated:false};
  if(flags.maintenance){
    const queue=await maintainQueue(client,apply,now);
    out.requests+=queue.requests;
    out.applied ||= queue.applied;
    out.retired=queue.retired;
    out.started=queue.started;
  }
  return out;
}

async function publish(client,apply,options) {
  const snapshot=await client.read();
  const result=plan(snapshot,options);
  const out={...result.summary,applied:false};
  if(options?.showReceipts)out.receipts=result.receipts;
  if(!result.requests.length)return out;
  let links,repairs;
  if(result.layout.moves.length){
    links=await client.readLinks();
    const source=snapshot.entries.map(e=>[e[0],families[e[1]],e[2]]);
    repairs=rebaseLinks(snapshot.book,source,result.layout.positions,links,result.delta?.checks);
    result.requests.push(...repairs.requests);
    out.links=repairs.requests.length;
    out.requests=result.requests.length;
  }
  if(Buffer.byteLength(JSON.stringify(result.requests))>1900000)throw Error('Oversized library change');
  await client.checkTargets(result);
  if(!apply)return out;
  if(!same(snapshot,await client.read()))throw Error('Inputs changed during calculation. Retry with a fresh snapshot.');
  if(links&&!same(links,await client.readLinks()))throw Error('Recipe links changed during calculation');
  await client.checkTargets(result);
  stampReceipts(result,snapshot.submissions,new Date());
  await client.write(result.requests);
  const after=await client.read();
  if(result.expectedIndex&&!same(result.expectedIndex,after.sourceIndex?.rows))
    throw Error('Check the published source index');
  const imported=new Map(after.entries.map(e=>[e[0],e]));
  if(links){
    if(imported.size!==result.relocated.length)throw Error('Check library size');
    for(const row of result.relocated){
      const saved=imported.get(row[0]);
      if(!saved||families[saved[1]]!==row[1]||saved[2]!==row[2]||saved[5]!==maps[row[5]]||
          !same(saved.slice(6,9),row.slice(6,9))||[9,10].some(k=>
            saved[k]!==row[k]&&!(Number.isFinite(saved[k])&&Number.isFinite(row[k])&&
              Math.abs(saved[k]-row[k])<1e-7)))throw Error('Check library order and recipe data');
    }
    verifyLinks(repairs.expected,await client.readLinks());
  }
  for(const row of result.added){
    const saved=imported.get(row[0]);
    if(!saved||saved[5]!==maps[row[5]]||!same(saved.slice(6,9),row.slice(6,9))||
        (row[1]==='Other' && (saved[1]!==2 || saved[3]!==result.otherNames.get(row[0]))))
      throw Error('Check the published recipe '+row[0]);
  }
  for (const r of result.receipts) {
    if(r.remote){
      if(!after.external.some(t=>t.ticket===r.ticket&&t.revision===r.remote.revision&&t.status==='Filed'&&
          t.pt===r.uid&&t.time===r.stamp))throw Error('Check Feishu filing receipt');
      continue;
    }
    const receipt=after.submissions[r.source-6];
    if (receipt?.[0]?.formattedValue!==r.ticket || receipt?.[1]?.formattedValue!==r.status || receipt[1].note!==r.stamp ||
        !after.entries.some(e=>e[0]===r.uid && e[1]===families.indexOf(r.tab) && e[2]===r.target))
      throw Error('Check the committed batch before retrying');
  }
  for(const [uid,day] of result.expectedDates){
    if(after.recipeDates?.[uid]?.numberValue!==day)throw Error('Check the published recipe date');
  }
  if(after.methodSlots)for(const [uid,slots] of result.expectedSlots){
    if(!same(slots,after.methodSlots[uid]))throw Error('Check the published brewing link positions');
  }
  await client.checkTargets(result,true);
  return {...out,applied:true};
}

async function main(args) {
  if (args[0]==='--snapshot' && args[1] && args.slice(2).every(a=>/^SUB-\d+$/.test(a))) {
    const raw=JSON.parse(fs.readFileSync(args[1],'utf8'));
    const data=args.length>2?simulate(raw,args.slice(2)):raw;
    if (!data.pilotSheets && !data.submissions.some(row=>row[1]?.formattedValue==='Accepted')) data.pilotSheets=[];
    const run=plan(data,{audit:true});
    return {mode:'offline',...run.summary};
  }
  if (args.length!==1 || !['--dry-run','--apply'].includes(args[0]))
    throw Error('Use --snapshot FILE [SUB-001 ...], --dry-run or --apply');
  const {sheetsClient}=require('./tome_sheets.cjs');
  const client=sheetsClient(process.env.TOME_SHEET_ID,process.env.TOME_ACCESS_TOKEN);
  const summary=await execute(client,args[0]==='--apply',{
    showReceipts:process.env.TOME_SHOW_RECEIPTS==='1',inspect:process.env.TOME_INSPECT==='1',
    regroup:process.env.TOME_REGROUP==='1'});
  return {...summary,sheets:client.stats};
}
// Only report locations in the checked-in adapter. Error messages may contain
// untrusted cell contents, route URLs or identifiers from the private workbook.
function failureLocation(error) {
  const allowed=['tome_sheets','tome_refresh','tome_submissions','tome_results','tome_master','tome_organize','tome_access','tome_clock','tome_queue','tome_retention','tome_sources','tome_source_index'];
  const frames=[];
  for(const line of String(error?.stack||'').split('\n').slice(1)){
    const match=/[\\/](tome_\w+)\.cjs:(\d{1,5}):\d+\)?$/.exec(line);
    if(match&&allowed.includes(match[1]))frames.push(match[1]+':'+match[2]);
    if(frames.length===3)break;
  }
  const http=/^Sheets (?:read|write) returned ([45]\d\d)\b/.exec(error?.message);
  return (frames.join(' ')||'unknown')+(http?' HTTP '+http[1]:'');
}
if(require.main===module)main(process.argv.slice(2)).then(s=>console.log(JSON.stringify(s,null,2))).catch(e=>{
  console.error(process.env.TOME_ACTIONS==='1'?'TOME_FAILURE '+failureLocation(e):e.message);
  process.exitCode=1;
});
module.exports={prepare,plan,execute,simulate,python,failureLocation};
