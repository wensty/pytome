"""Adapt an existing V3.11 public export for a read-only domestic mirror.

The two editorial queues are cleared, not hidden. Reuse the guide built
by mirror_guide.mjs and transplant only the required package parts. This keeps
the original styles, comments, filters, links and shared formula ranges intact.
"""
import argparse
import posixpath
import re
from collections import Counter
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
R = "{" + REL + "}"
PK = "{http://schemas.openxmlformats.org/package/2006/relationships}"
CT = "{http://schemas.openxmlformats.org/package/2006/content-types}"
XD = "{http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
for prefix, ns in [("", M), ("r", R), ("xdr", XD), ("a", A)]:
    ET.register_namespace(prefix, ns[1:-1])

# Permanent Google gid offsets. Resolve by title, never by current tab order.
TABS = {
    "Home": 0, "Tome Guide": 23, "Single effect Recipes": 17,
    "Legendary Recipes": 18, "Custom Recipes": 19, "Source Index": 22,
    "Submission": 20, "Submission · Effect Editor": 21,
    "Dull Lowlander": 1, "Salty Skirt": 3, "Salty X": 4, "Normal III": 2,
    "Normal III · Gold": 5, "Dull III · Ingredients": 6, "Dull III · Gold": 7,
    "Highlander III · Ingredients": 8, "Highlander III · Gold": 9,
    "Machine · Normal · Ingredients": 10, "Machine · Normal · Gold": 11,
    "Machine · Dull · Ingredients": 12, "Machine · Dull · Gold": 13,
    "Machine · Highlander · Ingredie": 14, "Machine · Highlander · Gold": 15,
}
MIRROR_TITLES = {tab: name for name, tab in TABS.items()}
MIRROR_TITLES[14] = "Machine · Highlander · Ing"
GUIDE_TITLES = ("镜像指南", "图标对照")
ZH_TITLES = dict(zip(
    [MIRROR_TITLES[n] for n in TABS.values()] + list(GUIDE_TITLES),
    ['主页', '使用指南', '单效果配方', '传奇配方', '自定义配方', '信源索引',
     '配方投稿', '效果编辑', '无盐单材料', '制盐·材料（盐裙）', '制盐·金币（盐X）',
     *(f'{kind}·{rule}·{metric}' for kind in ('三级', '炼金机')
       for rule in ('常规', '无盐', '每种限一') for metric in ('材料', '金币')),
     *GUIDE_TITLES], strict=True))
ZH_REQUIRED = frozenset(ZH_TITLES.values()) - {ZH_TITLES[MIRROR_TITLES[22]]}
REF = re.compile(r"(?:'Normal III'!)?\$([A-Z]+)\$(\d+)")
IMAGE = re.compile(r'IFERROR\(IMAGE\("https://wensty\.github\.io/pytome/icons/([ei])(\d+)\.png",4,30,30\),"([^"]+)"\)')


def xml(root):
    # Some OPC readers require unprefixed package manifests and relationship
    # elements. Both parts consist of a flat list of attribute-only entries.
    if root.tag in (PK + "Relationships", CT + "Types"):
        namespace, name = root.tag[1:].split("}")
        manifest = ET.Element(name, xmlns=namespace)
        for item in root:
            ET.SubElement(manifest, item.tag.split("}")[1], item.attrib)
        root = manifest
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def address(cell):
    col, row = re.fullmatch(r"([A-Z]+)(\d+)", cell).groups()
    number = 0
    for char in col:
        number = number * 26 + ord(char) - 64
    return number, int(row)


def read(parts, key):
    return ET.fromstring(parts[key])


def relpath(part):
    folder, name = posixpath.split(part)
    return posixpath.join(folder, "_rels", name + ".rels")


def internal(part, target):
    return posixpath.normpath(posixpath.join(posixpath.dirname(part), target)).lstrip("/")


