const test = require('node:test');
const assert = require('node:assert/strict');
const {deflateSync} = require('node:zlib');
const vm = require('node:vm');
const {buildPilot} = require('../tools/build_tome_pilot.cjs');
const {retireSubmission} = require('../tools/tome_queue.cjs');
const {maintainQueue}=require('../tools/tome_retention.cjs');
const {tomeClock_}=require('../tools/tome_clock.cjs');
const {execute}=require('../tools/tome_refresh.cjs');
const {acceptedUpdate}=require('../tools/tome_submissions.cjs');
const {tomeNameFormula_,tomeNameHint_}=require('../tools/tome_names.cjs');
const id = 'pilot-test-workbook-0000000001';
const source = buildPilot(id);
const subId = 722406340, fxId = 722406341;
const cell = s=>({formattedValue:s,userEnteredValue:{stringValue:s}});
const names = ['Windbloom',...Array.from({length:57},(_,i)=>'Item '+i),
  'Void Salt','Moon Salt','Sun Salt','Life Salt',"Philosopher's Salt"];
const route = {datasetId:'test',potionBaseId:'wine',plotItems:[
  {type:'add-ingredient',ingredientId:'Windbloom'}, {type:'void-salt',grains:100},
  {type:'add-rotation-salt',salt:'moon',grains:6},{type:'add-rotation-salt',salt:'sun',grains:17}
]};
const url = 'https://beta.potionous.app/plotter?data='+
  Buffer.concat([Buffer.from([1]),deflateSync(JSON.stringify(route))]).toString('base64url');

function fixture() {
  function tab(sheetId,name) {
    return {properties:{sheetId,title:name},data:[{rowData:[]}],protectedRanges:[{
      protectedRangeId:sheetId+10,range:{sheetId},description:'PyTome pilot · '+name,
      editors:{users:['owner']},requestingUserCanEdit:true,unprotectedRanges:[]}]};
  }
  const sub=tab(subId,'Submission'), fx=tab(fxId,'Submission · Effect Editor');
  const book={spreadsheetId:id,sheets:[fx,sub]};
  function set(sheet,row,col,value) {
    const line=sheet.data[0].rowData[row-1] ??= {values:[]};
    line.values[col-1]=typeof value==='string'?cell(value):value;
  }
  for(const [sheet,headers] of [
    [sub,{1:'Ticket',2:'Review',4:'Method',5:'Map',12:'Plotter URL',14:'Amount',21:'01',78:'58',79:'Void',83:'Philo'}],
    [fx,{2:'Quick pick',3:'Find effect',9:'01',49:'41'}]
  ]) for(const [col,s] of Object.entries(headers)) set(sheet,5,Number(col),s);
  names.forEach((name,i)=>set(sub,3,21+i,name));
  for (let i=1;i<=100;i++) {
    const ticket='SUB-'+String(i).padStart(3,'0');
    set(sub,i+5,1,ticket);
    set(sub,i+5,2,{userEnteredValue:{formulaValue:'=IF(C'+(i+5)+'="Add effects","","Pending")'}});
    // Reverse the effect pairs to exercise lookup by ticket, even after sorting.
    const row=206-i*2;
    set(fx,row,1,ticket);
    set(fx,row+1,1,'Final');
  }
  const triggers=[], batches=[];
  let locked=false;
  const context={
    Utilities:{formatDate:(_,zone,pattern)=>{
      assert.equal(zone,'America/Los_Angeles');assert.equal(pattern,'yyyy-MM-dd');return '2026-01-01';
    },base64DecodeWebSafe:s=>Buffer.from(s,'base64url'),
      newBlob:b=>({getDataAsString:()=>Buffer.from(b).toString()})},
    LockService:{getScriptLock:()=>({tryLock:()=>{assert.equal(locked,false);return locked=true},
      releaseLock:()=>{locked=false}})},
    Sheets:{Spreadsheets:{
      get(key,params) {
        assert.equal(key,id);
        assert.ok(params.ranges.every(r=>/^'(Submission|Submission · Effect Editor)'!/.test(r)));
        return structuredClone(book);
      },
      batchUpdate({requests},key) {
        assert.equal(key,id);
        assert.equal(locked,true);
        batches.push(requests);
        for(const {updateProtectedRange:p,updateCells:c,updateDimensionProperties:dim} of requests) {
          if (dim) continue;
          if(p) {
            assert.equal(p.fields,'unprotectedRanges');
            const q=p.protectedRange;
            const gate=book.sheets.find(s=>s.properties.sheetId===q.range.sheetId).protectedRanges[0];
            assert.equal(gate.protectedRangeId,q.protectedRangeId);
            gate.unprotectedRanges=q.unprotectedRanges;
          } else {
            const sheet=c.range.sheetId===subId?sub:fx;
            c.rows[0].values.forEach((v,i)=>{
              const col=c.range.startColumnIndex+i, line=sheet.data[0].rowData[c.range.startRowIndex].values;
              const next={...line[col],...v};
              if (c.fields.includes('userEnteredValue')) {
                next.userEnteredValue=v.userEnteredValue;
                next.formattedValue=v.userEnteredValue?.stringValue ||
                  v.userEnteredValue?.formulaValue?.match(/SUB-\d+/)?.[0] || '';
              }
              if (c.fields.includes('note')) next.note=v.note;
              if (c.fields.includes('textFormatRuns')) next.textFormatRuns=v.textFormatRuns;
              if (c.fields.includes('userEnteredFormat.textFormat.link')) next.userEnteredFormat=v.userEnteredFormat;
              set(sheet,c.range.endRowIndex,col+1,next);
            });
          }
        }
      }
    }},
    ScriptApp:{EventType:{ON_EDIT:'EDIT'},getProjectTriggers:()=>triggers,
      newTrigger:fn=>({forSpreadsheet:key=>({onEdit:()=>({create:()=>triggers.push({
        getHandlerFunction:()=>fn,getEventType:()=>'EDIT',getTriggerSourceId:()=>key
      })})})}),deleteTrigger:t=>triggers.splice(triggers.indexOf(t),1)}
  };
  vm.runInNewContext(source,context);
  const edit=(col,value,row=105)=>({range:{getSheet:()=>({getSheetId:()=>subId}),
    getColumn:()=>col,getRow:()=>row,getNumRows:()=>1,getNumColumns:()=>1},
    source:{getId:()=>id,getSpreadsheetTimeZone:()=>'America/Los_Angeles'},value});
  const model=()=>context.pilotModel_(book);
  return {sub,fx,book,set,context,triggers,batches,edit,model};
}

