const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const vm = require('node:vm');
const {acceptedUpdate,amountRule,quickChoices,newEntryFormula} = require('../tools/tome_submissions.cjs');
const {editorCatalog,editorMigration,finderRule}=require('../tools/tome_effect_editor.cjs');
const {tomeNameFormula_,nameHelpers}=require('../tools/tome_names.cjs');

function sheetHeaders(range) {
  if(range==='A5:CA5') return [Object.assign([],{2:'Recipe',3:'Method',4:'Map',11:'Plotter URL',20:'01',78:'Void'})];
  if(range==='A5:I5') return [Object.assign([],{1:'Quick pick',8:'01'})];
}

const value = x => ({userEnteredValue:typeof x==='number'?{numberValue:x}:{stringValue:x}});
function snapshot() {
  const effects = Array.from({length:41},(_,i)=>'Effect '+i);
  const order = effects.slice().reverse();
  const submissions = [], custom = [];
  const entry = (n,selection,tier,tiers=[])=>{
    const id='SUB-'+String(n).padStart(3,'0');
    const r=[id,'Accepted','','','Water'].map(value);
    r[2]={formattedValue:'Generated label',userEnteredValue:{formulaValue:'=A1'}};
    r[20]=value(1);
    r[78]=value(5);
    submissions.push(r);
    const detail=[{formattedValue:id},value(selection==='Custom'?'':selection),value(tier)];
    for (const [e,t] of tiers) detail[8+order.indexOf(effects[e])]=value(t);
    custom.unshift(detail);
  };
  entry(1,effects[0],3);
  entry(2,'Sun Salt-3','');
  entry(3,'Custom','',[[4,3],[0,1],[6,3]]);
  entry(4,'Custom','',[[2,2],[1,3]]);
  entry(5,'Custom','',[[0,3]]);
  entry(6,'Custom','');
  submissions[5][1]={userEnteredValue:{formulaValue:'="Accepted"'},formattedValue:'Accepted'};
  return {
    submissions,custom,settings:{order,elements:effects.map(()=>'Air'),salts:Array(5).fill('Salt'),
      sheetId:'book',meta:{}},results:{effects,herbs:Array(58).fill('Herb')},
    entries:[['PT-00001','Legendary',5,'SunSalt-3',['R1'],1,[[1,3],[2,2]]]],
    ledger:{'1|1=3,2=2|0=1|':{uid:'PT-00001',tab:'Legendary',row:5}},
    masters:{Single:{ids:Array(4),rowCount:5,lastUsedRow:4},
      Legendary:{ids:[,,,, 'PT-00001'],rowCount:5,lastUsedRow:5},
      Other:{ids:Array(4),rowCount:36,lastUsedRow:4}},
    home:Array.from({length:5},()=>[,,value(.08),,value(.00122)]),
    ingredientPrices:Array(58).fill(10)
  };
}
test('file by complete effect tiers and stable tickets, preserving excess tiers and preset costs',()=>{
  const data=snapshot(), out=acceptedUpdate(data);
  assert.deepEqual(out.added.map(e=>e[1]),['Single','Legendary','Other']);
  assert.deepEqual(out.added[2][6],[[0,1],[4,3],[6,3]]);
  assert.deepEqual(out.added[0].slice(9),[1.0061,10.4]);
  assert.deepEqual(out.receipts.map(r=>r.status),['Filed','Filed','Filed','Duplicate','Duplicate']);
  assert.equal(out.receipts[1].uid,out.receipts[3].uid);
  assert.equal(out.requests.filter(r=>r.copyPaste?.pasteType==='PASTE_VALUES').length,3);
  assert.equal(out.requests.filter(r=>r.appendDimension).length,1);
  assert.equal(Object.keys(data.ledger).length,1);
  for (const r of out.receipts) data.submissions[r.source-6][1]=value(r.status);
  assert.deepEqual(acceptedUpdate({...data,ledger:out.ledger}).requests,[]);
});
test('compact masters keep quantities, challenges and prices aligned with more than five extras',()=>{
  const data=snapshot();
  data.settings.indexed=true;
  const urls=Array.from({length:9},(_,i)=>'https://potionous.app/plotter?data=r'+i);
  data.submissions[0][3]=value(urls.join('\n'));
  const out=acceptedUpdate(data);
  assert.deepEqual(out.expectedSlots.get('PT-00002'),[urls[0],'',...urls.slice(1)]);
  const writes=out.requests.map(q=>q.updateCells).filter(q=>q?.start?.sheetId===722406337);
  const at=i=>writes.find(q=>q.start.columnIndex===i).rows[0].values;
  assert.equal(at(11).length,1);
  assert.equal(at(12)[0].userEnteredValue.numberValue,10.4);
  assert.equal(at(12)[3].userEnteredValue.numberValue,1);
  assert.equal(at(12)[61].userEnteredValue.numberValue,5);
  assert.equal(at(12)[66].userEnteredValue.numberValue,3);
  const amount=out.requests.find(q=>q.repeatCell).repeatCell;
  assert.equal(amount.range.startColumnIndex,120);
  assert.match(amount.cell.userEnteredValue.formulaValue,/P5:BU5.*BZ5/);
  assert.ok(out.requests.some(q=>q.copyPaste?.destination.startColumnIndex===121));
  assert.match(amountRule(722406340,6,7,true)[1].repeatCell.cell.userEnteredValue.formulaValue,/U6:BZ6/);
});
test('retain a method link and a script-labelled Plotter URL separately',()=>{
  const data=snapshot(), url='https://potionous.app/plotter?data=sample', method='https://discord.com/channels/1/2/3';
  data.submissions[0][3]={...value('Discord'),hyperlink:method};
  data.submissions[0][11]={...value('Plotter - Potionous'),hyperlink:url};
  const out=acceptedUpdate(data);
  assert.equal(out.links['SUB-001'],url);
  assert.equal(out.methods['SUB-001'],method);
  const cells=out.requests.flatMap(q=>q.updateCells?.rows.flatMap(r=>r.values)||[]);
  assert.ok(cells.some(c=>c.userEnteredFormat?.textFormat?.link?.uri===method));
  assert.ok(cells.some(c=>c.userEnteredFormat?.textFormat?.link?.uri===url));
});
test('multiple routes and duplicate approvals share one ID and preserve every unique URL',()=>{
  const data=snapshot(),main='https://potionous.app/plotter?data=a',
    beta='https://beta.potionous.app/plotter?data=b',post='https://discord.com/channels/1/2/3';
  data.submissions[0][11]=value(main);
  data.submissions[0][3]=value([post,beta,post].join('\n'));
  data.submissions[4][3]={...value('two links'),textFormatRuns:[
    {format:{link:{uri:post}}},{startIndex:4,format:{link:{uri:'https://example.org/map'}}}]};
  const out=acceptedUpdate(data);
  assert.deepEqual(out.expectedLinks.get(out.receipts[0].uid),[main,post,beta,'https://example.org/map']);
  const writes=out.requests.map(q=>q.updateCells).filter(q=>q?.start?.sheetId===722406337);
  const at=i=>writes.find(q=>q.start.columnIndex===i).rows[0].values;
  assert.equal(at(1)[7].userEnteredValue.stringValue,'Water');
  assert.equal(at(17)[3].userEnteredValue.numberValue,1);
  assert.equal(at(17)[66].userEnteredValue.numberValue,3);
  assert.equal(at(9).length,1);
  assert.deepEqual([...at(9),...at(11).slice(0,3)].map(c=>c.userEnteredFormat.textFormat.link.uri),
    [main,post,beta,'https://example.org/map']);
  data.submissions[0][3]=value(post+'\nnot a link');
  assert.throws(()=>acceptedUpdate(data),/Invalid instruction/);
});
test('J and L stay reserved even when extra routes arrive before any media',()=>{
  const {sourceSlots,sourceLabels}=require('../tools/tome_sources.cjs');
  const {addSource}=require('../tools/tome_sources.cjs');
  assert.throws(()=>addSource(['',null],'https://example.org/test',true),/occupied/);
  const {deflateSync}=require('node:zlib');
  const route=d=>'https://potionous.app/plotter?data='+Buffer.concat([Buffer.of(1),deflateSync(
    JSON.stringify({plotItems:[{type:'stir-cauldron',distance:3},{type:'pour-solvent',distance:d}]}))]).toString('base64url');
  const a=route(2),b=route(3),media='https://www.bilibili.com/video/sample',post='https://discord.com/channels/1/2/3';
  assert.deepEqual(sourceSlots([media,post]),['',media,post,'','','','']);
  assert.deepEqual(sourceSlots([a,b]),[a,'',b,'','','','']);
  const slots=sourceSlots([a,b,media,a,post]);
  assert.deepEqual(slots,[a,media,b,post,'','','']);
  assert.deepEqual(sourceLabels(slots).slice(0,4),['Plotter 1/2\nPour 2','Bilibili 1/2','Plotter 2/2\nPour 3','Discord 2/2']);
  const data=snapshot();
  data.submissions[0][3]=value(a+'\n'+b);
  const out=acceptedUpdate(data);
  const writes=out.requests.map(q=>q.updateCells).filter(q=>q?.start?.sheetId===722406337);
  const at=i=>writes.find(q=>q.start.columnIndex===i).rows[0].values;
  assert.equal(at(9)[0].userEnteredValue.stringValue,'Plotter 1/2\nPour 2');
  assert.ok(!at(11)[0].userEnteredValue);
  assert.equal(at(11)[1].userEnteredFormat.textFormat.link.uri,b);
  assert.throws(()=>sourceSlots([1,2,3,4,5,6,7].map(route)),/free method slots/);
});
test('a later route relabels only a generated primary and preserves the media slot',()=>{
  const data=snapshot(),primary='https://potionous.app/plotter?data=s1',other='https://beta.potionous.app/plotter?data=s2';
  const uid='PT-00002';
  data.ledger['0|0=3|0=1|0=5']={uid,tab:'Single',row:5};
  data.masters.Single.ids[4]=uid;
  data.methodSlots={[uid]:[primary,'','','','','','']};
  data.methodCaptions={[uid]:['Open']};
  data.submissions[0][11]=value(other);
  data.submissions[4][11]=value(other);
  const updates=()=>acceptedUpdate(data).requests.map(r=>r.updateCells)
    .filter(r=>r?.range?.sheetId===722406337&&r.range.startColumnIndex<17);
  const writes=updates();
  assert.deepEqual(writes.map(r=>r.range.startColumnIndex),[9,12]);
  assert.deepEqual(writes.map(r=>r.rows[0].values[0].userEnteredValue.stringValue),['Plotter 1/2','Plotter 2/2']);
  assert.equal(writes[0].rows[0].values[0].userEnteredFormat.textFormat.link.uri,primary);
  data.methodCaptions[uid][0]='Handwritten';
  assert.deepEqual(updates().map(r=>r.range.startColumnIndex),[12]);
});
test('a duplicate appends only to empty slots, failing safely at capacity',()=>{
  const data=snapshot(),post='https://example.org/new',old='https://example.org/old';
  const row=data.submissions[0];
  data.submissions=[row];row[3]=value(post);
  data.ledger['0|0=3|0=1|0=5']={uid:'PT-00002',tab:'Single',row:5};
  data.masters.Single.ids[4]='PT-00002';
  data.methodSlots={'PT-00002':[old,null,'','','','','']};
  const out=acceptedUpdate(data);
  assert.equal(out.receipts[0].status,'Duplicate');
  assert.equal(out.added.length,0);
  assert.equal(out.requests[0].updateCells.range.startColumnIndex,12);
  assert.equal(out.requests[0].updateCells.rows[0].values[0].userEnteredFormat.textFormat.link.uri,post);
  data.methodSlots['PT-00002'].fill(old);
  assert.throws(()=>acceptedUpdate(data),/free method slots/);
  row[3]=value(old);
  assert.equal(acceptedUpdate(data).requests.length,1);
});
test('a recipe date survives filing with no URL, one route or extra links',()=>{
  const data=snapshot();
  data.submissions[0][12]=value(46000);
  data.submissions[4][12]=value(44952); // same recipe, earlier day
  data.submissions[1][12]=value('2023-01-26');
  data.submissions[1][11]=value('https://potionous.app/plotter?data=example');
  data.submissions[2][12]=value(46100);
  data.submissions[2][3]=value('https://discord.com/channels/1/2/3');
  const out=acceptedUpdate(data);
  const writes=out.requests.map(q=>q.updateCells).filter(q=>q?.range?.startColumnIndex===10);
  assert.equal(writes.length,3);
  assert.deepEqual(writes.map(q=>q.rows[0].values[0].userEnteredValue.numberValue),[44952,44952,46100]);
  assert.ok(writes.every(q=>q.fields==='userEnteredValue'&&q.range.endColumnIndex===11));
  assert.equal(out.expectedDates.get(out.receipts[0].uid),44952);
  data.submissions[0][12]=value('2026-02-29');
  assert.throws(()=>acceptedUpdate(data),/recipe date/);
  data.submissions[0][12]=value('01/02/2026');
  assert.throws(()=>acceptedUpdate(data),/recipe date/);
});
test('later duplicates never move the recorded day forward or consume a method slot',()=>{
  const data=snapshot(),row=data.submissions[0],uid='PT-00002';
  data.submissions=[row];
  data.ledger['0|0=3|0=1|0=5']={uid,tab:'Single',row:5};
  data.masters.Single.ids[4]=uid;
  data.recipeDates={[uid]:{numberValue:45000}};
  assert.equal(acceptedUpdate(data).expectedDates.size,0);
  row[12]=value(45001);
  assert.equal(acceptedUpdate(data).expectedDates.size,0);
  row[12]=value(44999);
  assert.equal(acceptedUpdate(data).expectedDates.get(uid),44999);
  delete data.recipeDates[uid];
  assert.equal(acceptedUpdate(data).expectedDates.get(uid),44999);
  data.methodSlots={[uid]:Array(7).fill('')};
  row[3]=value('https://example.org/source');
  assert.equal(acceptedUpdate(data).requests[0].updateCells.range.startColumnIndex,11);
});
test('ingredient and salt codes respect cardinal precedence, zero ingredients and dual rotation',()=>{
  const {tomeChallenges_}=require('../tools/tome_challenges.cjs');
  const codes=(...ids)=>tomeChallenges_(Array.from({length:63},(_,i)=>ids.includes(i)?1:0));
  assert.deepEqual(codes(),{type:'',salt:''});
  assert.deepEqual(codes(62),{type:'',salt:'Sc'});
  assert.deepEqual(codes(6,57,59,60),{type:'Cr',salt:'G'});
  assert.deepEqual(codes(7,35),{type:'Ca',salt:'Du'});
  assert.deepEqual(codes(0,6,58,59),{type:'M',salt:'R'});
  assert.deepEqual(codes(5,56,60),{type:'F',salt:'So'});
  assert.deepEqual(codes(1,3,58),{type:'H',salt:'De'});
  assert.deepEqual(codes(1,5,61),{type:'O',salt:'I'});
});
test('optional M and manual tiers use the same preset and mixed input is rejected',()=>{
  const data=snapshot(), detail=data.custom.find(r=>r[0].formattedValue==='SUB-002');
  const before=acceptedUpdate(data);
  detail[2]=value('M');
  assert.deepEqual(acceptedUpdate(data).added,before.added);
  detail[9]=value(2);
  assert.throws(()=>acceptedUpdate(data),/quick entry/);
});
test('a single quick pick includes its tier and a machine slot has no second selector',()=>{
  const data=snapshot(), get=id=>data.custom.find(r=>r[0].formattedValue===id);
  const labels=quickChoices(data.results.effects,['Sun Salt-3']);
  assert.equal(labels.length,124);
  assert.deepEqual(labels.slice(0,3),['Effect 0 I','Effect 0 II','Effect 0 III']);
  assert.equal(labels.at(-1),'Sun Salt-3');
  const legacy=acceptedUpdate(data);
  const detail=get('SUB-001');
  detail[1]=value('Effect 0 III');
  detail[2]=value('');
  assert.deepEqual(acceptedUpdate(data).added,legacy.added);
  detail[1]=value('Effect 0 II');
  assert.deepEqual(acceptedUpdate(data).added[0][6],[[0,2]]);
  detail[1]=value('Effect 0 IV');
  assert.throws(()=>acceptedUpdate(data),/incorrect preset/);
});
test('derive Amount from ordinary ingredients and Philosopher’s Salt, keeping six manual codes',()=>{
  const sub=amountRule(722406340,6,105)[1].repeatCell;
  assert.equal(sub.range.startColumnIndex,13);
  assert.match(sub.cell.userEnteredValue.formulaValue,/COUNTIF\(U6:BZ6,">0"\)/);
  assert.ok(sub.cell.userEnteredValue.formulaValue.includes('=0,IF(COUNTIF(CE6,">0")=1,"Z","")'));
  assert.ok(sub.cell.userEnteredValue.formulaValue.includes('IF(MAX(U6:BZ6)=1,"B","L")'));
  const plan=acceptedUpdate(snapshot());
  const amounts=plan.requests.flatMap(r=>r.repeatCell||[]);
  assert.equal(amounts.length,3);
  for(const q of amounts) {
    const row=q.range.startRowIndex+1;
    assert.equal(q.range.startColumnIndex,125);
    assert.ok(q.cell.userEnteredValue.formulaValue.includes('=0,IF(COUNTIF(CE'+row+',">0")=1,"Z","")'));
    assert.ok(q.cell.userEnteredValue.formulaValue.includes('MAX(U'+row+':BZ'+row+')=1,"B","L"'));
    assert.ok(q.cell.userEnteredValue.formulaValue.includes('MAX(U'+row+':BZ'+row+')=1,"H","A"'));
  }
  for(const q of plan.requests.filter(r=>r.copyPaste?.pasteType==='PASTE_VALUES')){
    assert.equal(q.copyPaste.source.startColumnIndex,14);
    assert.equal(q.copyPaste.destination.startColumnIndex,126);
    assert.equal(q.copyPaste.destination.endColumnIndex,132);
  }
});