def load(file):
    with ZipFile(file) as book:
        if (len(book.namelist()) != len(set(book.namelist())) or len(book.namelist()) > 4096
                or sum(item.file_size for item in book.infolist()) > 128 * 1024**2):
            raise ValueError("Unexpected archive size or duplicate parts")
        return {name: book.read(name) for name in book.namelist()}


def put_text(cell, value):
    for child in list(cell):
        cell.remove(child)
    cell.set("t", "inlineStr")
    ET.SubElement(ET.SubElement(cell, M + "is"), M + "t").text = value


def bilibili(url):
    """Classify the actual hyperlink, never the visible label or a URL substring."""
    try:
        u = urlsplit(url)
        host = (u.hostname or "").lower().rstrip(".")
        return (u.scheme in ("http", "https") and u.username is None and u.port in (None, 80, 443)
                and "\\" not in u.netloc and (host in ("bilibili.com", "b23.tv")
                                             or host.endswith(".bilibili.com")))
    except ValueError:
        return False


def cell_text(cell, strings):
    if cell is None:
        return ""
    if cell.get("t") == "inlineStr":
        return "".join(cell.itertext())
    value = cell.findtext(M + "v", "")
    return "".join(strings[int(value)].itertext()) if cell.get("t") == "s" else value


def clear_content(cell):
    cell[:] = []
    cell.attrib.pop("t", None)


class MirrorMedia:
    """Project Media into the mirror without changing the source or recipe IDs."""

    def __init__(self, strings, counts):
        self.strings = strings
        self.counts = counts
        self.groups = {}
        self.excluded = set()

    def allow(self, url):
        if bilibili(url):
            self.counts["bilibili"] += 1
            return True
        if url:
            self.excluded.add(url)
            self.counts["media_removed"] += 1
        return False

    def index(self, sheet, targets, links):
        # Keep row positions stable so Plotter jumps keep their destinations.
        for row in sheet.iter(M + "row"):
            n = row.get("r")
            if int(n) < 5:
                continue
            cells = {c.get("r"): c for c in row.iter(M + "c")}
            if cell_text(cells.get("D" + n), self.strings) != "Media":
                continue
            pt = cell_text(cells.get("A" + n), self.strings)
            if not pt or pt in self.groups:
                raise ValueError("Check Media group in Source Index row " + n)
            slots = sorted((ref for ref in cells if address(ref)[0] >= 5), key=address)
            kept = []
            for ref in slots:
                h = links.pop(ref, None)
                if h is not None:
                    target = targets[h.get(R + "id")]
                    if self.allow(target):
                        kept.append((h, target))
                clear_content(cells[ref])
            self.groups[pt] = (n, kept)
            if len(kept) < 2:
                for ref, cell in cells.items():
                    links.pop(ref, None)
                    clear_content(cell)
            else:
                for i, (ref, (h, _)) in enumerate(zip(slots, kept), 1):
                    put_text(cells[ref], f"Bilibili {i}/{len(kept)}")
                    h.set("ref", ref)
                    links[ref] = h

    def library(self, sheet, rels, targets, links):
        for row in sheet.iter(M + "row"):
            n = row.get("r")
            if int(n) < 4:
                continue
            ref = "O" + n
            cells = {c.get("r"): c for c in row.iter(M + "c") if c.get("r") in ("A" + n, ref)}
            cell = cells.get(ref)
            label = cell_text(cell, self.strings)
            if n == "4":
                if label != "Media":
                    raise ValueError("Expected the Media heading in O4")
                continue
            pt = cell_text(cells.get("A" + n), self.strings)
            h = links.get(ref)
            if pt in self.groups:
                number, kept = self.groups.pop(pt)
                if not label.startswith("Media ×") or h is None:
                    raise ValueError("Unmatched Media count on " + pt)
                if len(kept) > 1:
                    put_text(cell, f"Media ×{len(kept)}")
                    links[ref] = link(ref, "Source Index", "E" + number)
                    continue
                if kept:
                    source, target = kept[0]
                    rid = "rBili" + n
                    if rid in targets:
                        raise ValueError("Duplicate relationship on " + pt)
                    ET.SubElement(rels, PK + "Relationship", Id=rid, Type=REL + "/hyperlink",
                                  Target=target, TargetMode="External")
                    links[ref] = ET.Element(M + "hyperlink", {"ref": ref, R + "id": rid})
                    if source.get("location"):
                        links[ref].set("location", source.get("location"))
                    put_text(cell, "Bilibili")
                    continue
            elif label.startswith("Media ×"):
                raise ValueError("Missing Media group for " + pt)
            elif h is not None and self.allow(targets.get(h.get(R + "id"), "")):
                put_text(cell, "Bilibili")
                continue
            if cell is not None:
                clear_content(cell)
            links.pop(ref, None)

    def filter(self, tab, sheet, rels):
        if tab not in (17, 18, 19, 22) and not 1 <= tab <= 15:
            return
        block = sheet.find(M + "hyperlinks")
        targets = {r.get("Id"): r.get("Target") for r in rels}
        links = {h.get("ref"): h for h in sheet.iter(M + "hyperlink")}
        if tab == 22:
            self.index(sheet, targets, links)
        elif tab in (17, 18, 19):
            self.library(sheet, rels, targets, links)
        else:
            # Results can repeat a Media URL instead of a Plotter route.
            # Only remove the link. The underlying quantity or slot is data.
            for ref, h in list(links.items()):
                if targets.get(h.get(R + "id")) in self.excluded:
                    del links[ref]
                    self.counts["media_shortcuts_removed"] += 1
        if block is not None:
            if links:
                block[:] = links.values()
            else:
                sheet.remove(block)


