'use strict';
// One-time layout change for the native workbook. No edits to the ticket grid.
const {anchor}=require('./tome_master.cjs');
const home=722406320, sub=722406340;
const rgb=h=>Object.fromEntries(['red','green','blue'].map((k,i)=>[k,parseInt(h.slice(2*i,2*i+2),16)/255]));
const range=(r,c,last=c)=>({sheetId:sub,startRowIndex:r-1,endRowIndex:r,startColumnIndex:c-1,endColumnIndex:last});
const size=(sheetId,dimension,start,end,pixelSize)=>({updateDimensionProperties:{
  range:{sheetId,dimension,startIndex:start-1,endIndex:end},properties:{pixelSize},fields:'pixelSize'}});
const links=[
  ['Air','U5','CDCDCD'],['Magic','AB5','EFC5FB'],['Water','AI5','98BCF9'],['Life','AP5','8ABE68'],
  ['Earth','AW5','D3B08D'],['Death','BD5','CED75B'],['Fire','BK5','E5A55A'],['Explosion','BR5','E56F69'],
  ['Universal','BY5','DBC4A0'],['Salts','CA5','DBC4A0']
];

// Pass the A1:K5 grid with hyperlinks and userEnteredValue from the original Submission header.
function navigationLayout(book,rows) {
  const cell=(r,c)=>rows[r-1]?.values?.[c-1]||{};
  const label=(r,c)=>cell(r,c).userEnteredValue?.stringValue;
  const url=a=>anchor(book,sub,a);
  if(!/^[\w-]{25,100}$/.test(book)||label(5,1)!=='Ticket'||label(5,11)!=='Plotter'||
     !label(2,2)?.startsWith('Click Recipe')||!label(2,4)?.startsWith('Paste instructions')||
     !label(2,11)?.startsWith('Open +')||cell(2,1).hyperlink!==url('C5')||
     links.some(([,a],i)=>cell(4,i+2).hyperlink!==url(a)))
    throw Error('Expected the original Submission navigation with all ten destinations');
  for(const r of [2,4])for(let c=2;c<=11;c++){
    const v=cell(r,c);
    if(v.userEnteredValue?.formulaValue||v.dataValidation||
       (r===2&&![2,4,11].includes(c)&&v.userEnteredValue))throw Error('Check the header before merging');
  }
  const requests=[size(home,'COLUMNS',1,8,160),size(sub,'COLUMNS',4,5,104),
    size(sub,'COLUMNS',6,10,52),{unmergeCells:{range:range(2,4,10)}}];
  function button(i){
    const [s,,bg]=links[i];
    return {userEnteredValue:{stringValue:s},userEnteredFormat:{backgroundColorStyle:{rgbColor:rgb(bg)},
      horizontalAlignment:'CENTER',verticalAlignment:'MIDDLE',wrapStrategy:'CLIP',
      textFormat:{fontFamily:'Arial',fontSize:11,bold:true,underline:true,
        foregroundColorStyle:{rgbColor:rgb('382015')}}}};
  }
  const edge={style:'SOLID',colorStyle:{rgbColor:rgb('AC835C')}};
  for(const [r,items,hint] of [
    [2,[0,1,2,3,8],'Click Recipe to edit effects. To withdraw,\nchoose Withdraw draft under Find effect.'],
    [4,[4,5,6,7,9],'Add a Discord or web link in Method.\nSelect a map and enter ingredient amounts.\nExpand + for Plotter URL, date and codes.']
  ]){
    const values=Array.from({length:10},()=>({}));
    values[0]={userEnteredValue:{stringValue:hint},userEnteredFormat:{
      backgroundColorStyle:{rgbColor:rgb('EBD5AE')},horizontalAlignment:'CENTER',verticalAlignment:'MIDDLE',
      wrapStrategy:'WRAP',textFormat:{fontFamily:'Arial',fontSize:10,foregroundColorStyle:{rgbColor:rgb('57341F')}}}};
    const starts=[4,5,6,8,10];
    starts.forEach((c,j)=>{values[c-2]=button(items[j])});
    requests.push(size(sub,'ROWS',r,r,58),{updateCells:{range:range(r,2,11),
      rows:[{values}],fields:'userEnteredValue,userEnteredFormat,note,textFormatRuns'}});
    // Each wide element button spans two narrow icon columns. Keep row 3 collapsible.
    for(const c of r===2?[6,8,10]:[2,6,8,10])
      requests.push({mergeCells:{range:range(r,c,c+1),mergeType:'MERGE_ALL'}});
    for(const [c,end] of [[2,3],[4,4],[5,5],[6,7],[8,9],[10,11]])
      requests.push({updateBorders:{range:range(r,c,end),top:edge,bottom:edge,left:edge,right:edge}});
    // Clearing the previous rich text runs also clears the cell-level link.
    // Restore links on the top-left cells after the merges.
    starts.forEach((c,j)=>{
      const uri=url(links[items[j]][1]);
      requests.push({updateCells:{range:range(r,c),fields:'userEnteredFormat.textFormat.link',
        rows:[{values:[{userEnteredFormat:{textFormat:{link:{uri}}}}]}]}});
    });
  }
  return requests;
}
module.exports={navigationLayout};