test('zero ingredients require Philosopher’s Salt even when other salts are present',()=>{
  const data=snapshot(), r=data.submissions[0];
  r[20]=value(0);
  delete r[78];
  r[79]=value(1);
  r[82]=value(0);
  assert.throws(()=>acceptedUpdate(data),/require Philosopher/);
  delete r[79];
  delete r[82];
  assert.throws(()=>acceptedUpdate(data),/No inputs/);
  r[82]=value(15749);
  assert.deepEqual(acceptedUpdate(data).added[0].slice(7,9),[[],[[4,15749]]]);
  r[81]=value(2794);
  assert.deepEqual(acceptedUpdate(data).added[0].slice(7,9),[[],[[3,2794],[4,15749]]]);
});

function protectedTabs() {
  return ['Submission','Submission · Effect Editor'].map((name,i)=>{
    const sheetId=722406340+i;
    return {properties:{sheetId},protectedRanges:[{description:'PyTome pilot · '+name,
      range:{sheetId},editors:{users:['owner']},unprotectedRanges:[]}]};
  });
}

test('Final names are independent of the complete effect match and never replace an existing ID',()=>{
  const data=snapshot(), row=data.submissions[1], top=data.custom.find(r=>r[0].formattedValue==='SUB-002');
  data.submissions=[row];
  data.pilotSheets=protectedTabs();
  row[0].note='PyTome · SUB-002 · Accepted after locking both tabs.';
  const bottom=[{formattedValue:'Final'}];
  data.custom=[top,bottom];
  const col=i=>8+data.settings.order.indexOf(data.results.effects[i]);
  const tier=(i,t)=>{top[col(i)]=value(t);bottom[col(i)]={formattedValue:t?String(t):''}};
  tier(1,3);
  tier(2,2);
  bottom[1]={userEnteredValue:{formulaValue:tomeNameFormula_(6)},formattedValue:'Effect 2 II + Effect 1 III'};
  assert.equal(acceptedUpdate(data).added[0][1],'Legendary');
  const checkName=name=>{
    const result=acceptedUpdate(data);
    assert.equal(result.added[0][1],'Other');
    const write=result.requests.find(r=>r.updateCells?.start?.columnIndex===1).updateCells;
    assert.deepEqual(write.rows[0].values[0].userEnteredValue,{stringValue:name});
  };
  bottom[1]=value('Sun Salt-3');
  checkName('Sun Salt-3');
  tier(1,0);
  bottom[1]=value('  晚霞   brew  ');
  checkName('晚霞 brew');
  delete bottom[1];
  assert.equal(acceptedUpdate(data).added[0][1],'Single');
  tier(6,2);
  checkName('Effect 6 II + Effect 2 II');
  bottom[1]={userEnteredValue:{formulaValue:'=A1'}};
  assert.throws(()=>acceptedUpdate(data),/plain text/);
  bottom[1]=value('Add effects');
  assert.throws(()=>acceptedUpdate(data),/Reserved/);
  bottom[1]=value('Alias');
  tier(6,0);
  tier(1,3);
  row[4]=value('Oil');delete row[78];
  const duplicate=acceptedUpdate(data);
  assert.equal(duplicate.receipts[0].uid,'PT-00001');
  assert.equal(duplicate.receipts[0].status,'Duplicate');
  assert.equal(duplicate.added.length,0);
  data.pilotSheets[1].protectedRanges[0].unprotectedRanges.push({
    startRowIndex:6,endRowIndex:7,startColumnIndex:1,endColumnIndex:2});
  assert.throws(()=>acceptedUpdate(data),/sheet protections/);
  assert.match(newEntryFormula('sample'),/B7:B205/);
  assert.match(nameHelpers(104)[1],/COUNTA\(I104:AW104\)=0/);
});

