'use strict';
const assert=require('node:assert/strict');
const test=require('node:test');
const {execute,plan,simulate,prepare}=require('../tools/tome_refresh.cjs');
const {sheetsClient,verifyTargets,homePrices,skirtColumns,rankingIds,saltSlots,tabNames}=require('../tools/tome_sheets.cjs');
const {baseId}=require('../tools/tome_results.cjs');

test('stir precision counts distances with more than three decimals and distinct high tiers',()=>{
  const {preciseStirs,difficult}=require('../tools/tome_comparison.cjs');
  const {deflateSync}=require('node:zlib');
  const url=(version,b)=>'https://beta.potionous.app/plotter?data='+Buffer.concat([Buffer.from([version]),deflateSync(b)]).toString('base64url');
  const stir=distance=>({type:'stir-cauldron',distance});
  const steps=[stir(1.001),stir(2.345),stir(0.0001),stir(0.123456),{type:'pour-solvent',distance:1.12345}];
  for(const v of [0,1]){
    const link=url(v,JSON.stringify(v?{plotItems:steps}:steps));
    assert.equal(preciseStirs(link),2);
    assert.equal(difficult(link,[[0,1],[1,2],[2,3]]),false);
    assert.equal(difficult(link,[[0,1],[1,3]]),true);
  }
  assert.equal(difficult(url(0,JSON.stringify([stir(1.001)])),[]),false);
  assert.equal(preciseStirs(url(0,JSON.stringify([stir(null)]))),undefined);
  assert.equal(difficult('https://potionous.app/plotter?data=invalid',[]),false);
  const bin=Buffer.from('0000000178000000057761746572000000000000000000000000000105010000000000000000','hex');
  bin.writeDoubleBE(0.00001,bin.length-8);
  assert.equal(preciseStirs(url(2,bin)),1);
});

test('fourth frozen check shifts the full library including the sixth effect and reserved column',()=>{
  const {masterBatches}=require('../tools/tome_sheets.cjs');
  assert.match([...masterBatches([5],true,true,true)][0][0].range,/A5:EB5/);
  const a=fixture(),old='PT-00010';
  const url='https://potionous.app/plotter?data=second';
  Object.assign(a,{review:true,precision:true,frontChallenges:true,sourceIndex:{size:5,rows:[]},
    methodSlots:{[old]:['https://potionous.app/plotter?data=first','']},
    challenges:{[old]:['CaH','H','W','A','Du','N','']}});
  a.submissions[1][11]=v(url);
  a.submissions[1][12]=v('2025-05-15');
  const {update,archive}=prepare(a,schema);
  const writes=update.requests.map(r=>r.updateCells).filter(Boolean);
  const at=c=>writes.find(r=>(r.start?.columnIndex??r.range?.startColumnIndex)===c).rows[0].values;
  assert.equal(at(6).length,7);
  assert.equal(at(13)[0].userEnteredFormat.textFormat.link.uri,url);
  assert.ok(at(14)[0].userEnteredValue.numberValue>0);
  assert.equal(at(15).length,1);
  assert.equal(at(16).length,3);
  assert.equal(at(27).length,104);
  const amount=update.requests.find(r=>r.repeatCell?.range.startColumnIndex===19);
  assert.match(amount.repeatCell.cell.userEnteredValue.formulaValue,/AB6:CG6.*CL6/);
  const {comparisonRequests}=require('../tools/tome_comparison.cjs');
  const colors=comparisonRequests(archive.entries,update.added,update.expectedSlots,schema.herbs,true);
  assert.deepEqual(colors.map(r=>r.updateCells.rows[0].values.length),[1,4]);
  const {resultFormat}=require('../tools/tome_results.cjs');
  assert.equal(resultFormat(3,20,1119).numberFormat.pattern,'#,##0');
  assert.equal(resultFormat(3,11,'Wine').backgroundColor.red,216/255);
  assert.deepEqual(resultFormat(15,9,'Oil'),resultFormat(4,11,'Oil'));
  assert.equal(resultFormat(3,12,'PT-01863'),undefined);
});
const {navigationLayout}=require('../tools/tome_navigation.cjs');
const {anchor,lowlanderRuns}=require('../tools/tome_master.cjs');
const {organize,rebaseLinks,verifyLinks}=require('../tools/tome_organize.cjs');
const v=x=>({formattedValue:String(x),userEnteredValue:typeof x==='number'?{numberValue:x}:{stringValue:x}});
const schema={effects:Array.from({length:41},(_,i)=>'Effect '+i),
  herbs:Array.from({length:58},(_,i)=>'Herb '+i),legendary:[['VoidSalt-1',[[0,2],[1,3]]]]};

test('library and editor titles keep their original sheet ID offsets',()=>{
  assert.deepEqual(tabNames.slice(16),[null,'Single effect Recipes','Legendary Recipes','Custom Recipes',
    'Submission','Submission · Effect Editor','Source Index']);
});

