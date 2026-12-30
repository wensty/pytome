/** @OnlyCurrentDoc */
// If the project already has onOpen, move this call into it and omit this wrapper.
function onOpen() {
  addPyTomeSubmissionMenu();
}

function addPyTomeSubmissionMenu() {
  SpreadsheetApp.getUi().createMenu('Tome submissions')
    .addItem('Next empty submission', 'nextSubmission')
    .addItem('Import from Plotter…', 'pyTomeImportPlotter')
    .addItem('Import with salt estimates…', 'pyTomeImportWithSalts')
    .addSeparator()
    .addItem('Return to this recipe', 'submissionEditor')
    .addItem('Quick pick or edit tiers', 'submissionEffects')
    .addItem('Enter effects as text…', 'pyTomeEnterEffects')
    .addItem('Ingredients', 'submissionIngredients')
    .addItem('Salts', 'submissionSalts')
    .addToUi();
}

function nextSubmission() { focusSubmission_('new'); }
function submissionEditor() { focusSubmission_('recipe'); }
function submissionEffects() { focusSubmission_('effects'); }
function submissionIngredients() { focusSubmission_('ingredients'); }
function submissionSalts() { focusSubmission_('salts'); }

function pyTomeCheckFields_(sheet) {
  const fields = sheet.getRange('A5:CA5').getDisplayValues()[0];
  if (fields[2] !== 'Recipe' || fields[3] !== 'Method' || fields[4] !== 'Map' ||
      fields[11] !== 'Plotter URL' || fields[20] !== '01' || fields[78] !== 'Void')
    throw Error('Check the submission columns.');
}

function pyTomeTarget_(action) {
  const book = SpreadsheetApp.getActiveSpreadsheet();
  const submissions = book.getSheetByName('Submission');
  const effects = book.getSheetByName('Submission · Effect Editor');
  const target = action === 'effects' ? effects : submissions;
  const column = {new: 3, recipe: 3, effects: 2, ingredients: 21, salts: 79}[action];
  if (!submissions || !effects || !column) throw Error('Check the submission tabs.');
  // Batch the header checks. onOpen never needs spreadsheet data.
  pyTomeCheckFields_(submissions);
  const editor = effects.getRange('A5:I5').getDisplayValues()[0];
  if (editor[1] !== 'Quick pick' || editor[8] !== '01') {
    throw Error('Check the submission layout before navigating.');
  }
  const paired = editor[2] === 'Find effect';
  let row;
  if (action === 'new') {
    const pilot = paired && submissions.getSheetId() === 722406340;
    const tickets = pilot ? submissions.getRange('A6:A105').getDisplayValues() : [];
    const available=new Set();
    if (pilot) {
      const rows=effects.getRange('A6:AW205').getDisplayValues();
      for (let i=0; i<rows.length; i+=2) {
        const r=rows[i];
        if (rows[i+1]?.[0]==='Final' && !r[1] && !r[2] && !r.slice(8).some(Boolean))
          available.add(r[0]);
      }
    }
    const index = submissions.getRange('B6:CE105').getDisplayValues().findIndex(
      (r,i) => (pilot ? /^SUB-\d+$/.test(tickets[i][0]) && available.has(tickets[i][0]) &&
        ['','Pending','Needs edits'].includes(r[0]) : !r[0]) &&
        r[1] === 'Add effects' && !r.slice(2).some(Boolean));
    if (index < 0) throw Error('No empty submission slots.');
    row = 6 + index;
  } else {
    const active = book.getActiveSheet();
    let current = book.getActiveRange().getRow();
    const onPair = paired && active.getSheetId() === effects.getSheetId();
    if (![submissions, effects].some(s => s.getSheetId() === active.getSheetId()) ||
        current < 6 || current > (onPair ? 205 : 105)) throw Error('Select a submission row first.');
    if (onPair && current % 2 === 1) current--;
    const ticket = active.getRange(current, 1).getDisplayValue();
    const longList = paired && target === effects;
    const ids = target.getRange(longList ? 'A6:A205' : 'A6:A105').getDisplayValues().map(v => v[0]);
    if (!/^SUB-\d+$/.test(ticket) || ids.indexOf(ticket) < 0 ||
        ids.indexOf(ticket) !== ids.lastIndexOf(ticket) ||
        (longList && (ids.indexOf(ticket)%2 || ids[ids.indexOf(ticket)+1] !== 'Final')))
      throw Error('Check the ticket number and its Final row.');
    row = 6 + ids.indexOf(ticket);
  }
  return {book, target, row, column, paired};
}

