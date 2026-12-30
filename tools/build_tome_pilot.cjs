// Build a single pasteable file for a private standalone Apps Script project.
const fs = require('node:fs');
const path = require('node:path');

function buildPilot(id) {
  if (!/^[a-zA-Z0-9_-]{25,100}$/.test(id || '')) throw Error('Supply the private copy ID.');
  const read = name => fs.readFileSync(path.join(__dirname, name), 'utf8');
  const menu = read('submission_menu.gs');
  const section = (start, end) => {
    const a = menu.indexOf(start), b = menu.indexOf(end, a);
    if (a < 0 || b <= a) throw Error('Check the Plotter decoder boundaries.');
    return menu.slice(a, b);
  };
  return read('tome_pilot.gs').replace('__PRIVATE_COPY_ID__', id) + '\n' +
    read('tome_names.cjs').split('function nameHelpers')[0] +
    read('tome_access.cjs').split('module.exports=')[0] +
    read('tome_clock.cjs').split('module.exports=')[0] +
    read('tome_challenges.cjs').split('module.exports=')[0] +
    section('// Potionous shares contain', '// A pasted URL') +
    section('function pyTomePlotterPlan_', '// An explicit menu action');
}

if (require.main === module) {
  const code = buildPilot(process.argv[2]);
  const dir = path.join(__dirname, '..', 'build');
  fs.mkdirSync(dir, {recursive:true});
  fs.writeFileSync(path.join(dir, 'TomePilot.gs'), code);
}
module.exports = {buildPilot};