test('installer is idempotent and opens all drafts, independent of their IDs',()=>{
  const {context:c,triggers,batches,model}=fixture();
  assert.doesNotMatch(source,/UrlFetchApp|SpreadsheetApp|@OnlyCurrentDoc|function onOpen|function onEdit|__PRIVATE_COPY_ID__/);
  triggers.push({getHandlerFunction:()=>'unrelated'});
  c.installTomePilot();
  c.installTomePilot();
  assert.equal(triggers.length,2);
  assert.equal(batches.length,1);
  const m=model();
  assert.equal(m.tickets.filter(t=>t.open).length,100);
  assert.equal(m.tickets.find(t=>t.id==='SUB-042').locked,false);
  assert.equal(m.tickets.find(t=>t.id==='SUB-043').open,true);
  for(const t of m.tickets) {
    assert.equal(t.open,!t.locked);
    for(let col=1;col<=90;col++) assert.equal(m.sub.intersects(t.r,col,col),
      t.open && ([4,5,12,13].includes(col)||(col>=15&&col<=83)));
    for(let col=1;col<=96;col++) assert.equal(m.fx.intersects(t.er,col,col),
      t.open && ([2,3].includes(col)||(col>=9&&col<=49)));
    assert.equal(m.fx.intersects(t.er+1,1,96),false);
  }
  c.stopTomePilot();
  assert.equal(triggers.length,1);
  assert.equal(batches.length,1);
});

