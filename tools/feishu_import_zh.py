"""Offline Feishu import. Preserve workbook relationships, IDs and original notes."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from . import build_mirror as x
from . import feishu_cell_images, feishu_notes_zh
from .feishu_copy_zh import subheadings, translations
from .feishu_labels import OPTIONS
from .feishu_pilot import column

TERMS = json.loads((Path(__file__).resolve().parents[1] / 'src/pytome/data/locale/zh_cn.json').read_text('utf8'))
ITEMS = TERMS['ingredients'] | TERMS['salts']
EFFECTS = TERMS['effects']
NAMES = {
    **ITEMS, **EFFECTS, **TERMS['bases'],
    'Nigredo': '黑化', 'Albedo': '白化', 'Citrinitas': '黄化', 'Rubedo': '赤化',
    'Stone': '贤者之石', 'Philo Stone': '贤者之石', 'Philo Salt': '贤者之盐',
    'Philosopher Stone': '贤者之石', "Philosopher's Stone": '贤者之石',
    'Philosopher’s Stone': '贤者之石',
    'Per potion   ·   One icon per tier': '每瓶效果　·　每格一级',
    'Balanced': '已平衡', 'Open': '打开', 'Bilibili': '哔哩哔哩', 'Final': '最终等级',
    'Unknown': '未知',
}
TOKEN = re.compile(r"(?<![A-Za-z])(?:" + '|'.join(map(re.escape, sorted(NAMES, key=len, reverse=True))) +
                   r")(?![A-Za-z])")
SALTS = {'虚空盐':'虚无之盐', '月盐':'月之盐', '日盐':'日之盐', '生命盐':'生命之盐', '红化':'赤化'}
# Keep the name of the combined salt challenge distinct from the Sun Salt item.
OLD = re.compile(r'虚空盐|(?<!日)月盐|日盐|生命盐|红化')

# The live pilot still uses its original tab names and dropdown vocabulary.
# Apply these display names only to the independent, offline import.
TITLES = x.ZH_TITLES
DIRECT_COPY = {
    1: dict(A10='怎样查看配方做法？', C10='点配方库 M 列打开 Plotter 路线，O 列查看哔哩哔哩视频。N 列显示日期。',
            F10='路线与视频 ›', C22='05　配方信源',
            C16='Google 端每天处理已通过审核的投稿，成功入库后会分配新的 PT 编号。飞书测试稿不进入正式库。',
            B38='M 列打开 Plotter，N 列显示日期，O 列打开哔哩哔哩视频。空白表示暂未收录。',
            F38='配方信源 ›', A66='05　配方信源　·　路线、日期与视频', F66='查看配方 ›',
            A67='M　路线', B67='点「打开」查看这条配方的 Plotter 路线。实际用量以配方库的记录为准。',
            A68='N　日期', B68='日期与链接分开记录。有日期的配方也可能没有路线或视频。', F68='查看日期 ›',
            A69='O　视频', B69='中文镜像只显示哔哩哔哩视频。同一视频可能演示多种配方，请核对基底、等级和用量。',
            A70='核对做法', B70='用料相同的配方仍有独立的 PT 编号。紫色标记供对照。发现链接错误时，请在对应编号上评论。',
            B76='每条投稿可在 L 列填写一条 Plotter 路线，在 D 列填写一个哔哩哔哩视频。M 列填写日期。',
            B91='Google 端计划每天北京时间 08:37 更新，也可以手动触发。每条已入库的配方都有独立的 PT 编号。',
            B92='已入库或已拒绝的投稿在处理满 72 小时后可清理。配方库中的 PT 记录保留。'),
    **{i: dict(L2='M 看路线，N 看日期，O 看 B 站视频。\n直接点击对应链接即可打开。\n勘误请在 A 列编号上评论。') for i in (2, 3, 4)},
    6: dict(B4='D 列可填一个哔哩哔哩视频链接，L 列可填一条 Plotter 路线。'),
    23: dict(A10='配方信源', B10='查阅说明 ›', C10='在配方库查看路线、日期和视频。'),
}
DIRECT_LINKS = {1: {'F38': (1,'A66'), 'F66': (2,'A4'), 'F68': (2,'N4')}, 23: {'B10': (1,'A66')}}
MARKS = {
    **OPTIONS,
    'Highlander': '每种限一', 'Whirl': '仅绕涡', 'Whole': '不磨',
    'Extreme': '两端', 'Whole+': '不磨或撞碎', 'Legacy A': '旧标 A',
    'Void': '虚无之盐', 'Moon': '月之盐', 'Sun': '日之盐', 'Life': '生命之盐',
}


def mark_formula(expression):
    """Only translate the known string results of the quantity formula."""
    return re.sub(r'"(Highlander|Lowlander|Mono|Zero)"',
                  lambda m: '"' + MARKS[m[1]] + '"', expression)


def local_reference(value):
    """The exporter emits a single cell or range, sometimes without sheet quotes."""
    tab, sep, addr = value.rpartition('!')
    if tab.startswith("'") and tab.endswith("'"):
        tab = tab[1:-1].replace("''", "'")
    if not sep or tab not in TITLES or not re.fullmatch(r'\$?[A-Z]{1,3}\$?[1-9]\d*(?::\$?[A-Z]{1,3}\$?[1-9]\d*)?', addr):
        raise ValueError('Unexpected internal sheet reference: ' + value)
    return "'" + TITLES[tab].replace("'", "''") + "'!" + addr


def rename_tabs(book):
    for node in book.iter(x.M+'definedName'):
        if node.text and '!' in node.text:
            node.text = local_reference(node.text)
    for node in book.iter(x.M+'sheet'):
        node.set('name', TITLES[node.get('name')])


def local_controls(sheet):
    for link in sheet.iter(x.M+'hyperlink'):
        if link.get('location') and not link.get(x.R+'id'):
            link.set('location', local_reference(link.get('location')))
    for formula in sheet.iter(x.M+'f'):
        if formula.text and '!' in formula.text:
            formula.text = local_reference(formula.text)
    for entry in sheet.iter(x.M+'formula1'):
        if entry.text == '"Water,Oil,Wine,Unknown"':
            entry.text = '"水,油,酒,未知"'


def labels(i, values):
    """Restrict translation to known layout fields, never author names or recipe notes."""
    result = translations(i, values)
    result.update(subheadings(i, values))
    if i == 0:
        result.update(C12='预设金币 / 粒', D12='按金币制盐',
                      A18='点盐名查看材料榜，点「金币榜」查看金币优化。右侧两列均为整批产率。',
                      G26='投稿区预览', C35='投稿与效果页可按编号往返。自动填充、审核锁定和入库尚未启用。')
        result.update(A6='制盐·材料', G18='制盐·材料', H18='制盐·金币',
                      E34='制盐·材料', G34='制盐·金币', G29='每种限一')
    elif i == 1:
        result.update(
            C5='单瓶药剂看三级或炼金机的材料榜。批量制盐看「制盐·材料（盐裙）」，同种材料先合并再取整。',
            B54='配方库的 S–Y 列是七项挑战，Z 列预留给额外标记。投稿页对应 N–T 列。点列上方的「＋」可展开。',
            B55='「每种限一」指每种普通材料至多一份。「单种」指至多用一种，份数不限。\n「仅一份」和「零材料」同时满足这两项。按允许范围查「仅一份」时也包括零材料。',
            B56='可限用草药、菌菇或晶体。「草药或菌菇」允许两类混用。\n八种基础材料可细分为基础草药和基础菌菇。「纯盐」不用普通材料。',
            B57='一份风之花标「仅一份」，两份风之花标「单种」。两种都只用基础草药。零材料配方需要贤者之盐。',
            B58='「仅绕涡」只允许为沿漩涡移动而加热。「仅传送」只允许为传送而加热。\n「不加热」同时满足这两项。',
            F58='仅绕涡 / 仅传送',
            B60='每份材料可单独选择研磨程度。「两端」允许不磨或全磨。\n「两端或撞碎」还允许撞墙碎裂，不能任选中间研磨度。',
            F60='两端 / 两端或撞碎',
            B61='「撞碎」指撞墙可达到的研磨上限，通常很低，且因材料而异。\n「不磨或撞碎」和「撞碎或全磨」各允许两档。',
            B62='单个盐名只允许用该种盐。「日月盐」可用日之盐、月之盐或两者混用。\n无盐配方满足所有限盐规则。「–」允许任意组合。',
            A63='Y　搅拌', B63='「搅拌到底」要求在使用风箱前走完当前路径。\nZ 列预留给额外标记，每行可记录另一种做法的完整挑战组合。',
            B64='材料数量、材料种类和用盐按实测用量判断。\n加热、加基底、研磨和搅拌留空时按不限处理。拿不准时可不填。',
            B65='「旧标 A」保留了旧版材料种类或搅拌栏中含义尚未确认的记录。它不等同于表示不限的「–」。', F65='旧标 A',
            B102='普通材料和盐均不限。「三级·常规·材料」按材料当量排名，「三级·常规·金币」按金币成本排名。',
            B120='「制盐·材料（盐裙）」优先节省普通材料，「制盐·金币（盐X）」优先节省金币。同一槽位在两张表上可能选用不同的配方。')
        result.update(B29='预设值表示每粒盐折合的金币或材料当量。点盐名看材料榜，点 D 列看金币榜。G、H 列为批量产率。',
                      A71='06　飞书投稿　·　版面预览', A72='试用导航',
                      B72='本版可浏览空白投稿区和效果编辑页。尚未开放投稿，请勿填写真实配方或个人信息。',
                      B73='点 A 列的 FS 编号可进入对应效果行。再次点同一编号即可返回。其余填写说明供功能开放后使用。',
                      A78='启用后再提交', B78='本版没有自动填充、审核锁定或入库。服务启用后，提交前请核对等级、用量、日期和链接。',
                      A80='07　效果编辑　·　预设与手动等级（启用后）',
                      B81='服务启用后，B 列可快选单效果或传奇配方。还可在右侧逐项填写等级。当前只开放编号导航。',
                      B86='在 A 列点击对应的 FS 编号，返回同一条投稿。左上角「返回投稿」可回到投稿页表头。',
                      A87='08　审核与撤回　·　启用后适用',
                      B95='例如 15 III 表示用 15 份材料取得三级效果。带链接的格子可以打开对应路线。')
    elif i in (2, 3, 4):
        result.update(F3='每格一级', F4='药剂效果　·　每格一级', Z4='额外标记',
                      CL2='每个数字表示该效果的等级，空白表示没有该效果。左侧图标显示不全时，可在这里核对。')
    elif i == 6:
        result.update(D1='投稿预览', B2='点 A 列的 FS 编号查看对应效果行。', B3='本版仅供浏览，暂未开放投稿。',
                      L2='L 列为路线，M 列为日期。暂不自动填充。',
                      N2='挑战栏供功能开放后使用。当前不计算标记，也不会送审。',
                      CA2='五种盐都以粒为单位。记录用量时以实测值为准。', L3='此页未接入自动填充。')
        for col in 'NOS':
            result[col+'4'] = '按用量'
    elif i == 7:
        result.update(D1='效果编辑预览', A2='点 A 列的 FS 编号回到对应投稿。预设和自动计算尚未启用。',
                      A3='每条投稿占两行，上行记录输入，下行显示结果。',
                      A4='可展开第 3 行查看效果名称。本版仅供浏览。',
                      D2='效果预览区', C5='定位 / 撤回')
        for col in ('I','Q','Y','AG','AO'):
            result[col+'2'] = '每个效果占一列。启用后可在上行填写等级，在下行核对最终结果。'
    elif i == 8:
        result['F2'] = '15 III 表示用 15 份取得三级效果。\n点带链接的格子查看路线。\n先比等级，再比用量。'
    elif i in (9, 10):
        result['D192'] = '产量含三倍制盐加成。求解时比较全部 58 种材料，可组合不同配方来减少整批取整后的消耗。'
    elif 11 <= i <= 22:
        result['B4'] = '每格一级　·　展开 H 查看详情'
    elif i == 23:
        result.update(C15='点 FS 编号可在两张投稿页间往返。当前未开放投稿，反馈请引用 PT 编号。')
    elif i == 24:
        result.update(A1='药剂效果', E1='材料与盐',
                      A2='此页为全表图源。其他页面直接引用 B 列和 F 列的图标，请保持图标顺序。')
    result.update(DIRECT_COPY.get(i, {}))
    return {cell: OLD.sub(lambda m: SALTS[m[0]], text) for cell, text in result.items()}


def content(i, ref, text):
    col, row = x.address(ref)
    if i in (2, 3, 4) and row == 3:
        return NAMES.get(text, text)
    if i in (2, 3, 4) and row >= 5:
        if 19 <= col <= 25:
            return MARKS.get(text, text)
        if col not in (2, 12, 13, 15) or (i == 4 and col == 2):
            return text
    elif i in (6, 7):
        return NAMES.get(text, text)
    elif i in (0, 8):
        return NAMES.get(text, text)
    elif not 9 <= i <= 22:
        return text
    if col == 13 and (count := re.fullmatch(r'(\d+) inputs\s*·\s*Hover for full list', text)):
        return count[1]+' 种用料 · 见右侧'
    return TOKEN.sub(lambda m: NAMES[m[0]], text)


def sheet_links(sheet):
    block = sheet.find(x.M+'hyperlinks')
    if block is None:
        raise ValueError('Missing navigation')
    return block


def gold_links(sheet, cells):
    # A numeric hyperlink becomes rich text in Feishu. Give the action its own cell.
    merges = sheet.find(x.M+'mergeCells')
    links = sheet_links(sheet)
    for n in range(12, 18):
        merges.remove(next(el for el in merges if el.get('ref') == f'C{n}:D{n}'))
        cells[f'D{n}'].set('s', cells[f'C{n}' if n==12 else f'B{n}'].get('s'))
    merges.set('count', str(len(merges)))
    for n, dest in enumerate((9, 21, 46, 80, 129), 13):
        h = x.link(f'D{n}', 'Salty X', 'A'+str(dest))
        if n < 17:
            old = next(l for l in links if l.get('ref') == f'H{n}')
            if old.get('location') != h.get('location') or old.get(x.R+'id'):
                raise ValueError('Salt destination changed')
            links.remove(old)
        links.append(h)
        x.put_text(cells[f'D{n}'], '金币榜 ›')
        cells[f'H{n}'].set('s', cells['H17'].get('s'))


def tickets(i, sheet, cells):
    # Keep C and all formula/entry areas empty. The ticket is the fixed navigation key.
    links = sheet_links(sheet)
    for n in range(100):
        row, fx = 6+n, 6+n*2
        source = 'A'+str(row if i==6 else fx)
        if x.cell_text(cells[source], []) != f'FS-{n+1:03d}':
            raise ValueError('Ticket sequence changed')
        links.append(x.link(source, x.MIRROR_TITLES[21 if i==6 else 20],
                            'B'+str(fx) if i==6 else 'C'+str(row)))
    for r in sheet.iter(x.M+'row'):
        if int(r.get('r')) >= 6:
            r.attrib.pop('hidden', None)


def icon_header_styles(stylesheet, template, fill):
    """Share the effect editor's gold type and thin borders across both icon strips."""
    formats = stylesheet.find(x.M+'numFmts')
    if formats is None:
        formats = ET.Element(x.M+'numFmts')
        stylesheet.insert(0, formats)
    fmt = next((f.get('numFmtId') for f in formats if f.get('formatCode') == '00'), None)
    if fmt is None:
        fmt = str(max([163] + [int(f.get('numFmtId')) for f in formats]) + 1)
        ET.SubElement(formats, x.M+'numFmt', numFmtId=fmt, formatCode='00')
        formats.set('count', str(len(formats)))

    styles = stylesheet.find(x.M+'cellXfs')
    label = deepcopy(styles[int(template.get('s'))])
    label.attrib.pop('quotePrefix', None)
    label.attrib.update(fillId=fill, applyFill='1', applyFont='1', applyBorder='1',
                        applyAlignment='1', numFmtId='0', applyNumberFormat='1')
    alignment = label.find(x.M+'alignment')
    if alignment is None:
        alignment = ET.SubElement(label, x.M+'alignment')
    alignment.attrib.update(horizontal='center', vertical='center', wrapText='0')
    number = deepcopy(label)
    number.set('numFmtId', fmt)
    ids = str(len(styles)), str(len(styles) + 1)
    styles.extend([label, number])
    styles.set('count', str(len(styles)))
    return ids