function fixture(){
  const id='SUB-005',r=[v(id),v('Pending'),null,null,v('Water')];
  r[20]=v(1);
  const detail=[v(id)],final=[v('Final')];
  detail[8]=v(3); final[8]=v(3);
  const b={book:'test',order:schema.effects,custom:[[],[],detail,final],
    submissions:[[],r],ingredientPrices:Array(58).fill(10),
    home:Array.from({length:5},()=>[null,null,v(.08),null,v(.002)]),
    sizes:[5,5,36],entries:[['PT-00010',0,5,'Effect 0 III',['R30'],'Water',[[0,3]],[[0,1]],[],1,10]]};
  return simulate(b,[id]);
}
const options={schema,compute:()=>assert.fail('Unnecessary solve')};
test('protected mirror approval and Google ticket can file identical inputs in one atomic batch',()=>{
  const a=fixture(), data={base:0,tiers:[3,...Array(40).fill(0)],items:[1,...Array(62).fill(0)],
    date:'2026-12-31',name:'',urls:[],actions:['H','W','A','N']};
  const row=['FS-001','Accepted','','','Water','Effect 0 III','Herb 0 × 1','','','','',data.date,'',
    '1234567890abcdef',JSON.stringify(data)];
  row.push(require('node:crypto').createHash('sha256').update(
    JSON.stringify([row[0],...row.slice(3,12),row[13],row[14]])).digest('hex'));
  const q={properties:{sheetId:722406344,title:'Mirror review'},protectedRanges:[{
    range:{sheetId:722406344},description:'pyTome / Feishu owner review',editors:{users:['fixture']}}],
    data:[{startRow:3,rowData:[{values:[v('Ticket'),...Array(14),v('Digest')]},{values:row.map(v)}]}]};
  const read=()=>require('../tools/tome_feishu.cjs').reviews([q,...a.pilotSheets]);
  Object.assign(a,{review:true,frontChallenges:true,directSources:true,external:read(),
    methodSlots:{'PT-00010':['','']},challenges:{'PT-00010':['CaH','H','W','A','Du','N','']}});
  const {update}=prepare(a,schema);
  assert.deepEqual(update.receipts.map(t=>[t.ticket,t.uid]),[['SUB-005','PT-00011'],['FS-001','PT-00012']]);
  require('../tools/tome_retention.cjs').stampReceipts(update,a.submissions,new Date());
  assert.equal(update.requests.filter(r=>r.updateCells?.start?.sheetId===722406344).length,3);
  q.protectedRanges[0].warningOnly=true;
  assert.throws(read);
  q.protectedRanges[0].warningOnly=false;
  q.data[0].rowData[1].values[1]=v('Reviewing');
  assert.deepEqual(read(),[]);
  q.data[0].rowData[1].values[3]=v('tampered');
  assert.throws(read);
});
test('direct layout preserves exact duplicates as adjacent PT candidates, even on reread',()=>{
  const a=fixture(),route='https://potionous.app/plotter?data=same';
  const flags=['CaH','H','W','A','Du','N',''];
  Object.assign(a,{review:true,frontChallenges:true,directSources:true,
    methodSlots:{'PT-00010':[route,'']},challenges:{'PT-00010':flags}});
  a.submissions[1][11]=v(route);
  const {update,archive}=prepare(a,schema);
  assert.deepEqual(update.receipts.map(r=>[r.status,r.uid]),[['Filed','PT-00011']]);
  assert.equal(require('../tools/tome_methods.cjs').costInputs(archive.entries,update.added).added.length,0);
  const paints=require('../tools/tome_comparison.cjs').comparisonRequests(
    archive.entries,update.added,update.expectedSlots,schema.herbs);
  assert.equal(paints.length,2);
  assert.deepEqual(paints[0].updateCells.rows[0].values[0],paints[1].updateCells.rows[0].values[0]);
  a.entries.push(['PT-00011',0,6,...a.entries[0].slice(3)]);
  a.sizes[0]=6;
  a.methodSlots['PT-00011']=[route,''];
  a.challenges['PT-00011']=flags;
  a.submissions[1][1]=v('Filed');
  const after=prepare(a,schema);
  assert.equal(after.archive.entries.length,2);
  assert.equal(after.update.receipts.length,0);
});
test('direct sources keep the compact layout and reject orphaned jumps',()=>{
  const {directLayout}=require('../tools/tome_sheets.cjs');
  const metadata={spreadsheetId:'test',sheets:[{properties:{sheetId:baseId+17,title:tabNames[17]}}]};
  assert.equal(directLayout(metadata,'test',{}),true);
  assert.throws(()=>directLayout(metadata,'test',{orphan:{}}),/Unresolved/);
  metadata.sheets.push({properties:{sheetId:baseId+22,title:tabNames[22]}});
  assert.equal(directLayout(metadata,'test',{}),false);
  metadata.sheets[1].properties.title='Renamed';
  assert.throws(()=>directLayout(metadata,'test',{}),/Unresolved/);
  const a=fixture(),route='https://potionous.app/plotter?data=one',media='https://b23.tv/example';
  Object.assign(a,{review:true,frontChallenges:true,directSources:true,
    methodSlots:{'PT-00010':['','']},challenges:{'PT-00010':['CaH','H','W','A','Du','N','']}});
  a.submissions[1][11]=v(route);
  a.submissions[1][3]=v(media);
  const update=prepare(a,schema).update;
  assert.deepEqual(update.expectedSlots.get('PT-00011'),[route,media]);
  assert.ok(update.requests.some(r=>r.updateCells?.start?.columnIndex===26));
  for(const extra of [route+'2',media+'\nhttps://b23.tv/other']){
    a.submissions[1][3]=v(extra);
    const before=structuredClone(a);
    const held=plan(a,options);
    assert.equal(held.summary.deferredSources,1);
    assert.equal(held.requests.length,0);
    assert.equal(held.receipts.length,0);
    assert.deepEqual(a,before);
  }
});
test('an indexed duplicate adds a guest-readable link and is idempotent on re-read',()=>{
  const {readIndex,indexId,headings}=require('../tools/tome_source_index.cjs');
  const snap=fixture(),uid='PT-00010',first='https://potionous.app/plotter?data=old';
  const second='https://beta.potionous.app/plotter?data=next';
  Object.assign(snap,{sourceIndex:{rows:[],size:5},jumps:{},methodSlots:{[uid]:[first,'']},
    methodCaptions:{[uid]:['Open',null]}});
  snap.submissions[1][11]=v(second);
  const p=plan(snap,options);
  assert.equal(p.summary.additionalSources,1);
  assert.equal(p.receipts[0].status,'Duplicate');
  const index=p.requests.find(q=>q.updateCells?.range?.sheetId===indexId).updateCells;
  const cells=index.rows[0].values.map(c=>({...c,hyperlink:c.userEnteredFormat.textFormat.link?.uri}));
  assert.equal(cells[4].hyperlink,first);
  assert.equal(cells[5].hyperlink,second);
  assert.equal(cells[0].hyperlink,anchor(snap.book,baseId+17,'A5'));
  const jump=p.requests.findLast(q=>q.updateCells?.range?.startColumnIndex===9).updateCells.rows[0].values[0];
  const link=snap.jumps[uid+'#0']={label:jump.userEnteredValue.stringValue,url:jump.userEnteredFormat.textFormat.link.uri};
  assert.equal(link.url,anchor(snap.book,indexId,'A5'));
  assert.equal(link.label,'Plotter ×2');
  snap.methodSlots[uid][0]=link.url;
  assert.equal(index.range.endColumnIndex,6);
  assert.equal(cells.length,6);
  const sheet={properties:{gridProperties:{rowCount:5,columnCount:6}},protectedRanges:[{range:{sheetId:indexId}}]};
  const lines=[[],[],[],headings.map(v),cells];
  snap.sourceIndex=readIndex(sheet,lines,snap.methodSlots,snap.jumps,snap.book);
  assert.deepEqual(snap.sourceIndex.rows,p.expectedIndex);
  assert.deepEqual(snap.methodSlots[uid],[first,'',second]);
  snap.submissions[1][1]=v('Duplicate');
  assert.equal(plan(snap,options).requests.length,0);
  assert.throws(()=>readIndex(sheet,lines,snap.methodSlots,snap.jumps,snap.book),/records/);
  assert.throws(()=>readIndex({...sheet,protectedRanges:[]},lines,{}, {},snap.book),/protection/);
});
test('index inserts keep PT blocks together and repair jumps in both directions',()=>{
  const {indexUpdates,indexId}=require('../tools/tome_source_index.cjs');
  const records=new Map(['PT-00001','PT-00002'].map((uid,j)=>[uid,{uid,row:5+j,tab:'Legendary',
    title:'Potion',base:'Oil',slots:['','https://example.org/main','https://example.org/alt'+j]}]));
  const first=indexUpdates('book',{size:5,rows:[]},records);
  records.get('PT-00001').slots[0]='https://potionous.app/plotter?data=one';
  records.get('PT-00001').slots.push('https://potionous.app/plotter?data=two');
  records.get('PT-00001').slots.push('https://example.org/another');
  records.get('PT-00002').row=8;
  const next=indexUpdates('book',{size:6,rows:first.expected},records);
  assert.equal(next.requests.find(q=>q.insertDimension).insertDimension.range.startIndex,5);
  assert.deepEqual(next.expected.map(v=>v.uid),['PT-00001','PT-00001','PT-00002']);
  assert.equal(next.expected[0].urls.length,3);
  assert.equal(next.expected[1].urls.length,2);
  assert.equal(next.requests.find(q=>q.appendDimension).appendDimension.dimension,'COLUMNS');
  assert.equal(next.expected[2].back,anchor('book',baseId+18,'A8'));
  const jump=next.requests.find(q=>q.updateCells?.range?.sheetId===baseId+18&&q.updateCells.range.startRowIndex===7);
  assert.equal(jump.updateCells.range.startColumnIndex,11);
  assert.equal(jump.updateCells.rows[0].values[0].userEnteredFormat.textFormat.link.uri,anchor('book',indexId,'A7'));
});
test('each category jumps to its own row, while single media links remain direct',()=>{
  const {indexUpdates,indexId}=require('../tools/tome_source_index.cjs');
  const uid='PT-00001',plot='https://potionous.app/plotter?data=',post='https://example.org/';
  const record={uid,title:'Healing',base:'Water',tab:'Single',row:6,slots:[plot+'a',post+'a',plot+'b']};
  const jumps=()=>indexUpdates('book',{size:5,rows:[]},new Map([[uid,record]])).requests
    .filter(q=>q.updateCells?.range.sheetId===baseId+17).map(q=>[q.updateCells.range.startColumnIndex,
      q.updateCells.rows[0].values[0].userEnteredFormat.textFormat.link.uri]);
  assert.deepEqual(jumps(),[[9,anchor('book',indexId,'A5')]]);
  record.slots.push(post+'b');
  assert.deepEqual(jumps(),[[9,anchor('book',indexId,'A5')],[11,anchor('book',indexId,'A6')]]);
});
test('parallel sources round-trip across mixed categories with stable per-category order',()=>{
  const {indexUpdates,indexId,headings,readIndex}=require('../tools/tome_source_index.cjs');
  const {sourceSlots}=require('../tools/tome_sources.cjs');
  const uid='PT-00035',p='https://potionous.app/plotter?data=',m='https://example.org/';
  const slots=sourceSlots([m+1,m+2,p+1,m+3,p+2,p+3,p+4],true);
  assert.deepEqual(slots,[p+1,m+1,p+2,p+3,p+4,m+2,m+3]);
  const old={size:5,rows:[]},record={uid,title:'Potion',base:'Oil',row:7,tab:'Other',slots};
  const result=indexUpdates('book',old,new Map([[uid,record]]));
  const sheet={properties:{gridProperties:{rowCount:6,columnCount:8}},protectedRanges:[{range:{sheetId:indexId}}]};
  const lines=[[],[],[],[...headings,'Link 3','Link 4'].map(v)];
  const jumps={},target={[uid]:['','']};
  for(const {updateCells:c} of result.requests)if(c&&c.range.startRowIndex>=4){
    const row=c.rows[0].values.map(v=>({...v,hyperlink:v.userEnteredFormat.textFormat.link?.uri}));
    if(c.range.sheetId===indexId)lines.push(row);
    else {
      const k=c.range.startColumnIndex===9?0:1;
      jumps[uid+'#'+k]={url:target[uid][k]=row[0].hyperlink,label:row[0].userEnteredValue.stringValue};
    }
  }
  const index=readIndex(sheet,lines,target,jumps,'book');
  assert.deepEqual(target[uid],slots);
  assert.deepEqual(index.rows,result.expected);
  assert.deepEqual(indexUpdates('book',index,new Map([[uid,{...record,jumps}]])).requests,[]);
  lines[4][6]={};
  assert.throws(()=>readIndex(sheet,lines,{[uid]:['','']},jumps,'book'),/records/);
});
test('insert complete rows by effect, descending tier, base, salt, equivalent and cost',()=>{
  const entry=(n,i,t,base,eq,gold,salt=false)=>['PT-'+n,'Single',4+n,null,[],base,[[i,t]],[],
    salt?[[2,1]]:[],eq,gold];
  const a=[entry(1,1,3,0,2,6),entry(2,1,3,0,2,8),entry(3,1,2,0,4,9),
    entry(4,0,1,0,1,3),entry(5,1,3,1,1,3),entry(6,1,3,0,2,7),entry(7,1,3,0,1,2,true)];
  const opt=[schema.effects,schema.effects.slice().reverse(),new Set(['Single'])];
  const p=organize(a,...opt);
  assert.deepEqual(p.moves,['PT-5','PT-6','PT-7']);
  const rows=a.slice();
  for(const {moveDimension:m} of p.requests)if(m){
    assert.equal(m.source.sheetId,baseId+17);
    assert.equal(m.source.dimension,'ROWS');
    rows.splice(m.destinationIndex-4,0,...rows.splice(m.source.startIndex-4,1));
  }
  assert.deepEqual(rows.map(e=>e[0]),[1,6,2,7,5,3,4].map(i=>'PT-'+i));
  rows.forEach((e,i)=>assert.equal(p.positions.get(e[0])??e[2],i+5));
  assert.deepEqual(organize(rows.map((e,i)=>[e[0],e[1],i+5,...e.slice(3)]),...opt).requests,[]);
  assert.throws(()=>organize(a.slice(1),...opt),/rows/);
});
test('legendary slot order survives lexicographic differences and other recipes never move',()=>{
  const a=['Salt-9','Salt-10','Salt-9'].map((slot,i)=>['PT-'+i,'Legendary',i+5,slot,[],0,[],[],[],2,10]);
  a.push(['PT-4','Other',6],['PT-5','Other',5]);
  const p=organize(a,[],[],new Set(['Legendary','Other']));
  assert.deepEqual([...p.positions],[['PT-2',6],['PT-1',7]]);
  assert.equal(p.requests[0].moveDimension.source.sheetId,baseId+18);
});
test('move links by ID without overwriting the separate brewing link or a newly calculated winner',()=>{
  const url=row=>anchor('test',baseId+17,'A'+row),route='https://example.org/route';
  const data=new Map([['1,5,6',{...v('5 III'),textFormatRuns:[
    {format:{link:{uri:route},bold:true}},{startIndex:2,format:{link:{uri:url(6)}}}]}],
    ['3,11,12',{...v('PT-1'),hyperlink:url(5)}],['2,6,12',{...v('PT-1'),hyperlink:url(5)}]]);
  const changes=rebaseLinks('test',[['PT-1','Single',5],['PT-2','Single',6]],
    new Map([['PT-1',6],['PT-2',5]]),data,[{p:2,r:6,c:12,fields:['textFormatRuns']}]);
  assert.equal(changes.requests.length,2);
  const patch=changes.requests[0].updateCells.rows[0].values[0];
  assert.deepEqual(patch.textFormatRuns[0],data.get('1,5,6').textFormatRuns[0]);
  assert.equal(patch.textFormatRuns[1].format.link.uri,url(5));
  assert.throws(()=>verifyLinks(changes.expected,data),/updated/);
  data.get('1,5,6').textFormatRuns=patch.textFormatRuns;
  data.get('3,11,12').hyperlink=url(6);
  verifyLinks(changes.expected,data);
});
test('Lowlander typography preserves split routes and a shared link through a row move',()=>{
  const url=r=>anchor('test',baseId+17,'A'+r),route='https://example.org/brew';
  for(const label of ['1 I','12 II','25 III']){
    const [amount,tier]=lowlanderRuns(label,route,url(5));
    assert.equal(label.slice(tier.startIndex),label.split(' ')[1]);
    assert.equal(amount.format.link.uri,route);
    assert.equal(tier.format.link.uri,url(5));
    assert.ok(amount.format.fontSize>tier.format.fontSize);
    assert.equal(amount.format.bold,true);
    assert.equal(amount.format.underline||tier.format.underline,false);
  }
  const runs=lowlanderRuns('20 III',null,url(5));
  for(const {format} of runs){
    assert.equal(format.link.uri,url(5));
    delete format.link;
  }
  const cell={...v('20 III'),hyperlink:url(5),textFormatRuns:runs};
  const data=new Map([['1,7,8',cell]]);
  const plan=rebaseLinks('test',[['PT-1','Single',5]],new Map([['PT-1',6]]),data);
  const patch=plan.requests[0].updateCells.rows[0].values[0];
  assert.deepEqual(patch.textFormatRuns,lowlanderRuns('20 III',null,url(6)));
  assert.throws(()=>verifyLinks(plan.expected,data),/updated/);
  cell.hyperlink=url(6);
  verifyLinks(plan.expected,data);
});
test('manual reorganization is idempotent, skips the solver and rejects stale links',async()=>{
  const a=fixture();a.submissions[1][1]=v('Filed');
  a.entries.push(['PT-00011',0,6,'Effect 0 III',[],'Water',[[0,3]],[[2,1]],[],1,5]);
  a.sizes[0]=6;
  let calls=0,writes=0;
  const client={poll:async()=>false,read:async()=>structuredClone(a),
    readLinks:async()=>new Map(),checkTargets:async()=>{},write:async reqs=>{
      assert.equal(reqs[0].moveDimension.destinationIndex,4);
      writes++;a.entries.reverse();a.entries.forEach((r,i)=>r[2]=5+i);
    }};
  const o={...options,regroup:true};
  assert.equal((await execute(client,false,o)).moved,1);
  await assert.rejects(execute({...client,readLinks:async()=>new Map([['1,7,6',v(++calls)]])},true,o),/links changed/);
  assert.equal(writes,0);
  assert.equal((await execute(client,true,o)).applied,true);
  assert.equal((await execute(client,true,o)).moved,0);
  assert.equal(writes,1);
});
test('public diagnostics only identify code locations and Sheets HTTP codes',()=>{
  const {failureLocation}=require('../tools/tome_refresh.cjs');
  const err={message:'Sheets read returned 429',stack:'private input\n    at get (/private/tools/tome_sheets.cjs:117:11)\n    at file (/another/private.cjs:7:3)'};
  assert.equal(failureLocation(err),'tome_sheets:117 HTTP 429');
  assert.equal(failureLocation(new Error('private route')),'unknown');
});
test('Salty Skirt identifies columns from linked icons without name notes',()=>{
  const header=[...schema.herbs,'Void Salt','Moon Salt','Sun Salt','Life Salt',"Philosopher's Salt"];
  const icon=col=>({userEnteredValue:{formulaValue:"='Normal III'!$"+col+'$4'}});
  assert.deepEqual(skirtColumns([icon('N'),icon('BS'),icon('BU'),icon('BX')],header),
    ['Herb 0','Herb 57','Moon Salt',"Philosopher's Salt"]);
  assert.throws(()=>skirtColumns([{note:'Moon Salt'}],header),/icon/);
  assert.throws(()=>skirtColumns([icon('U'),icon('U')],header),/icon/);
});
test('both salt objectives keep repeated IDs and skip each pair of header rows',()=>{
  const sheets=[4,3].map(p=>({properties:{sheetId:baseId+p},data:[{
    startRow:10,startColumn:11,rowData:Array.from({length:179},(_,i)=>({
      values:[v([21,22,46,47,80,81,129,130].includes(i+11)?'Total':'PT-'+p)]
    }))
  }]}));
  const [materials,gold]=saltSlots(sheets);
  assert.deepEqual(materials.map(x=>x.length),[10,23,32,47,59]);
  assert.ok(materials.flat().every(id=>id==='PT-3'));
  assert.ok(gold.flat().every(id=>id==='PT-4'));
  sheets[1].data[0].rowData[178].values=[];
  assert.throws(()=>saltSlots(sheets),/Invalid salt recipe slot/);
});
test('both salt pages sum single potions below the rounded batch summary',()=>{
  const {resultChanges,keyNames}=require('../tools/tome_results.cjs');
  const axes={cols:schema.herbs,rows:['Water','Oil','Wine'].flatMap(b=>schema.effects.map(e=>[b,e])).slice(0,83)};
  const snapshot={book:'test',order:schema.effects,axes,ss:['Herb 2','Moon Salt']};
  const a='PT-00001',b='PT-00002',tiers=[[0,3]];
  const entries=[[a,'Single',5,null,[],0,tiers,[[2,1]],[[1,3]]],
    [b,'Single',6,null,[],0,tiers,[[0,1],[2,1]],[[1,1]]]];
  const machine=[5,9,9,12,12,5,9,9,12,12].map((n,i)=>['stage',i?(i-1)%5:null,Array(n).fill([a])]);
  const tables=Object.fromEntries(keyNames.map(k=>[k,{strong:schema.effects.map(()=>[a]),machine}]));
  const orders=[10,23,32,47,59].map(n=>({slots:Array(n).fill(['stage',a,tiers]),
    herbs:[[2,Math.ceil(n*2.5)]],salts:[[1,Math.ceil(n*7.5)]],raw:Math.ceil(n*2.5),total:100}));
  const before={tables,low:{},values:{[a]:[1,10]},salts:[0,1].map(()=>({orders:structuredClone(orders),yields:Array(5).fill(50)}))};
  const after=structuredClone(before);
  for(const {orders:[first]} of after.salts){
    first.slots[0]=['stage',b,tiers];
    first.herbs=[[0,3],[2,25]];first.salts=[[1,70]];first.raw=28;
  }
  const {checks,expansions}=resultChanges(snapshot,schema,entries,{},before,after);
  assert.deepEqual(expansions,[0]);
  for(const [p,herb,moon] of [[3,14,15],[4,13,72]]){
    const at=(r,c)=>checks.find(d=>d.p===p&&d.r===r&&d.c===c);
    assert.equal(at(3,herb).next.v,3);
    assert.equal(at(3,moon).next.v,70);
    assert.equal(at(9,4).old.v,'10 slots  ·  10 ingredients');
    assert.equal(at(9,4).next.v,'10 slots  ·  11 ingredients');
    assert.equal(at(9,herb).next.v,1);
    assert.equal(at(9,moon).old.v,30);
    assert.equal(at(9,moon).next.v,28);
    assert.equal(at(11,moon).next.v,1);
    assert.equal(at(21,4),undefined);
  }
});
test('rankings are scoped by mode and metric and ignore old labels',()=>{
  const pages=[2,5,6,7,8,9,10,11,12,13,14,15].map(p=>({
    properties:{sheetId:baseId+p},data:[{startRow:4,startColumn:11,
      rowData:['PT-000'+String(p).padStart(2,'0'),'R30','↑ Top','Salt needed'].map(x=>({values:[v(x)]}))}]
  }));
  assert.deepEqual(rankingIds(pages).DullCost,['PT-00007','PT-00013']);
  assert.deepEqual(prepare(fixture(),schema).archive.entries[0][4],[]);
  assert.throws(()=>rankingIds(pages.slice(1)),/Missing ranking/);
});
test('navigation keeps the ten original targets and avoids the hidden names and entry rows',()=>{
  const id='test-navigation-copy-0000000001',link=a=>anchor(id,baseId+20,a);
  const rows=Array.from({length:5},()=>({values:[]}));
  rows[1].values[0]={hyperlink:link('C5')};
  rows[1].values[1]=v('Click Recipe to edit.');
  rows[1].values[3]=v('Paste instructions in Method');
  rows[1].values[10]=v('Open + for details');
  const targets=['U5','AB5','AI5','AP5','AW5','BD5','BK5','BR5','BY5','CA5'];
  targets.forEach((a,i)=>rows[3].values[i+1]={hyperlink:link(a)});
  rows[4].values[0]=v('Ticket');rows[4].values[10]=v('Plotter');
  const plan=navigationLayout(id,rows);
  const actual=[];
  for(const req of plan){
    if(req.updateDimensionProperties)continue;
    const {range}=Object.values(req)[0];
    assert.equal(range.sheetId,baseId+20);
    assert.ok([1,3].includes(range.startRowIndex));
    assert.ok(range.startColumnIndex>=1&&range.endColumnIndex<=11);
    if(req.updateCells?.fields==='userEnteredFormat.textFormat.link')
      actual.push(req.updateCells.rows[0].values[0].userEnteredFormat.textFormat.link.uri);
  }
  assert.deepEqual(actual.sort(),targets.map(link).sort());
  rows[1].values[6]=v('Manual note');
  assert.throws(()=>navigationLayout(id,rows),/merging/);
});
test('Home prices follow element columns and both universal items, with literal matching names',()=>{
  const rows=Array.from({length:24},()=>[]);
  for(let col=0;col<8;col++)for(let j=0;j<7;j++){
    const n=col*7+j;
    rows[j*3][col]=v(schema.herbs[n]);rows[j*3+1][col]=v(n+0.5);
  }
  rows[22]=schema.herbs.slice(56).map(v);
  rows[23]=[v(56.5),v(57.5)];
  assert.deepEqual(homePrices(rows,schema.herbs),schema.herbs.map((_,i)=>i+0.5));
  rows[22].reverse();
  assert.throws(()=>homePrices(rows,schema.herbs),/A69/);
  rows[1][0]={userEnteredValue:{formulaValue:'=1'},formattedValue:'1'};
  assert.throws(()=>homePrices(rows,schema.herbs),/A47/);
});
test('normalized whole-cell recipe links and two independent matrix links',()=>{
  const run=(uri,startIndex=0)=>({startIndex,format:{link:{uri}}});
  const checks=[{p:3,r:40,c:12,fields:['textFormatRuns'],next:{runs:[run('record')]}}];
  const cell={hyperlink:'record'},map=new Map([['3,40,12',cell]]);
  verifyTargets(checks,map,true);
  checks[0].next.runs=[run('plotter'),run('record',2)];
  assert.throws(()=>verifyTargets(checks,map,true),/links/);
  cell.textFormatRuns=[run('plotter'),run('record',2)];
  verifyTargets(checks,map,true);
  cell.textFormatRuns[1].startIndex=1;
  assert.throws(()=>verifyTargets(checks,map,true),/links/);
});
test('no review receipt, unlocked pair or stale values cannot be published',()=>{
  const a=fixture();delete a.submissions[1][0].note;
  assert.throws(()=>plan(a,options),/Reviewing/);
  const b=fixture();b.pilotSheets[1].protectedRanges[0].unprotectedRanges=[{startRowIndex:7,endRowIndex:8}];
  assert.throws(()=>plan(b,options),/protections/);
  const c=fixture();c.custom[3][8]=v(2);
  assert.throws(()=>plan(c,options),/Final tiers/);
});
test('unapproved input is inert, duplicate updates only the ticket after an empty row',()=>{
  const a=fixture();
  const out=plan(a,options);
  assert.equal(out.receipts[0].status,'Duplicate');
  assert.equal(out.requests.length,2);
  assert.equal(out.requests[0].updateCells.range.startRowIndex,6);
  assert.equal(out.requests[0].updateCells.fields,'note');
  assert.equal(out.requests[0].updateCells.rows[0].values[0].note,'PyTome · SUB-005 · Locked on both tabs.');
  assert.equal(out.requests[1].updateCells.range.startColumnIndex,1);
  for(const state of ['Filed','Duplicate','Declined','Reviewing','Needs edits','Pending']){
    a.submissions[1][1]=v(state);
    assert.deepEqual(plan(a,options).requests,[]);
  }
});
test('custom, single and legendary targets use independent master rows',()=>{
  for(const [extra,tab,row] of [[0,'Single',6],[1,'Other',5],[3,'Legendary',5]]){
    const a=fixture();a.submissions[1][20]=v(2);
    if(extra) {
      a.custom[2][8]=a.custom[3][8]=v(2);
      a.custom[2][9]=a.custom[3][9]=v(extra);
    }
    const {update:u}=prepare(a,schema);
    assert.deepEqual(u.added[0].slice(0,3),['PT-00011',tab,row]);
    assert.equal(u.receipts[0].source,7);
  }
});
test('an idle timer skips the expensive read, a stale input cancels the whole write',async()=>{
  const idle=await execute({poll:async()=>false},true);
  assert.equal(idle.requests,0);
  let i=0;
  const mock={read:async()=>{const a=fixture();if(i++)a.submissions[1][1]=v('Declined');return a;},
    write:async()=>assert.fail('Unexpected write'),checkTargets:async()=>{}};
  await assert.rejects(execute(mock,true,options),/Inputs changed/);
  i=0;
  const dry=await execute(mock,false,{...options,showReceipts:true});
  assert.equal(dry.applied,false);
  assert.equal(dry.receipts[0].ticket,'SUB-005');
  assert.equal(dry.receipts[0].uid,'PT-00010');
});
test('an explicit layout inspection reaches all libraries with an empty queue and cannot write',async()=>{
  const a=fixture();a.submissions[1][1]=v('Filed');
  const client={poll:async()=>false,read:async()=>a};
  const inspect={...options,inspect:true};
  const out=await execute(client,false,inspect);
  assert.equal(out.library,1);
  assert.equal(out.accepted,0);
  assert.equal(out.applied,false);
  await assert.rejects(execute(client,true,inspect),/read-only/);
});
test('a failed solver cannot produce a partial master update',async()=>{
  const a=fixture();a.submissions[1][20]=v(3);
  await assert.rejects(execute({read:async()=>a,write:()=>assert.fail('Unexpected write')},true,
    {schema,compute:()=>{throw Error('No convergence')}}),/No convergence/);
});
test('one verified batch becomes a no-op on the next run',async()=>{
  const a=fixture();let writes=0;
  const mock={read:async()=>structuredClone(a),checkTargets:async()=>{},
    write:async req=>{writes++;
      const cell=req.at(-1).updateCells.rows[0].values[0];
      assert.match(cell.note,/^PyTome · SUB-005 · Duplicate · .*Z$/);
      a.submissions[1][1]={...v(cell.userEnteredValue.stringValue),note:cell.note};}};
  assert.equal((await execute(mock,true,options)).applied,true);
  assert.equal((await execute(mock,true,options)).requests,0);
  assert.equal(writes,1);
});
test('value preflight detects manual changes and verifies the actual post-write value',()=>{
  const checks=[{p:1,r:8,c:7,oldCol:7,fields:['userEnteredValue'],old:{v:'14 I'},next:{v:'12 II'}}];
  const map=new Map([['1,8,7',v('14 I')]]);
  verifyTargets(checks,map,false);
  assert.throws(()=>verifyTargets(checks,map,true),/G8/);
  map.set('1,8,7',{userEnteredValue:{formulaValue:'="14 I"'}});
  assert.throws(()=>verifyTargets(checks,map,false),/G8/);
  map.set('1,8,7',v('12 II'));verifyTargets(checks,map,true);
});
test('a displayed Accepted from a formula cannot wake the scheduled job',async()=>{
  const id='a'.repeat(40);
  const mock=async(url,init)=>{
    assert.equal(init.method,'GET');
    assert.ok(url.startsWith('https://sheets.googleapis.com/v4/spreadsheets/'+id+'?'));
    return {ok:true,json:async()=>({spreadsheetId:id,sheets:[{
      properties:{title:'Submission',sheetId:baseId+20},
      data:[{rowData:[{values:[v('Ticket'),v('Review')]},
        {values:[v('SUB-001'),{userEnteredValue:{formulaValue:'="Accepted"'},formattedValue:'Accepted'}]}]}]
    }]})};
  };
  assert.equal(await sheetsClient(id,'unused',mock).poll(),false);
});
test('the cheap poll wakes on a new or overdue decision, independently of publication',async()=>{
  const id='d'.repeat(40),review=v('Declined');
  const client=sheetsClient(id,'unused',async url=>{
    assert.deepEqual(new URL(url).searchParams.getAll('ranges'),["'Submission'!A5:B105"]);
    assert.match(new URL(url).searchParams.get('fields'),/note/);
    return {ok:true,json:async()=>({spreadsheetId:id,sheets:[{
      properties:{title:'Submission',sheetId:baseId+20},
      data:[{rowData:[{values:[v('Ticket'),v('Review')]},{values:[v('SUB-002'),review]}]}]
    }]})};
  });
  const poll=()=>client.pollQueue(new Date('2026-01-04T12:00:00.000Z'));
  assert.deepEqual(await poll(),{accepted:false,maintenance:true});
  review.note='PyTome · SUB-002 · Declined · 2026-01-01T12:00:00.001Z';
  assert.equal((await poll()).maintenance,false);
  review.note=review.note.replace('001Z','000Z');
  assert.equal((await poll()).maintenance,true);
  review.userEnteredValue={formulaValue:'="Declined"'};
  delete review.note;
  assert.deepEqual(await poll(),{accepted:false,maintenance:false});
});
test('bounded reads cover every master row once across tab boundaries',()=>{
  const {masterBatches}=require('../tools/tome_sheets.cjs');
  for(const sizes of [[1557,223,36],[1558,223,36],[324,325,5],[5,5,5]]){
    const batches=[...masterBatches(sizes)],next=[5,5,5];
    assert.equal(batches.length,Math.ceil(sizes.reduce((n,x)=>n+x-4,0)/320));
    for(const batch of batches){
      let count=0;
      for(const {k,start,range} of batch){
        const [,first,last]=/!A(\d+):EC(\d+)$/.exec(range);
        assert.equal(Number(first),start);
        assert.equal(start,next[k]);
        assert.ok(+last>=start&&+last<=sizes[k]);
        next[k]=Number(last)+1;
        count+=next[k]-start;
      }
      assert.ok(count<=320);
    }
    assert.deepEqual(next,sizes.map(n=>n+1));
  }
});
test('verify row spans by origin even with reversed blocks, gaps, blanks and inserted columns',async()=>{
  const id='b'.repeat(40),requests=[];
  const point=(r,c,oldCol,n)=>({p:3,r,c,oldCol,addedCol:!oldCol,fields:['userEnteredValue'],
    old:{v:n},next:{v:n}});
  const checks=[point(1,1,1,1),point(1,2,null,9),point(1,4,3,3),point(7,5,4,null)];
  let after=false,missing=false;
  const client=sheetsClient(id,'unused',async url=>{
    requests.push(new URL(url).searchParams.getAll('ranges'));
    const data=[{rowData:[{values:after?[v(1),v(9),v(22),v(3)]:[v(1),v(22),v(3)]}]}];
    if(!missing)data.unshift({startRow:6,startColumn:after?4:3});
    return {ok:true,json:async()=>({spreadsheetId:id,sheets:[
      {properties:{title:'Salty Skirt',sheetId:baseId+3},data}]})};
  });
  await client.checkTargets({delta:{checks}});
  after=true;
  await client.checkTargets({delta:{checks}},true);
  assert.deepEqual(requests,[["'Salty Skirt'!A1:C1","'Salty Skirt'!D7:D7"],
    ["'Salty Skirt'!A1:D1","'Salty Skirt'!E7:E7"]]);
  missing=true;
  await assert.rejects(client.checkTargets({delta:{checks}},true),/Missing range/);
});
test('transient read failures back off, with no replay of writes or denied reads',async()=>{
  const id='c'.repeat(40),delays=[],codes=[429,503,200,403,503];
  const client=sheetsClient(id,'unused',async()=>{
    const status=codes.shift();
    return {ok:status===200,status,json:async()=>({spreadsheetId:id,sheets:[{
      properties:{title:'Submission',sheetId:baseId+20},
      data:[{rowData:[{values:[v('Ticket'),v('Review')]}]}]
    }]})};
  },async ms=>delays.push(ms));
  assert.equal((await execute(client,true)).accepted,0);
  assert.deepEqual(client.stats,{reads:3,writes:0,retries:2});
  assert.ok(delays[0]>=1000&&delays[1]>=2000);
  await assert.rejects(client.poll(),/403/);
  await assert.rejects(client.write([{}]),/503/);
  assert.deepEqual(client.stats,{reads:4,writes:1,retries:2});
  const limited=sheetsClient(id,'unused',async()=>({ok:false,status:429}),async()=>{});
  await assert.rejects(limited.poll(),/429/);
  assert.deepEqual(limited.stats,{reads:7,writes:0,retries:6});
});

