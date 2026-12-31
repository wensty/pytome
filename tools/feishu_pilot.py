"""Feishu mirror pilot. Treat document events as hints, never as approvals."""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re

from src.pytome.ingredients import Ingredients, Salts
from src.pytome.plotter_routes import read_route
from .feishu_trial import inventory, protect, require
from .feishu_labels import canonical, display, header as matches_header


ITEMS = tuple(i.ingredient_name for i in Ingredients) + tuple(s.salt_name for s in Salts)
OPEN = ("", "Pending", "Needs edits")
LOCAL = timezone(timedelta(hours=8))


def column(n):
    text = ""
    while n:
        n, d = divmod(n - 1, 26)
        text = chr(65 + d) + text
    return text


def route_inputs(url):
    """Only return values for whitelisted cells. Never open a submitted URL."""
    if not isinstance(url, str):
        return {}
    decoded = read_route(url.strip())
    if not decoded:
        return {}
    base, steps = decoded
    if len(steps) > 10000 or base.lower() not in ("", "water", "oil", "wine"):
        return {}
    quantities = {}
    for step in steps:
        action = step["type"]
        if action == "add-ingredient":
            name = step.get("ingredientId")
            if not isinstance(name, str) or {"count", "amount", "quantity"}.intersection(step):
                return {}
            name = "GoblinShroom" if name == "GoblinMushroom" else name
            item = Ingredients.__members__.get(name)
            if item is None:
                return {}
            n, count = 21 + int(item), 1
        elif action in ("void-salt", "add-rotation-salt"):
            n = 79 if action == "void-salt" else {"moon": 80, "sun": 81}.get(step.get("salt"))
            count = step.get("grains")
            if n is None or type(count) is not int or count < 0:
                return {}
        elif action in ("heat-vortex", "pour-solvent", "stir-cauldron", "set-position", "set-rotation"):
            continue
        else:
            return {}
        if count:
            quantities[n] = quantities.get(n, 0) + count
            if quantities[n] > 2**53 - 1:
                return {}
    if quantities and base:
        quantities[5] = base.title()
    return quantities


@dataclass(frozen=True, repr=False)
class Draft:
    ticket: str
    row: int
    effect: int
    fields: tuple
    levels: tuple
    name: str

    @property
    def status(self):
        return self.fields[1]

    def inputs(self):
        # Amount, Type and Salt may be calculated even on an empty installed form.
        return (*self.fields[3:5], self.fields[11], *self.fields[15:18], *self.fields[19:], self.levels[1],
                *self.levels[8:], self.name)


def fill(previous, current, day):
    """Only respond to an observed fresh change on the same open ticket."""
    if previous is None or previous.status not in OPEN or current.status not in OPEN:
        return {}
    if (previous.ticket, previous.row, previous.effect) != (current.ticket, current.row, current.effect):
        return {}
    if not any(x != "" for x in current.inputs()) or previous.inputs() == current.inputs():
        return {}
    updates = {}
    if previous.fields[11] == "" and current.fields[11] != "":
        updates = route_inputs(current.fields[11])
    if not any(x != "" for x in previous.inputs()) and previous.fields[12] == "":
        updates[13] = day
    return {c: v for c, v in updates.items() if current.fields[c-1] == ""}


def literal(cell):
    if cell is None:
        return ""
    if type(cell) in (str, int, float):
        return cell
    if isinstance(cell, list) and len(cell) == 1:
        cell = cell[0]
    if isinstance(cell, dict) and "formula" not in cell:
        url = cell.get("link") or cell.get("url")
        if isinstance(url, str) and url:
            return url
        if cell.get("type") == "text" and isinstance(cell.get("text"), str) and cell["text"]:
            return cell["text"]
    return "[occupied]"


def method_links(cell):
    """Only accept a rich-text list if it consists entirely of separate links."""
    if not isinstance(cell, list) or len(cell) < 2:
        return literal(cell)
    links = []
    for part in cell:
        value = literal(part)
        if not isinstance(value, str):
            return "[occupied]"
        for line in value.splitlines():
            if line.strip():
                if not line.strip().startswith('https://'):
                    return "[occupied]"
                links.append(line.strip())
    return '\n'.join(links) or '[occupied]'


def ticket_label(value):
    """Native in-book navigation is allowed only in the fixed ticket column."""
    if isinstance(value, list) and len(value) == 1 and isinstance(value[0], dict):
        run = value[0]
        if (run.get('type') == 'url' and isinstance(run.get('cellPosition'), dict)
                and not run.get('link') and 'formula' not in run
                and re.fullmatch(r'FS-[0-9]{3,8}', str(run.get('text', '')))):
            return run['text']
    return literal(value)


def rows(api, regions):
    names = [f"{sid}!{area}" for sid, area, _, _ in regions]
    result = api.send("Read paired queue", "GET", "values_batch_get?ranges=" +
                      ",".join(names) + "&valueRenderOption=Formula")
    blocks = result.get("valueRanges")
    require(isinstance(blocks, list) and len(blocks) == len(names), "Incomplete queue response.")
    tables = []
    for block, name, (_, _, height, width) in zip(blocks, names, regions):
        require(block.get("range") == name and block.get("majorDimension", "ROWS") == "ROWS",
                "Wrong queue range.")
        data = block.get("values")
        require(isinstance(data, list) and len(data) <= height, "Invalid queue height.")
        table = []
        for i in range(height):
            row = data[i] if i < len(data) and data[i] is not None else []
            require(isinstance(row, list) and len(row) <= width, "Invalid queue width.")
            table.append(tuple(ticket_label(x) if j == 0 and width in (49,83) and re.match(r'^[^!]+!A\d+:', name)
                               else method_links(x) if width == 83 and j == 3 else literal(x)
                               for j,x in enumerate(row)) + ("",) * (width - len(row)))
        tables.append(table)
    return tables


