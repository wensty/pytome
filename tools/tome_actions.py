"""Run one owner-authorized refresh in GitHub Actions without logging sheet data."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

if __package__:
    from .tome_admin import ROOT, verify_owner
else:
    from tome_admin import ROOT, verify_owner


SCOPE = "https://www.googleapis.com/auth/drive.file"
REPO = "wensty/pytome"
TOKEN_URL = "https://oauth2.googleapis.com/token"


class RefreshFailed(RuntimeError):
    """Only allow source locations and HTTP status codes into public logs."""


def failure_location(stderr):
    last = (stderr or "").strip().splitlines()[-1:] or [""]
    frame = r"tome_(?:sheets|refresh|submissions|results|master|organize|access|clock|queue|retention|sources|source_index):[0-9]{1,5}"
    match = re.fullmatch(rf"TOME_FAILURE ((?:unknown|{frame}(?: {frame}){{0,2}})(?: HTTP [45][0-9]{{2}})?)", last[0])
    return match[1] if match else "unknown"


def publish(env):
    if env["GITHUB_REPOSITORY"] != REPO or env["GITHUB_REF"] != "refs/heads/main":
        raise PermissionError("Unexpected repository or branch")
    mode, event = env["TOME_REFRESH_MODE"], env["GITHUB_EVENT_NAME"]
    if mode not in ("dry-run", "apply") or event not in ("schedule", "workflow_dispatch"):
        raise PermissionError("Unexpected trigger or mode")
    write = event == "schedule" or env.get("TOME_PUBLISH") == "true"
    if write and event == "workflow_dispatch" and mode != "apply":
        raise PermissionError("Publishing is disabled")
    if write and mode == "apply":
        owner = env["GITHUB_REPOSITORY_OWNER"]
        if env["GITHUB_TRIGGERING_ACTOR"] != owner or (event == "workflow_dispatch" and env["GITHUB_ACTOR"] != owner):
            raise PermissionError("Owner approval required")
        return True
    return False


def access_token(env, post):
    data = {k: env["TOME_GOOGLE_" + k.upper()] for k in ("client_id", "client_secret", "refresh_token")}
    if not all(data.values()):
        raise PermissionError("Missing Google configuration")
    response = post(TOKEN_URL, data={**data, "grant_type": "refresh_token"}, timeout=30, allow_redirects=False)
    if response.status_code != 200:
        raise PermissionError("Google refused the refresh grant")
    body = response.json()
    if body.get("scope", "").split() != [SCOPE] or not body.get("access_token"):
        raise PermissionError("Expected a per-file Google access token")
    return body["access_token"]


def run_job(env, get, post, launch=subprocess.run):
    apply = publish(env)
    inspect = env.get("TOME_INSPECT") == "true"
    if inspect and (apply or env["GITHUB_EVENT_NAME"] != "workflow_dispatch"):
        raise PermissionError("Inspection requires a manual dry run")
    token = access_token(env, post)
    book = env["TOME_SHEET_ID"]
    verify_owner(book, token, get)
    child = {k: env[k] for k in ("PATH", "HOME", "LANG", "TMPDIR", "LD_LIBRARY_PATH") if k in env}
    child.update(PYTHON=sys.executable, TOME_ACCESS_TOKEN=token, TOME_SHEET_ID=book, TOME_ACTIONS="1")
    if env.get("TOME_FS_REVIEW") == "1":
        child["TOME_FS_REVIEW"] = "1"
    if inspect:
        child["TOME_INSPECT"] = "1"
    if env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and env.get("TOME_REGROUP") == "true":
        child["TOME_REGROUP"] = "1"
    # Raw errors may contain private submission text. Only expose aggregate counts.
    result = launch(["node", str(ROOT / "tools" / "tome_refresh.cjs"), "--apply" if apply else "--dry-run"],
                    cwd=ROOT, env=child, capture_output=True, text=True, timeout=760, check=False)
    if result.returncode:
        raise RefreshFailed(failure_location(result.stderr))
    summary = json.loads(result.stdout)
    if summary.get("applied") and not apply:
        raise RuntimeError("Unexpected write")
    if apply and summary.get("accepted") and not summary.get("applied"):
        raise RuntimeError("Expected a verified write")
    status = "Published and verified" if summary.get("applied") else ("No approvals" if apply else "Dry run")
    message = (f"{status} · Accepted {int(summary['accepted'])} · "
               f"Filed {int(summary.get('Filed', 0))} · Duplicate {int(summary.get('Duplicate', 0))}")
    if "additionalSources" in summary:
        message += f" · Additional sources {int(summary['additionalSources'])}"
    if summary.get("deferredSources"):
        message += f" · Held for review (multiple links of one type) {int(summary['deferredSources'])}"
    if summary.get("recalculated"):
        counts = summary.get("changed", {})
        solver = "rerun" if summary.get("reranSolver") else "reused"
        message += (f" · Result tabs {len(counts)} · Result cells {sum(map(int, counts.values()))}"
                    f" · Batch solver {solver}")
        if "changedSlots" in summary:
            skirt, gold = map(int, summary["changedSlots"])
            message += (f" · Salty Skirt {skirt} slots, {int(summary['addedColumns'])} new columns"
                        f" · Salty X {gold} slots")
    if inspect:
        message += f" · Library checked {int(summary['library'])}"
    if "moved" in summary:
        message += (f" · Row moves {int(summary['moved'])} · Changed positions {int(summary['shifted'])}"
                    f" · Links updated {int(summary.get('links', 0))}")
    if "retired" in summary:
        message += (f" · Tickets retired {int(summary['retired'])}"
                    f" · Additional clocks {int(summary['started'])}")
    if "sheets" in summary:
        stats = summary["sheets"]
        message += (f" · Sheets reads {int(stats['reads'])} · writes {int(stats['writes'])}"
                    f" · retries {int(stats['retries'])}")
    return message


def main():
    import requests
    try:
        message = run_job(os.environ, requests.get, requests.post)
    except PermissionError:
        sys.exit("Authorization failed. Check the actor, repository mode, owner grant and token expiry.")
    except RefreshFailed as exc:
        sys.exit(f"Refresh stopped at {exc}. Check the workbook before retrying.")
    except Exception:
        sys.exit("Refresh could not be verified. Check the workbook before retrying. No private details logged.")
    print(message)
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as report:
        print("###", message, file=report)


if __name__ == "__main__":
    main()