test('paired editor combines presets and overrides and checks the live Final values',()=>{
  const data=snapshot();
  data.submissions=data.submissions.slice(1,2);
  data.submissions[0][0].note='PyTome · SUB-002 · Accepted after locking both tabs.';
  data.pilotSheets=protectedTabs();
  const top=data.custom.find(r=>r[0].formattedValue==='SUB-002');
  const result=[{formattedValue:'Final'}];
  data.custom=[top,result];
  const col=i=>8+data.settings.order.indexOf(data.results.effects[i]);
  top[2]=value('Effect 14'); // search only
  top[col(1)]=value(0);
  top[col(6)]=value(3);
  result[col(2)]={formattedValue:'2'};
  result[col(6)]={effectiveValue:{numberValue:3}};
  const out=acceptedUpdate(data);
  assert.deepEqual(out.added[0][6],[[2,2],[6,3]]);
  assert.equal(out.added[0][1],'Other');
  top[col(2)]=value(1);
  assert.throws(()=>acceptedUpdate(data),/Final tiers differ/);
  result[col(2)]={formattedValue:'1'};
  assert.deepEqual(acceptedUpdate(data).added[0][6],[[2,1],[6,3]]);
  delete top[col(1)];
  result[col(1)]={formattedValue:'3'};
  assert.deepEqual(acceptedUpdate(data).added[0][6],[[1,3],[2,1],[6,3]]);
  data.custom.pop();
  top[2]=value('');
  assert.throws(()=>acceptedUpdate(data),/Missing Final rows/);
  delete data.pilotSheets;
  assert.throws(()=>acceptedUpdate(data),/quick entry/);
});

