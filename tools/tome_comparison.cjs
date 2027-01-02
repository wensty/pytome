'use strict';
// Optional visual comparisons. Do not fetch user links or use predictions for pricing.
const {inflateSync}=require('node:zlib');
const {physicalKey}=require('./tome_methods.cjs');
const {sheetId}=require('./tome_master.cjs');
const {isPlotter}=require('./tome_sources.cjs');
const clean=s=>s.toLowerCase().replace(/[^a-z0-9]/g,'').replace('goblinmushroom','goblinshroom');

function binary(data){
  let p=0;
  function uint(n){const x=data.readUIntBE(p,n);p+=n;return x;}
  function name(n){const len=uint(n),s=data.toString('utf8',p,p+len);p+=len;return s;}
  function distance(){
    const x=data.readDoubleBE(p);p+=8;
    if(!Number.isFinite(x))throw Error('Invalid measurement');
    return x;
  }
  if(!name(4)||!['water','wine','oil'].includes(name(4))||uint(4)||uint(4))return;
  const ingredients=Array.from({length:uint(2)},()=>name(1));
  const count=uint(4),steps=[];
  if(count>10000||ingredients.some(s=>!s))return;
  for(let i=0;i<count;i++){
    const tag=uint(2);
    if(tag===0x0001){
      const ingredientId=ingredients[uint(1)],grind=distance();
      if(!ingredientId||grind<0||grind>1)return;
      steps.push({type:'add-ingredient',ingredientId});
    }else if(tag===0x0101){
      steps.push({type:'add-rotation-salt',salt:['sun','moon'][uint(1)],grains:uint(2)});
    }else if(tag===0x0501)steps.push({type:'stir-cauldron',distance:distance()});
    else if([0x0302,0x0401].includes(tag))steps.push({type:tag===0x0302?'heat-vortex':'pour-solvent',distance:distance()});
    else if(tag===0x0600){distance();distance();}
    else return;
  }
  if(p===data.length)return steps;
}

function decode(url){
  try{
    if(!url||url.length>48000||!isPlotter(url))return;
    const params=new URL(url).searchParams.getAll('data');
    if(params.length!==1||!/^[a-zA-Z0-9_-]+[.=]{0,2}$/.test(params[0]))return;
    const raw=Buffer.from(params[0].replace(/[.=]+$/,''),'base64url');
    if(![0,1,2].includes(raw[0]))return;
    const {buffer,engine}=inflateSync(raw.subarray(1),{info:true,maxOutputLength:524288});
    if(engine.bytesWritten!==raw.length-1)return;
    const route=raw[0]===2?binary(buffer):JSON.parse(buffer.toString('utf8'));
    const steps=raw[0]===1?route?.plotItems:route;
    if(!Array.isArray(steps)||!steps.length||steps.length>10000)return;
    return steps;
  }catch{return undefined;}
}

// Count instructions, not effects gained or the number of excess digits.
// Rounding the decoded number avoids 1.001 * 1000 floating point noise.
function preciseStirs(url){
  const steps=decode(url);
  if(!steps)return;
  let count=0;
  for(const step of steps){
    if(!step||!['add-ingredient','void-salt','add-rotation-salt','set-position',
      'set-rotation','pour-solvent','stir-cauldron','heat-vortex'].includes(step.type))return;
    if(step.type!=='stir-cauldron')continue;
    const d=step.distance;
    if(!Number.isFinite(d))return;
    if(Number(d.toFixed(3))!==d)count++;
  }
  return count;
}

function difficult(url,tiers){
  return preciseStirs(url)>tiers.filter(([,level])=>level>=2).length;
}

function compare(url,herbs,inputs,salts){
  try{
    const steps=decode(url);
    if(!steps)return;
    const names=herbs.map(clean),items=herbs.map(()=>0),grains=[0,0,0];
    for(const step of steps){
      if(step.type==='add-ingredient'){
        const index=names.indexOf(clean(step.ingredientId));
        if(index<0||['amount','count','quantity'].some(k=>Object.hasOwn(step,k)))return;
        items[index]++;
      }else if(step.type==='void-salt'||step.type==='add-rotation-salt'){
        const index=step.type==='void-salt'?0:['void','moon','sun'].indexOf(step.salt);
        if(index<0||!Number.isSafeInteger(step.grains)||step.grains<0)return;
        grains[index]+=step.grains;
      }else if(!['set-position','set-rotation','pour-solvent','stir-cauldron','heat-vortex'].includes(step.type))return;
    }
    const different=(counts,pairs)=>{
      const actual=new Map(pairs);
      return counts.some((n,i)=>n!==(actual.get(i)??0));
    };
    return [different(items,inputs),different(grains,salts)];
  }catch{return undefined;}
}

// Row positions here are the append positions, before native row moves.
function comparisonRequests(entries,added,slots,herbs,precision=false){
  const rgb=(r,g,b)=>({red:r/255,green:g/255,blue:b/255});
  const blank=rgb(245,228,196),colors=[rgb(183,155,212),rgb(148,185,121),rgb(126,181,213),rgb(235,143,65)];
  const counts=new Map(),affected=new Set(added.map(physicalKey));
  for(const e of entries.concat(added)){
    const key=physicalKey(e);
    if(affected.has(key))counts.set(key,(counts.get(key)||0)+1);
  }
  const paint=(e,flags)=>({updateCells:{start:{sheetId:sheetId(e[1]),rowIndex:e[2]-1,columnIndex:2},
    fields:'userEnteredFormat.backgroundColor',rows:[{values:flags.map((v,i)=>({
      userEnteredFormat:{backgroundColor:v?colors[i]:blank}}))}]}});
  const requests=entries.filter(e=>affected.has(physicalKey(e))).map(e=>paint(e,[true]));
  for(const e of added){
    const plots=(slots.get(e[0])||[]).filter(u=>u&&isPlotter(u));
    const diff=plots.length===1&&compare(plots[0],herbs,e[7],e[8]);
    const flags=[counts.get(physicalKey(e))>1,...(diff||[false,false])];
    if(precision)flags.push(plots.length===1&&difficult(plots[0],e[6]));
    requests.push(paint(e,flags));
  }
  return requests;
}
module.exports={compare,comparisonRequests,preciseStirs,difficult};