test('Pending to Accepted locks the matching pair and issues a usable receipt in one batch',()=>{
  const {sub,fx,set,edit,context:c,model,batches,book}=fixture();
  set(fx,3,1,tomeNameHint_());
  set(sub,6,2,'Pending');
  set(sub,6,5,'Water');
  set(sub,6,21,cell('1'));
  set(fx,204,2,'Healing III');
  set(fx,205,9,{formattedValue:'3'});
  c.installTomePilot();
  assert.equal(model().fx.intersects(205,2,2),true);
  set(sub,6,2,'Accepted');
  c.tomePilotEdit({...edit(2,'Accepted',6),oldValue:'Pending'});
  assert.equal(batches.length,2);
  assert.equal(batches[1].filter(r=>r.updateProtectedRange).length,2);
  const m=model();
  assert.equal(m.sub.cell(6,1).note,'PyTome · SUB-001 · Accepted after locking both tabs.');
  assert.equal(m.tickets[0].locked,true);
  assert.equal(m.fx.intersects(203,2,2),true);
  c.syncTomePilot();
  assert.equal(batches.length,2);

  // Feed the actual receipt and protections into the filing code at their physical offsets.
  const effects=['Healing',...Array.from({length:40},(_,i)=>'Effect '+i)];
  const rows=tab=>tab.data[0].rowData.slice(5).map(r=>r.values);
  const price=n=>({userEnteredValue:{numberValue:n}});
  const out=acceptedUpdate({
    submissions:rows(sub),custom:rows(fx),pilotSheets:book.sheets,
    settings:{order:effects,elements:effects.map(()=>'Air'),salts:Array(5).fill('Salt'),sheetId:id,meta:{}},
    results:{effects,herbs:names.slice(0,58)},entries:[],ledger:{},
    masters:{Single:{ids:Array(4),rowCount:5,lastUsedRow:4}},
    home:Array.from({length:5},()=>[,,price(.08),,price(.00122)]),ingredientPrices:Array(58).fill(10)
  });
  assert.deepEqual(out.receipts.map(r=>r.ticket),['SUB-001']);
  set(sub,6,2,'Needs edits');
  c.tomePilotEdit({...edit(2,'Needs edits',6),oldValue:'Accepted'});
  assert.equal(model().sub.cell(6,1).note,'');
  assert.equal(model().fx.intersects(205,2,2),true);
});

test('only a populated recycled Pending formula qualifies for direct approval',()=>{
  const {sub,set,edit,context:c,model}=fixture();
  c.installTomePilot();
  for(const [row,recipe] of [[6,'Add effects'],[7,'Healing III']]) {
    const oldValue=model().sub.cell(row,2).userEnteredValue.formulaValue;
    set(sub,row,3,recipe);
    set(sub,row,2,'Accepted');
    c.tomePilotEdit({...edit(2,'Accepted',row),oldValue});
  }
  assert.match(model().sub.cell(6,1).note,/Select Reviewing/);
  assert.match(model().sub.cell(7,1).note,/Accepted after locking/);
});

test('direct approval is confined to the live edited ticket and cannot be replayed by a sync',()=>{
  const {sub,set,edit,context:c,model}=fixture();
  c.installTomePilot();
  set(sub,6,2,'Accepted');
  set(sub,7,2,'Accepted');
  set(sub,8,2,'Pending');
  set(sub,9,2,{userEnteredValue:{formulaValue:'="Accepted"'},formattedValue:'Accepted'});
  const accept=(row,oldValue='Pending')=>c.tomePilotEdit({...edit(2,'Accepted',row),oldValue});
  accept(6);
  accept(7,'Needs edits');
  accept(8);
  accept(9);
  c.syncTomePilot();
  const m=model();
  assert.match(m.sub.cell(6,1).note,/Accepted after locking/);
  assert.match(m.sub.cell(7,1).note,/Select Reviewing/);
  assert.equal(m.tickets[2].open,true);
  assert.equal(m.sub.cell(8,1).note,undefined);
  assert.doesNotMatch(m.sub.cell(9,1).note,/Accepted after locking/);
});

test('without a Pending edit event, acceptance still needs a previously frozen pair',()=>{
  const {sub,set,edit,context:c,model,batches}=fixture();
  c.installTomePilot();
  function status(next) {
    set(sub,105,2,next);
    c.tomePilotEdit(edit(2,'stale event'));
    return model().sub.cell(105,1).note;
  }
  assert.match(status('Accepted'),/Select Reviewing/);
  assert.equal(model().tickets.at(-1).locked,true);
  assert.equal(status('Needs edits'),'');
  assert.match(status('Reviewing'),/Locked for review/);
  assert.equal(batches.at(-1).length,3);
  assert.equal(model().fx.intersects(6,2,2),false);
  assert.equal(model().fx.intersects(8,2,2),true);
  assert.match(status('Accepted'),/Accepted after locking/);
  for(const s of ['Filed','Duplicate','Declined','Unexpected']) {
    status(s);
    assert.equal(model().tickets.at(-1).locked,true);
  }
  status('Pending');
  assert.equal(model().tickets.at(-1).locked,false);
  status({userEnteredValue:{formulaValue:'="Pending"'},formattedValue:'Pending'});
  assert.equal(model().tickets.at(-1).locked,true);
});