def number_headers(i, cells, strings, header_styles):
    """Keep icon ordinals numeric while displaying the original two digits."""
    first, count = {6: (21, 58), 7: (9, 41)}[i]
    label, number = header_styles
    for n in range(1, count + 1):
        ref = column(first + n - 1) + '5'
        cell = cells[ref]
        if cell.find(x.M+'f') is not None or x.cell_text(cell, strings) not in (str(n), f'{n:02d}'):
            raise ValueError(f'Unexpected icon number at {ref}')
        x.clear_content(cell)
        cell.set('s', number)
        ET.SubElement(cell, x.M+'v').text = str(n)
    if i == 6:
        for col in range(79, 84):  # CA:CE are named salts, not ordinals.
            cells[column(col) + '5'].set('s', label)
    return count


def layout(i, sheet, cells, styles, variants, palette):
    for row in sheet.iter(x.M+'row'):
        n = int(row.get('r'))
        height = (40 if i == 0 and n == 18 else 64 if i in (2,3,4) and n==2 else
                  54 if i in (6,7,8) and n==2 else 36 if i==7 and n in (4,5) else
                  58 if 11<=i<=22 and n==2 else 0)
        if float(row.get('ht', '0')) < height:
            row.set('ht', str(height))
            row.set('customHeight','1')
    if i in (2, 3, 4):
        # Keep Z in the collapsed group, with room for a future combination.
        for col in sheet.iter(x.M+'col'):
            if col.get('min') == col.get('max') == '26':
                col.set('width', '18')
    if i==24:
        for col in sheet.iter(x.M+'col'):
            if col.get('min') in ('4','7') and col.get('min') == col.get('max'):
                col.set('hidden','1')
        for ref in ('D','G'):
            for name, cell in cells.items():
                if name.rstrip('0123456789')==ref:
                    x.clear_content(cell)
        return
    if i not in (0,6,7):
        return
    for ref,c in cells.items():
        col, row = x.address(ref)
        if i==0:
            if col not in (7,8) or row not in range(13,18):
                continue
            fill, font = None, 'number'
        elif row<5 or col>(83 if i==6 else 49):
            continue
        elif row==5:
            if col >= (21 if i==6 else 9):
                continue
            fill,font = 'header','title'
        elif col==1:
            fill,font = 'ticket', 'jump' if i==6 or row%2==0 else 'number'
        elif i==6:
            fill = ('auto' if col in (2,3,6,7,8,9,10,11,14,15,19)
                    else 'input' if col<21 else None)
            font = 'number'
        else:
            fill = 'input' if col==2 or row%2==0 and (col==3 or col>=9) else 'auto'
            font = 'number'
        key = (c.get('s','0'), fill, font)
        if key not in variants:
            style = deepcopy(styles[int(key[0])])
            if fill or style.get('fillId','0')=='0':
                style.set('fillId',palette[fill or 'input'])
                style.set('applyFill','1')
            style.set('fontId',palette[font])
            style.set('applyFont','1')
            align = style.find(x.M+'alignment')
            if align is None:
                align = ET.SubElement(style,x.M+'alignment')
            align.attrib.update(horizontal='center',vertical='center',wrapText='1')
            style.set('applyAlignment','1')
            variants[key]=str(len(styles))
            styles.append(style)
        c.set('s',variants[key])