test('publishing pilot tickets requires a review receipt and both native locks',()=>{
  const data=snapshot(), top=data.custom.find(r=>r[0].formattedValue==='SUB-002');
  const id='SUB-043', row=data.submissions[1];
  data.submissions=[row];
  row[0]=value(id);
  top[0].formattedValue=id;
  const bottom=[{formattedValue:'Final'}];
  for (const [index,tier] of data.entries[0][6])
    bottom[8+data.settings.order.indexOf(data.results.effects[index])]={effectiveValue:{numberValue:tier}};
  data.custom=[top,bottom];
  assert.throws(()=>acceptedUpdate(data),/wait for the lock/);
  row[0].note='PyTome · '+id+' · Accepted after locking both tabs.';
  assert.throws(()=>acceptedUpdate(data),/sheet protections/);
  data.pilotSheets=protectedTabs();
  assert.equal(acceptedUpdate(data).receipts[0].ticket,id);
  for (const sheet of data.pilotSheets) {
    const ranges=sheet.protectedRanges[0].unprotectedRanges;
    ranges.push({startRowIndex:5,endRowIndex:6});
    assert.throws(()=>acceptedUpdate(data),/sheet protections/);
    ranges.pop();
  }
  row[14]={userEnteredValue:{formulaValue:'=1'}};
  assert.throws(()=>acceptedUpdate(data),/literal values/);
  delete row[14];
  // A withdrawn ticket and an unnumbered pair can precede a valid approval.
  // The original grid offsets must still be used for the receipt and locks.
  data.submissions=[[value('SUB-001'),value('Pending')],[],row];
  data.custom=[[],[{formattedValue:'Final'}],[{formattedValue:'SUB-001'}],[{formattedValue:'Final'}],top,bottom];
  assert.equal(acceptedUpdate(data).receipts[0].source,8);
  data.pilotSheets[1].protectedRanges[0].unprotectedRanges.push({startRowIndex:9,endRowIndex:10});
  assert.throws(()=>acceptedUpdate(data),/sheet protections/);
  data.custom[0][8]=value(1);
  assert.throws(()=>acceptedUpdate(data),/Unnumbered effect inputs/);
});

