"""Feishu-native paired form. Render only trusted formula templates."""
from __future__ import annotations

import base64
from hashlib import sha256
import json
from pathlib import Path
import re
import time

from src.pytome.challenges import CHALLENGES
from src.pytome.effects import Effects
from src.pytome.master_catalog import LEGENDARY
from .build_mirror import MIRROR_TITLES
from .feishu_pilot import column, rows, snapshot
from .feishu_trial import inventory, require
from .feishu_labels import canonical, display, translate_results

TITLES = (MIRROR_TITLES[20], MIRROR_TITLES[21])
WITHDRAW = ('Withdraw draft', 'Confirm withdrawal')
STATES = ('Pending', 'Reviewing', 'Needs edits', 'Accepted', 'Rejected')
ACTIONS = {16: 'Heat', 17: 'Base use', 18: 'Grind', 20: 'Stir'}
BASES = ('Water', 'Oil', 'Wine')
EFFECTS = tuple(e.effect_name for e in Effects)
STATE = Path(__file__).resolve().parents[1] / 'build/mirror/submission/state.json'


def catalog(names):
    require(len(names) == 41 and set(names) == set(EFFECTS), 'Unexpected effect headings.')
    picks = {f"{name} {'I'*tier}": tuple(tier if v == name else 0 for v in names)
             for name in sorted(names) for tier in (1, 2, 3)}
    for tiers, label in LEGENDARY.items():
        label = re.sub(r'([a-z])(Salt|Stone)', r'\1 \2', label)
        picks[label] = tuple(tiers[EFFECTS.index(n)] for n in names)
    require(len(picks) == 155, 'Missing quick picks.')
    return picks


