// Prepare one Sheets batch from a fresh snapshot. This module has no credentials.
const {families, masterPlan, publishRows, methodCell, methodColumns, dateColumn, sheetId} = require('./tome_master.cjs');
const {actionCodes,methodLookup}=require('./tome_methods.cjs');
const {addSource,sourceLabels,isPlotter}=require('./tome_sources.cjs');

const {tomeChallenges_,tomeRuleCode_,tomeRuleName_}=require('./tome_challenges.cjs');
const {customName}=require('./tome_names.cjs');
const {TOME_SUB_NAME,TOME_FX_NAME}=require('./tome_access.cjs');
const submissionId = 722406340;
const literal = c => c?.userEnteredValue?.numberValue ?? c?.userEnteredValue?.stringValue ?? '';
const sparse = xs => xs.flatMap((n,i) => n ? [[i,n]] : []);
const vectorKey = pairs => pairs.map(([i,n]) => i+'='+n).join(',');
const readable = code => code.replace(/([a-z])(Salt|Stone)/,'$1 $2');
const cells = (id,r,c,last=c) => ({
  sheetId:id,startRowIndex:r-1,endRowIndex:r,startColumnIndex:c-1,endColumnIndex:last
});

// Only a positive Philosopher's Salt amount confirms a zero-ingredient recipe.
// Other salts don't change the classification. Empty tickets remain unmarked.
function amountRule(sheetId,first,last,indexed=false,front=false,review=false,named=false,precision=false) {
  const submission=sheetId===submissionId;
  const compact=indexed&&!submission;
  const column=submission?14:precision?20:review?19:front?16:compact?121:126;
  const start=precision?'AB':review?'AA':front?'X':compact?'P':'U', end=precision?'CG':review?'CF':front?'CC':compact?'BU':'BZ';
  const inputs=start+first+':'+end+first;
  const philo=(precision?'CL':review?'CK':front?'CH':compact?'BZ':'CE')+first;
  const range={...cells(sheetId,first,column),endRowIndex:last};
  const label=code=>'"'+(named?tomeRuleName_(0,code):review&&code==='A'?'-':code)+'"';
  const zero='IF(COUNTIF('+philo+',">0")=1,'+label('Z')+',"")';
  const single='IF(MAX('+inputs+')=1,'+label('B')+','+label('L')+')';
  const formulaValue='=IF(COUNTIF('+inputs+',">0")=0,'+zero+',IF(COUNTIF('+inputs+',">0")=1,'+single+',IF(MAX('+inputs+')=1,'+label('H')+','+label('A')+')))';
  return [
    {setDataValidation:{range}},
    {repeatCell:{range,cell:{userEnteredValue:{formulaValue}},fields:'userEnteredValue'}}
  ];
}

function quickChoices(effects,presets) {
  return effects.flatMap(effect=>['I','II','III'].map(t=>effect+' '+t)).concat(presets);
}

// Reuse an empty open ticket wherever it sits. A partial route can have
// just its quantities filled, without a name, map or URL yet.
function newEntryFormula(bookId) {
  if (!/^[A-Za-z0-9_-]+$/.test(bookId)) throw Error('Invalid workbook ID');
  const url='https://docs.google.com/spreadsheets/d/'+bookId+'/edit#gid='+submissionId+'&range=C';
  // A zero tier can suppress a preset and still display "Add effects".
  // Match raw inputs by ticket so a later contributor cannot inherit the edit.
  const fx="'"+TOME_FX_NAME+"'!";
  const counts=range=>'BYROW('+range+',LAMBDA(items,COUNTA(items)))';
  // A name alone can start a draft. Check the next row in the same pair.
  // An unused automatic name displays a dash, including after withdrawal.
  const names=fx+'B7:B205';
  const named='VSTACK(('+names+'<>"")*('+names+'<>"—"),0)';
  const editor='HSTACK('+fx+'A6:A205,'+counts(fx+'B6:C205')+'+'+counts(fx+'I6:AW205')+'+'+named+')';
  const free=['REGEXMATCH(A6:A105&"","^SUB-[0-9]+$")',
    'REGEXMATCH(B6:B105&"","^(Pending|Needs edits)?$")','C6:C105="Add effects"',
    ...['D6:E105','L6:M105','O6:CE105'].map(range=>counts(range)+'=0'),
    'IFNA(VLOOKUP(A6:A105,'+editor+',2,FALSE),-1)=0'].map(s=>'('+s+')').join('*');
  return '=IFERROR(HYPERLINK("'+url+'"&(MATCH(1,ARRAYFORMULA('+free+'),0)+5),"New entry ↓"),"Full")';
}