test('first paste fills herbs and estimated salts, ignoring stale inputs, wrong files and closed rows',()=>{
  const {context:c,edit,set,sub,model,batches}=fixture();
  c.installTomePilot();
  set(sub,105,12,url);
  set(sub,105,80,{userEnteredValue:{numberValue:0}});
  set(sub,105,81,{userEnteredValue:{numberValue:9}});
  const event=edit(12,url);
  c.tomePilotEdit({...event,source:{getId:()=>'another-file'}});
  c.tomePilotEdit({...event,oldValue:'already filled'});
  c.tomePilotEdit({...event,range:{...event.range,getNumRows:()=>2}});
  c.tomePilotEdit(edit(12,url+'wrong'));
  set(sub,47,2,'Filed');
  set(sub,47,12,url);
  c.tomePilotEdit(edit(12,url,47));
  set(sub,105,2,'Reviewing');
  c.tomePilotEdit(event);
  assert.equal(batches.length,1);
  set(sub,105,2,'Pending');
  const original=c.Sheets.Spreadsheets.get;
  let reads=0;
  c.Sheets.Spreadsheets.get=(...args)=>{
    if (++reads===2) set(sub,105,5,'Oil');
    return original(...args);
  };
  c.tomePilotEdit(event);
  assert.equal(batches.length,1);
  c.tomePilotEdit(event);
  c.tomePilotEdit(event);
  assert.equal(batches.length,2);
  assert.equal(batches[1].length,5);
  assert.equal(model().sub.cell(105,13).userEnteredValue.numberValue,46023);
  assert.equal(model().sub.display(105,15),'Ca');
  assert.equal(model().sub.display(105,19),'R');
  assert.equal(model().sub.display(105,5),'Oil');
  assert.equal(model().sub.cell(105,21).userEnteredValue.numberValue,1);
  assert.equal(model().sub.cell(105,79).userEnteredValue.numberValue,100);
  assert.equal(model().sub.cell(105,80).userEnteredValue.numberValue,0);
  assert.equal(model().sub.cell(105,81).userEnteredValue.numberValue,9);
  for (const col of [82,83]) assert.equal(model().sub.cell(105,col).userEnteredValue,undefined);
  set(sub,104,12,url);
  c.tomePilotEdit(edit(12,url,104));
  assert.deepEqual([79,80,81].map(col=>model().sub.cell(104,col).userEnteredValue.numberValue),[100,6,17]);
});

test('stamp only real edits, match effect rows by ID and respect manual challenge codes',()=>{
  const {context:c,set,edit,sub,fx,model}=fixture();
  c.installTomePilot();
  const day=r=>model().sub.cell(r,13).userEnteredValue?.numberValue;
  const pick=edit(2,'Light III',6);
  pick.range.getSheet=()=>({getSheetId:()=>fxId});
  set(fx,6,2,'Light III');
  c.tomePilotEdit(pick);
  assert.equal(day(105),46023);
  assert.equal(day(6),undefined);
  set(sub,105,13,{userEnteredValue:{numberValue:44000}});
  const enter=(col,n)=>{
    set(sub,105,col,{userEnteredValue:{numberValue:n}});
    c.tomePilotEdit(edit(col,String(n)));
  };
  enter(27,2);
  assert.equal(model().sub.display(105,15),'Cr');
  assert.equal(model().sub.display(105,19),'Du');
  enter(80,4);
  assert.equal(model().sub.display(105,19),'L');
  enter(81,2);
  assert.equal(model().sub.display(105,19),'G');
  set(sub,105,15,'A');
  enter(21,1);
  assert.equal(model().sub.display(105,15),'A');
  assert.equal(day(105),44000);
  assert.equal(day(104),undefined);
});

test('only an explicit pour on a matching Plotter route suggests wet base',()=>{
  const {context:c,set,edit,sub,model}=fixture();
  c.installTomePilot();
  const paste=(row,steps)=>{
    const data={...route,plotItems:route.plotItems.concat(steps)};
    const link='https://potionous.app/plotter?data='+Buffer.concat([Buffer.from([1]),
      deflateSync(JSON.stringify(data))]).toString('base64url');
    set(sub,row,12,link);
    c.tomePilotEdit(edit(12,link,row));
    return model().sub.display(row,17);
  };
  assert.equal(paste(6,[{type:'pour-solvent'}]),'W');
  assert.equal(paste(7,[]),'');
  set(sub,8,17,'D');
  assert.equal(paste(8,[{type:'pour-solvent'}]),'D');
  assert.equal(paste(9,[{type:'pour-solvent'},{type:'set-position'}]),'');
  set(sub,10,14,{userEnteredValue:{formulaValue:'="Mono"'}});
  assert.equal(paste(10,[{type:'pour-solvent'}]),'–');
});