def fingerprint(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def save(state, path=STATE):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.new')
    temp.write_text(json.dumps(state, indent=2), encoding='utf8')
    temp.replace(path)


def dimension(sid, axis, first, last, label):
    return dict(dimension=dict(sheetId=sid, majorDimension=axis, startIndex=first, endIndex=last),
                lockInfo='pyTome / ' + label)


def protections(tabs):
    sub, fx = tabs
    result = [dimension(s, 'ROWS', 1, 5, 'Headers') for s in tabs]
    for sid, blocks in [(sub, [(1, 3), (6, 11), (14, 15), (19, 19), (84, 90)]),
                        (fx, [(1, 1), (4, 8), (50, 96)])]:
        for left, right in blocks:
            result.append(dimension(sid, 'COLUMNS', left, right, 'Review and calculated fields'))
    return result


def verify(api, specs, ids):
    require(len(ids) == len(specs) == len(set(ids)) and
            all(isinstance(i, str) and re.fullmatch('[0-9]{1,32}', i) for i in ids), 'Invalid locks.')
    actual = []
    # Ten IDs in one request returned 90226. Five were verified on the mirror.
    for i in range(0, len(ids), 5):
        actual.extend(api.send('Check locks', 'GET', 'protected_range_batch_get?protectIds=' +
                               ','.join(ids[i:i+5]))['protectedRanges'])
    found = {r['protectId']: r for r in actual}
    for pid, spec in zip(ids, specs):
        require(pid in found and all(found[pid].get(k) == v for k, v in spec.items())
                and not found[pid].get('users') and len(found[pid].get('editors', [])) == 1,
                'Protection changed. Check the form before proceeding.')
    require(len({fingerprint(row['editors']) for row in actual}) == 1, 'Protection owner mismatch.')
    return fingerprint(actual[0]['editors'])


def lock(api, specs):
    created = api.send('Protect form', 'POST', 'protected_dimension',
                       {'addProtectedDimension': specs})['addProtectedDimension']
    by_dim = {fingerprint(item['dimension']): item['protectId'] for item in created}
    return [by_dim[fingerprint(spec['dimension'])] for spec in specs]


def unlock(api, specs, ids):
    verify(api, specs, ids)
    result = api.send('Release reviewed draft', 'DELETE', 'protected_range_batch_del', {'protectIds': ids})
    require(set(result['delProtectIds']) == set(ids), 'Check released row IDs.')


def menus(tabs, picks, names, *, chinese=False):
    sub, fx = tabs
    result = [(sub, 'B6:B105', STATES), (sub, 'E6:E105', BASES)]
    for n, field in ACTIONS.items():
        c = column(n)
        result.append((sub, f'{c}6:{c}105', [v for v in CHALLENGES[field].values() if v != 'Legacy A']))
    for y in range(6, 205, 2):
        result.extend([(fx, f'B{y}:B{y}', tuple(picks)), (fx, f'C{y}:C{y}', (*WITHDRAW, *sorted(names)))])
    if chinese:
        return [(s, a, tuple(map(display, opts))) for s, a, opts in result]
    return result


def menu_check(api, tabs, expected):
    found = {}
    for sid, area in zip(tabs, ('B6:T105', 'B6:C205')):
        data = api.send('Check menus', 'GET', f'dataValidation?range={sid}!{area}&dataValidationType=list')
        for item in data.get('dataValidations', []):
            for key in item['ranges']:
                found[key] = tuple(item['conditionValues'])
    missing = []
    for sid, area, values in expected:
        key = sid + '!' + area
        existing = found.get(key)
        if existing is None:
            missing.append((sid, area, values))
        else:
            require(existing == tuple(values), 'Unexpected menu at ' + area)
    return missing


def install_menus(api, tabs, expected):
    missing = menu_check(api, tabs, expected)
    for i, (sid, area, values) in enumerate(missing, 1):
        api.send('Create dropdown', 'POST', 'dataValidation', {
            'range': sid+'!'+area, 'dataValidationType': 'list',
            'dataValidation': {'conditionValues': values, 'options': {
                'multipleValues': False, 'highlightValidData': False}}})
        if i % 25 == 0:
            print('Menus installed', i, '/', len(missing), flush=True)
        time.sleep(.28)
    require(not menu_check(api, tabs, expected), 'Missing dropdowns.')


def connect_form(api, install=False):
    by_title = inventory(api.sheets())
    pair = tuple(next(k for k, t in by_title.items() if t == name) for name in TITLES)
    state = json.loads(STATE.read_text('utf8')) if STATE.exists() else {}
    target = fingerprint([api._key, pair])
    require((not state and install) or state.get('target') == target, 'Form not installed on this target.')
    names = tuple(map(canonical, rows(api, [(pair[1], 'I3:AW3', 1, 41)])[0][0]))
    picks = catalog(names)
    drafts = snapshot(api, pair)
    require(all(d.ticket == f'FS-{i+1:03}' and d.row == i+6 and d.effect == i*2+6
                for i, d in enumerate(drafts.values())), 'Ticket layout changed.')
    if install:
        require(all(not d.status and not any(x != '' for x in d.inputs()) and
                    d.fields[12] == '' and d.levels[2] == '' for d in drafts.values()),
                'Install needs empty input fields.')
        if not state:
            require(not any(x != '' for r in rows(api, [(pair[1], 'AX1:CR205', 205, 47)])[0] for x in r),
                    'Helper area already in use.')
            require(all(not any(d.fields[i-1] != '' for i in (3,6,7,8,9,10,11,14,15,19))
                        for d in drafts.values()), 'Check existing previews.')
            state = dict(target=target, reviews={}, locks=lock(api, protections(pair)), ready=False)
            save(state)
    owner = verify(api, protections(pair), state['locks'])
    if install and 'owner' not in state:
        state['owner'] = owner
        save(state)
    require(owner == state.get('owner'), 'Unexpected protection owner.')
    return pair, names, picks, state


def formula(text):
    return {'type': 'formula', 'text': '=' + text}


def range_code(cell):
    """Feishu's URL range parameter uses unpadded Base64url of an A1 address."""
    require(re.fullmatch(r'[A-Z]{1,3}[1-9][0-9]*', cell), 'Invalid link address.')
    return base64.urlsafe_b64encode(cell.encode('ascii')).decode('ascii').rstrip('=')


def cell_url(base, sheet, cell):
    return f'{base}?sheet={sheet}&range={range_code(cell)}'


def material_rules(r):
    used = f'COUNTIF(U{r}:BZ{r},">0")'
    mono = f'MAX(U{r}:BZ{r})=1'
    amount = f'IF({used}=0,IF(CE{r}>0,"Zero",""),IF({used}=1,IF({mono},"Mono","Lowlander"),IF({mono},"Highlander","–")))'

    def count(indices):
        return '+'.join(
            f'IF({column(i+21)}{r}>0,1,0)' for i in indices)

    # Keep these three sets in the same order as tome_challenges.cjs.
    counts = [count(indices) for indices in (
        (6,13,20,27,34,41,48,55,57), (0,7,14,21,28,35,42,49),
        (2,5,7,9,10,18,19,24,29,30,31,33,35,36,37,40,43,46,49,54,56))]
    cr, ca, fungi = [f'{c}{r}' for c in ('CH', 'CI', 'CJ')]
    category = (f'IF({used}=0,IF(CE{r}>0,"Salt-only",""),IF({cr}={used},"Crystals",'
                f'IF({cr}>0,"–",IF({ca}={used},IF({fungi}=0,"Card. herbs",IF({fungi}={used},'
                f'"Card. fungi","Cardinal")),IF({fungi}=0,"Herbs",IF({fungi}={used},"Fungi","Organic"))))))')
    n = f'COUNTIF(CA{r}:CE{r},">0")'
    salt = (f'IF({n}=0,IF({used}=0,"","None"),IF({n}=1,IF(CA{r}>0,"Void",IF(CB{r}>0,"Moon",'
            f'IF(CC{r}>0,"Sun",IF(CD{r}>0,"Life","Philo")))),IF(AND({n}=2,CB{r}>0,CC{r}>0),"Moon & Sun","–")))')
    return [formula(amount), formula(category)], [formula(x) for x in counts], formula(salt)


def preview(tabs, index, url, *, chinese=False, native=False):
    sub, fx = tabs
    r, y = index+6, index*2+6
    final = y+1
    cols = [column(i) for i in range(9, 50)]
    terms = [f'REPT("{i:02}",IFERROR(MIN(3,0+{c}{final}),0))' for i, c in enumerate(cols, 1)]
    parts = [formula('&'.join(terms[i:i+15])) for i in range(0, len(terms), 15)]
    seq = f'CP{y}&CQ{y}&CR{y}'
    icons = [formula(f'IFERROR(IF(LEN(CN{y})<{2*k},"",INDEX($I$4:$AW$4,1,VALUE(MID(CN{y},{2*k-1},2)))),"")')
             for k in range(1, 6)]
    levels = []
    for i, c in enumerate(cols, 2):
        base = f'IFERROR(VLOOKUP(B{y},$AX$6:$CM$160,{i},FALSE),0)'
        manual = f'IFERROR(IF(VALUE({c}{y})=0,"",IF(OR(VALUE({c}{y})=1,VALUE({c}{y})=2,VALUE({c}{y})=3),VALUE({c}{y}),"?")),"?")'
        levels.append(formula(f'IF(LEN({c}{y}&"")=0,IF({base}>0,{base},""),{manual})'))
    # Use the first visible tier for the brief label. Keep every tier in Final.
    lead = f'INDEX($I$3:$AW$3,1,VALUE(LEFT(CN{y},2)))'
    tier = f'INDEX(I{final}:AW{final},1,VALUE(LEFT(CN{y},2)))'
    label = (f'IF(COUNTIF(I{final}:AW{final},"~?")>0,"Check tiers",IF(LEN(CN{y})=0,"",'
             f'IF(LEN(TRIM(B{final}&""))>0,TRIM(B{final}&""),IF(AND(B{y}<>"",COUNTA(I{y}:AW{y})=0),'
             f'B{y},{lead}&" "&REPT("I",{tier})&IF(COUNT(I{final}:AW{final})>1," + "&(COUNT(I{final}:AW{final})-1),"")))))')
    # Each ticket has its own row. MATCH selects the code for I through AW on that row.
    targets = ','.join(f'"{range_code(c+str(y))}"' for c in cols)
    action = (f'IF(C{y}="Withdraw draft","Confirm ↑",IF(C{y}="Confirm withdrawal","Waiting…",'
              f'IFERROR(IF(C{y}="","",HYPERLINK("{url}?sheet={fx}&range="&'
              f'CHOOSE(MATCH(C{y},I3:AW3,0),{targets}),"Edit "&C{y}&" →")),"")))')
    ref = "'" + ('效果编辑' if native else TITLES[1]) + "'!"
    editor = cell_url(url, fx, f'B{y}')
    main = [formula(f'IF({ref}CN{y}="","",{ref}{c}{y})') for c in 'DEFGH']
    main.append(formula(f'IF(L{r}="","",IF(OR(LEFT(L{r},30)="https://potionous.app/plotter?",'
                        f'LEFT(L{r},35)="https://beta.potionous.app/plotter?"),HYPERLINK(L{r},"Open"),"Check URL"))'))
    category, counts, salts = material_rules(r)
    blocks = [(fx, f'I{final}:AW{final}', [levels]), (fx, f'CN{y}:CR{y}', [[formula(seq), formula(label), *parts]]),
            (fx, f'D{y}:H{y}', [icons]), (fx, f'C{final}:C{final}', [[formula(action)]]),
            (sub, f'C{r}:C{r}', [[formula(f'HYPERLINK("{editor}",IF({ref}CO{y}="","Add effects",{ref}CO{y}))')]]),
            (sub, f'F{r}:K{r}', [main]), (sub, f'N{r}:O{r}', [category]),
            (sub, f'CH{r}:CJ{r}', [counts]), (sub, f'S{r}:S{r}', [[salts]])]
    if native:
        # A already carries the imported in-document jump. Preserve it and use C
        # for the name and the protected receipt, without opening another window.
        blocks[4][2][0][0] = formula(
            f'IF(CF{r}<>"",CF{r}&IF({ref}CO{y}="",""," · "&{ref}CO{y}),'
            f'IF({ref}CO{y}="","",{ref}CO{y}))')
        blocks[3][2][0][0] = formula(
            f'IF(C{y}="撤回草稿","请在上方确认",IF(C{y}="确认撤回","等待撤回…",'
            f'IFERROR(IF(C{y}="","",C{y}&" → "&ADDRESS({y},MATCH(C{y},I3:AW3,0)+8,4)),"")))')
    if chinese:
        messages = {'Check tiers':'请检查等级', 'Confirm ↑':'请在上方确认', 'Waiting…':'等待撤回…',
                    'Edit ':'编辑 ', 'Open':'打开', 'Check URL':'检查链接', 'Add effects':'选择效果 ›'}
        for idx in (1, 3, 4, 5, 6, 8):
            for cell in blocks[idx][2][0]:
                text = translate_results(cell['text'])
                for old, new in messages.items():
                    text = text.replace(f'"{old}"', f'"{new}"')
                cell['text'] = text
    if native:
        for idx in (6,8):
            for cell in blocks[idx][2][0]:
                for old,new in [('每种至多一份','每种限一'),('虚空盐','虚无之盐'),('月盐','月之盐'),
                                ('日盐','日之盐'),('生命盐','生命之盐')]:
                    cell['text'] = cell['text'].replace(f'"{old}"', f'"{new}"')
    return blocks