// A delayed or missing edit trigger must never turn an open pilot ticket into
// a publishable recipe. Check the current native protections as well as the
// receipt written by the standalone project, including for migrated recipes.
function checkPilotApproval(sheets,ticket,source,effectRow,row,detail) {
  if (row[0]?.note !== 'PyTome · '+ticket+' · Accepted after locking both tabs.')
    throw Error(ticket+' · Select Reviewing and wait for the lock before accepting');
  for (const [id,name,first,last] of [[submissionId,TOME_SUB_NAME,source,source],
    [722406341,TOME_FX_NAME,effectRow,effectRow+1]]) {
    const sheet = sheets?.find(s=>s.properties.sheetId===id);
    const gate = sheet?.protectedRanges?.find(p=>p.description==='PyTome pilot · '+name);
    if (!gate || gate.warningOnly || gate.range?.sheetId!==id || Object.keys(gate.range).length!==1 ||
        gate.editors?.users?.length!==1 || gate.editors?.groups?.length || gate.editors?.domainUsersCanEdit ||
        gate.unprotectedRanges?.some(x=>(x.startRowIndex??0)<last && (x.endRowIndex??Infinity)>=first))
      throw Error(ticket+' · Verify the current sheet protections on '+name);
  }
  const inputs = [row[3],row[4],row[11],row[12],...row.slice(14,83),detail[1],detail[2],...detail.slice(8,49)];
  if (inputs.some(c=>c?.userEnteredValue?.formulaValue))
    throw Error(ticket+' · Paste literal values or links in pilot inputs');
}