test('frozen comparison columns preserve source-specific PTs and shift every filing field',()=>{
  const {costInputs}=require('../tools/tome_methods.cjs');
  const {masterBatches}=require('../tools/tome_sheets.cjs');
  assert.match([...masterBatches([5],true,true)][0][0].range,/A5:EA5/);
  const a=fixture(),old='PT-00010',next='PT-00011';
  const first='https://potionous.app/plotter?data=first';
  const second='https://beta.potionous.app/plotter?data=second';
  const flags=['CaH','H','W','A','Du','N',''];
  Object.assign(a,{review:true,frontChallenges:true,sourceIndex:{size:5,rows:[]},
    methodSlots:{[old]:[first,'']},challenges:{[old]:flags}});
  a.submissions[1][11]=v(second);
  a.submissions[1][12]=v('2025-05-15');
  a.submissions[1][14]=v('Cr'); // The actual ingredient determines the type.
  const {update,archive}=prepare(a,schema);
  assert.equal(update.receipts[0].status,'Filed');
  assert.equal(costInputs(archive.entries,update.added).added.length,0);
  const writes=update.requests.map(r=>r.updateCells).filter(Boolean);
  const at=c=>writes.find(r=>(r.start?.columnIndex??r.range?.startColumnIndex)===c).rows[0].values;
  assert.equal(at(1).length,1);
  assert.equal(at(5).length,7);
  assert.equal(at(12)[0].userEnteredFormat.textFormat.link.uri,second);
  assert.ok(at(13)[0].userEnteredValue.numberValue>0);
  assert.equal(at(14).length,1);
  assert.equal(at(15).length,3);
  assert.equal(at(26).length,104);
  assert.deepEqual(at(19).map(v=>v.userEnteredValue.stringValue),['CaH','-','-','-','Du','-']);
  const amount=update.requests.find(r=>r.repeatCell?.range.startColumnIndex===18);
  assert.match(amount.repeatCell.cell.userEnteredValue.formulaValue,/AA6:CF6.*CK6.*"H","-"/);
  const {comparisonRequests}=require('../tools/tome_comparison.cjs');
  const colors=comparisonRequests(archive.entries,update.added,update.expectedSlots,schema.herbs);
  assert.deepEqual(colors.map(r=>r.updateCells.rows[0].values.length),[1,3]);
  assert.ok(colors.every(r=>r.updateCells.start.columnIndex===2));
  a.sizes[0]++;
  a.entries.push([next,0,6,...a.entries[0].slice(3)]);
  a.methodSlots[next]=[second,''];
  a.challenges[next]=flags;
  const again=prepare(a,schema).update;
  assert.equal(again.receipts[0].uid,next);
  assert.equal(again.receipts[0].status,'Duplicate');
  a.methodSlots[next]=[first,''];
  assert.throws(()=>prepare(a,schema),/Duplicate master/);
});