test('named challenges suggest ingredient and salt labels without overriding edits',()=>{
  const {context:c,set,edit,sub,model}=fixture();
  c.installTomePilot();
  set(sub,105,14,{userEnteredValue:{formulaValue:'="Mono"'}});
  const add=col=>{
    set(sub,105,col,{userEnteredValue:{numberValue:1}});
    c.tomePilotEdit(edit(col,'1'));
  };
  add(21);
  assert.equal(model().sub.display(105,15),'Card. herbs');
  assert.equal(model().sub.display(105,19),'None');
  add(80);
  add(81);
  assert.equal(model().sub.display(105,19),'Moon & Sun');
  set(sub,105,15,'Herbs');
  add(27);
  assert.equal(model().sub.display(105,15),'Herbs');
});

test('only explicit confirmation clears the matching open inputs on both tabs',()=>{
  const {sub,fx,set,edit,context:c,model,batches}=fixture();
  c.installTomePilot();
  const e=edit(3,'Confirm withdrawal',6);
  e.range.getSheet=()=>({getSheetId:()=>fxId});
  set(fx,6,3,e.value);
  set(fx,6,9,'2');
  set(sub,105,12,url);
  set(sub,105,79,'7');
  set(sub,104,12,'other');
  c.tomePilotEdit(e);
  e.oldValue='Withdraw draft';
  set(sub,105,2,'Reviewing');
  c.tomePilotEdit(e);
  assert.equal(batches.length,1);
  set(sub,105,2,'Pending');
  c.tomePilotEdit(e);
  assert.equal(batches[1].length,5);
  assert.equal(model().sub.display(105,1),'SUB-100');
  assert.equal(model().sub.display(105,2),'Pending');
  assert.equal(model().sub.display(104,12),'other');
  for (const [tab,r,col] of [['fx',6,3],['fx',6,9],['sub',105,12],['sub',105,79]])
    assert.equal(model()[tab].cell(r,col).userEnteredValue,undefined);
  c.tomePilotEdit(e);
  assert.equal(batches.length,2);
});

test('holes do not prevent withdrawal on a migrated ticket or import on a later row',()=>{
  const {sub,fx,set,context:c,model,edit}=fixture();
  for (const id of [2,15,48]) {
    set(sub,5+id,1,{});
    set(sub,5+id,2,{});
    set(fx,206-2*id,1,{});
  }
  set(sub,6,2,'Pending');
  set(sub,6,4,'Test method');
  set(sub,8,4,'Another recipe');
  c.installTomePilot();
  assert.equal(model().tickets.length,97);
  assert.equal(model().sub.intersects(7,4,5),false);
  assert.equal(model().fx.intersects(202,2,3),false);
  const e=edit(3,'Confirm withdrawal',204);
  e.oldValue='Withdraw draft';
  e.range.getSheet=()=>({getSheetId:()=>fxId});
  set(fx,204,3,e.value);
  c.tomePilotEdit(e);
  assert.equal(model().sub.display(6,4),'');
  assert.equal(model().sub.display(8,4),'Another recipe');
  assert.equal(model().sub.display(6,1),'SUB-001');
  set(sub,105,12,url);
  c.tomePilotEdit(edit(12,url));
  assert.equal(model().sub.cell(105,79).userEnteredValue.numberValue,100);
  set(sub,105,2,'Reviewing');
  c.syncTomePilot();
  assert.ok(model().tickets.find(t=>t.id==='SUB-100').locked);
});