function focusSubmission_(action) {
  const {book, target, row, column} = pyTomeTarget_(action);
  book.setActiveSheet(target);
  target.getRange(row, column).activate();
}

function pyTomeParseEffects_(text, names) {
  const keys = names.map(n => n.trim().toLowerCase());
  if (keys.length !== 41 || keys.includes('') || new Set(keys).size !== 41)
    throw Error('Check the 41 effect names in row 3.');
  const values = Array(41).fill('');
  for (const part of text.split(/[+,;，；\n]/)) {
    const match = part.trim().match(/^(.+?)\s+([123]|I{1,3})$/i);
    const i = match ? keys.indexOf(match[1].trim().toLowerCase()) : -1;
    if (i < 0 || values[i]) throw Error('Unrecognized or repeated effect: ' + part.trim());
    values[i] = Number(match[2]) || match[2].length;
  }
  return values;
}

// Only the selected ticket's 41 tier cells are editable here. Never write a
// route or review decision. Recheck the ticket after the blocking prompt.
function pyTomeEnterEffects() {
  const {book, target, row, paired} = pyTomeTarget_('effects');
  const ticket = target.getRange(row, 1).getDisplayValue();
  const names = target.getRange('I3:AW3').getDisplayValues()[0];
  const tiers = target.getRange(row, 9, 1, 41);
  const quick = target.getRange(row, 2, 1, paired ? 1 : 2);
  if (!paired && !quick.isBlank()) throw Error('Clear Quick pick before entering a custom mix.');
  const pick = paired ? quick.getDisplayValue() : '';
  const before = tiers.getValues()[0];
  const preview = paired ? target.getRange(row+1, 9, 1, 41).getValues()[0] : before;
  const current = preview.map((n,i) => n ? names[i]+' '+n : '').filter(Boolean).join(' + ');
  const ui = SpreadsheetApp.getUi();
  const response = ui.prompt('Replace effects for '+ticket,
    'Current effects: '+(current || 'none')+'\nEnter the full mix, for example Rage II + Enlargement 3.',
    ui.ButtonSet.OK_CANCEL);
  if (response.getSelectedButton() !== ui.Button.OK) return;
  let values;
  try {
    values = pyTomeParseEffects_(response.getResponseText(),names);
    if (pick) {
      const index = target.getRange('BC6:BC160').getDisplayValues().findIndex(v=>v[0]===pick);
      if (index < 0) throw Error('Unknown quick pick. Check the starting recipe.');
      const base = target.getRange(index+6,56,1,41).getValues()[0];
      values = values.map((n,i)=>Number(n)===Number(base[i]) ? '' : n || 0);
    }
  } catch (error) {
    ui.alert(error.message);
    return;
  }
  const lock = LockService.getDocumentLock();
  if (!lock.tryLock(5000)) throw Error('Another update is running. Try again.');
  try {
    if (target.getRange(row, 1).getDisplayValue() !== ticket ||
        (paired ? quick.getDisplayValue() !== pick : !quick.isBlank()) ||
        JSON.stringify(target.getRange('I3:AW3').getDisplayValues()[0]) !== JSON.stringify(names) ||
        JSON.stringify(tiers.getValues()[0]) !== JSON.stringify(before) ||
        tiers.getFormulas()[0].some(Boolean))
      throw Error('The row changed. Check the ticket and try again.');
    if (!tiers.canEdit()) throw Error('The effect inputs are protected.');
    tiers.setValues([values]);
    SpreadsheetApp.flush();
  } finally {
    lock.releaseLock();
  }
  book.toast('Saved effects for '+ticket);
}

