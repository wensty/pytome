// J and L are reserved. Older snapshots have five fixed slots after them.
const {inflateSync}=require('node:zlib');
const {isDeepStrictEqual}=require('node:util');

const methodColumns=[10,12,13,14,15,16,17];
const sourceHeaders=['Media','Extra 1','Extra 2','Extra 3','Extra 4','Extra 5'];
const isPlotter=url=>/^https?:\/\/(?:beta\.)?potionous\.app\/plotter\/?(?:[?#]|$)/i.test(url);

function addSource(slots,url,indexed=false) {
  if(slots.includes(url))return;
  const primary=isPlotter(url)?0:1;
  // Null denotes a manually occupied cell, even if it has no URL.
  if(indexed&&slots[primary]===null)throw Error('Check manually occupied primary source');
  const index=slots[primary]===''?primary:slots.indexOf('',2);
  if(indexed&&(slots.filter(Boolean).length>=64||url.length>16000))throw Error('Source limit exceeded');
  if(index<0&&indexed){slots.push(url);return;}
  if(index<0)throw Error('No free method slots. Keep the submission for review');
  slots[index]=url;
}

function sourceSlots(urls,indexed=false) {
  const slots=Array(indexed?2:methodColumns.length).fill('');
  for(const url of urls)if(url)addSource(slots,url,indexed);
  return slots;
}

function stepsOf(url) {
  if(url.length>48000)return null;
  const data=new URL(url).searchParams.getAll('data');
  if(data.length!==1||!/^[\w-]+[.=]{0,2}$/.test(data[0]))return null;
  const raw=Buffer.from(data[0].replace(/\.+$/,''),'base64url');
  if(raw[0]!==0&&raw[0]!==1)return null;
  const decoded=JSON.parse(inflateSync(raw.subarray(1),{maxOutputLength:512*1024}).toString('utf8'));
  const steps=raw[0]===0?decoded:decoded?.plotItems;
  return Array.isArray(steps)&&steps.every(s=>typeof s?.type==='string')?steps:null;
}

function shortAction(step) {
  if(!step)return 'End';
  const {type,distance,grains,grindPercent}=step;
  const number=n=>typeof n==='number'&&Number.isFinite(n);
  switch(type){
    case 'pour-solvent':return number(distance)?'Pour '+distance:'Pour';
    case 'stir-cauldron':return number(distance)?'Stir '+distance:'Stir';
    case 'heat-vortex':return number(distance)?'Heat '+distance:'Heat';
    case 'add-ingredient':return number(grindPercent)?'Grind '+Number((100*grindPercent).toFixed(4))+'%':'Grind';
    case 'void-salt':return number(grains)?'Void '+grains:'Void';
    case 'add-rotation-salt':return number(grains)?(step.salt==='sun'?'Sun ':step.salt==='moon'?'Moon ':'Salt ')+grains:'Salt';
    default:return '';
  }
}

function routeHints(urls) {
  // Preview only. Never fetch a URL or infer challenges from a route.
  if(urls.length<2)return [];
  try {
    const routes=urls.map(stepsOf);
    if(routes.some(r=>!r))return [];
    for(let i=0;i<Math.max(...routes.map(r=>r.length));i++){
      if(routes.every(r=>isDeepStrictEqual(r[i],routes[0][i])))continue;
      const hints=routes.map(r=>shortAction(r[i]));
      if(!hints.every(s=>s&&s.length<=10)||new Set(hints).size===1)return [];
      return {step:i+1,hints};
    }
  } catch {
    // Malformed and unsupported shares still keep their original URL and number.
  }
  return [];
}

function sourceLabels(slots) {
  const plotters=slots.filter(u=>u&&isPlotter(u)), {hints=[]}=routeHints(plotters);
  const media=slots.filter(Boolean).length-plotters.length;
  let p=0,m=0;
  return slots.map(url=>{
    if(!url)return '';
    if(isPlotter(url)){
      if(plotters.length===1)return 'Open';
      const hint=hints[p];
      return 'Plotter '+(++p)+'/'+plotters.length+(hint?'\n'+hint:'');
    }
    const label=/^https?:\/\/(?:www\.)?discord(?:app)?\.com\//i.test(url)?'Discord':
      /^https?:\/\/(?:www\.)?bilibili\.com\//i.test(url)?'Bilibili':
      /^https?:\/\/(?:www\.)?reddit\.com\//i.test(url)?'Reddit':'Media';
    return media>1?label+' '+(++m)+'/'+media:label;
  });
}

module.exports={methodColumns,sourceHeaders,sourceSlots,sourceLabels,addSource,isPlotter,routeHints};
