// One-time migration of the existing native preview. No credentials or network.
// Keep input rows in place by inserting the result rows from bottom to top.
const editor = 722406341, submission = 722406340;
const {tomeNameFormula_,tomeNameHint_,nameHelpers}=require('./tome_names.cjs');
const {TOME_FX_NAME}=require('./tome_access.cjs');
const editorHint='B · Quick pick     C · Find effect or withdraw\nRename beside Final for Custom Recipes. Clear to reset.';
const nameNote='Choose a starting point. Tiers entered above Final override it. Type a name beside Final to file in Custom Recipes. Clear the name to use the automatic label again.';
const ink='693D2C', dark='452519', wine='742E23', sand='D9BD94', pale='F7E7C5', paper='E0C59D', gold='F1CC83';
const rgb=h=>Object.fromEntries(['red','green','blue'].map((key,i)=>[key,parseInt(h.slice(i*2,i*2+2),16)/255]));
const grid=(sheetId,row,col,end=row,right=col)=>({sheetId,startRowIndex:row-1,endRowIndex:end,startColumnIndex:col-1,endColumnIndex:right});
const cell=x=>x===''?{}:{userEnteredValue:x.startsWith('=')?{formulaValue:x}:{stringValue:x}};
const block=(range,rows,fields='userEnteredValue')=>({updateCells:{range,rows:rows.map(values=>({values})),fields}});
const value=(row,col,v,sheet=editor)=>block(grid(sheet,row,col),[ [cell(v)] ]);
const fill=(range,formula)=>({repeatCell:{range,cell:cell(formula),fields:'userEnteredValue'}});
const dim=(dimension,start,end,properties)=>({updateDimensionProperties:{
  range:{sheetId:editor,dimension,startIndex:start-1,endIndex:end},properties,fields:Object.keys(properties).join(',')
}});
const format=(range,userEnteredFormat)=>({repeatCell:{range,cell:{userEnteredFormat},
  fields:Object.keys(userEnteredFormat).map(k=>'userEnteredFormat.'+k).join(',')}});
const style=(bg,fg=dark,bold=false,size=10)=>({backgroundColor:rgb(bg),
  textFormat:{fontFamily:'Arial',fontSize:size,foregroundColor:rgb(fg),bold},
  horizontalAlignment:'CENTER',verticalAlignment:'MIDDLE',wrapStrategy:'CLIP'});
const border=(color,style='SOLID')=>({style,colorStyle:{rgbColor:rgb(color)}});
function nameRule() {
  return {addConditionalFormatRule:{index:0,rule:{
    ranges:[grid(editor,7,2,205,2)],
    booleanRule:{condition:{type:'CUSTOM_FORMULA',values:[{
      userEnteredValue:'=AND(ISODD(ROW()),NOT(ISFORMULA(B7)),LEN(TRIM(B7&""))>0)'
    }]},format:{backgroundColor:rgb('F5D58E'),textFormat:{bold:true,foregroundColor:rgb(wine)}}}
  }}};
}
const list=(range,items,inputMessage,showCustomUi)=>({setDataValidation:{range,
  rule:{condition:{type:'ONE_OF_LIST',values:items.map(userEnteredValue=>({userEnteredValue}))},
    strict:true,showCustomUi,inputMessage}}});
const note=(row,col,note)=>block(grid(editor,row,col),[[{note}]],'note');

function editorCatalog(names,presets) {
  if (names.length!==41 || names.some(n=>!n) || new Set(names).size!==41 ||
      presets.length!==32 || new Set(presets.map(p=>p[1])).size!==32)
    throw Error('Check the 41 effect names and 32 machine slots.');
  const entries=names.flatMap((name,i)=>[1,2,3].map(n=>[name+' '+'I'.repeat(n),[[i,n]]]));
  for (const [signature,label] of presets) {
    const tiers=signature.split(' + ').map(part=>{
      const m=/^(.+) (I{1,3})$/.exec(part);
      if (!m || !names.includes(m[1])) throw Error('Unknown effect in '+label);
      return [names.indexOf(m[1]),m[2].length];
    });
    if (!label || tiers.reduce((n,pair)=>n+pair[1],0)!==5 ||
        new Set(tiers.map(pair=>pair[0])).size!==tiers.length) throw Error('Invalid slot '+label);
    entries.push([label,tiers]);
  }
  return entries;
}

function finderRule(names) {
  return {condition:{type:'ONE_OF_LIST',values:['Withdraw draft','Confirm withdrawal',...names.slice().sort()]
    .map(userEnteredValue=>({userEnteredValue}))},strict:true,showCustomUi:true,
    inputMessage:'Find an effect or withdraw this draft. Confirm withdrawal clears this ticket on both tabs.'};
}