test('English challenge labels preserve field-specific codes and method identity',()=>{
  const {tomeRuleCode_,tomeRuleName_,tomeNamedRules_}=require('../tools/tome_challenges.cjs');
  const {amountRule}=require('../tools/tome_submissions.cjs');
  const fields=['Z B H L A','P CaH CaF Ca H F Cr O M A','C L T H','D W','P W- F C W+ CF E- E+ A','Du De I So L Sc G R','W N A'];
  fields.forEach((list,i)=>{
    for(const code of list.split(' ')){
      assert.equal(tomeRuleCode_(i,tomeRuleName_(i,code)),code);
      assert.equal(tomeRuleCode_(i,code),code);
    }
    for(const blank of ['','-','–','—'])assert.equal(tomeRuleCode_(i,blank),'AMHWARN'[i]);
  });
  assert.throws(()=>tomeRuleCode_(4,'Dry'),/challenge/);
  const sub=amountRule(722406340,6,104,false,false,false,true)[1].repeatCell.cell;
  assert.ok(tomeNamedRules_(sub));
  assert.match(sub.userEnteredValue.formulaValue,/U6:BZ6.*CE6.*"Zero".*"Mono","Lowlander".*"Highlander","–"/);
  const a=fixture(),old='PT-00010';
  const flags=['CaH','L','D','CF','Du','W',''];
  Object.assign(a,{review:true,namedChallenges:true,frontChallenges:true,sourceIndex:{size:5,rows:[]},
    methodSlots:{[old]:['','']},challenges:{[old]:flags}});
  const ticket=a.submissions[1];
  ['Crystals','Lukewarm','Dry','Crack & Full','Moon & Sun','Wasteless'].forEach((s,i)=>ticket[i+14]=v(s));
  assert.equal(prepare(a,schema).update.receipts[0].status,'Duplicate');
  ticket[15]=v('Whirl');
  assert.equal(prepare(a,schema).update.receipts[0].status,'Duplicate');
  ticket[15]=v('Teleport');
  const teleport=prepare(a,schema).update;
  assert.equal(teleport.receipts[0].status,'Filed');
  const heat=teleport.requests.find(r=>r.updateCells?.range?.startColumnIndex===19);
  assert.equal(heat.updateCells.rows[0].values[1].userEnteredValue.stringValue,'Teleport');
  ticket[15]=v('L');
  ticket[17]=v('Salt-only');
  assert.throws(()=>prepare(a,schema),/salt-only/);
  ticket[17]=v('Crack');
  ticket[16]=v('W');
  const out=prepare(a,schema).update;
  assert.equal(out.receipts[0].status,'Filed');
  const row=out.requests.find(r=>r.updateCells?.range?.startColumnIndex===19).updateCells.rows[0];
  assert.deepEqual(row.values.map(c=>c.userEnteredValue.stringValue),['Card. herbs','Whirl','–','Crack','None','Wasteless']);
  assert.ok(tomeNamedRules_(out.requests.find(r=>r.repeatCell?.range.startColumnIndex===18).repeatCell.cell));
});

