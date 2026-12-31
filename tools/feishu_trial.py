"""Check Feishu writes and dimension locks on a new disposable mirror tab only."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from functools import partial
import json
import re
from secrets import token_hex
import sys

from . import feishu_check as check, feishu_login, feishu_verify


def require(ok, reason):
    if not ok:
        raise check.ProbeError(reason)


class Session:
    """Use the saved document identity. Never print request bodies or credentials."""

    def __init__(self, login, direct):
        self._read = partial(check.call, direct=direct)
        self._key, self._auth = check.connect(login.url, login.app_id, login.secret, self._read)
        self._base = "/sheets/v2/spreadsheets/" + self._key + "/"
        self._direct = direct

    def sheets(self):
        return check.list_sheets(self._key, self._auth, self._read)

    def send(self, stage, method, endpoint, body=None):
        if method == "GET":
            response = self._read(stage, self._base + endpoint, auth=self._auth)
        else:
            require((method, endpoint) in {
                ("POST", "sheets_batch_update"), ("PUT", "values"),
                ("POST", "protected_dimension"), ("DELETE", "protected_range_batch_del"),
                ("POST", "dimension_range"), ("POST", "values_batch_update"),
                ("POST", "dataValidation"), ("PUT", "styles_batch_update")
            }, "Unexpected write endpoint.")
            headers = {"Authorization": "Bearer " + self._auth,
                       "Content-Type": "application/json; charset=utf-8"}
            response = check._send(stage, self._base + endpoint, headers, json.dumps(body).encode(),
                                   self._direct, method=method)
        return response.get("data") or {}


def inventory(pages):
    result = {}
    for p in pages:
        sid = p.get("sheet_id")
        require(isinstance(sid, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", sid)
                and sid not in result and p.get("title"), "Unexpected tab metadata.")
        result[sid] = p["title"]
    return result


def read_test(api, sid):
    area = sid + "!A1:C3"
    blocks = api.send("Read test cells", "GET", "values_batch_get?ranges=" + area)["valueRanges"]
    require(len(blocks) == 1 and blocks[0]["range"] == area, "Unexpected test cell range.")
    return [[x if type(x) in (int, float) else feishu_verify.content(x)[0] for x in row]
            for row in blocks[0]["values"]]


def write(api, sid, area, values):
    api.send("Write test cells", "PUT", "values",
             {"valueRange": {"range": sid + "!" + area, "values": values}})


def verify_lock(api, spec, pid):
    axis = spec["dimension"]["majorDimension"]
    locks = api.send("Read " + axis + " protection", "GET",
                     "protected_range_batch_get?protectIds=" + pid)["protectedRanges"]
    require(len(locks) == 1 and locks[0].get("protectId") == pid
            and locks[0].get("dimension") == spec["dimension"]
            and locks[0].get("lockInfo") == spec["lockInfo"], "Unexpected protection. Refusing to unlock it.")


@contextmanager
def protect(api, sid, title, axis, index, last=None):
    dim = dict(sheetId=sid, majorDimension=axis, startIndex=index, endIndex=last or index)
    spec = {"dimension": dim, "lockInfo": title}
    result = api.send("Create " + axis + " protection", "POST", "protected_dimension",
                      {"addProtectedDimension": [spec]})
    items = result["addProtectedDimension"]
    require(len(items) == 1 and items[0].get("dimension") == dim, "Lock creation range mismatch.")
    pid = items[0].get("protectId")
    require(isinstance(pid, str) and re.fullmatch(r"[0-9]{1,32}", pid), "Unexpected protection ID.")
    verify_lock(api, spec, pid)
    print(axis, "protection confirmed.", flush=True)
    try:
        yield partial(verify_lock, api, spec, pid)
    finally:
        verify_lock(api, spec, pid)
        deleted = api.send("Remove " + axis + " protection", "DELETE",
                           "protected_range_batch_del", {"protectIds": [pid]})
        require(deleted.get("delProtectIds") == [pid], "Removal of trial protection unconfirmed.")
        print(axis, "protection removed.", flush=True)


def exercise_review(api, sid, title, values):
    # Only the creating app is tested. Other editor identities need a separate check.
    with protect(api, sid, title, "COLUMNS", 2) as check_column:
        write(api, sid, "B2:B2", [["Reviewing"]])
        values[1][1] = "Reviewing"
        require(read_test(api, sid) == values, "Review column write failed.")
        with protect(api, sid, title, "ROWS", 3):
            check_column()
            # A3 is row-only, B3 is the intersection, C2 is outside both locks.
            write(api, sid, "A3:B3", [["FS-TEST-2", "Accepted"]])
            values[2][:2] = ["FS-TEST-2", "Accepted"]
            write(api, sid, "C2:C2", [["Oil"]])
            values[1][2] = "Oil"
            require(read_test(api, sid) == values, "Overlapping lock write failed.")
            print("App writes inside, outside and at the intersection verified.", flush=True)
        check_column()
        write(api, sid, "A3:A3", [["released"]])
        values[2][0] = "released"
        require(read_test(api, sid) == values, "Released row write failed.")
        print("Row released. Review column still protected.", flush=True)
    write(api, sid, "B2:B2", [["released"]])
    values[1][1] = "released"
    require(read_test(api, sid) == values, "Released column write failed.")


@contextmanager
def temporary_tab(api, url):
    pages = api.sheets()
    summary = check.inspect_tabs(url, pages)
    require(not summary["missing"] and summary["linked_tab"] is not False, "Wrong or incomplete mirror.")
    before = inventory(pages)
    title = "pyTome test " + token_hex(6)
    require(title not in before.values(), "Trial title collision.")
    print("Verified mirror tabs:", len(before), flush=True)
    add = {"addSheet": {"properties": {"title": title, "index": len(before)}}}
    try:
        result = api.send("Create trial tab", "POST", "sheets_batch_update", {"requests": [add]})
        sheet = result["replies"][0]["addSheet"]["properties"]
        sid = sheet["sheetId"]
        require(sheet["title"] == title and isinstance(sid, str) and sid not in before
                and re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", sid), "New tab identity unconfirmed.")
    except Exception:
        if inventory(api.sheets()) == before:
            print("Original tab list unchanged.")
        else:
            print("Check for an unconfirmed trial tab:", title)
        raise

    print("Created", title, flush=True)
    try:
        require(inventory(api.sheets()).get(sid) == title, "Could not verify trial tab.")
        yield sid, title
    finally:
        # Delete only the tab whose new ID and unique title were both confirmed.
        current = inventory(api.sheets())
        if sid in current:
            require(current[sid] == title and sid not in before, "Trial tab renamed. Cleanup stopped.")
            api.send("Delete trial tab", "POST", "sheets_batch_update",
                     {"requests": [{"deleteSheet": {"sheetId": sid}}]})
        after = inventory(api.sheets())
        require(sid not in after, "Trial tab removal unconfirmed.")
        require(before == after, "Trial tab removed, but the original tab list changed.")
        print("Cleanup verified. All original tab IDs and titles preserved.")


def run(api, url):
    with temporary_tab(api, url) as (sid, title):
        values = [[title, "Review", "Input"], ["FS-TEST", "Pending", "Water"], ["PT-TEST", "Hold", 3]]
        write(api, sid, "A1:C3", values)
        require(read_test(api, sid) == values, "Initial test data did not round-trip.")
        print("Text and numeric cells verified.", flush=True)
        exercise_review(api, sid, title, values)
    print("App checks passed. Other editor identities were not tested.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", action="store_true", required=True, help="Create, test and remove a temporary tab.")
    p.add_argument("--direct", action="store_true", help="Use a direct connection for this run.")
    p.add_argument("url", nargs="?", help="Optional target must match the saved mirror.")
    args = p.parse_args()
    try:
        login = feishu_login.load()
        require(login is not None, "First verify and save this mirror with tools.feishu_check --remember.")
        saved = check.mirror_url(login.url)
        require(not args.url or check.mirror_url(args.url) == saved, "The URL does not match the saved mirror.")
        run(Session(login, args.direct), saved)
        return 0
    except (feishu_login.LoginError, check.ProbeError) as error:
        print(error, file=sys.stderr)
    except (KeyError, IndexError, TypeError, AttributeError, ValueError):
        print("Unexpected response shape. Check the last confirmed stage.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
