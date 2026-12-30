'use strict';
// Positions are temporary. Move complete native rows so IDs, routes, formulas
// and the discussion attached to a recipe travel together.
const {isDeepStrictEqual:same}=require('node:util');
const {anchor,sheetId}=require('./tome_master.cjs');
const {baseId}=require('./tome_results.cjs');

const {physicalKey}=require('./tome_methods.cjs');

function compare(a,b){
  for(let i=0;i<a.length;i++)if(a[i]!==b[i])return a[i]-b[i];
  return 0;
}

function organize(entries,effects,order,tabs,lastColumn=124){
  const requests=[],positions=new Map(),moves=[];
  for(const tab of ['Single','Legendary']){
    if(!tabs.has(tab))continue;
    const original=entries.filter(e=>e[1]===tab).sort((a,b)=>a[2]-b[2]);
    const id=sheetId(tab),slots=new Map(),rows=[];
    // Keep sibling techniques adjacent, even when a different recipe
    // happens to tie both cost metrics and has an intervening ID.
    const firstId=new Map();
    for(const e of original){
      const signature=physicalKey(e);
      firstId.set(signature,Math.min(firstId.get(signature)??Infinity,Number(e[0].slice(3))));
    }
    for(const [i,e] of original.entries()){
      const [uid,,row,code,,base,tiers,,,eq,gold]=e;
      if(row!==5+i || !Number.isFinite(eq)||!Number.isFinite(gold))
        throw Error('Check library rows and costs before moving recipes');
      const single=tab==='Single';
      // Existing legendary slots stay in their established order, including
      // slots with names whose lexicographic and numeric order differ.
      if(!single&&!slots.has(code))slots.set(code,slots.size);
      const group=single?order.indexOf(effects[tiers[0][0]]):slots.get(code);
      if(single?(tiers.length!==1||group<0):!code)throw Error('Unexpected library family');
      const key=[group,single?-tiers[0][1]:0,base,Number(e[8].length>0),eq,gold,firstId.get(physicalKey(e)),Number(uid.slice(3))];
      // Insert into the already ordered prefix. The next unread original row
      // is still in its initial position even after previous insertions.
      let at=i;
      while(at && compare(key,rows[at-1].key)<0)at--;
      if(at!==i){
        const moveDimension={source:{sheetId:id,dimension:'ROWS',startIndex:row-1,endIndex:row},
          destinationIndex:at+4};
        requests.push({moveDimension});
        moves.push(uid);
      }
      rows.splice(at,0,{key,e});
    }
    const borders=new Set();
    for(const [i,{e}] of rows.entries()){
      if(e[2]===i+5)continue;
      positions.set(e[0],i+5);
      if(i===0||original[e[2]-6]?.[0]!==rows[i-1].e[0])borders.add(i);
    }
    for(const i of borders){
      const boundary=i===0||compare(rows[i].key.slice(0,2),rows[i-1].key)!==0;
      const [red,green,blue]=boundary?[130,82,51]:[177,143,103];
      requests.push({updateBorders:{range:{sheetId:id,startRowIndex:i+4,endRowIndex:i+5,
        startColumnIndex:0,endColumnIndex:lastColumn},top:{style:'SOLID',colorStyle:{
          rgbColor:{red:red/255,green:green/255,blue:blue/255}}}}});
    }
  }
  return {positions,requests,moves};
}

// Sheets can keep two font sizes but lift their shared URI onto the cell.
function linkTargets(cell){
  return cell?.textFormatRuns?.length
    ? cell.textFormatRuns.map(run=>run.format?.link?.uri??cell.hyperlink)
    : [cell?.hyperlink];
}

// Rich text URIs contain literal A1 addresses. Rebase the managed destinations
// by old PT ID, leaving external brewing links and the rest of each run intact.
function rebaseLinks(book,entries,positions,cells,checks=[]){
  const address=new Map(),requests=[],expected=new Map();
  for(const [uid,tab,row] of entries){
    const old=anchor(book,sheetId(tab),'A'+row);
    const next=anchor(book,sheetId(tab),'A'+(positions.get(uid)??row));
    address.set(old,{uid,next});
    address.set(old.slice(old.indexOf('#')),{uid,next});
  }
  const replaced=new Set(checks.filter(t=>t.fields.some(f=>f==='textFormatRuns'||
    f==='userEnteredFormat.textFormat.link')).map(t=>[t.p,t.r,t.c].join(',')));
  for(const [key,cell] of cells){
    if(replaced.has(key))continue; // the new winner already points at its final row
    const [p,r,c]=key.split(',').map(Number);
    const value=cell.userEnteredValue?.stringValue;
    const runs=cell.textFormatRuns||[];
    const links=linkTargets(cell);
    const next=links.map(uri=>{
      const dest=address.get(uri);
      if(c===12&&p!==1&&/^PT-\d+$/.test(value)&&dest?.uid!==value)
        throw Error('Unexpected recipe link in result table');
      if(!dest)return uri;
      return dest.next;
    });
    if(same(links,next))continue;
    if(cell.userEnteredValue?.formulaValue)throw Error('Preserve a custom formula link');
    const range={sheetId:baseId+p,startRowIndex:r-1,endRowIndex:r,startColumnIndex:c-1,endColumnIndex:c};
    const fields=runs.length?'textFormatRuns':'userEnteredFormat.textFormat.link';
    const patch=runs.length?{textFormatRuns:runs.map((run,i)=>next[i]===links[i]?run:
      {...run,format:{...run.format,link:{uri:next[i]}}})}:{userEnteredFormat:{textFormat:{link:{uri:next[0]}}}};
    requests.push({updateCells:{range,fields,rows:[{values:[patch]}]}});
    expected.set(key,{value,next});
  }
  return {requests,expected};
}

function verifyLinks(expected,cells){
  for(const [key,{value,next}] of expected){
    const cell=cells.get(key);
    const links=linkTargets(cell);
    if(cell?.userEnteredValue?.stringValue!==value||!same(links,next))
      throw Error('Check the updated recipe links');
  }
}
module.exports={organize,rebaseLinks,verifyLinks};
