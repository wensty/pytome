// Shared by the private editor and the filing job. Zero-based positions in
// the Tome's canonical ingredient order. Legacy layouts prefer Cardinal.
function tomeChallenges_(items,review=false) {
  if(items.length!==63 || !items.every(n=>Number.isSafeInteger(n)&&n>=0))
    throw Error('Expected 58 ingredient and 5 salt amounts');
  const crystals=[6,13,20,27,34,41,48,55,57];
  const cardinal=[0,7,14,21,28,35,42,49];
  const fungi=[2,5,7,9,10,18,19,24,29,30,31,33,35,36,37,40,43,46,49,54,56];
  const used=items.slice(0,58).flatMap((n,i)=>n?[i]:[]);
  const all=group=>used.every(i=>group.includes(i));
  const any=group=>used.some(i=>group.includes(i));
  let type=!used.length?'':all(crystals)?'Cr':any(crystals)?'M':all(cardinal)?'Ca':
    !any(fungi)?'H':all(fungi)?'F':'O';
  if(review){
    if(!used.length&&items[62])type='P';
    else if(type==='Ca')type=all(fungi)?'CaF':!any(fungi)?'CaH':'Ca';
  }
  const grains=['De','L','So','I','Sc'].filter((_,i)=>items[i+58]);
  const salt=!grains.length?(used.length?'Du':''):grains.length===1?grains[0]:
    grains.join(',')==='L,So'?'G':'R';
  return {type,salt};
}

// In column order from Amount through Stir. A dash is a known permission,
// while a blank draft is still open for input. Codes are field-specific.
const TOME_RULES = [
  {Z:'Zero',B:'Mono',H:'Highlander',L:'Lowlander',A:'–'},
  {P:'Salt-only',CaH:'Card. herbs',CaF:'Card. fungi',Ca:'Cardinal',H:'Herbs',F:'Fungi',
    Cr:'Crystals',O:'Organic',M:'–',A:'Legacy A'},
  {C:'Cold',L:'Whirl',T:'Teleport',H:'–'},
  {D:'Dry',W:'–'},
  {P:'Salt-only','W-':'Whole',F:'Full',C:'Crack','W+':'Whole+',CF:'Crack & Full',
    'E-':'Extreme','E+':'Extreme+',A:'–'},
  {Du:'None',De:'Void',I:'Life',So:'Sun',L:'Moon',Sc:'Philo',G:'Moon & Sun',R:'–'},
  {W:'Wasteless',N:'–',A:'Legacy A'}
];

function tomeNamedRules_(cell) {
  // The protected Amount formula distinguishes the two layouts even when
  // a ticket is empty or all of its other values are still short codes.
  return !!cell?.userEnteredValue?.formulaValue?.includes('"Mono"');
}

function tomeRuleName_(field,code) {
  if (!code) return '';
  const rules=TOME_RULES[field];
  if (!Object.prototype.hasOwnProperty.call(rules,code)) throw Error('Invalid challenge code');
  return rules[code];
}

function tomeRuleCode_(field,value) {
  // Older entries called travel without teleportation Lukewarm.
  if (field===2 && value==='Lukewarm') return 'L';
  const label=(value===''||value==='-'||value==='—')?'–':value;
  const entry=Object.entries(TOME_RULES[field]).find(([key,name])=>label===key||label===name);
  if (!entry) throw Error('Invalid challenge in field '+(field+1));
  return entry[0];
}

module.exports={tomeChallenges_,tomeNamedRules_,tomeRuleCode_,tomeRuleName_};
