"""Exercise draft fill and review on two temporary tabs. No original queue writes."""
from __future__ import annotations

import argparse
import base64
from contextlib import ExitStack
import json
import sys
from time import sleep, monotonic
import zlib

from . import feishu_check as check, feishu_login
from .feishu_events import configuration, start_listener
from .feishu_pilot import ITEMS, Pilot, batch
from .feishu_trial import Session, protect, require, temporary_tab, write


def sample_url():
    route = {"datasetId": "trial", "potionBaseId": "water", "plotItems": [
        {"type": "add-ingredient", "ingredientId": "Windbloom"},
        {"type": "add-rotation-salt", "salt": "moon", "grains": 15},
        {"type": "add-rotation-salt", "salt": "sun", "grains": 45}]}
    token = base64.urlsafe_b64encode(b"\x01" + zlib.compress(json.dumps(route).encode())).decode()
    return "https://beta.potionous.app/plotter?data=" + token


def prepare(api, tabs):
    sub, fx = tabs
    pages = {p["sheet_id"]:p for p in api.sheets()}
    for sid, width in ((sub,83),(fx,49)):
        size = pages[sid]["grid_properties"]["column_count"]
        if size < width:
            api.send("Extend trial columns", "POST", "dimension_range",
                     {"dimension":{"sheetId":sid, "majorDimension":"COLUMNS","length":width-size}})
    # Reverse the ticket order on purpose. Worksheet row numbers cannot identify a ticket.
    batch(api, [
        (sub, "A1:A1", [["pyTome temporary test"]]),
        (sub, "U3:CE3", [list(ITEMS)]),
        (sub, "A5:E5", [["Ticket","Review","Recipe","Method","Map"]]),
        (sub, "L5:M5", [["Plotter URL","Date"]]),
        (sub, "A6:B7", [["FS-001","Pending"],["FS-002","Pending"]]),
        (fx, "A5:C5", [["Ticket","Quick pick","Find effect"]]),
        (fx, "A6:A9", [["FS-002"],["Final"],["FS-001"],["Final"]])
    ])


def browser_test(pilot, changes, hold):
    print("Test sheet:", pilot.tabs[0], "Enter Water in E7.", flush=True)
    deadline = monotonic() + hold
    while monotonic() < deadline:
        if not changes.wait(min(30, max(0, deadline-monotonic()))):
            if pilot.read()["FS-002"].fields[4] == "Water":
                print("Water observed by polling. Still waiting for a file notice.", flush=True)
            continue
        require(not changes.failed.is_set(), "Listener stopped.")
        received = monotonic()
        sleep(0.8)
        changes.wait(0)
        actions = pilot.tick()
        print("Mirror edit event. Plans:", len(actions), flush=True)
        if ("FS-002", "fill 1 blanks") in actions:
            draft = pilot.previous["FS-002"]
            require(draft.fields[4] == "Water" and draft.fields[12], "Check the test entry.")
            print(f"WebSocket to date readback: {monotonic()-received:.1f}s.", flush=True)
            sleep(12)
            return
    raise check.ProbeError("No matching browser edit notice in the test window.")


def demo(api, url, hold=0, changes=None):
    with ExitStack() as stack:
        sheets = [stack.enter_context(temporary_tab(api, url)) for _ in range(2)]
        sub, fx = (s[0] for s in sheets)
        prepare(api, (sub, fx))
        guards = [stack.enter_context(protect(api, sid, title, "COLUMNS", 1, end))
                  for (sid, title), end in zip(sheets, (2, 1))]
        pilot = Pilot(api, sheets, 2, guards)
        stack.callback(pilot.close)
        # Simulate a pasted beta link alongside a manually recorded Moon Salt value.
        batch(api, [(sub, "L6:L6", [[sample_url()]]), (sub, "CB6:CB6", [[17]])])
        require(pilot.tick() == [("FS-001","fill 4 blanks")], "Unexpected fill plan.")
        t = pilot.read()["FS-001"]
        require(t.fields[4] == "Water" and t.fields[12] and t.fields[20] == 1
                and t.fields[79:81] == (17,45) and t.effect == 8, "Draft import mismatch.")
        require(not pilot.tick(), "Own write triggered another change.")
        print("Beta route, date and manual salt verified. Replay idle.", flush=True)
        write(api, sub, "B6:B6", [["Reviewing"]])
        require(pilot.tick() == [("FS-001","lock both")] and "FS-001" in pilot.held, "Lock failed.")
        print("Submission row 6 and matching effect rows 8-9 locked.", flush=True)
        if changes is not None:
            browser_test(pilot, changes, hold)
        write(api, sub, "B6:B6", [["Needs edits"]])
        require(("FS-001","release both") in pilot.tick() and not pilot.held, "Release failed.")
        for verify in guards:
            verify()
        print("Both locks released. Ticket and review columns remain protected.", flush=True)
    print("Temporary pair removed. No filing or changes to original queue.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", action="store_true", required=True)
    p.add_argument("--direct", action="store_true")
    p.add_argument("--hold", type=int, choices=range(901), default=0, metavar="SECONDS",
                   help="Wait this long for a real browser edit via WebSocket.")
    args = p.parse_args()
    try:
        login = configuration()
        api = Session(login, args.direct)
        changes = start_listener(login, api._key) if args.hold else None
        demo(api, login.url, args.hold, changes)
        return 0
    except (feishu_login.LoginError, check.ProbeError) as error:
        print(error, file=sys.stderr)
    except (ValueError, TypeError, AttributeError, IndexError, KeyError):
        print("Unexpected response shape.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
