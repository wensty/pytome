// Shared by the standalone editor, the queue and the publisher. Keep the
// automatic label in a protected cell so clearing an override is reversible.
function tomeNameFormula_(r) {
  return '=IF($AY'+r+'=0,"—",$BB'+(r+1)+')';
}

function tomeNameHint_() {
  return 'Rename beside Final to file in Custom Recipes. Clear to reset.';
}

function nameHelpers(r) {
  const f=r+1;
  // BB is a compact label for the two narrow input tabs. AX and the
  // publisher retain every tier even when there are more than five icons.
  const count='COUNTIF(I'+f+':AW'+f+',">0")';
  const brief='IF(AND(LEN(AX'+r+')>25,'+count+'>1),LEFT(AX'+r+',FIND(" + ",AX'+r+')-1)&" + "&('+count+'-1)&" more",AX'+r+')';
  const auto='=IF(AND(B'+r+'<>"",COUNTA(I'+r+':AW'+r+')=0),B'+r+','+brief+')';
  const name='TRIM(B'+f+'&"")';
  const display='=IF(AY'+r+'=0,"Add effects",IF(OR(ISFORMULA(B'+f+'),'+name+'=""),BB'+f+','+name+'))';
  return [display,auto];
}

function customName(cell,r) {
  const v=cell?.userEnteredValue;
  if(!v || v.formulaValue===tomeNameFormula_(r) || v.formulaValue==='=IF($AY'+r+'=0,"—",$BB'+r+')')return '';
  if(typeof v.stringValue!=='string' || /[\u0000-\u001f\u007f]/.test(v.stringValue))
    throw Error('Use a plain text recipe name');
  const name=v.stringValue.trim().replace(/ +/g,' ');
  if(/^(?:—|Add effects|Check both inputs|Pick effect|Choose tier|Check tier)$/i.test(name))
    throw Error('Reserved editor label');
  return name;
}

module.exports={tomeNameFormula_,tomeNameHint_,nameHelpers,customName};
