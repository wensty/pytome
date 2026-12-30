'use strict';
// A PT identifies one brewing method. Prices and the salt solver only depend
// on the base, final tiers and quantities, even when two methods have IDs.
const {isPlotter}=require('./tome_sources.cjs');

const physicalKey=e=>JSON.stringify([e[5],e[6],e[7],e[8]]);
function costInputs(entries,added){
  const seen=new Set();
  function first(e){
    const key=physicalKey(e);
    if(seen.has(key))return false;
    seen.add(key);
    return true;
  }
  return {entries:entries.filter(first),added:added.filter(first)};
}

// Type, salt and amount describe the ingredients. Missing action values are
// unknown. A new ID requires an actual difference between two recorded actions.
const actions=[1,2,3,5];
const allowed=[['C','L','H'],['D','W'],['F','E+','E-','W+','W-','A'],['N','W','A']];
function actionCodes(codes){
  return actions.map((i,k)=>{
    const code=codes?.[i]??'';
    if(code && !allowed[k].includes(code))throw Error('Invalid brewing challenge');
    return code;
  });
}
const incompatible=(a,b)=>a.some((v,i)=>v&&b[i]&&v!==b[i]);
function register(ledger,groups,key,record,challenges){
  const siblings=groups.get(key)??[];
  const codes=actionCodes(challenges?.[record.uid]);
  for(const prev of siblings){
    if(!incompatible(codes,actionCodes(challenges?.[prev.uid])))
      throw Error('Duplicate master recipe '+record.uid);
  }
  ledger[siblings.length?key+'#'+record.uid:key]=record;
  siblings.push(record);
  groups.set(key,siblings);
}

function methodLookup(ledger,challenges,methodSlots,updates){
  const groups=new Map(),known=new Map();
  for(const [key,record] of Object.entries(ledger)){
    const base=key.split('#')[0];
    if(!groups.has(base))groups.set(base,[]);
    groups.get(base).push(record);
    known.set(record.uid,actionCodes(challenges?.[record.uid]));
  }
  function select(key,codes,urls,fail){
    const siblings=groups.get(key)??[];
    if(!siblings.length)return;
    const matches=siblings.filter(r=>!incompatible(known.get(r.uid),codes));
    const plots=urls.filter(isPlotter);
    const byRoute=siblings.filter(r=>plots.some(u=>(updates.get(r.uid)??methodSlots?.[r.uid]??[]).includes(u)));
    if(byRoute.length){
      if(byRoute.length!==1 || !matches.includes(byRoute[0]))fail('Check Plotter ownership and challenge codes');
      return byRoute[0];
    }
    if(matches.length===1)return matches[0];
    if(matches.length>1)fail('Choose a brewing method with the action flags or its Plotter link');
    // Legacy snapshots without method metadata retain their previous behavior.
    if(!challenges && !plots.length && siblings.length===1)return siblings[0];
    return undefined;
  }
  function remember(key,record,codes){
    const siblings=groups.get(key)??[];
    const slot=siblings.length?key+'#'+record.uid:key;
    siblings.push(record);
    groups.set(key,siblings);
    known.set(record.uid,codes);
    return slot;
  }
  return {select,remember};
}

module.exports={physicalKey,costInputs,register,methodLookup,actionCodes};