def read_draft(ticket, row, effect, fields, levels, name):
    main = tuple(canonical(v) if i in (2, 5, 16, 17, 18, 20) else v
                 for i, v in enumerate(fields, 1))
    editor = tuple(canonical(v) if i in (2, 3) else v for i, v in enumerate(levels, 1))
    return Draft(ticket, row, effect, main, editor, name)


def snapshot(api, tabs, count=100):
    sub, fx = tabs
    names, main, effects = rows(api, [(sub, "U3:CE3", 1, 63),
                                      (sub, f"A5:CE{5+count}", count+1, 83),
                                      (fx, f"A5:AW{5+count*2}", 2*count+1, 49)])
    if names[0] != ITEMS:
        from .feishu_import_zh import ITEMS as zh_items
        require(names[0] == tuple(zh_items[item] for item in ITEMS), "Check the ingredient and salt order.")
    for header, expected in [(main[0], {1:"Ticket", 2:"Review", 5:"Map", 12:"Plotter URL", 13:"Date"}),
                             (effects[0], {2:"Quick pick", 3:"Find effect"})]:
        require(all(matches_header(header[i-1], v) for i,v in expected.items()), "Unexpected queue headers.")
    indexes, drafts = {}, {}
    for i in range(1, len(effects), 2):
        ticket = effects[i][0]
        require(ticket not in indexes and matches_header(effects[i+1][0], "Final"), "Invalid effect pair.")
        indexes[ticket] = i
    for r, fields in enumerate(main[1:], 6):
        ticket = fields[0]
        require(isinstance(ticket, str) and re.fullmatch(r"FS-[0-9]{3,8}", ticket) and
                int(ticket[3:]) > 0 and ticket not in drafts and ticket in indexes,
                "Missing, invalid or duplicate ticket.")
        i = indexes[ticket]
        drafts[ticket] = read_draft(ticket, r, i+5, fields, effects[i], effects[i+1][1])
    return drafts


def batch(api, ranges):
    api.send("Write pilot ranges", "POST", "values_batch_update", {"valueRanges": [
        {"range": sid + "!" + area, "values": values} for sid, area, values in ranges
    ]})


@contextmanager
def lock_pair(api, tabs, draft):
    sub, fx = tabs
    label = "pyTome review " + draft.ticket
    with protect(api, sub, label, "ROWS", draft.row) as first:
        with protect(api, fx, label, "ROWS", draft.effect, draft.effect+1) as second:
            first()
            yield first, second


class Pilot:
    """One serial reader. With no test-tab guards the pilot only previews changes."""

    def __init__(self, api, sheets, count=100, guards=(), *, chinese=False):
        self.chinese = chinese
        self.api, self.sheets, self.count, self.guards = api, sheets, count, guards
        self.tabs = tuple(sid for sid, _ in sheets)
        self.previous = self.read()
        self.held = {}

    def read(self):
        return snapshot(self.api, self.tabs, self.count)

    def check_target(self, draft):
        pages = inventory(self.api.sheets())
        require(len(self.guards) == 2 and len(set(self.tabs)) == 2 and
                all(pages.get(sid) == name and re.fullmatch(r"pyTome test [a-f0-9]{12}", name)
                    for sid, name in self.sheets), "No verified pair of temporary tabs.")
        for guard in self.guards:
            guard()
        require(self.read().get(draft.ticket) == draft, "Draft changed during check.")

    def tick(self):
        current = self.read()
        today = datetime.now(LOCAL).date().isoformat()
        changes = []
        for ticket, draft in current.items():
            old = self.previous.get(ticket)
            if old == draft:
                continue
            if old is None or (old.row, old.effect) != (draft.row, draft.effect):
                changes.append((ticket, "moved"))
                continue
            if draft.status == "Reviewing" and old.status in OPEN and ticket not in self.held:
                if self.guards:
                    self.check_target(draft)
                    pair = ExitStack()
                    try:
                        checks = pair.enter_context(lock_pair(self.api, self.tabs, draft))
                        self.check_target(draft)
                    except BaseException:
                        pair.close()
                        raise
                    self.held[ticket] = (pair, checks, draft)
                changes.append((ticket, "lock both"))
            elif draft.status == "Needs edits" and ticket in self.held:
                self.check_target(draft)
                pair, checks, locked = self.held[ticket]
                require((draft.row, draft.effect) == (locked.row, locked.effect), "Ticket moved under review.")
                for verify in checks:
                    verify()
                pair.close()
                del self.held[ticket]
                changes.append((ticket, "release both"))
            elif draft.status not in OPEN or ticket in self.held:
                # A status is never proof of review. This worker cannot publish recipes.
                changes.append((ticket, "manual review"))
            else:
                patch = fill(old, draft, today)
                if patch:
                    if self.guards:
                        self.check_target(draft)
                        batch(self.api, [(self.tabs[0], f"{column(n)}{draft.row}:{column(n)}{draft.row}",
                                          [[display(v) if self.chinese and n==5 else v]]) for n,v in patch.items()])
                        after = self.read()[ticket]
                        require(all(after.fields[n-1] == v for n,v in patch.items()), "Fill readback failed.")
                        current[ticket] = after
                    changes.append((ticket, f"fill {len(patch)} blanks"))
        self.previous = current
        return changes

    def close(self):
        with ExitStack() as stack:
            for pair, _, _ in self.held.values():
                stack.callback(pair.close)
            self.held.clear()