test('comparison flags separate ingredients and three predictable salts without fetching links',()=>{
  const {compare}=require('../tools/tome_comparison.cjs');
  const {deflateSync}=require('node:zlib');
  const {tomeChallenges_}=require('../tools/tome_challenges.cjs');
  const route={plotItems:[{type:'add-ingredient',ingredientId:'windbloom'},
    {type:'add-rotation-salt',salt:'moon',grains:14}]};
  const encoded=Buffer.concat([Buffer.from([1]),deflateSync(JSON.stringify(route))]);
  const u='https://beta.potionous.app/plotter?data='+encoded.toString('base64url');
  assert.deepEqual(compare(u,['Windbloom'],[[0,1]],[[1,15]]),[false,true]);
  assert.deepEqual(compare(u,['Windbloom'],[[0,2]],[[1,14],[4,1]]),[true,false]);
  assert.equal(compare(u,['unknown'],[],[]),undefined);
  assert.equal(compare(u+'&data=other',[],[],[]),undefined);
  const kind=(...items)=>tomeChallenges_(Array.from({length:63},(_,i)=>Number(items.includes(i))),true).type;
  assert.deepEqual([kind(0),kind(7),kind(0,7),kind(62)],['CaH','CaF','Ca','P']);
});

test('distinct brewing actions receive distinct adjacent IDs with one solver input',()=>{
  const {prepare}=require('../tools/tome_refresh.cjs');
  const {costInputs}=require('../tools/tome_methods.cjs');
  const a=fixture();
  a.frontChallenges=true;
  a.sourceIndex={size:5,rows:[]};
  a.methodSlots={'PT-00010':['https://potionous.app/plotter?data=first','']};
  a.challenges={'PT-00010':['Ca','C','W','F','Du','N','']};
  a.submissions[1][16]=v('D');
  a.submissions[1][17]=v('A');
  a.submissions[1][11]=v('https://potionous.app/plotter?data=second');
  const {archive,update}=prepare(a,schema);
  assert.equal(update.receipts[0].status,'Filed');
  assert.equal(update.receipts[0].uid,'PT-00011');
  assert.equal(costInputs(archive.entries,update.added).added.length,0);
  const generated=update.requests.find(r=>r.repeatCell?.range?.startColumnIndex===15);
  assert.match(generated.repeatCell.cell.userEnteredValue.formulaValue,/X6:CC6/);
  assert.match(generated.repeatCell.cell.userEnteredValue.formulaValue,/CH6/);
  const inputs=update.requests.find(r=>r.updateCells?.start?.columnIndex===23).updateCells;
  assert.equal(inputs.rows[0].values.length,104);
  assert.equal(inputs.rows[0].values[0].userEnteredValue.numberValue,1);
  const other=['PT-00012','Single',6,null,[],0,[[0,3]],[[1,1]],[],1,10];
  assert.equal(organize([...archive.entries,other,update.added[0].map((v,i)=>i===2?7:v)],
    schema.effects,schema.effects,new Set(['Single'])).positions.get('PT-00011'),6);
  a.sizes[0]=6;
  a.entries.push([...a.entries[0]]);
  a.entries[1][0]='PT-00011';
  a.entries[1][2]=6;
  a.challenges['PT-00011']=['Ca','C','D','A','Du','N',''];
  a.methodSlots['PT-00011']=[a.submissions[1][11].formattedValue,''];
  const b=prepare(a,schema);
  assert.equal(b.update.receipts[0].status,'Duplicate');
  assert.equal(b.update.receipts[0].uid,'PT-00011');
  assert.equal(costInputs(b.archive.entries,[]).entries.length,1);
  a.submissions[1][11]=v('https://potionous.app/plotter?data=first');
  assert.throws(()=>prepare(a,schema),/Plotter ownership/);
  for(const i of [11,16,17])delete a.submissions[1][i];
  assert.throws(()=>prepare(a,schema),/Choose a brewing method/);
  a.challenges['PT-00011']=a.challenges['PT-00010'];
  assert.throws(()=>prepare(a,schema),/Duplicate master/);
});