test('Find effect shows the two withdrawal actions first, then all 41 effects',()=>{
  const names=snapshot().results.effects;
  const rule=finderRule(names);
  assert.deepEqual(rule.condition.values.map(v=>v.userEnteredValue),
    ['Withdraw draft','Confirm withdrawal',...names.slice().sort()]);
  assert.ok(rule.strict && rule.showCustomUi);
});

test('editor migration uses 41 effects, 155 starting points and one result row per ticket',()=>{
  const names=snapshot().results.effects;
  const presets=Array.from({length:32},(_,i)=>['Effect '+i+' II + Effect 40 III','Slot-'+i]);
  const choices=quickChoices(names,presets.map(p=>p[1]));
  const args={book:'example',names,presets,choices,colors:names.map(()=>({red:1})),
    rowCount:105,columnCount:54,ruleCount:10};
  const catalog=editorCatalog(names,presets);
  assert.deepEqual(catalog[154],[choices[154],[[31,2],[40,3]]]);
  const plan=editorMigration(args);
  assert.equal(plan.filter(r=>r.insertDimension).length,99);
  const spills=plan.filter(q=>q.updateCells?.range.startColumnIndex===8 &&
    q.updateCells.range.startRowIndex>=5);
  assert.equal(spills.length,100);
  assert.ok(spills.every(r=>r.updateCells.range.startRowIndex%2===0));
  assert.match(spills.at(-1).updateCells.rows[0].values[0].userEnteredValue.formulaValue,/I204:AW204/);
  assert.throws(()=>editorMigration({...args,rowCount:205}),/Unexpected layout/);
});
test('refuse stale destinations, incomplete combinations and unsafe input',()=>{
  const a=snapshot();
  a.masters.Other.lastUsedRow=5;
  assert.throws(()=>acceptedUpdate(a),/unused row/);
  const b=snapshot();
  b.submissions[5][1]=value('Accepted');
  assert.throws(()=>acceptedUpdate(b),/Missing effects/);
  const c=snapshot();
  c.submissions[1][20]={userEnteredValue:{formulaValue:'=3'}};
  assert.throws(()=>acceptedUpdate(c),/quantity/);
  const d=snapshot();
  d.submissions[0][11]=value('javascript:bad');
  assert.throws(()=>acceptedUpdate(d),/URL/);
});
test('optional Sheets menu follows re-ordered tickets and only updates selection',()=>{
  const moves=[], data={'C5':'Recipe','D5':'Method','B5':'Quick pick','U5':'01','CA5':'Void','I5':'01'};
  function sheet(id,ids) {
    return {getSheetId:()=>id,getRange:(r,c)=>({
      getDisplayValue:()=>data[r]??ids[r-6],
      getDisplayValues:()=>sheetHeaders(r) || (r==='B6:CE105'?
        [['','Add effects',...Array(79).fill(''),1],['','Add effects']]:ids.map(t=>[t])),
      activate:()=>moves.push([id,r,c])
    })};
  }
  const a=sheet(1,['SUB-001','SUB-002']), b=sheet(2,['SUB-002','SUB-001']);
  let active=a;
  const book={getSheetByName:n=>n.endsWith('Submission')?a:b,getActiveSheet:()=>active,
    getActiveRange:()=>({getRow:()=>moves.at(-1)?.[1]||6}),setActiveSheet:s=>active=s};
  const context={SpreadsheetApp:{getActiveSpreadsheet:()=>book}};
  vm.runInNewContext(fs.readFileSync(require.resolve('../tools/submission_menu.gs'),'utf8'),context);
  assert.equal(typeof context.addPyTomeSubmissionMenu,'function');
  assert.equal(typeof context.onOpen,'function');
  assert.equal(context.onEdit,undefined);
  context.submissionEffects();
  context.submissionEditor();
  context.submissionSalts();
  context.nextSubmission();
  assert.deepEqual(moves,[[2,7,2],[1,6,3],[1,6,79],[1,7,3]]);
});

test('new entry reuses a cleared migrated ticket and skips closed or partial drafts',()=>{
  const formula=newEntryFormula('trial');
  assert.ok(formula.includes('^(Pending|Needs edits)?$'));
  assert.ok(formula.includes('BYROW(O6:CE105'));
  assert.ok(formula.includes("BYROW('Submission · Effect Editor'!I6:AW205"));
  assert.ok(formula.includes('VLOOKUP(A6:A105'));
  const moves=[];
  const submission={getSheetId:()=>722406340,getRange:(r,c)=>({
    getDisplayValues:()=>sheetHeaders(r) || (r==='A6:A105'?
      [['SUB-042'],['SUB-045'],['SUB-043'],['SUB-001']]:
      [['Filed','Add effects'],['','Add effects',...Array(79).fill(''),1],['','Add effects'],['Pending','Add effects']]),
    activate:()=>moves.push([r,c])
  })};
  const effects={getRange:r=>({getDisplayValues:()=>r==='A6:AW205'?
    [['SUB-001'],['Final'],['SUB-043',...Array(7).fill(''),'0'],['Final'],
      ['SUB-042'],['Final'],['SUB-045'],['Final']]:
    [Object.assign(sheetHeaders('A5:I5')[0],{2:'Find effect'})]})};
  const book={getSheetByName:n=>n.endsWith('Submission')?submission:effects,setActiveSheet(){},toast(){}};
  const ctx={SpreadsheetApp:{getActiveSpreadsheet:()=>book}};
  vm.runInNewContext(fs.readFileSync(require.resolve('../tools/submission_menu.gs'),'utf8'),ctx);
  ctx.nextSubmission();
  assert.deepEqual(moves,[[9,3]]);
});