test('only open Final B can be named, and a delayed clear cannot erase a replacement',()=>{
  const {sub,fx,set,context:c,model,edit}=fixture();
  set(fx,3,1,tomeNameHint_());
  c.installTomePilot();
  const m=model();
  for (let i=1;i<=96;i++)assert.equal(m.fx.intersects(7,i,i),i===2);
  const event=edit(2,undefined,7);
  event.range.getSheet=()=>({getSheetId:()=>fxId});
  set(fx,7,2,'First');
  c.tomePilotEdit({...event,value:'First'});
  assert.ok(model().sub.cell(105,13).userEnteredValue.numberValue);
  set(fx,7,2,'Second');
  c.tomePilotEdit(event);
  assert.equal(model().fx.display(7,2),'Second');
  set(fx,7,2,{});
  c.tomePilotEdit(event);
  assert.equal(model().fx.cell(7,2).userEnteredValue.formulaValue,tomeNameFormula_(6));
  set(fx,7,2,'Third');
  set(fx,6,3,'Confirm withdrawal');
  c.pilotWithdrawEdit_(6);
  assert.equal(model().fx.cell(7,2).userEnteredValue.formulaValue,tomeNameFormula_(6));
  set(sub,105,2,'Reviewing');
  c.syncTomePilot();
  assert.equal(model().fx.intersects(7,2,2),false);
  set(fx,7,2,{});
  c.tomePilotEdit(event);
  assert.equal(model().fx.cell(7,2).userEnteredValue,undefined);
});

test('retirement compacts independently ordered grids and locks the now unnumbered tail',()=>{
  const {sub,fx,set,context:c,model}=fixture();
  set(fx,3,1,tomeNameHint_());
  set(fx,133,2,'Brew');
  for (let er=6;er<=204;er+=2) {
    const id=fx.data[0].rowData[er-1].values[0].formattedValue;
    set(fx,er,1,{formattedValue:id,userEnteredValue:{formulaValue:'=HYPERLINK("'+id+'","'+id+'")'}});
  }
  set(sub,105,14,{userEnteredValue:{formulaValue:'=1'}});
  set(fx,204,54,{userEnteredValue:{formulaValue:'=1'}});
  set(fx,205,9,{userEnteredValue:{formulaValue:'=1'}});
  set(sub,44,4,'method');
  set(fx,132,9,'2');
  set(sub,43,2,'Declined');
  set(sub,47,2,'Filed');
  c.installTomePilot();
  assert.throws(()=>retireSubmission(model(),'SUB-044',c.pilotAccess_),/Lock/);
  const plan=retireSubmission(model(),'SUB-038',c.pilotAccess_);
  c.pilotMutex_(()=>c.pilotApply_(plan.requests));
  const m=model();
  assert.equal(m.tickets.length,99);
  assert.equal(m.tickets.filter(t=>t.open).length,98);
  const first=m.tickets.find(t=>t.id==='SUB-043');
  assert.equal(first.r,47);
  set(fx,first.er,3,'Confirm withdrawal');
  assert.equal(c.pilotWithdrawal_(model(),first.er).id,'SUB-043');
  assert.equal(c.pilotWithdrawal_(model(),m.tickets.find(t=>t.id==='SUB-042').er),null);
  assert.equal(m.tickets.some(t=>t.id==='SUB-038'),false);
  assert.equal(m.sub.display(43,1),'SUB-039');
  assert.equal(m.sub.display(43,4),'method');
  assert.equal(m.fx.display(130,1),'SUB-037');
  assert.equal(m.fx.display(130,9),'2');
  assert.equal(m.fx.display(131,2),'Brew');
  assert.equal(m.fx.cell(133,2).userEnteredValue.formulaValue,tomeNameFormula_(132));
  assert.equal(m.sub.intersects(105,1,90),false);
  assert.equal(m.fx.intersects(204,1,96),false);
  assert.equal(c.pilotReview_(m).length,0);
});

const start=new Date('2026-01-05T12:00:00Z');
const at=ms=>new Date(start.getTime()+ms);
const hold=72*60*60*1000;

test('only ticket-specific completion notes expire, at 72 hours, with a fresh clock after reopening',()=>{
  for(const status of ['Filed','Duplicate','Declined']){
    const note=tomeClock_('SUB-002',status,null,start).note;
    assert.equal(tomeClock_('SUB-002',status,note,at(hold-1)).due,false);
    assert.equal(tomeClock_('SUB-002',status,note,at(hold)).due,true);
    assert.equal(tomeClock_('SUB-002',status,note,at(-1)).due,false);
    for(const state of ['Pending','Needs edits','Reviewing','Accepted',undefined]){
      assert.deepEqual(tomeClock_('SUB-002',state,note,at(hold)),{note:''});
    }
    for(const bad of [note.replace('002','003'),note.replace('01-05','02-31'),'user note'])
      assert.deepEqual(tomeClock_('SUB-002',status,bad,at(hold)),{unknown:true});
  }
  const {set,sub,context:c,model}=fixture();
  set(sub,8,2,'Declined');
  c.installTomePilot();
  const note=model().sub.cell(8,2).note;
  assert.match(note,/SUB-003 · Declined · .*Z$/);
  set(sub,8,2,{...cell('Needs edits'),note});
  c.syncTomePilot();
  assert.equal(model().sub.cell(8,2).note,'');
  assert.equal(model().tickets[2].open,true);
});