// Potionous shares contain a version byte followed by zlib, not a gzip file.
// Decode locally in Apps Script V8. No external libraries or network requests.
// RFC 1950/1951. Cap expansion before JSON parsing, including back references.
function pyTomeInflate_(data) {
  function invalid() { throw Error('Invalid or damaged Plotter data.'); }
  if (data.length < 8 || (data[0] & 15) !== 8 || data[0] > 120 ||
      (data[1] & 32) || (data[0] * 256 + data[1]) % 31) invalid();
  const end = data.length - 4;
  const out = new Uint8Array(512 * 1024);
  let bit = 16, used = 0;
  function read(count) {
    if (bit + count > end * 8) invalid();
    const i = bit >> 3, shift = bit & 7;
    bit += count;
    return ((data[i] | data[i+1] << 8 | data[i+2] << 16) >>> shift) & ((1 << count) - 1);
  }
  function put(byte) {
    if (used >= out.length) throw Error('Plotter route is too large.');
    out[used++] = byte;
  }
  // Canonical codes are assigned in order of code length, then symbol.
  function tree(lengths) {
    const counts = Array(16).fill(0), next = Array(16).fill(0);
    for (const n of lengths) if (n) counts[n]++;
    const codes = Array.from({length:16}, () => []);
    for (let n = 1; n <= 15; n++) {
      next[n] = (next[n-1] + counts[n-1]) * 2;
      if (next[n] + counts[n] > (1 << n)) invalid();
    }
    lengths.forEach((n, symbol) => { if (n) codes[n][next[n]++] = symbol; });
    return function symbol() {
      let code = 0;
      for (let n = 1; n <= 15; n++) {
        code = code * 2 + read(1);
        if (codes[n][code] !== undefined) return codes[n][code];
      }
      invalid();
    };
  }
  function dynamicTrees() {
    const literals = read(5) + 257, distances = read(5) + 1, count = read(4) + 4;
    if (literals > 286) invalid();
    const order = [16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15];
    const widths = Array(19).fill(0);
    for (let i = 0; i < count; i++) widths[order[i]] = read(3);
    const next = tree(widths), lengths = [];
    while (lengths.length < literals + distances) {
      const n = next();
      if (n < 16) lengths.push(n);
      else {
        if (n === 16 && !lengths.length) invalid();
        const repeat = n === 16 ? 3 + read(2) : n === 17 ? 3 + read(3) : 11 + read(7);
        const width = n === 16 ? lengths[lengths.length-1] : 0;
        for (let i = 0; i < repeat; i++) lengths.push(width);
      }
    }
    if (lengths.length !== literals + distances || !lengths[256]) invalid();
    return [tree(lengths.slice(0, literals)), tree(lengths.slice(literals))];
  }
  const lengths = [3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258];
  const distances = [1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,1025,1537,2049,3073,4097,6145,8193,12289,16385,24577];
  let last;
  do {
    last = read(1);
    const type = read(2);
    if (type === 3) invalid();
    if (type === 0) {
      bit = (bit + 7) & ~7;
      const n = read(16);
      if ((n ^ read(16)) !== 65535) invalid();
      for (let i = 0; i < n; i++) put(read(8));
      continue;
    }
    const [literal, distance] = type === 2 ? dynamicTrees() : [
      tree(Array.from({length:288}, (_,i) => i < 144 ? 8 : i < 256 ? 9 : i < 280 ? 7 : 8)),
      tree(Array(32).fill(5))
    ];
    while (true) {
      const symbol = literal();
      if (symbol === 256) break;
      if (symbol < 256) { put(symbol); continue; }
      const l = symbol - 257;
      if (l > 28) invalid();
      const count = lengths[l] + read(l < 8 || l === 28 ? 0 : (l >> 2) - 1);
      const d = distance();
      if (d >= distances.length) invalid();
      const back = distances[d] + read(d < 4 ? 0 : (d >> 1) - 1);
      if (back > used) invalid();
      for (let i = 0; i < count; i++) put(out[used-back]);
    }
  } while (!last);
  if (Math.ceil(bit / 8) !== end) invalid();
  let a = 1, b = 0;
  for (let i = 0; i < used; i++) {
    a = (a + out[i]) % 65521;
    b = (b + a) % 65521;
  }
  if (b !== data[end] * 256 + data[end+1] || a !== data[end+2] * 256 + data[end+3]) invalid();
  return out.subarray(0, used);
}