test('the text editor accepts full combinations and rejects formulas or duplicate effects',()=>{
  const context={};
  vm.runInNewContext(fs.readFileSync(require.resolve('../tools/submission_menu.gs'),'utf8'),context);
  const names=['Rage','Enlargement','Anti Magic',...Array.from({length:38},(_,i)=>'Effect '+i)];
  const parse=t=>Array.from(context.pyTomeParseEffects_(t,names));
  assert.deepEqual(parse('Rage II + Enlargement 3, Anti Magic I').slice(0,4),[2,3,1,'']);
  for (const s of ['', 'Rage 4', 'Rage I, rage II', '=SUM(A1) 1', 'Unknown 2'])
    assert.throws(()=>parse(s));
});

test('the prompt writes only the matching tier range and skips cancellations or concurrent edits',()=>{
  const headers={'C5':'Recipe','D5':'Method','U5':'01','CA5':'Void','B5':'Quick pick','I5':'01'};
  const names=['Rage','Enlargement',...Array.from({length:39},(_,i)=>'Effect '+i)];
  const writes=[], tiers=Array(41).fill('');
  let reply='cancel', busy=false;
  const sheet=id=>({getSheetId:()=>id,getRange:(r,c,h,w)=>({
    getDisplayValue:()=>headers[r] || 'SUB-001',
    getDisplayValues:()=>sheetHeaders(r) || (r==='I3:AW3'?[names]:[['SUB-002'],['SUB-001']]),
    isBlank:()=>true,canEdit:()=>true,getValues:()=>[tiers.slice()],getFormulas:()=>[Array(41).fill('')],
    setValues:values=>writes.push([id,r,c,h,w,values[0]])
  })});
  const s=sheet(1), e=sheet(2), book={getSheetByName:n=>n.endsWith('Submission')?s:e,
    getActiveSheet:()=>s,getActiveRange:()=>({getRow:()=>6}),toast(){}};
  const ui={ButtonSet:{OK_CANCEL:1},Button:{OK:'ok'},prompt(){
    if(reply==='change') tiers[1]=1;
    return {getSelectedButton:()=>reply==='cancel'?'cancel':'ok',getResponseText:()=>'Rage II + Enlargement 3'};
  }};
  const ctx={SpreadsheetApp:{getActiveSpreadsheet:()=>book,getUi:()=>ui,flush(){}},
    LockService:{getDocumentLock:()=>({tryLock(){busy=true;return true},releaseLock(){busy=false}})}};
  vm.runInNewContext(fs.readFileSync(require.resolve('../tools/submission_menu.gs'),'utf8'),ctx);
  ctx.pyTomeEnterEffects();
  reply='change';
  assert.throws(()=>ctx.pyTomeEnterEffects(),/row changed/);
  assert.equal(busy,false);
  assert.equal(writes.length,0);
  reply='ok';
  ctx.pyTomeEnterEffects();
  assert.equal(writes.length,1);
  assert.deepEqual(writes[0].slice(0,5),[2,7,9,1,41]);
  assert.deepEqual(Array.from(writes[0][5]).slice(0,3),[2,3,'']);
  assert.equal(busy,false);
});

// Exercise the actual Apps Script file offline, including Google-style signed bytes.
const {deflateSync, constants} = require('node:zlib');
const {randomBytes} = require('node:crypto');
const script = fs.readFileSync(require.resolve('../tools/submission_menu.gs'),'utf8');
const Utilities = {
  base64DecodeWebSafe(s) {
    assert.equal(s.length%4, 0);
    return Array.from(new Int8Array(Buffer.from(s,'base64url')));
  },
  newBlob(bytes) {
    assert.ok(bytes.every(x=>Number.isInteger(x) && x>=-128 && x<=127));
    return {getDataAsString:()=>Buffer.from(bytes).toString('utf8')};
  }
};
const gs={Utilities};
vm.runInNewContext(script,gs);

test('menu navigates from Final to the correct ticket and edits a preset without treating Find as an effect',()=>{
  const writes=[],moves=[],pick='Healing III',ids=Array.from({length:100},(_,i)=>['SUB-'+String(i+1).padStart(3,'0')]);
  const effects=['Healing','Poison',...Array.from({length:39},(_,i)=>'Item'+i)];
  const blank=Array(41).fill('');
  const base=blank.slice();
  base[0]=3;
  const e={getSheetId:()=>2,getRange:(r,c,h,w)=>({
    getDisplayValues:()=>r==='A5:I5'?[Object.assign(sheetHeaders(r)[0],{2:'Find effect'})]:
      (r==='I3:AW3'?[effects]:r==='BC6:BC160'?[[pick]]:
      ids.flatMap(x=>[x,['Final']])),
    getDisplayValue:()=>c===2?pick:r===204?'SUB-100':'Final',
    getValues:()=>[r===205||c===56?base:blank],
    getFormulas:()=>[blank],canEdit:()=>true,isBlank:()=>false,
    setValues:v=>writes.push([r,c,w,Array.from(v[0])])
  })};
  const s={getSheetId:()=>1,getRange:(r,c)=>({
    getDisplayValues:()=>sheetHeaders(r)||ids,activate:()=>moves.push([r,c])
  })};
  const book={getSheetByName:n=>n.endsWith('Submission')?s:e,getActiveSheet:()=>e,
    getActiveRange:()=>({getRow:()=>205}),setActiveSheet(){},toast(){}};
  const ui={ButtonSet:{OK_CANCEL:1},Button:{OK:1},prompt:()=>({getSelectedButton:()=>1,getResponseText:()=>'Poison II'})};
  const ctx={SpreadsheetApp:{getActiveSpreadsheet:()=>book,getUi:()=>ui,flush(){}},
    LockService:{getDocumentLock:()=>({tryLock:()=>true,releaseLock(){}})}};
  vm.runInNewContext(script,ctx);
  ctx.submissionEditor();
  assert.deepEqual(moves,[[105,3]]);
  ctx.pyTomeEnterEffects();
  assert.deepEqual(writes,[[204,9,41,[0,2,...blank.slice(2)]]]);
});
const names = ['Goblin Shroom',"Dryad's Saddle",'Windbloom',...Array.from({length:55},(_,i)=>'Item'+i),
  'Void Salt','Moon Salt','Sun Salt','Life Salt',"Philosopher's Salt"];