def link(ref, title, cell):
    if not re.fullmatch(r"[A-Z]+\d+(?::[A-Z]+\d+)?", cell):
        raise ValueError("Bad internal destination " + cell)
    return ET.Element(M + "hyperlink", ref=ref, location=f"'{title}'!{cell}")


def append_styles(parts, template):
    styles = read(parts, "xl/styles.xml")
    extra = read(template, "xl/styles.xml")
    offsets = {}
    for tag in ("fonts", "fills", "borders", "cellXfs"):
        dest = styles.find(M + tag)
        offsets[tag] = len(dest)
        for item in extra.find(M + tag):
            if tag == "cellXfs":
                for kind in ("font", "fill", "border"):
                    attr = kind + "Id"
                    item.set(attr, str(int(item.get(attr, "0")) + offsets[kind + "s"]))
            dest.append(item)
        dest.set("count", str(len(dest)))
    parts["xl/styles.xml"] = xml(styles)
    return offsets["cellXfs"]


def catalogue(template):
    draw = "xl/drawings/drawing1.xml"
    files = {r.get("Id"): internal(draw, r.get("Target")) for r in read(template, relpath(draw))}
    labels = {cell.get("r"): cell.findtext(M + "v") for cell in
              read(template, "xl/worksheets/sheet2.xml").iter(M + "c")}
    icons = {}
    for pic in read(template, draw):
        start = pic.find(XD + "from")
        row = int(start.findtext(XD + "row")) + 1
        col = int(start.findtext(XD + "col"))
        key = labels[("A" if col == 1 else "E") + str(row)]
        name = labels[("D" if col == 1 else "G") + str(row)]
        short = labels["C" + str(row)] if col == 1 else key
        image = template[files[pic.find(".//" + A + "blip").get(R + "embed")]]
        if not image.startswith(b"\x89PNG") or key in icons:
            raise ValueError("Invalid icon template")
        icons[key] = (name, short, image, pic)
    if len(icons) != 104:
        raise ValueError("Rebuild the guide with all 104 icons")
    return icons


def sources(sheet, icons):
    result = {}
    for c in sheet.iter(M + "c"):
        f = c.findtext(M + "f", "")
        if "IMAGE(" not in f:
            continue
        m = IMAGE.fullmatch(f)
        if not m:
            raise ValueError("Unknown icon source at " + c.get("r"))
        key = m[1].upper() + f"{int(m[2])+1:02d}"
        if icons[key][0] != m[3]:
            raise ValueError("Check the icon order at " + key)
        result[c.get("r")] = key
    if set(result.values()) != set(icons) or len(result) != len(icons):
        raise ValueError("Incomplete source catalogue")
    return result


