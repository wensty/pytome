"""Build a Chinese Base projection from the same export and stable PT rows as Sheets."""
from collections import defaultdict
import json
import math
from pathlib import Path
import re
import time
from urllib.parse import quote, urlsplit

from . import build_mirror as xml
from .feishu_trial import require

LIB, RESULTS, MATRIX = "配方库", "结果目录", "无盐单材料"
KEYS = {LIB: "配方编号", RESULTS: "位置", MATRIX: "组合"}
REF = "配方详情"
CATEGORIES = {17: "单效果", 18: "传奇", 19: "自定义"}
FLAGS = dict(zip(("相同用料", "材料差异", "盐量差异", "精细搅拌"),
                 ("#B79BD4", "#94B979", "#7EB5D5", "#EB8F41")))
CHALLENGES = ("材料数量", "材料种类", "加热", "加基底", "研磨", "用盐", "搅拌", "额外标记")
TIERS = ("", "I", "II", "III")
PT = re.compile(r"PT-[0-9]{5,10}")
LANG = json.loads((Path(__file__).resolve().parents[1] / "src/pytome/data/locale/zh_cn.json").read_text("utf8"))
ITEMS = {**LANG["ingredients"], **LANG["salts"]}
MATERIALS = list(ITEMS.values())
EFFECTS = list(LANG["effects"].values())
STAGES = {**LANG["salts"], "Albedo": "白化", "Citrinitas": "黄化", "Nigredo": "黑化",
          "Rubedo": "赤化", "Philosopher Stone": "贤者之石"}


def text(cell):
    return cell.get("text", "") if isinstance(cell, dict) else cell or ""


def link(cell, video=False):
    if not isinstance(cell, dict) or not cell.get("link"):
        return None
    url = cell["link"]
    u = urlsplit(url)
    require(u.scheme == "https" and (xml.bilibili(url) if video else
            u.hostname in ("potionous.app", "beta.potionous.app")), "Unexpected catalogue URL")
    return {"link": url, "text": "哔哩哔哩" if video else
            "测试版路线" if u.hostname.startswith("beta.") else "打开路线"}


def pretty(labels, amounts):
    return "、".join(f"{k} × {n}" for k, n in zip(labels, amounts, strict=True) if n)