def drop_empty_index(parts, workbook, paths):
    name = x.MIRROR_TITLES[22]
    if name not in paths:
        return
    path = paths[name]
    index = x.read(parts, path)
    if feishu_cell_images.convert(parts, path, index, {}):
        raise ValueError('Unexpected pictures on Source Index')
    if any(len(c) and x.address(c.get('r'))[1] > 4 for c in index.iter(x.M+'c')) or (
        x.relpath(path) in parts and len(x.read(parts, x.relpath(path)))):
        raise ValueError('Review the populated Source Index before exporting direct links')
    sheets = workbook.find(x.M+'sheets')
    target = next(s for s in sheets if s.get('name') == name)
    position = list(sheets).index(target)
    for entry in workbook.iter(x.M+'definedName'):
        n = int(entry.get('localSheetId', '-1'))
        if n == position:
            raise ValueError('Check named ranges on the retired sheet')
        if n > position:
            entry.set('localSheetId', str(n-1))
    sheets.remove(target)
    for part, key, value in [(x.relpath('xl/workbook.xml'), 'Id', target.get(x.R+'id')),
                             ('[Content_Types].xml', 'PartName', '/'+path)]:
        root = x.read(parts, part)
        root.remove(next(e for e in root if e.get(key) == value))
        parts[part] = x.xml(root)
    del parts[path], paths[name]
    parts.pop(x.relpath(path), None)