function queueFixture(){
  const f=fixture(), {sub,fx,set,book,context:c}=f;
  set(fx,3,1,tomeNameHint_());
  for(let er=6;er<=204;er+=2){
    const id=fx.data[0].rowData[er-1].values[0].formattedValue;
    set(fx,er,1,{formattedValue:id,userEnteredValue:{formulaValue:'=HYPERLINK("'+id+'","'+id+'")'}});
    set(fx,er+1,2,{userEnteredValue:{formulaValue:tomeNameFormula_(er)}});
  }
  set(sub,105,14,{userEnteredValue:{formulaValue:'=1'}});
  set(fx,204,54,{userEnteredValue:{formulaValue:'=1'}});
  set(fx,205,9,{userEnteredValue:{formulaValue:'=1'}});
  for(const [r,status] of [[6,'Filed'],[7,'Duplicate'],[10,'Declined'],[11,'Declined'],[12,'Reviewing'],[13,'Filed']])
    set(sub,r,2,status);
  c.installTomePilot();
  for(const r of [6,7,10,11,13]){
    const value=sub.data[0].rowData[r-1].values[1];
    value.note=r===6?'PyTome · SUB-001 · Filed · Legacy retirement approved':
      r===11?undefined:tomeClock_('SUB-'+String(r-5).padStart(3,'0'),value.formattedValue,null,r===13?at(1):start).note;
  }
  const client={readQueue:async()=>structuredClone(book),
    write:async req=>c.pilotMutex_(()=>c.pilotApply_(req)),pollQueue:async()=>({maintenance:true})};
  return {...f,client};
}

test('a single paired batch compacts expired and legacy tickets, preserving links, locks, names and dates',async()=>{
  const {client,model,set,sub,fx,batches}=queueFixture();
  const rich=[{startIndex:0,format:{link:{uri:'https://example.org/a'}}},
    {startIndex:2,format:{link:{uri:'https://example.org/b'}}}];
  set(sub,8,4,{...cell('a b'),textFormatRuns:rich});
  set(sub,8,13,{userEnteredValue:{numberValue:43000},note:'Earlier brew'});
  set(sub,8,83,{userEnteredValue:{numberValue:5}});
  set(fx,200,9,'2');
  set(fx,201,2,'Custom brew');
  const before=batches.length;
  const preview=await maintainQueue(client,false,at(hold));
  assert.equal(preview.retired,3);
  assert.equal(preview.started,1);
  assert.equal(batches.length,before);
  const result=await maintainQueue(client,true,at(hold));
  assert.equal(result.retired,3);
  assert.equal(batches.length,before+1);
  const m=model();
  assert.equal(m.tickets.length,100);
  assert.deepEqual([...m.tickets.slice(-3)].map(t=>t.id),['SUB-001','SUB-002','SUB-005']);
  assert.deepEqual([...m.tickets.slice(-3)].map(t=>t.er),[200,202,204]);
  assert.equal(m.sub.display(6,1),'SUB-003');
  assert.deepEqual(m.sub.cell(6,4).textFormatRuns,rich);
  assert.equal(m.sub.cell(6,13).note,'Earlier brew');
  assert.equal(m.sub.cell(6,83).userEnteredValue.numberValue,5);
  assert.equal(m.fx.display(198,9),'2');
  assert.equal(m.fx.display(199,2),'Custom brew');
  assert.match(m.sub.cell(8,2).note,/SUB-006 · Declined · 2026-01-08/);
  assert.equal(m.sub.display(9,2),'Reviewing');
  assert.equal(m.tickets.find(t=>t.id==='SUB-007').locked,true);
  assert.equal(m.tickets.find(t=>t.id==='SUB-008').locked,true);
  assert.equal(m.tickets.at(-1).open,true);
  assert.equal((await maintainQueue(client,true,at(hold))).requests,0);
});