class TierStyles:
    """Reuse each tier cell's original fill and borders when replacing its picture."""

    def __init__(self, styles):
        self.styles = styles
        self.cache = {}
        self.fonts = {}

    def apply(self, cell, text):
        fonts = self.styles.find(M + "fonts")
        formats = self.styles.find(M + "cellXfs")
        # Narrowest tier columns are ~36 px. Two- and three-character effect
        # names must fit even if the importer ignores shrink-to-fit.
        size = 8 if len(text) > 2 else 10
        if size not in self.fonts:
            self.fonts[size] = len(fonts)
            font = ET.SubElement(fonts, M + "font")
            ET.SubElement(font, M + "name", val="Microsoft YaHei")
            ET.SubElement(font, M + "color", rgb="FF482A19")
            ET.SubElement(font, M + "sz", val=str(size))
            fonts.set("count", str(len(fonts)))
        original = int(cell.get("s", 0))
        key = original, size
        if key not in self.cache:
            style = deepcopy(formats[original])
            style.attrib.update(fontId=str(self.fonts[size]), applyFont="1", applyAlignment="1")
            alignment = style.find(M + "alignment")
            if alignment is None:
                alignment = ET.Element(M + "alignment")
                style.insert(0, alignment)
            alignment.attrib.update(horizontal="center", vertical="center", wrapText="0", shrinkToFit="1")
            self.cache[key] = str(len(formats))
            formats.append(style)
            formats.set("count", str(len(formats)))
        cell.set("s", self.cache[key])


def replace_icons(sheet, tab, refs, icons, compact, tier_styles=None):
    # Google exports the C:D repeat symbols on Normal III as shared formulas.
    shared, places = {}, {}
    previous = None
    tier = 0
    for c in sheet.iter(M + "c"):
        formula = c.find(M + "f")
        if formula is None:
            continue
        ref = c.get("r")
        f = formula.text or ""
        match = REF.fullmatch(f)
        key = None
        if tab == 2 and ref in refs:
            key = refs[ref]
        elif match and (tab == 2 or f.startswith("'Normal III'!")):
            key = refs[match[1] + match[2]]
        si = formula.get("si")
        if key and si is not None:
            shared[si] = key
        elif not f and si in shared:
            key = shared[si]
        if not key:
            if f and not (tab in (17, 18, 19) and ref.startswith("S") and f.startswith("IF(COUNTIF(")):
                raise ValueError(f"Unexpected formula on tab {tab} at {ref}")
            continue
        # Only the six per-potion cells are interchangeable. Keep matrix axes,
        # ingredient headers, hidden effect headers and the editor untouched.
        x, y = address(ref)
        start = 6 if tab in (17, 18, 19) else 4 if tab in (3, 4) else 2
        if (tier_styles and key.startswith("E") and 2 <= tab <= 19
                and y >= 5 and start <= x < start + 6):
            tier = tier + 1 if previous == (x - 1, y, key) else 1
            previous = x, y, key
            if tier > 3:
                raise ValueError("Unexpected effect tier at " + ref)
            text = (icons[key][1], "Ⅱ", "Ⅲ")[tier - 1]
            put_text(c, text)
            tier_styles.apply(c, text)
        elif compact:
            put_text(c, icons[key][1])
        else:
            c.remove(formula)
            value = c.find(M + "v")
            if value is not None:
                c.remove(value)
            c.attrib.pop("t", None)
            places[ref] = key
    return places


