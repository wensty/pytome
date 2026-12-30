// A carries the lock receipt. B carries a separate clock so that a protection
// sync cannot move the deadline. Never use the contributor's recipe date.
function tomeClock_(id, status, note, now) {
  const prefix='PyTome · '+id+' · ';
  const closed=['Filed','Duplicate','Declined'].includes(status);
  if (!note) return closed ? {note:prefix+status+' · '+now.toISOString()} : {};
  // Explicit migration opt-in for an owner-confirmed historical filing only.
  if (note===prefix+'Filed · Legacy retirement approved')
    return status==='Filed' ? {due:true} : {note:''};
  const match=note.startsWith(prefix) &&
    /^(Filed|Duplicate|Declined) · (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z)$/.exec(note.slice(prefix.length));
  if (!match || !Number.isFinite(Date.parse(match[2])) || new Date(match[2]).toISOString()!==match[2])
    return {unknown:true};
  if (!closed) return {note:''};
  if (status!==match[1]) return {note:prefix+status+' · '+now.toISOString()};
  return {due:now.getTime()-Date.parse(match[2])>=72*60*60*1000};
}

module.exports={tomeClock_};