test('reuse resets both sheets when an expired ticket is already last, then starts a new clock',async()=>{
  const {client,model,set,sub,fx,context:c}=queueFixture();
  await maintainQueue(client,true,at(hold));
  const last=model().tickets.at(-1);
  assert.equal(last.id,'SUB-005');
  const {r,er,id}=last;
  set(sub,r,4,{...cell('old video'),textFormatRuns:[{startIndex:0,format:{link:{uri:'https://example.org'}}}]});
  set(sub,r,5,'Wine');
  set(sub,r,12,{...cell('Plotter'),userEnteredFormat:{textFormat:{link:{uri:url}}}});
  set(sub,r,13,{userEnteredValue:{numberValue:43000},note:'old date'});
  set(sub,r,16,'Whirl');
  set(sub,r,83,{userEnteredValue:{numberValue:55}});
  set(fx,er,2,'Healing III');
  set(fx,er,3,'Healing');
  set(fx,er,9,'2');
  set(fx,er+1,2,'Old name');
  set(sub,r,2,'Declined');
  c.syncTomePilot();
  // Use an isolated clock for the recycled tail. Other tickets stay live.
  const now=at(hold);
  sub.data[0].rowData[r-1].values[1].note=tomeClock_(id,'Declined',null,start).note;
  assert.equal((await maintainQueue(client,true,now)).retired,1);
  const m=model(),fresh=m.tickets.at(-1);
  assert.deepEqual([fresh.id,fresh.r,fresh.er,fresh.open,fresh.locked],[id,r,er,true,false]);
  assert.equal(m.fx.display(er,1),id);
  assert.equal(m.sub.cell(r,1).note,undefined);
  assert.equal(m.sub.cell(r,2).note,undefined);
  assert.equal(m.sub.cell(r,2).userEnteredValue.formulaValue,'=IF(C'+r+'="Add effects","","Pending")');
  for(const [tab,row,cols] of [[m.sub,r,[4,5,12,13,16,83]],[m.fx,er,[2,3,9]]]){
    for(const col of cols){
      const x=tab.cell(row,col);
      assert.ok(!x.userEnteredValue && !x.textFormatRuns && !x.userEnteredFormat?.textFormat?.link && !x.note);
    }
  }
  assert.equal(m.fx.cell(er+1,2).userEnteredValue.formulaValue,tomeNameFormula_(er));
  assert.equal((await maintainQueue(client,true,now)).requests,0);
  set(sub,r,5,'Water');
  set(sub,r,2,'Declined');
  c.syncTomePilot();
  sub.data[0].rowData[r-1].values[1].note=undefined;
  assert.equal((await maintainQueue(client,true,now)).started,1);
  assert.equal(model().sub.cell(r,2).note,tomeClock_(id,'Declined',null,now).note);
  assert.equal(model().sub.display(r,5),'Water');
});

test('a cleanup-only run skips the masters and aborts before stale or unprotected writes',async()=>{
  const {client,batches,set,sub,fx}=queueFixture();
  const before=batches.length;
  const out=await execute(client,false);
  assert.equal(out.accepted,0);
  assert.ok(out.retired>=1);
  let calls=0;
  await assert.rejects(maintainQueue({...client,readQueue:async()=>{
    if (++calls===2) set(sub,9,5,'Oil');
    return client.readQueue();
  }},true,at(hold)),/changed/);
  sub.data[0].rowData[5].values[0].note='';
  await assert.rejects(maintainQueue(client,true,at(hold)),/lock receipt/);
  fx.protectedRanges[0].unprotectedRanges=[];
  await assert.rejects(maintainQueue(client,true,at(hold)),/protections/);
  assert.equal(batches.length,before);
});

test('wrong tabs, invalid tickets, unsafe protection or headers stop before any write',()=>{
  for (const damage of [
    f=>f.book.spreadsheetId='another-file', f=>f.set(f.fx,7,1,'Changed'),
    f=>f.set(f.sub,105,1,'SUB-001'), f=>f.set(f.sub,5,12,'Other'),
    f=>f.fx.protectedRanges[0].warningOnly=true,
    f=>f.sub.protectedRanges[0].editors.domainUsersCanEdit=true,
    f=>f.sub.protectedRanges[0].unprotectedRanges.push({sheetId:subId,startRowIndex:5,startColumnIndex:1,endRowIndex:10,endColumnIndex:2})
  ]) {
    const f=fixture();
    damage(f);
    assert.throws(()=>f.context.installTomePilot());
    assert.equal(f.batches.length,0);
    assert.equal(f.triggers.length,0);
  }
});