const steps = [
  {type:'add-ingredient',ingredientId:'GoblinMushroom',grindPercent:0.12},
  {type:'add-ingredient',ingredientId:'GoblinMushroom',grindPercent:0},
  {type:'add-ingredient',ingredientId:'DryadsSaddle'},
  {type:'stir-cauldron'}, {type:'pour-solvent'}, {type:'heat-vortex'},
  {type:'void-salt',grains:55}, {type:'add-rotation-salt',salt:'moon',grains:9},
  {type:'set-position'}, {type:'set-rotation'}, {type:'add-rotation-salt',salt:'sun',grains:0},
  {type:'add-rotation-salt',salt:'sun',grains:37}, {type:'add-rotation-salt',salt:'moon',grains:2}
];
const prefix='https://potionous.app/plotter?data=';
function share(plotItems=steps, base='oil', version=1) {
  const data = version===0 ? plotItems : {datasetId:'test-α',potionBaseId:base,plotItems};
  return prefix + Buffer.concat([Buffer.from([version]),deflateSync(JSON.stringify(data))]).toString('base64url');
}
function plan(overrides={},url=share(),includeSalts=false) {
  return gs.pyTomePlotterPlan_({names,ticket:'SUB-012',base:'',amounts:Array(61).fill(''),url:'',...overrides},url,includeSalts);
}

test('open only installs the menu and coexists with the four old manual tools',()=>{
  const actions=[];
  const menu={addItem(label,fn){actions.push(fn);return this},addSeparator(){return this},addToUi(){}};
  const legacy=['rewriteEmbeddedLinksToHyperlinkFormat','extractHyperlinks','decodeLinks',
    'decodeShareString','inflate','replaceCostInFormulas'];
  const context={SpreadsheetApp:{getUi:()=>({createMenu:()=>menu})}};
  for(const fn of legacy) context[fn]=assert.fail;
  vm.runInNewContext(script,context);
  context.onOpen();
  assert.ok(actions.includes('pyTomeImportPlotter'));
  assert.ok(actions.includes('pyTomeImportWithSalts'));
  assert.equal(context.onEdit,undefined);
  for(const fn of actions) assert.equal(typeof context[fn],'function');
  for(const fn of legacy) assert.equal(context[fn],assert.fail);
});

test('bounded zlib handles stored, fixed, dynamic and multiple blocks and rejects damaged data',()=>{
  for (const options of [{level:0},{strategy:constants.Z_FIXED},{level:9}]) {
    for(const input of [Buffer.from('Potionous '.repeat(11000)),randomBytes(70000)]) {
      const bytes=deflateSync(input,options);
      assert.deepEqual(Buffer.from(gs.pyTomeInflate_(bytes)),input);
      bytes[bytes.length-1]^=1;
      assert.throws(()=>gs.pyTomeInflate_(bytes),/damaged/);
      assert.throws(()=>gs.pyTomeInflate_(bytes.subarray(0,bytes.length-6)),/damaged/);
    }
  }
  assert.throws(()=>gs.pyTomeInflate_(deflateSync(Buffer.alloc(524289))),/too large/);
});

test('both Plotter hosts, version 0, URL-safe padding and reordered ingredient headers',()=>{
  const url=share().replace('://potionous','://beta.potionous');
  const result=plan({},url,true);
  assert.deepEqual(Array.from(result.writes,p=>Array.from(p)),
    [[5,'Oil'],[12,url],[21,2],[22,1],[79,55],[80,11],[81,37]]);
  assert.match(result.preview,/Manual position/);
  const v0=share(steps,'water',0);
  const old=plan({url:v0},v0);
  assert.deepEqual(Array.from(old.writes,p=>p[0]),[21,22]);
  assert.match(old.preview,/no map/);
  const moved=names.slice();
  [moved[0],moved[44]]=[moved[44],moved[0]];
  assert.ok(plan({names:moved}).writes.some(([col,n])=>col===65 && n===2));
});