function finderFormula(book,r) {
  const url='https://docs.google.com/spreadsheets/d/'+book+'/edit#gid='+editor+'&range=';
  const range='I'+(r+1)+':AW'+(r+1);
  const go='HYPERLINK("'+url+'"&ADDRESS(ROW()-1,IF(C'+r+'="",IFERROR(MATCH(TRUE,ARRAYFORMULA('+range+'<>""),0),1),MATCH(C'+r+',$I$3:$AW$3,0))+8,4),IF(C'+r+'="","Go to tiers →","Edit "&C'+r+'&" →"))';
  return '=IF(C'+r+'="Withdraw draft","Confirm or clear ↑",IF(C'+r+'="Confirm withdrawal","If unchanged, retry",'+go+'))';
}

function editorMigration({book,names,presets,choices,colors,rowCount,columnCount,ruleCount}) {
  const catalog=editorCatalog(names,presets);
  if(rowCount!==105 || columnCount!==54 || ruleCount!==10 || colors.length!==41 ||
    !/^[\w-]+$/.test(book) || JSON.stringify(catalog.map(p=>p[0]))!==JSON.stringify(choices))
    throw Error('Unexpected layout or quick picks. Do not reapply an existing migration.');
  const req=[], g=(...args)=>grid(editor,...args);
  const add=(...ops)=>req.push(...ops);
  const url='https://docs.google.com/spreadsheets/d/'+book+'/edit#gid='+editor+'&range=';
  const ce="'"+TOME_FX_NAME+"'!";
  const ticketMatch='MATCH(A6,'+ce+'$A$6:$A$205,0)';
  for(let i=ruleCount-1;i>=0;i--) add({deleteConditionalFormatRule:{sheetId:editor,index:i}});
  add({appendDimension:{sheetId:editor,dimension:'COLUMNS',length:42}},
      {appendDimension:{sheetId:editor,dimension:'ROWS',length:1}});
  for(let i=104;i>=6;i--) add({insertDimension:{range:{sheetId:editor,dimension:'ROWS',startIndex:i,endIndex:i+1},inheritFromBefore:true}});
  // A, B and I:AW of the original rows retain the user's ticket, choice and edits.
  add(dim('COLUMNS',50,96,{hiddenByUser:true}),dim('COLUMNS',3,3,{hiddenByUser:false,pixelSize:186}),
      dim('COLUMNS',2,2,{pixelSize:211}),dim('COLUMNS',9,49,{pixelSize:80}),
      dim('ROWS',6,205,{pixelSize:35}),dim('ROWS',3,3,{pixelSize:39}),
      dim('ROWS',5,5,{pixelSize:26}),dim('ROWS',2,2,{pixelSize:44}),
      {updateDimensionGroup:{dimensionGroup:{range:{sheetId:editor,dimension:'ROWS',startIndex:2,endIndex:3},depth:1,collapsed:false},fields:'collapsed'}},
      dim('ROWS',3,3,{hiddenByUser:false}),
      value(2,1,editorHint),
      value(3,1,tomeNameHint_()),
      value(4,1,'Blank keeps the preset   ·   1–3 sets a tier   ·   0 removes it'),
      value(2,4,'Click the ticket to return to your submission.'),
      value(3,4,'First five tiers'),value(4,4,'One icon per tier'),
      value(5,3,'Find effect'),
      note(5,2,nameNote),
      note(5,3,'Choose an effect, then use the link below. To clear an open draft on both tabs, select Withdraw draft, then Confirm withdrawal in this same cell. Clear C to cancel. The ticket stays in place.'),
      value(2,2,'Click Recipe to edit. To withdraw, use Find effect on the next tab.',submission),
      block(grid(submission,5,3),[[{note:'Open the effect editor. The Final row combines the quick pick and your edits.'}]],'note'));
  for(const col of [9,17,25,33,41]) add(
    value(1,col,'Effect tiers   ·   '+names[col-9]+' – '+names[Math.min(col-2,40)]),
    value(2,col,'Edit above Final   ·   1–3 sets a tier   ·   0 removes it   ·   Clear to restore the preset'));
  add(format(g(3,9,3,49),{...style(sand,ink,true,9),wrapStrategy:'WRAP'}),
      format(g(5,3),style(ink,'FFFFFF',true)),
      {setDataValidation:{range:g(6,2,205,3)}},
      {setDataValidation:{range:g(6,9,205,96)}},
      {setDataValidation:{range:g(6,4,205,8)}},
      block(g(6,52,37,53),presets.map(row=>row.map(cell))),
      block(g(38,52,205,53),Array.from({length:168},()=>[{},{}])),
      block(g(6,55,160,96),catalog.map(([label,tiers])=>{
        const row=Array.from({length:42},()=>({}));
        row[0]=cell(label);
        for(const [i,n] of tiers) row[1+i]={userEnteredValue:{numberValue:n}};
        return row;
      })));
  // One row formula spills the final 41 numbers. Explicit zero removes a tier.
  const tierRow=r=>'=ARRAYFORMULA(LET(baseLevels,IFNA(INDEX($BD$6:$CR$160,MATCH($B'+r+',$BC$6:$BC$160,0),0),0),manual,I'+r+':AW'+r+',levels,IF(manual<>"",VALUE(manual),baseLevels),IF(levels>0,levels,"")))';
  const icon=(r,i)=>'=IF($AY'+r+'<'+i+',"",INDEX($I$4:$AW$4,1,XMATCH('+i+',SCAN(0,$I'+(r+1)+':$AW'+(r+1)+',LAMBDA(acc,tier,acc+N(tier))),1)))';
  const icons=[],helpers=[],labels=[];
  const numeric=['0','1','2','3'];
  const finder=finderRule(names);
  for(let r=6;r<=204;r+=2) {
    const f=r+1, range='I'+f+':AW'+f;
    const go=finderFormula(book,r);
    add({setDataValidation:{range:g(r,2),rule:{condition:{type:'ONE_OF_RANGE',values:[{userEnteredValue:'=$BC$6:$BC$160'}]},strict:true,showCustomUi:true,inputMessage:'Choose a starting point. The numbers you type take priority.'}}},
        {setDataValidation:{range:g(r,3),rule:finder}},
        list(g(r,9,r,49),numeric,'Clear to inherit. Set 1–3 to add or change. Set 0 to remove.',false),
        block(g(f,1,f,3),[[cell('Final'),cell(tomeNameFormula_(r)),cell(go)]]),
        value(f,9,tierRow(r)),
        {mergeCells:{range:g(f,4,f,8),mergeType:'MERGE_ALL'}});
    icons.push([1,2,3,4,5].map(i=>cell(icon(r,i))));
    icons.push([cell('=IF(AY'+r+'=0,"No effects yet",COUNTIF('+range+',">0")&IF(COUNTIF('+range+',">0")=1," effect"," effects")&"   ·   "&AY'+r+'&IF(AY'+r+'=1," tier"," tiers")&IF(AY'+r+'>5,"   ·   5 shown",""))'),{},{},{},{}]);
    helpers.push([cell('=TEXTJOIN(" + ",TRUE,ARRAYFORMULA(IF('+range+'<>"",$I$3:$AW$3&" "&REPT("I",'+range+'),"")))'),cell('=SUM('+range+')')],[{},{}]);
    labels.push(...nameHelpers(r).map(v=>[cell(v)]));
  }
  add(block(g(6,4,205,8),icons),block(g(6,50,205,51),helpers),block(g(6,54,205,54),labels),
      fill(grid(submission,6,3,105,3),'=HYPERLINK("'+url+'B"&('+ticketMatch+'+5),INDEX('+ce+'$BB$6:$BB$205,'+ticketMatch+'))'),
      fill(grid(submission,6,6,105,10),'=INDEX('+ce+'$D$6:$H$205,MATCH($A6,'+ce+'$A$6:$A$205,0),COLUMN()-5)'));
  // Separate editable and calculated rows visually, retaining the workbook palette.
  const thin=border('BE9A71'),strong=border('865739');
  // Keep the existing ticket link formatting in A. Replacing the whole text
  // format after a HYPERLINK has evaluated can strip its clickable target.
  add(format(g(6,2,205,49),style(pale)),
      format(g(6,9,205,49),style(pale,ink,true,11)),
      {updateBorders:{range:g(6,1,205,49),innerHorizontal:thin,innerVertical:thin,left:strong,right:strong,top:strong,bottom:strong}});
  for(let r=7;r<=205;r+=2) {
    add(format(g(r,1,r,8),style(paper,ink,true,9)),
        format(g(r,3),style('ECD393',wine,true,9)),
        {updateBorders:{range:g(r,1,r,49),bottom:strong}});
  }
  const conditional=(ranges,condition,backgroundColor)=>add({addConditionalFormatRule:{index:0,rule:{
    ranges,booleanRule:{condition,format:{backgroundColor}}}}});
  const expr=userEnteredValue=>({type:'CUSTOM_FORMULA',values:[{userEnteredValue}]});
  conditional([g(6,9,205,49)],expr('=ISODD(ROW())'),rgb(paper));
  const colorRanges=new Map();
  colors.forEach((color,i)=>{
    const key=JSON.stringify(color);
    if(!colorRanges.has(key))colorRanges.set(key,[]);
    colorRanges.get(key).push(g(6,9+i,205,9+i));
  });
  for(const [key,ranges] of colorRanges) conditional(ranges,{type:'NUMBER_GREATER',values:[{userEnteredValue:'0'}]},JSON.parse(key));
  conditional([g(6,9,205,49)],expr('=AND(ISEVEN(ROW()),$C6=I$3)'),rgb('FFE497'));
  conditional([g(6,9,205,49)],expr('=AND(ISEVEN(ROW()),ISNUMBER(I6),I6=0)'),rgb('EAB7A4'));
  add(nameRule());
  return req;
}

module.exports={editorMigration,editorCatalog,finderFormula,finderRule,nameRule,nameNote,editorHint};
