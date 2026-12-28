"""Optionally refresh the V3.1 reference tables. This is separate from the Pages build."""

import argparse
import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from openpyxl import load_workbook

from pytome.effects import Compatibility, Effects
from pytome.ingredients import Ingredients, Salts

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "src/pytome/data"
SOURCE = DATA / "tome.xlsx"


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
    # Match the eight elemental groups to the Main Page price headers.
    # Boombloom and Lust Mushroom are transposed on the element sheet.
    main = [header_images(archive, 1, row) for row in (1, 3)]
    headers = {image: col for col, image in header_images(archive, 9, 1).items()}
    columns = [headers[row[i]] for row in main for i in range(4, 32)]
    if sorted(columns) != list(range(1, 57)):
        raise ValueError("Check the V3.1 ingredient headers before refreshing the site data")
    # Rainbow Cap and Fable Bismuth use different artwork on Main Page.
    columns.extend((57, 58))
    rows = list(sheet.rows)
    elements = [{"name": r[0].value, "color": "#" + r[0].fill.fgColor.rgb[-6:]} for r in rows[2:10]]
    for i, col in enumerate(columns):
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


def write_tables(directory):
    data = export()
    directory.mkdir(parents=True, exist_ok=True)
    for name, rows in data.items():
        if isinstance(rows, list):
            # One row per line keeps reviews of individual records small.
            lines = [json.dumps(row, ensure_ascii=False, allow_nan=False) for row in rows]
            content = "[\n  " + ",\n  ".join(lines) + "\n]"
        else:
            content = json.dumps(rows, ensure_ascii=False, allow_nan=False, indent=2)
        (directory / f"{name}.json").write_text(content + "\n", encoding="utf-8")
    print(f"Wrote {len(data)} reference tables to {directory}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "build/site-data")
    write_tables(parser.parse_args().output_dir)