def column(j):
    return (column((j - 1) // 26) if j > 26 else "") + chr(65 + (j - 1) % 26)


class Layout:
    """Read labels and notes which are not value writes in the Sheets manifest."""

    def __init__(self):
        self.matrix = {}
        self.batches = {}
        self.slots = {}
        self.notes = defaultdict(list)

    def collect(self, role, sheet, strings, parts, path):
        if role not in (1, 3, 4, *CATEGORIES):
            return
        by_row = {}
        start = None
        for row in sheet.iter(xml.M + "row"):
            n = int(row.get("r"))
            if role in CATEGORIES and n < 3:
                continue
            if role in CATEGORIES and n >= 5:
                first = next(iter(row), None)
                if first is not None and first.get("r") == f"A{n}":
                    by_row[n] = xml.cell_text(first, strings)
                continue
            cells = {xml.address(c.get("r"))[0]: c for c in row}
            def at(j):
                return xml.cell_text(cells[j], strings) if j in cells else ""
            if role in CATEGORIES and n == 3:
                start = 28 if at(28) == "Windbloom" else 27
                labels = [*ITEMS, *LANG["effects"]]
                require([at(i) for i in range(start, start + len(labels))] == labels,
                        "Unexpected library column order")
            if role == 1:
                if n == 3:
                    require([at(i) for i in range(6, 64)] == list(LANG["ingredients"]), "Matrix columns")
                if n >= 5 and at(1) in LANG["bases"]:
                    self.matrix[n] = LANG["bases"][at(1)], LANG["effects"][at(2)]
            if role in (3, 4):
                if n == 10:
                    indices = {}
                    for j, c in cells.items():
                        if j < 13:
                            continue
                        f = c.findtext(xml.M + "f", "")
                        if f:
                            pos = re.fullmatch(r"'Normal III'!\$([A-Z]+)\$4", f)
                            require(pos, "Unexpected batch heading")
                            idx = xml.address(pos[1] + "4")[0] - 14
                            require(0 <= idx < len(MATERIALS), "Unexpected material index")
                            indices[j] = MATERIALS[idx]
                    require(indices and len(set(indices.values())) == len(indices), "Invalid batch layout")
                    self.batches[role] = indices
                if n > 10 and PT.fullmatch(at(12)):
                    self.slots[role, n] = f"{STAGES[at(1)]} · {STAGES[at(3)]} {int(float(at(2)))}"
        require(role not in CATEGORIES or start is not None, "Missing recipe column headings")
        if role in (3, 4) or xml.relpath(path) not in parts:
            return
        for rel in xml.read(parts, xml.relpath(path)):
            if not rel.get("Type").endswith("/comments"):
                continue
            for note in xml.read(parts, xml.internal(path, rel.get("Target"))).iter(xml.M + "comment"):
                j, n = xml.address(note.get("ref"))
                if n < 5:
                    continue
                body = "".join(note.itertext()).strip()
                if role == 1:
                    self.notes[n, j].append(body)
                elif by_row.get(n):
                    title = {1: "配方编号", 2: "配方名称", start-14: "Plotter"}.get(j)
                    if start <= j < start + 104:
                        title = (MATERIALS + EFFECTS)[j - start]
                    self.notes[by_row[n]].append(f"【{title}】{body}")


def projection(records, state, names, layout):
    """Construct logical references. Only the writer resolves PTs to opaque IDs."""
    out = {table: {} for table in KEYS}
    lookup = defaultdict(list)
    def put(table, data):
        key = data[KEYS[table]]
        require(key and key not in out[table], "Duplicate catalogue key")
        out[table][key] = {k: v for k, v in data.items() if v not in (None, "", [])}
    for pt, (role, _, v, colors) in records.items():
        if role not in CATEGORIES:
            continue
        require(PT.fullmatch(pt) and v[1] == pt and state[pt][0] == role, "Invalid library identity")
        amounts = [v[j] for j in range(27, 90)]
        tiers = [v[j] for j in range(90, 131)]
        require(all(n is None or (type(n) is int and n >= 0) for n in amounts + tiers)
                and all((n or 0) < 4 for n in tiers) and any(tiers), "Invalid recipe values")
        effect = "、".join(k + " " + TIERS[n] for k, n in zip(EFFECTS, tiers, strict=True) if n)
        require(len(colors) in (3, 4), "Missing comparisons")
        active = {}
        for (field, color), current in zip(FLAGS.items(), colors):
            require(current.upper() in (color, "#F5E4C4"), "Unexpected comparison color")
            if current.upper() == color:
                active[field] = "是"
        data = {"配方编号": pt, "名称": v[2], "类别": CATEGORIES[role], "基底": v[12],
                "效果与等级": effect, "材料": pretty(MATERIALS[:58], amounts[:58]),
                "用盐明细": pretty(MATERIALS[58:], amounts[58:]) or "无盐",
                "Plotter": link(v[13]), "视频": link(v[15], True),
                "记录日期": int((v[14] - 25569) * 86400000 - 28800000) if v[14] else None,
                "金币": v[16], "材料当量": v[17], "集中度": v[18], **active,
                "原表备注": "\n".join(layout.notes.get(pt, [])),
                "原表位置": names[role] + " A" + str(state[pt][1]),
                "搅拌提示": "这个配方的指令精度极高，建议微调以降低复现难度。" if "精细搅拌" in active else None}
        data.update({k: v[i] for i, k in enumerate(CHALLENGES, 19)})
        data.update(zip(MATERIALS + EFFECTS, amounts + tiers, strict=True))
        put(LIB, data)
        if role == 17 and not any(amounts[58:]) and sum(bool(n) for n in amounts[:58]) == 1:
            ing, qty = next((k, data[k]) for k in MATERIALS[:58] if data[k])
            for e in EFFECTS:
                if data[e]:
                    lookup[v[12], e, ing, qty, data[e], (data["Plotter"] or {}).get("link")].append(pt)
    for role, n, v, _ in records.values():
        if 2 <= role <= 15 and isinstance(v.get(12), dict) and v[12].get("jump"):
            pt = v[12]["jump"]
            ss = role in (3, 4)
            base = v[11 if ss else 9]
            require(pt in out[LIB] and out[LIB][pt]["基底"] == base, "Unresolved result")
            if ss:
                slot = layout.slots[role, n]
                cols = layout.batches[role]
                require(all(not val or j in cols for j, val in v.items() if j >= 13), "Batch columns")
            else:
                slot = text(v[1])
                cols = dict(enumerate(MATERIALS, 14))
            used = [v[j] for j in cols]
            require(all(a is None or type(a) in (int, float) for a in used), "Invalid result quantities")
            put(RESULTS, {"位置": names[role] + " · " + slot, REF: [pt], "页面": names[role],
                          "槽位": slot, "效果与等级": text(v[10 if ss else 8]), "基底": base,
                          "计量": "整批" if ss else "每瓶", "用量": pretty(cols.values(), used),
                          "材料当量": None if ss else v[10], "金币": None if ss else v[11],
                          "原表位置": f"L{n}"})
        if role != 1 or n not in layout.matrix:
            continue
        base, effect = layout.matrix[n]
        for j, ing in enumerate(MATERIALS[:58], 6):
            note = "\n".join(layout.notes.get((n, j), []))
            cell = v[j]
            if not cell and not note:
                continue
            url = link(cell)
            pts, qty, grade = [], None, None
            if cell:
                label = text(cell).split()
                require(len(label) == 2 and label[1] in TIERS[1:], "Invalid matrix grade")
                qty, grade = int(label[0]), label[1]
                pts = lookup[base, effect, ing, qty, TIERS.index(grade), (url or {}).get("link")]
                require(pts, "Missing matrix PT")
            put(MATRIX, {"组合": " · ".join((base, effect, ing)), REF: pts, "基底": base,
                         "效果": effect, "素材": ing, "数量": qty, "等级": grade, "Plotter": url,
                         "原表备注": note, "原表位置": column(j) + str(n),
                         "关联说明": "多个候选" if len(pts) > 1 else None if pts else "空格备注"})
    require(all(out.values()) and set(layout.batches) == {3, 4} and layout.matrix,
            "Empty or incomplete catalogue")
    return out


def schema():
    number = {"记录日期": 5, "金币": 2, "材料当量": 2, "集中度": 2, "Plotter": 15, "视频": 15}
    return {
        LIB: {**dict.fromkeys(("配方编号", "名称", "效果与等级", "材料", "用盐明细", "原表备注",
                              "原表位置", "搅拌提示", CHALLENGES[-1]), 1), **number,
              **dict.fromkeys(("类别", "基底", *FLAGS, *CHALLENGES[:-1]), 3),
              **dict.fromkeys(MATERIALS + EFFECTS, 2)},
        RESULTS: {"位置": 1, REF: 18, "页面": 3, "槽位": 1, "效果与等级": 1, "基底": 3,
                  "计量": 3, "用量": 1, "材料当量": 2, "金币": 2, "原表位置": 1},
        MATRIX: {"组合": 1, REF: 18, "基底": 3, "效果": 3, "素材": 3, "数量": 2,
                 "等级": 3, "Plotter": 15, "原表备注": 1, "原表位置": 1, "关联说明": 1}}


def scalar(value):
    if isinstance(value, list) and all(isinstance(v, dict) and "text" in v for v in value):
        return "".join(v["text"] for v in value)
    return value


def references(value):
    if not value:
        return []
    if isinstance(value, list):
        return [r for element in value for r in references(element)]
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        for k in ("record_ids", "link_record_ids", "record_id", "id"):
            if k in value:
                return references(value[k])
        if value.get("table_id") and value.get("type") in ("link", "text") and value.get("text_arr") == []:
            return []
    raise ValueError("Unexpected reference data")


def equal(kind, old, value):
    if kind == 18:
        return sorted(references(old)) == sorted(value or [])
    if value is None:
        return old in (None, [], "")
    if kind == 15:
        if isinstance(old, list) and len(old) == 1:
            old = old[0]
        return isinstance(old, dict) and all(old.get(k) == value[k] for k in ("text", "link"))
    if kind == 2:
        return old not in ("", None) and math.isclose(float(old), value, abs_tol=1e-11, rel_tol=1e-12)
    return scalar(old) == value


class BaseClient:
    """Only records in the three preconfigured tables are writable."""

    def __init__(self, api, config):
        from . import feishu_check as check
        kind, node = check.target(config["url"])
        self.api = api
        self.ids = config["tables"]
        require(kind == "wiki" and set(self.ids) == set(KEYS) and len(set(self.ids.values())) == 3 and
                all(re.fullmatch(r"tbl[A-Za-z0-9]+", tid) for tid in self.ids.values()), "Base target")
        info = self.get("/wiki/v2/spaces/get_node?token=" + node)["node"]
        require(info["obj_type"] == "bitable" and check.TOKEN.fullmatch(info["obj_token"]), "Wrong Base")
        self.root = "/bitable/v1/apps/" + info["obj_token"] + "/tables"
        listing = self.get(self.root + "?page_size=100")
        titles = {t["table_id"]: t["name"] for t in listing["items"]}
        require(all(titles.get(tid) == name for name, tid in self.ids.items()), "Base identity changed")

    def get(self, path):
        from .feishu_check import ProbeError
        for retry in range(4):
            try:
                return self.api._read("Read catalogue", path, auth=self.api._auth)["data"]
            except ProbeError as e:
                if retry == 3 or (e.code and not e.throttled and str(e.code) not in ("1254607", "1254290")):
                    raise
                time.sleep(max(2 ** retry, min(30, e.retry_after or 0)))

    def pages(self, table, resource):
        require(resource in ("records", "fields"), "Catalogue read scope")
        url = self.root + "/" + self.ids[table] + "/" + resource + "?page_size=100"
        path = url
        visited = set()
        while True:
            time.sleep(0.22)
            data = self.get(path)
            yield from data.get("items") or []
            if not data.get("has_more"):
                return
            token = data["page_token"]
            require(token and token not in visited and len(visited) < 250, "Catalogue page loop")
            visited.add(token)
            path = url + "&page_token=" + quote(token, safe="")

    def write(self, table, create, rows):
        from . import feishu_check as check
        endpoint = "batch_create" if create else "batch_update"
        path = self.root + "/" + self.ids[table] + "/records/" + endpoint
        body = json.dumps({"records": rows}, ensure_ascii=False).encode()
        require(0 < len(rows) <= 100 and len(body) <= 1500000, "Catalogue batch limit")
        auth = {"Authorization": "Bearer " + self.api._auth, "Content-Type": "application/json"}
        # A lost response to a create is ambiguous. Re-read by business key on the next run.
        res = check._send("Publish catalogue", path, auth, body, self.api._direct, method="POST")
        require(len(res["data"]["records"]) == len(rows), "Short catalogue write")


class Catalogue:
    """Validate the whole plan before writing. Rebuild the plan after an interrupted run."""

    def __init__(self, client, desired):
        self.client = client
        self.kinds = schema()
        # Retired slots are represented only in this plan, not in the caller's snapshot.
        self.desired = desired = {table: dict(rows) for table, rows in desired.items()}
        self.live = {}
        self.pending = {}
        require(set(desired) == set(KEYS) and all(desired.values()), "Incomplete catalogue")
        for table, primary in KEYS.items():
            fields = list(client.pages(table, "fields"))
            kinds = {f["field_name"]: f["type"] for f in fields}
            require(kinds == self.kinds[table] and fields[0]["field_name"] == primary, "Catalogue schema")
            if table != LIB:
                prop = next(f["property"] for f in fields if f["field_name"] == REF)
                require(prop["table_id"] == client.ids[LIB] and bool(prop.get("multiple")) == (table == MATRIX),
                        "Wrong relation")
            self.live[table] = self.read(table)
        require(not (self.live[LIB].keys() - desired[LIB].keys()), "Review missing PT")
        for table, primary in KEYS.items():
            require(all(r.get(primary) == k and r.keys() <= self.kinds[table].keys()
                        for k, r in desired[table].items()), "Invalid source fields")
            for row in desired[table].values():
                linked = row.get(REF, [])
                require((table != RESULTS or len(linked) == 1) and len(linked) == len(set(linked)) and
                        all(pt in desired[LIB] for pt in linked), "Unknown or ambiguous target")
        # Retired positions stay reusable. Never remove a record, threaded comment or historical note.
        for table in (RESULTS, MATRIX):
            for key in self.live[table].keys() - desired[table].keys():
                old = self.live[table][key]["fields"]
                keep = ("页面", "槽位", "计量") if table == RESULTS else ("基底", "效果", "素材", "原表备注")
                desired[table][key] = {KEYS[table]: key, **{k: scalar(old[k]) for k in keep if old.get(k)}}
                if table == MATRIX:
                    desired[table][key]["关联说明"] = "空格备注" if old.get("原表备注") else "当前空缺"
        for table in KEYS:
            self.pending[table] = self.diff(table, preview=True)
        require(sum(map(len, self.pending.values())) <= 400, "Review unusually large catalogue change")

    def read(self, table):
        rows = {}
        for row in self.client.pages(table, "records"):
            key = scalar(row["fields"].get(KEYS[table]))
            require(isinstance(key, str) and key and key not in rows and
                    re.fullmatch(r"rec[A-Za-z0-9]+", row["record_id"]), "Duplicate or invalid catalogue identity")
            rows[key] = row
        return rows

    def diff(self, table, preview=False):
        changes = []
        for key, item in self.desired[table].items():
            data = dict(item)
            if REF in data:
                linked = []
                for pt in data[REF]:
                    row = self.live[LIB].get(pt)
                    require(row or preview, "Target not confirmed")
                    linked.append(row["record_id"] if row else "pending-" + pt)
                data[REF] = linked
            previous = self.live[table].get(key)
            if previous is None:
                changes.append({"fields": data})
                continue
            old = previous["fields"]
            patch = {}
            for k, kind in self.kinds[table].items():
                if k == "原表备注" and k not in data:
                    continue
                if not equal(kind, old.get(k), data.get(k)):
                    patch[k] = data.get(k)
            if patch:
                changes.append({"record_id": previous["record_id"], "fields": patch})
        return changes

    def apply(self):
        for table in KEYS:
            if not self.pending[table]:
                continue
            before = self.live[table]
            changes = self.diff(table)
            require(len(changes) == len(self.pending[table]), "Catalogue plan changed")
            for create in (True, False):
                batch = [r for r in changes if ("record_id" not in r) == create]
                for i in range(0, len(batch), 100):
                    self.client.write(table, create, batch[i:i+100])
            self.live[table] = self.read(table)
            require(self.live[table].keys() == self.desired[table].keys() and
                    all(self.live[table][k]["record_id"] == r["record_id"] for k, r in before.items())
                    and not self.diff(table), "Catalogue readback mismatch")

    def stats(self):
        return dict(catalogueRecipes=len(self.pending[LIB]), catalogueResults=len(self.pending[RESULTS]),
                    catalogueMatrix=len(self.pending[MATRIX]))