def localize(parts):
    book = 'xl/workbook.xml'
    rel = {r.get('Id'):x.internal(book,r.get('Target')) for r in x.read(parts,x.relpath(book))}
    workbook = x.read(parts,book)
    paths = {s.get('name'):rel[s.get(x.R+'id')] for s in workbook.iter(x.M+'sheet')}
    drop_empty_index(parts, workbook, paths)
    if set(paths) != set(TITLES) - {x.MIRROR_TITLES[22]} or len(set(TITLES.values()))!=len(TITLES):
        raise ValueError('Unknown snapshot')
    fonts = x.read(parts,'xl/styles.xml')
    styles = fonts.find(x.M+'cellXfs')
    def palette_ref(cell,kind):
        return styles[int(cell.get('s'))].get(kind+'Id')
    palette, variants, stats = {}, {}, Counter()
    strings = list(x.read(parts,'xl/sharedStrings.xml'))
    editor = x.read(parts, paths[x.MIRROR_TITLES[21]])
    for i, title in enumerate(TITLES):
        if i == 5:  # Reserve the original role number, independent of tab order.
            continue
        path=paths[title]
        sheet=editor if i == 7 else x.read(parts,path)
        cells={c.get('r'):c for c in sheet.iter(x.M+'c')}
        old={k:x.cell_text(c,strings) for k,c in cells.items() if len(c)}
        changes=labels(i,old)
        if i==0:
            for key, ref in [('header','A1'),('ticket','B13'),('auto','G13'),('input','H13')]:
                palette[key]=palette_ref(cells[ref],'fill')
            for key, ref in [('jump','B13'),('number','C13'),('title','A28')]:
                palette[key]=palette_ref(cells[ref],'font')
            template = editor.find(f".//{x.M}c[@r='I5']")
            header_styles = icon_header_styles(fonts, template, palette['header'])
            gold_links(sheet,cells)
        if i in (6,7):
            tickets(i,sheet,cells)
        if i==24 and old.get('H4') != ITEMS['Windbloom']:
            raise ValueError('Rebuild the Chinese guide with mirror_guide.mjs')
        for ref, text in changes.items():
            if ref not in cells or cells[ref].find(x.M+'f') is not None or (
                    old.get(ref) and cells[ref].get('t') not in ('s','str','inlineStr')):
                raise ValueError(f'Check translated label at {title}!{ref}')
            x.put_text(cells[ref],text)
            stats['captions']+=1
        for ref, text in old.items():
            if ref in changes or not text:
                continue
            c=cells[ref]
            formula=c.find(x.M+'f')
            if formula is not None:
                if i not in (2,3,4) or x.address(ref)[0]!=19 or c.get('t')!='str':
                    raise ValueError('Unexpected snapshot formula')
                if formula.text:
                    formula.text=mark_formula(formula.text)
                c.find(x.M+'v').text=MARKS.get(text,text)
            elif c.get('t') in ('s','inlineStr','str'):
                result=content(i,ref,text)
                if text!=result:
                    x.put_text(c,result)
                    stats['terms']+=1
        if i in (6, 7):
            stats['number_headers'] += number_headers(i, cells, strings, header_styles)
        # Remove stale English display attributes without changing link targets.
        for h in sheet.iter(x.M+'hyperlink'):
            if h.get('ref') in DIRECT_LINKS.get(i, {}):
                destination, cell = DIRECT_LINKS[i][h.get('ref')]
                if h.get(x.R+'id'):
                    raise ValueError('Unexpected external guide link')
                h.set('location', "'" + list(TITLES)[destination] + "'!" + cell)
            if (h.get('location') or '').split('!')[0].strip("'") == x.MIRROR_TITLES[22]:
                raise ValueError('Unresolved source index jump')
            c=cells[h.get('ref')]
            if h.get('display') is not None:
                h.set('display',x.cell_text(c,strings))
            if h.get('location') and not h.get(x.R+'id'):
                stats['jumps']+=1
        layout(i,sheet,cells,styles,variants,palette)
        stats['cell_images' if i==24 else 'references'] += feishu_cell_images.convert(
            parts, path, sheet, cells, catalogue=i==24)
        local_controls(sheet)
        stats['notes'] += feishu_notes_zh.localize(parts, path, i, ITEMS)
        parts[path]=x.xml(sheet)
    rename_tabs(workbook)
    parts[book]=x.xml(workbook)
    stats['tabs'] = len(paths)
    if stats['cell_images']!=104 or not stats['references']:
        raise ValueError('Missing native cell pictures or references')
    feishu_cell_images.embed(parts)
    styles.set('count',str(len(styles)))
    parts['xl/styles.xml']=x.xml(fonts)
    return stats
