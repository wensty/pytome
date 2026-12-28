"""Build GitHub Pages from the reviewed public reference data using only the standard library."""

import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
ICONS = ROOT / "src/pytome/data/icons"
SITE = ROOT / "build/site"
TABLES = ("effects", "items", "elements", "compatibility", "customers", "quests", "stock", "chapters")


def load_data():
    return {name: json.loads((WEB / "data" / f"{name}.json").read_text(encoding="utf-8")) for name in TABLES}


def build(output=SITE):
    data = load_data()
    output.mkdir(parents=True, exist_ok=True)
    for name in ("style.css", "app.js", "logic.js", "mark.svg"):
        shutil.copyfile(WEB / name, output / name)
    icons = output / "icons"
    icons.mkdir(exist_ok=True)
    for table, prefix in (("effects", "e"), ("items", "i")):
        for index, item in enumerate(data[table]):
            folder = "effects" if table == "effects" else "ingredients" if index < 58 else "salts"
            shutil.copyfile(ICONS / folder / (item["name"] + ".png"), icons / f"{prefix}{index}.png")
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
