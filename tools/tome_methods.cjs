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
const allowed=[['C','L','T','H'],['D','W'],['F','E+','E-','W+','W-','A','C','CF','P'],['N','W','A']];
function actionCodes(codes){
  return actions.map((i,k)=>{
    const code=codes?.[i]??'';
    if(code && !allowed[k].includes(code))throw Error('Invalid brewing challenge');
    return code;
  });
}
const incompatible=(a,b)=>a.some((v,i)=>v&&b[i]&&v!==b[i]);
// A legacy row can document a different route with the same challenge codes.
// Compare the actual recorded sources, independently of column order.
const sourceKey=urls=>JSON.stringify([...new Set((urls??[]).filter(Boolean))].sort());
function register(ledger,groups,key,record,challenges,sources,keepAll=false){
  const siblings=groups.get(key)??[];
  const codes=actionCodes(challenges?.[record.uid]);
  if(!keepAll)for(const prev of siblings){
    if(sources&&sourceKey(sources[record.uid])!==sourceKey(sources[prev.uid]))continue;
    if(!incompatible(codes,actionCodes(challenges?.[prev.uid])))
      throw Error('Duplicate master recipe '+record.uid);
  }
  ledger[siblings.length?key+'#'+record.uid:key]=record;
  siblings.push(record);
  groups.set(key,siblings);
}

// The desktop and beta hosts can carry the same share. Old spreadsheet
// exports also substituted dots for trailing Base64 padding.
function plotKey(url){
  if(!url||!isPlotter(url))return '';
  const data=new URL(url).searchParams.getAll('data');
  return data.length===1&&data[0]?'data:'+data[0].replace(/[.=]+$/,''):'url:'+url;
}

function methodLookup(ledger,challenges,methodSlots,updates,review=false){
  const groups=new Map(),known=new Map(),owners=new Map();
  function track(uid,urls){
    for(const url of urls){
      const key=plotKey(url);
      if(!key)continue;
      if(!owners.has(key))owners.set(key,new Set());
      owners.get(key).add(uid);
    }
  }
  // Existing conflicts can be reviewed independently. Do not make them a
  // prerequisite for reading or refreshing unrelated records.
  for(const [uid,urls] of Object.entries(methodSlots??{}))track(uid,urls);
  for(const [key,record] of Object.entries(ledger)){
    const base=key.split('#')[0];
    if(!groups.has(base))groups.set(base,[]);
    groups.get(base).push(record);
    known.set(record.uid,actionCodes(challenges?.[record.uid]));
  }
  function select(key,codes,urls,fail){
    const siblings=groups.get(key)??[];
    const matches=siblings.filter(r=>!incompatible(known.get(r.uid),codes));
    if(review){
      // Only exact submissions are duplicates. Never merge another contributor's
      // route into a previously reviewed PT or change its recorded challenge.
      const exact=matches.find(r=>sourceKey(updates.get(r.uid)??methodSlots?.[r.uid])===sourceKey(urls));
      if(exact)return exact;
      if(urls.map(plotKey).some(p=>p&&owners.has(p)))fail('Check Plotter ownership and challenge codes');
      return undefined;
    }
    const plots=urls.map(plotKey).filter(Boolean);
    const assigned=new Set(plots.flatMap(p=>[...(owners.get(p)??[])]));
    if(assigned.size){
      const owner=matches.find(r=>assigned.has(r.uid));
      if(assigned.size!==1||!owner)fail('Check Plotter ownership and challenge codes');
      track(owner.uid,urls);
      return owner;
    }
    if(matches.length===1){
      track(matches[0].uid,urls);
      return matches[0];
    }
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
    track(record.uid,updates.get(record.uid)??[]);
    return slot;
  }
  return {select,remember};
}

module.exports={physicalKey,costInputs,register,methodLookup,actionCodes};
