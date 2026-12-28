"""Export the public reference tables of Tome V3.1. No server or API credentials required."""

import hashlib
import json
import re
import shutil
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from openpyxl import load_workbook

from pytome.effects import Compatibility, Effects
from pytome.ingredients import Ingredients, Salts

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "src/pytome/data"
SOURCE = DATA / "tome.xlsx"
WEB = ROOT / "web"
SITE = ROOT / "build/site"


def key(name):
    return re.sub("[^a-z0-9]", "", name.lower())


def text(value):
    # New paragraphs carry meaning, including stage directions in merchant dialogue.
    lines = []
    for line in re.split(r"\n\s*\n", str(value)):
        line = re.sub(r"\s+", " ", line).strip()
        line = re.sub(r"([.!?])(?=[A-Z][a-z])", r"\1 ", line)
        if line and (not lines or line != lines[-1]):
            lines.append(line)
    return "\n\n".join(lines)


def dialogue(raw):
    """Keep two slightly different transcriptions as variants, collapse identical copies."""
    start = raw.find(raw[:16], 1)
    if start > 0 and abs(2 * start - len(raw)) < 20:
        first, second = text(raw[:start]), text(raw[start:])
        return first, second if first != second else ""
    return text(raw), ""


def requests(sheet, merchant=False):
    lookup = {key(e.name): e.value for e in Effects}
    lookup["inivisibility"] = Effects.Invisibility.value
    records = []
    for row in sheet.iter_rows(min_row=2, values_only=True):
        name, message, effects = row[:3]
        if not name:
            continue
        parts = re.findall(r"\(([^)]+)\)|([^(),]+)", effects)
        ids = [lookup[key(a or b)] for a, b in parts if key(a or b)]
        if not ids or (merchant and not message):
            raise ValueError(f"Incomplete request: {name}")
        entry = {"name": name, "effects": ids}
        if merchant:
            vendor, number = name.split("Quest_")
            entry["group"] = {"CrystalResearcher": "Crystalmancer", "Archdruid": "Arch Druid"}.get(
                vendor, re.sub(r"(?<!^)([A-Z])", r" \1", vendor))
            entry["number"] = int(number)
            entry["text"], entry["alternate"] = dialogue(message)
        else:
            story = re.match(r"^(.+)_\d+_", name)
            entry.update(group=story[1] if story else "", karma=row[3], text=text(message or ""))
        records.append(entry)
    return records


def merchants(sheet):
    rows = list(sheet.values)
    stock = []
    names = {key(i.ingredient_name): i.value for i in Ingredients}
    names["goblinmushroom"] = names["goblinshroom"]
    for col, cell in enumerate(rows[2]):
        if not cell:
            continue
        name, hour = re.fullmatch(r"(.+) \((.+)\)", cell).groups()
        width = 5 if rows[3][col + 1] == "ItemName" else 4
        for row in rows[4:]:
            item, *label, closeness, chapter, price = row[col:col + width]
            if not item or price is None:
                continue
            stock.append(dict(vendor=name, hour=hour, item=item, label=label[0] if label else "",
                              closeness=closeness, chapter=chapter, price=price,
                              ingredient=names.get(key(item.removesuffix(" Seed")))))
    return stock


def chapters(sheet):
    rows = list(sheet.values)
    parts = {}
    for col in (0, 3):
        for row in rows:
            desc, xp = row[col:col + 2]
            if not desc:
                continue
            if desc.startswith("Chapter "):
                tasks = parts[desc.split()[1]] = []
            elif desc != "Description":
                # Two entries have no XP in V3.1. Leave them null.
                tasks.append([text(desc), xp])
    return {n: parts[n] for n in "I II III IV V VI VII VIII IX X".split()}


def header_images(archive, sheet, row):
    xml = ET.fromstring(archive.read(f"xl/drawings/drawing{sheet}.xml"))
    return {int(p.findtext("{*}from/{*}col")): p.find(".//{*}cNvPr").get("name") for p in xml
            if p.findtext("{*}from/{*}row") == str(row - 1)}


def element_tables(sheet, archive, effects, items):
    # Boombloom and Lust Mushroom are transposed between the two tables.
    dump = header_images(archive, 2, 2)
    headers = {image: col for col, image in header_images(archive, 9, 1).items()}
    rows = list(sheet.rows)
    elements = [{"name": r[0].value, "color": "#" + r[0].fill.fgColor.rgb[-6:]} for r in rows[2:10]]
    for i in range(58):
        col = headers[dump[i + 19]]
        for field, start in (("normal", 2), ("short", 11)):
            items[i][field] = [r[col].value for r in rows[start:start + 8]]
    for row in rows[29:70]:
        name, main, raw = (c.value for c in row[:3])
        weights = dict(p.strip().split("=") for p in raw.split(";") if p.strip())
        effect = effects[Effects[name].value]
        effect["element"] = main
        effect["weights"] = [float(weights[el["name"]]) for el in elements]
    return elements


def export():
    workbook = load_workbook(SOURCE, read_only=True, data_only=True)
    try:
        main = list(workbook["Main Page"].iter_rows(max_row=13, values_only=True))
        gold = [*main[1][4:32], *main[3][4:32], main[3][0], main[3][2], *main[12][19:28:2]]
        items = [{"name": name, "price": price} for name, price in zip(
            [i.ingredient_name for i in Ingredients] + [s.salt_name for s in Salts], gold, strict=True)]
        effects = [dict(name=e.effect_name, group=e.effect_type.name, price=e.base_price) for e in Effects]
        with ZipFile(SOURCE) as archive:
            elements = element_tables(workbook["Elemental Potential of Ingredie"], archive, effects, items)
        return dict(effects=effects, items=items, elements=elements, compatibility=Compatibility,
                    customers=requests(workbook["Customer Requests"]),
                    quests=requests(workbook["Merchant Requests"], True),
                    stock=merchants(workbook["Merchant Items"]),
                    chapters=chapters(workbook["The Alchemists Path"]))
    finally:
        workbook.close()


def build(output=SITE):
    data = export()
    output.mkdir(parents=True, exist_ok=True)
    for name in ("style.css", "app.js", "logic.js", "mark.svg"):
        shutil.copyfile(WEB / name, output / name)
    icons = output / "icons"
    icons.mkdir(exist_ok=True)
    for table, prefix in (("effects", "e"), ("items", "i")):
        for index, item in enumerate(data[table]):
            folder = "effects" if table == "effects" else "ingredients" if index < 58 else "salts"
            shutil.copyfile(DATA / "icons" / folder / (item["name"] + ".png"), icons / f"{prefix}{index}.png")
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    (output / "data.js").write_text("globalThis.TOME=" + payload + ";\n", encoding="utf-8")
    # Ensure an updated translation or data file is not mixed with the previous build.
    html = (WEB / "index.html").read_text(encoding="utf-8")
    for name in ("style.css", "data.js", "logic.js", "app.js", "mark.svg"):
        version = hashlib.sha256((output / name).read_bytes()).hexdigest()[:12]
        html = html.replace(f'"{name}"', f'"{name}?v={version}"')
    (output / "index.html").write_text(html, encoding="utf-8")
    print({k: len(v) for k, v in data.items()})


if __name__ == "__main__":
    build()
