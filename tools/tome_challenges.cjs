// Shared by the private editor and the filing job. Zero-based positions in
// the Tome's canonical ingredient order. Cardinal takes precedence over fungi.
function tomeChallenges_(items) {
  if(items.length!==63 || !items.every(n=>Number.isSafeInteger(n)&&n>=0))
    throw Error('Expected 58 ingredient and 5 salt amounts');
  const crystals=[6,13,20,27,34,41,48,55,57];
  const cardinal=[0,7,14,21,28,35,42,49];
  const fungi=[2,5,7,9,10,18,19,24,29,30,31,33,35,36,37,40,43,46,49,54,56];
  const used=items.slice(0,58).flatMap((n,i)=>n?[i]:[]);
  const all=group=>used.every(i=>group.includes(i));
  const any=group=>used.some(i=>group.includes(i));
  const type=!used.length?'':all(crystals)?'Cr':any(crystals)?'M':all(cardinal)?'Ca':
    !any(fungi)?'H':all(fungi)?'F':'O';
  const grains=['De','L','So','I','Sc'].filter((_,i)=>items[i+58]);
  const salt=!grains.length?(used.length?'Du':''):grains.length===1?grains[0]:
    grains.join(',')==='L,So'?'G':'R';
  return {type,salt};
}

module.exports={tomeChallenges_};