// A single primary URL in L keeps the Plotter import unambiguous. D accepts
// additional URLs on separate lines or native rich-text links. Never fetch them.
function instructionUrls(field) {
  if(!field)return [];
  const raw=literal(field),runs=field.textFormatRuns||[];
  const parts=typeof raw==='string'?raw.split(/\r?\n/).map(s=>s.trim()).filter(Boolean):[];
  const valid=s=>/^https?:\/\/[^\s/]+(?:[/?#][^\s]*)?$/i.test(s);
  const embedded=runs.map(r=>r.format?.link?.uri).filter(Boolean);
  let urls;
  if(parts.length>1 && parts.every(valid))urls=parts;
  else if(embedded.length)urls=embedded;
  else if(field.hyperlink)urls=[field.hyperlink];
  else urls=parts;
  if((!urls.length && field.userEnteredValue && raw!=='') || urls.some(u=>!valid(u)) ||
      (field.userEnteredValue?.formulaValue&&!field.hyperlink))throw Error('Invalid instruction URL');
  return [...new Set(urls)];
}

// Preserve the local calendar day, independent of the runner's timezone and
// the UTC review clock. Never guess the order of a typed day and month.
function recipeDay(value,fail) {
  if(!value || value.stringValue==='')return null;
  const day=value.numberValue, s=value.stringValue;
  if(Number.isInteger(day)&&day>0&&day<=2958465)return day;
  if(typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)){
    const ms=Date.parse(s+'T00:00:00Z');
    if(Number.isFinite(ms)&&ms>=Date.UTC(1900,0,1)&&new Date(ms).toISOString().slice(0,10)===s)
      return ms/86400000+25569;
  }
  fail('Check the recipe date. Use a date or YYYY-MM-DD');
}

// submissions, custom and home are arrays of CellData[] starting at A6, A6
// and A13. The ledger uses the same sparse game IDs as master_catalog.identity.
const defaults=['M','H','W','A','R','N'];
function reviewCodes(row){
  const {type,salt}=tomeChallenges_(Array.from({length:63},(_,i)=>Number(literal(row[20+i]))),true);
  return defaults.map((_,i)=>{
    if(i===0)return type;
    if(i===4)return salt;
    const code=tomeRuleCode_(i+1,literal(row[14+i]));
    if(i===3&&code==='P'&&type!=='P')throw Error('Salt-only grind requires a salt-only recipe');
    return code;
  });
}

function acceptedUpdate({settings, results, entries, ledger, submissions, custom, home,external=[],
                         ingredientPrices, masters, pilotSheets, methodSlots, methodCaptions, recipeDates={}, challenges}) {
  const requests = [], added = [], receipts = [], links = {}, methods = {}, next = {...ledger};
  const expectedLinks=new Map(), slotUpdates=new Map(), otherNames=new Map();
  let deferredSources=0;
  const expectedDates=new Map(),newTitles=new Map();
  const indexed=!!settings.indexed,offset=indexed?5:0,front=!!settings.frontChallenges,review=!!settings.review;
  const checks=settings.precision?4:review?3:0;
  const methodsByInput=methodLookup(ledger,challenges,methodSlots,slotUpdates,review);
  const ids = new Set(), positions = new Set(), ends = {Single:4, Legendary:4, Other:4};
  let serial = 0;
  for (const {uid,tab,row} of Object.values(ledger)) {
    if (!families.includes(tab) || !/^PT-\d+$/.test(uid) || !Number.isInteger(row) || row<5 ||
        ids.has(uid) || positions.has(tab+row)) throw Error('Invalid master ledger');
    ids.add(uid);
    positions.add(tab+row);
    ends[tab] = Math.max(ends[tab],row);
    serial = Math.max(serial,Number(uid.slice(3)));
  }
  const effects = results.effects, order = settings.order.map(name=>effects.indexOf(name));
  if (new Set(order).size!==41 || order.length!==41 || order.includes(-1)) throw Error('Check effect order');
  const presets = new Map(), legendary = new Map();
  // The last recipe in a legendary slot can be retired. The game preset
  // still exists even when no record for it is currently on the sheet.
  for (const [code,tiers] of results.legendary||[]) {
    presets.set(readable(code),tiers);
    legendary.set(vectorKey(tiers),code);
  }
  for (const [,,,code,,,tiers] of entries) if (code) {
    presets.set(readable(code),tiers);
    legendary.set(vectorKey(tiers),code);
  }
  const rates = home.map(row=>[literal(row[2]),literal(row[4])]);
  if (rates.length!==5 || ingredientPrices.length!==58 ||
      [...rates.flat(),...ingredientPrices].some(v=>!Number.isFinite(v)||v<=0))
    throw Error('Expected five home presets and 58 ingredient prices');
  const tickets = new Set(), customById = new Map();
  const paired = custom.some(r=>r?.[0]?.formattedValue==='Final');
  if (pilotSheets && !paired) throw Error('Missing Final rows in pilot');
  for (let i=0;i<custom.length;i+=paired?2:1) {
    const row=custom[i] || [];
    const id = row[0]?.formattedValue;
    if (!id && paired) {
      const below=custom[i+1] || [];
      if (customName(below[1],i+6) || [row[0],row[1],row[2],...row.slice(8,49)].some(c=>c?.userEnteredValue) ||
          (below[0]?.formattedValue!=='Final' && below.some(c=>c?.userEnteredValue || c?.formattedValue)))
        throw Error('Unnumbered effect inputs');
      continue;
    }
    if (!/^SUB-\d+$/.test(id) || customById.has(id)) throw Error('Missing or duplicate custom ticket');
    const final = paired ? custom[i+1] : null;
    if (paired && final?.[0]?.formattedValue!=='Final') throw Error('Broken effect row pair');
    customById.set(id,{row,final,effectRow:i+6});
  }
  if(external.length&&!(paired&&pilotSheets&&review&&settings.directSources))
    throw Error('Missing Feishu filing prerequisites');
  const incomingFS=require('./tome_feishu.cjs').asInputs(external,order);
  const allRows=submissions.concat(incomingFS.map(t=>t.row));
  for (const [offset,row] of allRows.entries()) {
    if (!row || !row.some(c=>c?.userEnteredValue || c?.formattedValue)) continue;
    const ticket = literal(row[0]), source = offset+6;
    const fs=incomingFS[offset-submissions.length];
    if (!fs){
      if (!/^SUB-\d+$/.test(ticket) || tickets.has(ticket)) throw Error('Missing or duplicate submission ticket');
      tickets.add(ticket);
    }
    // A status formula or a self-filled draft cannot authorize publication.
    if (literal(row[1])!=='Accepted') continue;
    const fail = msg => {throw Error(ticket+' · '+msg)};
    const quantity = (c,max=Number.MAX_SAFE_INTEGER) => {
      const n = literal(c);
      if (c?.userEnteredValue?.formulaValue || (n!=='' &&
          (!/^\d+$/.test(String(n)) || !Number.isSafeInteger(Number(n)) || Number(n)>max)))
        fail('Invalid tier or quantity');
      return Number(n);
    };
    // C is a generated display label. Only the editor holds recipe inputs.
    const {row:detail,final,effectRow} = fs?{row:fs.detail,final:fs.final,effectRow:fs.external.source}:customById.get(ticket)||{};
    if (!detail || detail[1]?.userEnteredValue?.formulaValue || detail[2]?.userEnteredValue?.formulaValue)
      fail('Check the effect editor row');
    if (paired && !fs) checkPilotApproval(pilotSheets,ticket,source,effectRow,row,detail);
    let name='';
    try { if(paired) name=customName(final[1],effectRow); }
    catch (error) { fail(error.message); }
    // In paired editors C only controls navigation. Older sheets used it as tier.
    const selection = literal(detail[1]), tier = paired ? '' : literal(detail[2]);
    const base = ['Water','Oil','Wine'].indexOf(literal(row[4]));
    if (base<0) fail('Missing map');
    const vector = Array(41).fill(0);
    if (selection!=='' || tier!=='') {
      let start;
      if ((tier==='M'||tier==='') && presets.has(selection)) start=presets.get(selection);
      else if (tier==='' && typeof selection==='string') {
        const pick=/^(.+) (I{1,3})$/.exec(selection);
        if (pick && effects.includes(pick[1])) start=[[effects.indexOf(pick[1]),pick[2].length]];
      } else if (effects.includes(selection) && [1,2,3].includes(Number(tier))) {
        start=[[effects.indexOf(selection),Number(tier)]];
      }
      if (!start) fail('Missing effects or incorrect preset');
      for(const [i,n] of start) vector[i]=n;
    }
    order.forEach((k,i)=>{
      const input=detail[8+i], n=quantity(input,3);
      if (literal(input)!=='') {
        if (!paired && (selection!=='' || tier!=='')) fail('Choose quick entry or manual tiers, not both');
        vector[k]=n; // An explicit 0 suppresses the inherited tier.
      }
      if (paired) {
        const result=final[8+i];
        const displayed=result?.effectiveValue?.numberValue ?? result?.formattedValue ?? '';
        if(result?.effectiveValue?.errorValue || Number(displayed)!==vector[k])
          fail('Final tiers differ from the editor inputs');
      }
    });
    const tiers=sparse(vector);
    if (!tiers.length) fail('Missing effects or incorrect preset');
    const amounts = Array.from({length:63},(_,i)=>quantity(row[20+i]));
    if (!amounts.some(Boolean)) fail('No inputs');
    const herbs = sparse(amounts.slice(0,58)), salts = sparse(amounts.slice(58));
    if (!herbs.length && !amounts[62]) fail("Zero ingredients require Philosopher's Salt");
    const fx = vectorKey(tiers), code = legendary.get(fx) || null;
    const family = tiers.length===1 ? 'Single' : code ? 'Legendary' : 'Other';
    const key = [base,fx,vectorKey(herbs),vectorKey(salts)].join('|');
    const plot=instructionUrls(row[11]), extra=instructionUrls(row[3]);
    const incoming=[...new Set([...plot,...extra])];
    // Do not allocate a PT, stamp a receipt or discard extra evidence. Reviewers
    // can split the locked ticket; unrelated approvals can still be published.
    if(settings.directSources && new Set(incoming.map(isPlotter)).size<incoming.length){
      deferredSources++;
      continue;
    }
    if(plot.length>1)fail('Keep one Plotter URL in L and put the others in Method');
    const codes=actionCodes(review?reviewCodes(row):Array.from({length:6},(_,i)=>literal(row[14+i])));
    // Direct-source libraries keep every locked approval. The physical-key
    // comparison paints related PT rows; only the cost solver collapses twins.
    const prior=settings.directSources ? undefined : methodsByInput.select(key,codes,incoming,fail);
    const tab=prior?.tab || (name?'Other':family);
    const destination = prior || {
      tab,row:++ends[tab],uid:'PT-'+String(++serial).padStart(5,'0')
    };
    const {uid,row:target} = destination;
    if (prior && ((tab!=='Other' && tab!==family) || (ids.has(uid) && masters[tab].ids[target-1]!==uid)))
      fail('Master ID mismatch');
    const day=recipeDay(row[12]?.userEnteredValue,fail);
    if(day!==null){
      const previous=expectedDates.get(uid)??recipeDay(recipeDates[uid],fail);
      if(previous===null||day<previous)expectedDates.set(uid,day);
    }
    if(incoming.length){
      const slots=slotUpdates.get(uid) || (ids.has(uid)?methodSlots?.[uid]?.slice():Array(indexed?2:methodColumns.length).fill(''));
      if(!slots || (indexed?slots.length<2:slots.length!==methodColumns.length))fail('Read the existing method slots');
      for(const url of incoming){
        try { addSource(slots,url,indexed); } catch(error) { fail(error.message); }
      }
      slotUpdates.set(uid,slots);
      expectedLinks.set(uid,slots.filter(Boolean));
      if(plot.length)links[ticket]=plot[0];
      if(extra.length)methods[ticket]=extra.length===1?extra[0]:extra;
    }
    if (!prior) {
      const master = masters[tab];
      if (target<=master.lastUsedRow) fail('Destination must be an unused row');
      const gold = herbs.reduce((s,[i,n])=>s+n*ingredientPrices[i],0)
                 + salts.reduce((s,[i,n])=>s+n*rates[i][0],0);
      const eq = herbs.reduce((s,[,n])=>s+n,0) + salts.reduce((s,[i,n])=>s+n*rates[i][1],0);
      if(tab==='Other') otherNames.set(uid,name || order.filter(i=>vector[i])
        .map(i=>effects[i]+' '+'I'.repeat(vector[i])).join(' + '));
      added.push([uid,tab,target,code,[ticket],base,tiers,herbs,salts,eq,gold]);
      next[methodsByInput.remember(key,destination,codes)] = destination;
    }
    receipts.push({ticket,source,uid,target,tab,status:prior?'Duplicate':'Filed',...(fs?{remote:fs.external}:{})});
  }
  if (paired && (tickets.size!==customById.size || [...tickets].some(id=>!customById.has(id))))
    throw Error('Mismatched ticket sets');
  // Several tickets can add links to the same PT. Label each slot once, after all
  // tickets are merged. Preserve custom captions, formulas, notes and existing URLs.
  for(const [uid,slots] of slotUpdates){
    const old=methodSlots?.[uid];
    if(!old || slots.every((u,i)=>u===old[i]))continue;
    const {tab,target}=receipts.find(r=>r.uid===uid);
    const before=sourceLabels(old), labels=sourceLabels(slots);
    slots.forEach((url,i)=>{
      if(!url||(indexed&&i>=2))return;
      if(old[i]!=='' && (labels[i]===before[i] || methodCaptions?.[uid]?.[i]!==before[i]))return;
      requests.push({updateCells:{range:cells(sheetId(tab),target,methodColumns[i]+checks),
        fields:'userEnteredValue,userEnteredFormat.textFormat',rows:[{values:[methodCell(url,labels[i])]}]}});
    });
  }
  for (const tab of families) {
    if (ends[tab]===undefined || !added.some(e=>e[1]===tab)) continue;
    const primary={},others={};
    for(const [uid] of added){
      const slots=slotUpdates.get(uid);
      if(slots){primary[uid]=slots[0];others[uid]=slots.slice(1).filter(Boolean);}
    }
    const plan = masterPlan(settings,added,results,primary,tab,others,otherNames), m = masters[tab];
    for(const d of plan.data)newTitles.set(d.uid,d.values[1].userEnteredValue.stringValue);
    if (ends[tab]>m.rowCount) {
      requests.push({appendDimension:{sheetId:plan.id,dimension:'ROWS',length:ends[tab]-m.rowCount}});
      requests.push({updateDimensionProperties:{range:{sheetId:plan.id,dimension:'ROWS',
        startIndex:m.rowCount,endIndex:ends[tab]},properties:{pixelSize:40},fields:'pixelSize'}});
      for (const pasteType of ['PASTE_FORMAT','PASTE_DATA_VALIDATION'])
        requests.push({copyPaste:{source:cells(plan.id,m.rowCount,1,133-offset+checks),pasteType,
          destination:{...cells(plan.id,m.rowCount+1,1,133-offset+checks),endRowIndex:ends[tab]}}});
    }
    requests.push(...publishRows(plan,m.ids,{append:true}));
    requests.push(...amountRule(plan.id,added.find(e=>e[1]===tab)[2],ends[tab],indexed,front,review,settings.namedChallenges,settings.precision));
  }
  // Append rows first. One date write per PT ID, before the library is sorted.
  for(const [uid,day] of expectedDates){
    const {tab,target}=receipts.find(r=>r.uid===uid);
    requests.push({updateCells:{range:cells(sheetId(tab),target,dateColumn+checks),fields:'userEnteredValue',
      rows:[{values:[{userEnteredValue:{numberValue:day}}]}]}});
  }
  for (const {ticket,source,target,tab,status} of receipts) {
    if(review&&status==='Filed'){
      const codes=reviewCodes(allRows[source-6]);
      requests.push({updateCells:{range:cells(sheetId(tab),target,17+checks,22+checks),fields:'userEnteredValue',
        rows:[{values:codes.map((v,i)=>({userEnteredValue:{
          stringValue:settings.namedChallenges?tomeRuleName_(i+1,v):v===defaults[i]?'-':v
        }}))}]}});
    }
    if (!review&&status==='Filed') requests.push({copyPaste:{source:cells(submissionId,source,15,20),
      destination:cells(sheetId(tab),target,front?17:127-offset,front?22:132-offset),pasteType:'PASTE_VALUES'}});
    if(!review&&status==='Filed'){
      const inputs=submissions[source-6];
      const {type,salt}=tomeChallenges_(Array.from({length:63},(_,i)=>Number(literal(inputs[20+i]))));
      for(const [col,code] of [[15,type],[19,salt]]){
        if(code&&literal(inputs[col-1])==='')requests.push({updateCells:{
          range:cells(sheetId(tab),target,front?col+2:col+112-offset),fields:'userEnteredValue',
          rows:[{values:[{userEnteredValue:{stringValue:code}}]}]}});
      }
    }
    if(source>submissions.length+5)continue; // Remote receipt is committed by stampReceipts.
    // Sheets API writes do not run the owner's edit trigger. Close the approval
    // receipt in the same batch, without touching any threaded comments.
    if (paired) requests.push({updateCells:{range:cells(submissionId,source,1),fields:'note',
      rows:[{values:[{note:'PyTome · '+ticket+' · Locked on both tabs.'}]}]}});
    requests.push({updateCells:{range:cells(submissionId,source,2),fields:'userEnteredValue',
      rows:[{values:[{userEnteredValue:{stringValue:status}}]}]}});
  }
  return {requests,added,receipts,links,methods,expectedLinks,expectedSlots:slotUpdates,expectedDates,newTitles,otherNames,ledger:next,deferredSources};
}

module.exports = {acceptedUpdate,amountRule,quickChoices,newEntryFormula};