function pyTomeDecodePlotter_(url) {
  url = url.trim();
  const match = /^https?:\/\/(?:beta\.)?potionous\.app\/plotter\/?\?([^#\s]+)(?:#[^\s]*)?$/i.exec(url);
  if (!match || url.length > 48000) throw Error('Use a full Potionous Plotter link with ?data=…');
  const params = match[1].split('&').filter(p => p.startsWith('data='));
  if (params.length !== 1) throw Error('Expected one Plotter data parameter.');
  const token = decodeURIComponent(params[0].slice(5)).replace(/\.+$/, dots => '='.repeat(dots.length));
  if (!/^[A-Za-z0-9_-]+={0,2}$/.test(token) || token.length % 4 === 1)
    throw Error('Invalid Plotter share string.');
  const bytes = new Uint8Array(Utilities.base64DecodeWebSafe(token + '='.repeat((4 - token.length % 4) % 4)));
  if (bytes[0] !== 1 && bytes[0] !== 0) throw Error('Unsupported Plotter version.');
  const raw = pyTomeInflate_(bytes.subarray(1));
  const signed = Array.from(raw, n => n > 127 ? n - 256 : n);
  const route = JSON.parse(Utilities.newBlob(signed).getDataAsString('UTF-8'));
  if (bytes[0] === 0 && Array.isArray(route)) return {base:'', steps:route};
  if (bytes[0] !== 1 || !route || !Array.isArray(route.plotItems) ||
      typeof route.datasetId !== 'string' || !route.datasetId.trim())
    throw Error('Unrecognized Plotter route.');
  const base = ['Water','Oil','Wine'].find(s => s.toLowerCase() === String(route.potionBaseId).toLowerCase());
  if (!base) throw Error('Unknown Plotter base.');
  return {base, steps:route.plotItems};
}

// Use the sheet's displayed item order. Each add-ingredient consumes one
// ingredient regardless of grindPercent. Manual movement never implies a salt.
function pyTomeCountPlotter_(route, names) {
  const key = name => name.toLowerCase().replace(/[ '\u2019]/g, '');
  const ids = names.map(key);
  if (ids.length !== 63 || ids.includes('') || new Set(ids).size !== 63 ||
      ids.slice(58).join() !== 'voidsalt,moonsalt,sunsalt,lifesalt,philosopherssalt')
    throw Error('Check ingredient and salt names in U3:CE3.');
  const amounts = Array(61).fill(0); // No Life or Philosopher's Salt actions in these shares.
  let adjusted = false;
  for (const step of route.steps) {
    if (!step || typeof step.type !== 'string') throw Error('Invalid Plotter step.');
    switch (step.type) {
      case 'add-ingredient': {
        const name = step.ingredientId === 'GoblinMushroom' ? 'Goblin Shroom' : step.ingredientId;
        const index = typeof name === 'string' ? ids.indexOf(key(name)) : -1;
        if (index < 0 || index >= 58 || 'amount' in step || 'count' in step || 'quantity' in step)
          throw Error('Unknown Plotter ingredient or quantity. Enter inputs by hand.');
        amounts[index]++;
        break;
      }
      case 'void-salt':
      case 'add-rotation-salt': {
        const index = step.type === 'void-salt' ? 58 : step.salt === 'moon' ? 59 : step.salt === 'sun' ? 60 : -1;
        if (index < 0 || !Number.isSafeInteger(step.grains) || step.grains < 0 ||
            !Number.isSafeInteger(amounts[index] + step.grains)) throw Error('Unknown salt or invalid grain count.');
        amounts[index] += step.grains;
        break;
      }
      case 'set-position':
      case 'set-rotation':
        adjusted = true;
        break;
      case 'heat-vortex':
      case 'pour-solvent':
      case 'stir-cauldron':
        break;
      default:
        throw Error('Unknown Plotter step. Enter inputs by hand.');
    }
  }
  if (!amounts.some(Boolean)) throw Error('This route has no recorded ingredients or salts.');
  return {base:route.base, amounts, adjusted,
    poured:route.steps.some(step=>step.type==='pour-solvent')};
}

// A pasted URL can appear as a short rich-text title or a legacy HYPERLINK.
function pyTomePlotterUrl_(cell) {
  if (cell.isBlank()) return '';
  const rich = cell.getRichTextValue();
  if (rich) {
    const links = new Set(rich.getRuns().map(run => run.getLinkUrl()).filter(Boolean));
    if (links.size > 1) throw Error('Keep only one Plotter link in L.');
    if (links.size) return Array.from(links)[0].trim();
  }
  const literal = /^=HYPERLINK\(\s*"([^"]+)"\s*[,;)]/i.exec(cell.getFormula());
  const url = (literal ? literal[1] : cell.getDisplayValue()).trim();
  if (!url) throw Error('Check the existing Plotter cell in L.');
  return url;
}

function pyTomePlotterState_(sheet, row) {
  const line = sheet.getRange(row, 1, 1, 81);
  const values = line.getValues()[0], formulas = line.getFormulas()[0];
  const [ticket, review] = values;
  if (!/^SUB-\d+$/.test(ticket) || !['','Pending','Needs edits'].includes(review))
    throw Error('Choose a draft, Pending or Needs edits submission.');
  if (formulas[4] || formulas.slice(20).some(Boolean))
    throw Error('Check formulas in the input cells before importing.');
  const link = sheet.getRange(row, 12);
  return {ticket, review, base:values[4], url:pyTomePlotterUrl_(link),
    names:sheet.getRange('U3:CE3').getDisplayValues()[0], amounts:values.slice(20)};
}

function pyTomePlotterPlan_(state, url, includeSalts = false) {
  const route = pyTomeCountPlotter_(pyTomeDecodePlotter_(url), state.names);
  const writes = [], retained = [], inputs = [], salts = [];
  function fill(column, label, current, expected) {
    if (current === '') {
      if (expected) {
        writes.push([column, expected]);
        inputs.push(label + '   ' + expected);
      }
    } else if (String(current) !== String(expected)) {
      retained.push(label + '   ' + current + '   (Plotter ' + expected + ')');
    }
  }
  if (route.base) fill(5, 'Map', state.base, route.base);
  if (!state.url) writes.push([12, url]);
  route.amounts.forEach((n,i) => {
    if (i >= 58) {
      if (n) salts.push(state.names[i] + ' × ' + n);
      if (!includeSalts) return;
    }
    fill(21+i, state.names[i], state.amounts[i], n);
  });
  const preview = [];
  if (!state.url) preview.push('Save the Plotter link in L.');
  if (inputs.length) preview.push('Fill empty cells\n' + inputs.join('\n'));
  if (retained.length) preview.push('Keep your entries\n' + retained.join('\n'));
  if (!route.base) preview.push('This older share has no map. Select a map manually.');
  if (salts.length && !includeSalts)
    preview.push('Salt estimates for reference only\n' + salts.join(' · '));
  if (includeSalts && salts.length)
    preview.push('Salt quantities are estimates. Edit them under Salts after brewing.');
  if (route.adjusted) preview.push('Manual position or rotation changes found. Check the recorded totals.');
  preview.push('Enter effects separately. You can edit all imported values.');
  return {writes, preview:preview.join('\n\n'),poured:route.poured&&!route.adjusted&&!retained.length};
}

// An explicit menu action can read a collapsed L column. Never import on open,
// on edit, or across an entire sheet. Do not hold a lock while displaying UI.
function pyTomeImportPlotter() { pyTomeImportRoute_(false); }
function pyTomeImportWithSalts() { pyTomeImportRoute_(true); }

function pyTomeImportRoute_(includeSalts) {
  const ui = SpreadsheetApp.getUi();
  try {
    const {book, target, row} = pyTomeTarget_('recipe');
    const before = pyTomePlotterState_(target, row);
    let url = before.url;
    if (!url) {
      const response = ui.prompt('Plotter · ' + before.ticket,
        'Paste the full link from potionous.app/plotter or beta.potionous.app/plotter.',
        ui.ButtonSet.OK_CANCEL);
      if (response.getSelectedButton() !== ui.Button.OK) return;
      url = response.getResponseText().trim();
    }
    const plan = pyTomePlotterPlan_(before, url, includeSalts);
    if (!plan.writes.length) {
      ui.alert(before.ticket + ' · No empty cells to fill.\n\n' + plan.preview);
      return;
    }
    if (ui.alert('Fill empty cells for ' + before.ticket + '?', plan.preview,
        ui.ButtonSet.OK_CANCEL) !== ui.Button.OK) return;
    const lock = LockService.getDocumentLock();
    if (!lock.tryLock(5000)) throw Error('Another update is running. Try again.');
    try {
      pyTomeCheckFields_(target);
      const current = pyTomePlotterState_(target, row);
      if (JSON.stringify(current) !== JSON.stringify(before))
        throw Error('The submission changed. Check the ticket and try again.');
      const edits = plan.writes.map(([col, value]) => [target.getRange(row, col), value]);
      if (edits.some(([cell]) => !cell.isBlank() || !cell.canEdit()))
        throw Error('An input is protected or no longer empty. Check the row.');
      for (const [cell, value] of edits) cell.setValue(value);
      SpreadsheetApp.flush();
    } finally {
      lock.releaseLock();
    }
    book.toast('Imported Plotter inputs for ' + before.ticket + '. Check the effects.');
  } catch (error) {
    ui.alert(error.message);
  }
}