def images(parts, sheet, drawing, places, icons):
    if not places:
        return
    root = read(parts, drawing)
    if len(root):
        raise ValueError("Unexpected existing drawings")
    rels = ET.Element(PK + "Relationships")
    widths = {}
    for col in sheet.iter(M + "col"):
        for k in range(int(col.get("min")), int(col.get("max")) + 1):
            widths[k] = round(float(col.get("width", "8")) * 7)
    heights = {int(r.get("r")): round(float(r.get("ht", "15")) * 4/3) for r in sheet.iter(M + "row")}
    for key in sorted(set(places.values())):
        ET.SubElement(rels, PK + "Relationship", Id="r" + key, Type=REL + "/image", Target=f"../media/{key}.png")
    for i, (ref, key) in enumerate(places.items(), 1):
        name, _, _, sample = icons[key]
        pic = deepcopy(sample)
        col, row = address(ref)
        width, height = widths.get(col, 60), heights.get(row, 20)
        size = max(1, min(30, width - 2, height - 2))
        start = pic.find(XD + "from")
        for tag, val in (("col", col - 1), ("row", row - 1),
                         ("colOff", (width - size) * 9525 // 2), ("rowOff", (height - size) * 9525 // 2)):
            start.find(XD + tag).text = str(val)
        for tag in ("cx", "cy"):
            pic.find(XD + "ext").set(tag, str(size * 9525))
        pic.find(".//" + XD + "cNvPr").attrib.update(id=str(i), name=name + " " + ref, descr=name)
        pic.find(".//" + A + "blip").set(R + "embed", "r" + key)
        root.append(pic)
    parts[drawing] = xml(root)
    parts[relpath(drawing)] = xml(rels)


def redirect(sheet, rels, names):
    by_id = {r.get("Id"): r for r in rels}
    links = sheet.find(M + "hyperlinks")
    if links is None:
        return 0
    changed = 0
    for h in list(links):
        target = by_id.get(h.get(R + "id"))
        loc = h.get("location", "")
        gid = re.fullmatch(r"gid=(\d+)(?:&range=(.+))?", loc)
        if target is not None and gid and "docs.google.com/spreadsheets/" in target.get("Target"):
            tab = int(gid[1]) - 722406320
            if tab in names:
                h.attrib = link(h.get("ref"), names[tab], gid[2] or "A1").attrib
                changed += 1
    return changed


def clean_queue(sheet, tab):
    # Retain original widths, headers and cell addresses for a future Feishu
    # adapter. Never mirror a status, ticket note, URL or editor input.
    for tag in ("conditionalFormatting", "dataValidations", "legacyDrawing",
                "tableParts", "customSheetViews", "extLst", "autoFilter"):
        for block in sheet.findall(M + tag):
            sheet.remove(block)
    for row in sheet.iter(M + "row"):
        n = int(row.get("r"))
        if n <= 5:
            continue
        for c in row:
            ref = c.get("r")
            if not ref:
                continue
            c.attrib = {k: v for k, v in c.attrib.items() if k in ("s", "r")}
            c[:] = []
            if ref == "A" + str(n):
                seq = n - 5 if tab == 20 else (n - 6) // 2 + 1
                put_text(c, f"FS-{seq:03d}" if tab == 20 or n % 2 == 0 else "Final")
    links = sheet.find(M + "hyperlinks")
    if links is not None:
        links[:] = [h for h in links if address(h.get("ref").split(":")[0])[1] <= 5]
    return ({"D1": "预留投稿区", "B2": "飞书投稿尚未开放", "B3": "本页为飞书独立队列，不含 Google 投稿。",
             "L2": "测试版不自动解析路径。"} if tab == 20 else
            {"A2": "飞书效果编辑区尚未开放", "D2": "这里预留每条投稿的效果等级。", "A3": "请勿在镜像测试期间填写。"})


def supplements(parts, template, workbook, wrels, types, offset, names, icons, balanced):
    links = [(17, "A4"), (18, "A4"), (19, "A4"), (1, "A4"), (0, "A28"), (0, "A34"),
             (23, "A66"), ("图标对照", "A1"), (17, "C4"), (0, "A44"), (17, "M4"), (23, "A71")]
    for n, title in enumerate(GUIDE_TITLES, 1):
        part = f"xl/worksheets/sheet{23+n}.xml"
        rid = "rMirror" + str(n)
        ET.SubElement(workbook.find(M + "sheets"), M + "sheet",
                      {"name": title, "sheetId": str(23+n), R + "id": rid})
        ET.SubElement(wrels, PK + "Relationship", Id=rid, Type=REL + "/worksheet", Target=part[3:])
        ET.SubElement(types, CT + "Override", PartName="/" + part,
                      ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml")
        sheet = read(template, f"xl/worksheets/sheet{n}.xml")
        if balanced:
            labels = ({"C11": "每格一级。治疗、Ⅱ、Ⅲ 连在一起表示治疗三级。下一种效果从名称重新开始。"}
                      if n == 1 else {"A2": "配方行用中文标出效果。材料、无盐单材料矩阵和投稿页保留图标。"})
        else:
            labels = {}
        if n == 1:
            labels.update(A10="配方信源", B10="查阅说明", C10="在配方库查看路线、日期和视频。")
            labels["C14"] = "Plotter 保留配方路线。中文镜像的 Media 栏仅显示哔哩哔哩链接。"
        for c in sheet.iter(M + "c"):
            c.set("s", str(offset + int(c.get("s", 0))))
            if c.get("r") in labels:
                put_text(c, labels[c.get("r")])
            elif c.get("t") == "str":
                put_text(c, c.findtext(M + "v", ""))
        if n == 1:
            block = ET.Element(M + "hyperlinks")
            for i, (tab, dest) in enumerate(links, 4):
                block.append(link(f"B{i}", names.get(tab, tab), dest))
            after = sheet.find(M + "mergeCells")
            sheet.insert(list(sheet).index(after) + 1, block)
        else:
            drawing = "xl/drawings/drawing25.xml"
            rels = ET.Element(PK + "Relationships")
            ET.SubElement(rels, PK + "Relationship", Id=sheet.find(M + "drawing").get(R + "id"),
                          Type=REL + "/drawing", Target="../drawings/drawing25.xml")
            parts[relpath(part)] = xml(rels)
            ET.SubElement(types, CT + "Override", PartName="/" + drawing,
                          ContentType="application/vnd.openxmlformats-officedocument.drawing+xml")
            parts[drawing] = xml(ET.Element(XD + "wsDr"))
            cells = {("B" if k[0] == "E" else "F") + str(3 + int(k[1:])): k for k in icons}
            images(parts, sheet, drawing, cells, icons)
        parts[part] = xml(sheet)


def adapt(parts, template, compact, stamp, balanced=False):
    if balanced and compact:
        raise ValueError("Choose one mirror layout")
    ident = "xl/workbook.xml"
    workbook = read(parts, ident)
    wrels = read(parts, relpath(ident))
    paths = {r.get("Id"): internal(ident, r.get("Target")) for r in wrels}
    # The review transport holds immutable payloads and a private sync manifest.
    # Do not copy it (or its sheet relationships) into a reader-facing mirror.
    container = workbook.find(M + 'sheets')
    for node in list(container):
        if node.get('name') == 'Mirror review':
            rid = node.get(R + 'id')
            container.remove(node)
            wrels.remove(next(r for r in wrels if r.get('Id') == rid))
    tabs = list(workbook.iter(M + "sheet"))
    actual = {s.get("name") for s in tabs}
    if len(tabs) != len(actual) or actual not in (set(TABS), set(TABS) - {MIRROR_TITLES[22]}):
        raise ValueError("The V3.11 tab list changed. Review the public allowlist first.")
    names, files = {}, {}
    for s in tabs:
        tab = TABS[s.get("name")]
        s.set("name", MIRROR_TITLES[tab])
        names[tab] = s.get("name")
        files[tab] = paths[s.get(R + "id")]
    icons = catalogue(template)
    refs = sources(read(parts, files[2]), icons)
    offset = append_styles(parts, template)
    tiers = TierStyles(read(parts, "xl/styles.xml")) if balanced else None
    strings = read(parts, "xl/sharedStrings.xml")
    originals = list(strings)
    if balanced:
        # The salt block title and its adjacent totals share the same merged
        # geometry, so replace only the exact source label.
        for text in strings.iter(M + "t"):
            if text.text == "Per potion   ·   One icon per tier":
                text.text = "每瓶效果   ·   每格一级"
    strings[:] = []
    indices, counts = {}, Counter()
    media = MirrorMedia(originals, counts)
    # Process the source groups before their library cells and result shortcuts.
    first = (22, 17, 18, 19) if 22 in files else (17, 18, 19)
    for tab in (*first, *(k for k in files if k not in first)):
        part = files[tab]
        sheet = read(parts, part)
        rels = read(parts, relpath(part))
        media.filter(tab, sheet, rels)
        labels = {}
        if tab in (20, 21):
            labels = clean_queue(sheet, tab)
        if tab == 0:
            labels = {"A1": "炼金术士大典    ·    V3.11    /    " + stamp,
                      "A2": "镜像指南    ›", "C2": "图标对照    ›",
                      "E2": "第 7 行进入三类配方库，第 29–34 行选择优化条件。可用 PT 编号查找配方。",
                      "E25": "效果编辑区（预留）", "G26": "投稿区（预留）",
                      "A26": "镜像测试版。配方为导入时的快照，外部信源仍在原网站。",
                      "A35": "投稿说明", "C35": "投稿统一由 Google 端审核。当前飞书版仅供查阅，未启用投稿。"}
        if tab == 23:
            labels = {"A1": "The Alchemist’s Tome    /    原版使用说明", "E2": "原版投稿",
                      "B38": "M opens Plotter. N shows the recipe date. O opens a Bilibili video if available.",
                      "B67": "A single link opens directly. A blank Media cell means no Bilibili link is listed in this mirror.",
                      "B69": "Check the recipe name, base and challenge marks before comparing routes."}
        if tab in (17, 18, 19):
            labels["L2"] = "M opens Plotter. O opens Bilibili.\nN shows the recipe date.\nReport a mismatch on the PT ID in A."
        if balanced:
            if tab == 0:
                labels["A1"] = "炼金术士大典    ·    V3.11  轻图版    /    " + stamp
            elif tab in (17, 18, 19):
                labels.update(F3="每格一级，Ⅱ 和 Ⅲ 延续左侧效果", F4="效果   ·   每格一级",
                              CL2="数字表示该效果的等级。左侧显示不全时，请在这里查看完整配方。")
            elif 2 <= tab <= 15 and tab not in (3, 4):
                labels["B4"] = "每格一级   ·   展开 H 查看详情"
                if tab <= 9:
                    labels["H2"] = "每格一级。展开 M 查看材料用量。"
            elif tab == 23:
                labels["B37"] = "每格一级。治疗、Ⅱ、Ⅲ 连在一起表示治疗三级。L 为基底。展开 CL–DZ 查看全部效果等级。"
                labels["B111"] = "效果区每格一级。I 为基底，J 为材料当量，K 为金币，L 为配方编号，N 起为各材料用量。"
        for c in sheet.iter(M + "c"):
            if c.get("r") in labels:
                put_text(c, labels[c.get("r")])
            if c.get("t") == "s":
                v = c.find(M + "v")
                index = int(v.text)
                if index not in indices:
                    indices[index] = len(indices)
                    strings.append(originals[index])
                v.text = str(indices[index])
                counts["strings"] += 1
        places = replace_icons(sheet, tab, refs, icons, compact, tiers)
        counts["redirects"] += redirect(sheet, rels, names)
        if tab == 0:
            for h in sheet.iter(M + "hyperlink"):
                ref = h.get("ref")
                if ref in ("A2", "C2", "A35"):
                    dest = {"A2": "镜像指南", "C2": "图标对照", "A35": "镜像指南"}[ref]
                    h.attrib = link(ref, dest, "B15" if ref == "A35" else "A1").attrib
        keep = {e.get(R + "id") for e in sheet.iter() if e.get(R + "id")}
        rels[:] = [r for r in rels if r.get("Id") in keep or
                   (tab not in (20, 21) and r.get("Type").endswith("/comments"))]
        for r in rels:
            if r.get("Type") == REL + "/drawing":
                images(parts, sheet, internal(part, r.get("Target")), places, icons)
                counts["pictures"] += len(places)
        parts[part], parts[relpath(part)] = xml(sheet), xml(rels)
    if media.groups:
        raise ValueError("Source Index contains unmatched Media groups")
    strings.attrib.update(count=str(counts["strings"]), uniqueCount=str(len(indices)))
    parts["xl/sharedStrings.xml"] = xml(strings)
    types = read(parts, "[Content_Types].xml")
    if not any(t.get("Extension") == "png" for t in types):
        types.insert(0, ET.Element(CT + "Default", Extension="png", ContentType="image/png"))
    for key, (_, _, png, _) in icons.items():
        parts["xl/media/" + key + ".png"] = png
    if tiers:
        parts["xl/styles.xml"] = xml(tiers.styles)
    supplements(parts, template, workbook, wrels, types, offset, names, icons, balanced)
    parts[ident], parts[relpath(ident)] = xml(workbook), xml(wrels)
    # Copy only reachable parts. In particular this discards the old queue
    # comments, VML shapes, Excel table and unused URLs.
    keep = {"[Content_Types].xml"}
    def visit(part):
        if part in keep:
            return
        keep.add(part)
        path = relpath(part)
        if path in parts:
            keep.add(path)
            for rel in read(parts, path):
                if rel.get("TargetMode") == "External":
                    if rel.get("Type") != REL + "/hyperlink" or not rel.get("Target").startswith(("https://", "http://")):
                        raise ValueError("Unexpected external dependency")
                else:
                    visit(internal(part, rel.get("Target")))
    visit("")
    keep.remove("")
    if not set(files.values()).issubset(keep) or len(keep) < 104:
        raise ValueError("Incomplete relationship graph")
    types[:] = [x for x in types if x.get("PartName") is None or x.get("PartName").lstrip("/") in keep]
    parts["[Content_Types].xml"] = xml(types)
    return {p: parts[p] for p in sorted(keep)}, counts


def build(source, guide, target, compact=False, stamp=None, *, balanced=False, native_navigation=False,
          zh_import=False):
    if target.resolve() in {source.resolve(), guide.resolve()}:
        raise ValueError("Use a separate destination")
    stamp = stamp or datetime.fromtimestamp(source.stat().st_mtime).date().isoformat()
    data, counts = adapt(load(source), load(guide), compact, stamp, balanced)
    if zh_import:
        if compact or balanced or native_navigation:
            raise ValueError("Chinese import uses full images and includes native navigation")
        from .feishu_import_zh import localize
        counts.update(localize(data))
        if counts.pop("pictures") != counts["references"]:
            raise ValueError("Not all icons were converted")
    elif native_navigation:
        from .feishu_copy_zh import prepare_navigation
        counts['native_navigation'] = prepare_navigation(data)
    target.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(target, "x", compression=ZIP_DEFLATED) as out:
        for path, body in data.items():
            out.writestr(path, body)
    print(target, dict(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--guide", type=Path, default=Path("build/mirror/guide.xlsx"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--compact", action="store_true", help="Use text symbols outside the icon key")
    mode.add_argument("--balanced", action="store_true",
                      help="Keep picture headers and matrix axes, use text for repeated potion tiers")
    parser.add_argument("--native-navigation", action="store_true",
                        help="Translate internal navigation captions before import (python -m tools.build_mirror)")
    mode.add_argument("--zh-import", action="store_true",
                      help="Prepare a full Chinese snapshot with offline navigation and inactive forms")
    args = parser.parse_args()
    if (args.native_navigation or args.zh_import) and not __package__:
        parser.error("For Chinese navigation run python -m tools.build_mirror")
    build(args.source, args.guide, args.target, args.compact, balanced=args.balanced,
          native_navigation=args.native_navigation, zh_import=args.zh_import)