test('official and beta Plotter URLs decode identically with literal, escaped and legacy padding',()=>{
  // Stored DEFLATE blocks let this fixture cover every possible padding length.
  const seen=new Set();
  for(const datasetId of ['a','aa','aaa']) {
    const json=JSON.stringify({datasetId,potionBaseId:'wine',plotItems:steps});
    const bytes=Buffer.concat([Buffer.from([1]),deflateSync(json,{level:0})]);
    const padded=bytes.toString('base64').replace(/\+/g,'-').replace(/\//g,'_');
    seen.add(padded.match(/=*$/)[0].length);
    const expected=gs.pyTomeDecodePlotter_(prefix+bytes.toString('base64url'));
    assert.equal(expected.base,'Wine');
    assert.equal(JSON.stringify(expected.steps),JSON.stringify(steps));
    for(const host of ['potionous.app','beta.potionous.app']) {
      for(const suffix of [padded,encodeURIComponent(padded),padded.replace(/=/g,'.'),bytes.toString('base64url')]) {
        const url=' https://'+host+'/plotter?data='+suffix+'&view=1\n';
        assert.deepEqual(gs.pyTomeDecodePlotter_(url),expected);
      }
    }
  }
  assert.deepEqual([...seen].sort(),[0,1,2]);
});

test('invalid, ambiguous or unsupported routes never produce partial totals',()=>{
  for(const url of ['=HYPERLINK("x")',share().replace('potionous.app','potionous.app.example'),
    share()+'&data=x',prefix+'bad',share([], 'water'),share(steps,'unknown'),share(steps,'water',2)])
    assert.throws(()=>plan({},url));
  for(const extra of [{type:'unknown'},{type:'add-ingredient',ingredientId:'Fake'},
    {type:'add-ingredient',ingredientId:'Windbloom',count:2},{type:'void-salt',grains:-4},
    {type:'add-rotation-salt',salt:'moon',grains:0.5},{type:'add-rotation-salt',salt:'other',grains:1}])
    assert.throws(()=>plan({},share(steps.concat(extra))));
  const read=(links,formula='')=>gs.pyTomePlotterUrl_({isBlank:()=>false,getFormula:()=>formula,
    getRichTextValue:()=>({getRuns:()=>links.map(u=>({getLinkUrl:()=>u}))})});
  assert.equal(read([share(),share()]),share());
  assert.equal(read([],'=HYPERLINK("'+share()+'","Plotter")'),share());
  assert.throws(()=>read([share(),share(steps,'wine')]),/only one/);
});

test('salt estimates are opt-in and a second import preserves measured amounts, including zero',()=>{
  const url=share(), first=plan();
  assert.match(first.preview,/reference only/);
  assert.deepEqual(Array.from(first.writes,p=>p[0]),[5,12,21,22]);
  const amounts=Array(61).fill('');
  amounts[0]=3;
  amounts[59]=0;
  amounts[60]=17;
  const state={amounts,base:'Wine',url};
  assert.deepEqual(Array.from(plan(state).writes,p=>p[0]),[22]);
  const more=plan(state,url,true);
  assert.deepEqual(Array.from(more.writes,p=>Array.from(p)),[[22,1],[79,55]]);
  assert.match(more.preview,/Map.*Wine.*Oil/);
  assert.match(more.preview,/Goblin Shroom.*3.*2/);
  assert.match(more.preview,/Moon Salt.*0.*11/);
  assert.match(more.preview,/Sun Salt.*17.*37/);
  for(const [col,n] of more.writes) amounts[col-21]=n;
  assert.equal(plan(state,url,true).writes.length,0);
  const data=snapshot();
  data.submissions[0][11]=value(url);
  data.submissions[0][79]=value(0);
  data.submissions[0][80]=value(17);
  assert.deepEqual(acceptedUpdate(data).added[0][8],[[0,5],[2,17]]);
});

test('confirmed import fills only blanks on the matching ticket, with no automatic approval or effects',()=>{
  function run(options={}) {
    const url=share(), edits=[], alerts=[];
    const headers={C5:'Recipe',D5:'Method',E5:'Map',L5:'Plotter URL',U5:'01',CA5:'Void',B5:'Quick pick',I5:'01'};
    const values={1:'SUB-012',2:'Pending',...options.values};
    let locked=false;
    function sheet(id) {
      return {getSheetId:()=>id,getRange:(r,c,h,w)=>({
        getDisplayValue:()=>headers[r]??(id===2?'SUB-012':String(values[c]??'')),
        getDisplayValues:()=>sheetHeaders(r) || (r==='A6:A105'?[['SUB-013'],['SUB-012']]:r==='U3:CE3'?[names]:[[values[1],values[2]]]),
        getValues:()=>[Array.from({length:w},(_,i)=>values[c+i]??'')],
        getValue:()=>values[c]??'',isBlank:()=>!Object.hasOwn(values,c),
        getFormulas:()=>[Array(w).fill(options.formula||'')],getFormula:()=>'',
        getRichTextValue:()=>options.rich?{getRuns:()=>[{getLinkUrl:()=>url}]}:null,
        canEdit:()=>options.protected!==c,
        setValue:v=>{assert.equal(locked,true);edits.push([id,r,c,v]);values[c]=v}
      })};
    }
    const s=sheet(1),e=sheet(2);
    const ui={ButtonSet:{OK_CANCEL:1},Button:{OK:'ok'},
      prompt:()=>({getSelectedButton:()=>options.cancelPrompt?'cancel':'ok',getResponseText:()=>url}),
      alert(...args){alerts.push(args[0]);if(args.length===3)Object.assign(values,options.concurrent);
        return options.cancel?'cancel':'ok'}};
    const book={getSheetByName:n=>n.endsWith('Submission')?s:e,getActiveSheet:()=>e,
      getActiveRange:()=>({getRow:()=>6}),toast(){}};
    const ctx={Utilities, SpreadsheetApp:{getActiveSpreadsheet:()=>book,getUi:()=>ui,flush(){}},
      LockService:{getDocumentLock:()=>({tryLock(){locked=true;return true},releaseLock(){locked=false}})}};
    vm.runInNewContext(script,ctx);
    if(options.includeSalts) ctx.pyTomeImportWithSalts();
    else ctx.pyTomeImportPlotter();
    assert.equal(locked,false);
    return {edits,alerts};
  }
  assert.deepEqual(run().edits,[[1,7,5,'Oil'],[1,7,12,share()],[1,7,21,2],[1,7,22,1]]);
  assert.deepEqual(run({includeSalts:true}).edits,[[1,7,5,'Oil'],[1,7,12,share()],[1,7,21,2],[1,7,22,1],
    [1,7,79,55],[1,7,80,11],[1,7,81,37]]);
  const filled={5:'Oil',12:'Plotter - Potionous',21:2,22:1,79:55,80:11,81:37};
  assert.deepEqual(run({includeSalts:true,rich:true,values:{5:'Oil',12:'Plotter - Potionous',21:2,80:0}}).edits.map(e=>e[2]),[22,79,81]);
  assert.match(run({rich:true,values:filled}).alerts[0],/No empty/);
  for(const opts of [{cancel:true},{cancelPrompt:true},{values:{2:'Accepted'}},{values:{2:'Filed'}},
    {includeSalts:true,protected:81},{formula:'=0'},{concurrent:{1:'SUB-014'}},{concurrent:{5:'Wine'}},
    {concurrent:{2:'Accepted'}},{concurrent:{12:share(steps,'wine')}},{concurrent:{22:45}}])
    assert.deepEqual(run(opts).edits,[]);
});
