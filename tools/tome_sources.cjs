// J and L are reserved. Older snapshots have five fixed slots after them.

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
  if(index<0&&indexed){
    // Rebuild the same slot order regardless of the two index rows' positions.
    const media=primary===0?slots.findIndex((u,i)=>i>=2&&!isPlotter(u)):-1;
    slots.splice(media<0?slots.length:media,0,url);
    return;
  }
  if(index<0)throw Error('No free method slots. Keep the submission for review');
  slots[index]=url;
}

function sourceSlots(urls,indexed=false) {
  const slots=Array(indexed?2:methodColumns.length).fill('');
  for(const url of urls)if(url)addSource(slots,url,indexed);
  return slots;
}

function sourceLabels(slots) {
  const plotters=slots.filter(u=>u&&isPlotter(u));
  const media=slots.filter(Boolean).length-plotters.length;
  let p=0,m=0;
  return slots.map(url=>{
    if(!url)return '';
    if(isPlotter(url)){
      if(plotters.length===1)return 'Open';
      return 'Plotter '+(++p)+'/'+plotters.length;
    }
    const label=/^https?:\/\/(?:www\.)?discord(?:app)?\.com\//i.test(url)?'Discord':
      /^https?:\/\/(?:www\.)?bilibili\.com\//i.test(url)?'Bilibili':
      /^https?:\/\/(?:www\.)?reddit\.com\//i.test(url)?'Reddit':'Media';
    return media>1?label+' '+(++m)+'/'+media:label;
  });
}

module.exports={methodColumns,sourceHeaders,sourceSlots,sourceLabels,addSource,isPlotter};