test('Plotter ownership is unique across recipes and approvals while media can be shared',()=>{
  const {methodLookup}=require('../tools/tome_methods.cjs');
  const plot='https://potionous.app/plotter?data=ABC%3D';
  const other='https://beta.potionous.app/plotter?data=ABC.';
  const media='https://discord.com/channels/1/2/3';
  const a={uid:'PT-00001'},b={uid:'PT-00002'};
  const updates=new Map(), fail=s=>{throw Error(s)};
  const m=methodLookup({one:a,two:b},{},{[a.uid]:[plot,media]},updates);
  assert.equal(m.select('one',[],[other],fail),a);
  assert.throws(()=>m.select('two',[],[other],fail),/Plotter ownership/);
  assert.throws(()=>m.select('new',[],[plot],fail),/Plotter ownership/);
  assert.equal(m.select('two',[],[media],fail),b);
  const fresh='https://potionous.app/plotter?data=NEW';
  updates.set('PT-00003',[fresh]);
  m.remember('three',{uid:'PT-00003'},[]);
  assert.throws(()=>m.select('four',[],[fresh],fail),/Plotter ownership/);
  const existing=methodLookup({one:a,two:b},{},{[a.uid]:[plot],[b.uid]:[other]},new Map());
  assert.equal(existing.select('one',[],[media],fail),a);
  assert.throws(()=>existing.select('one',[],[plot],fail),/Plotter ownership/);
});
