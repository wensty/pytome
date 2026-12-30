"""Authorize only the selected workbook and install GitHub Actions secrets locally."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import parse_qs, urlsplit

if __package__:
    from .tome_actions import REPO, SCOPE, TOKEN_URL
    from .tome_admin import ROOT, bound_copy, verify_owner
else:
    from tome_actions import REPO, SCOPE, TOKEN_URL
    from tome_admin import ROOT, bound_copy, verify_owner


AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"


def authorize(cfg, book):
    """Select the pinned file inside Google's desktop OAuth consent flow."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    class WorkbookFlow(InstalledAppFlow):
        def fetch_token(self, **kwargs):
            query = parse_qs(urlsplit(kwargs["authorization_response"]).query, keep_blank_values=True)
            if "error" in query or query.get("picked_file_ids") != [book]:
                raise PermissionError("Select only the configured workbook")
            return super().fetch_token(**kwargs)

    # Use the documented desktop Picker endpoint even with older downloaded JSON.
    cfg = {"installed": {**cfg["installed"], "auth_uri": AUTH_URL}}
    flow = WorkbookFlow.from_client_config(cfg, [SCOPE], autogenerate_code_verifier=True)
    creds = flow.run_local_server(
        host="127.0.0.1", port=0, timeout_seconds=240, access_type="offline",
        prompt="consent", trigger_onepick="true", file_ids=book,
        mimetypes="application/vnd.google-apps.spreadsheet",
        authorization_prompt_message="Sign in as the file owner and select the V3.11 workbook.",
        success_message="Return to the terminal to check the selection and confirm setup.",
    )
    if not creds.refresh_token or not creds.token or set(creds.granted_scopes or creds.scopes) != {SCOPE}:
        raise PermissionError("A dedicated per-file refresh grant is required")
    return creds


def install(book, client, refresh, apply, launch=subprocess.run):
    """Pass all private values on stdin. A failed rotation leaves updates disabled."""
    def gh(*args, value=None):
        launch(["gh", *args, "--repo", REPO], input=value, text=True, check=True,
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)

    gh("variable", "set", "TOME_REFRESH_MODE", "--body", "off")
    for name, value in (("TOME_SHEET_ID", book), ("TOME_GOOGLE_CLIENT_ID", client["client_id"]),
                        ("TOME_GOOGLE_CLIENT_SECRET", client["client_secret"]),
                        ("TOME_GOOGLE_REFRESH_TOKEN", refresh)):
        gh("secret", "set", name, value=value)
    gh("variable", "set", "TOME_REFRESH_MODE", "--body", "apply" if apply else "dry-run")
    gh("workflow", "run", "tome-refresh.yml", "--ref", "main", "-f", "publish=false")


def connect(args):
    import requests

    book = bound_copy((ROOT / "build" / "TomePilot.gs").read_text(encoding="utf-8"))
    if args.client.resolve().is_relative_to(ROOT):
        raise ValueError("Store the desktop client outside the repository")
    cfg = json.loads(args.client.read_text(encoding="utf-8"))
    client = cfg["installed"]
    if (client["auth_uri"] not in (AUTH_URL, "https://accounts.google.com/o/oauth2/auth")
            or client["token_uri"] != TOKEN_URL or "web" in cfg):
        raise ValueError("Use a Google desktop client")
    login = subprocess.check_output(["gh", "api", "user", "--jq", ".login"], text=True, timeout=30).strip()
    if login != REPO.split("/")[0]:
        raise PermissionError("Sign in as the repository owner")
    print(f"Target https://docs.google.com/spreadsheets/d/{book}/edit")
    print(f"Repository {REPO}. Use a dedicated Google Cloud project with only this file authorized.")
    creds = authorize(cfg, book)
    verify_owner(book, creds.token, requests.get)
    headers = {"Authorization": "Bearer " + creds.token}
    response = requests.get("https://sheets.googleapis.com/v4/spreadsheets/" + book,
                            params={"fields": "spreadsheetId,sheets(properties(sheetId,title))"},
                            headers=headers, timeout=30, allow_redirects=False)
    response.raise_for_status()
    meta = response.json()
    tabs = {s["properties"]["sheetId"]: s["properties"]["title"] for s in meta["sheets"]}
    if meta["spreadsheetId"] != book or tabs.get(722406340) != "Submission" or tabs.get(722406341) != "Submission · Effect Editor":
        raise ValueError("Unexpected workbook layout")
    print("Owner and workbook verified. GitHub Actions will receive the file ID and OAuth credentials as secrets.")
    print("Anyone able to change trusted workflows could use these credentials. Protect main and repository write access.")
    print("Scheduled mode:", "publish reviewed submissions" if args.enable else "dry run")
    if input("Type CONNECT to continue: ").strip() != "CONNECT":
        return
    install(book, client, creds.refresh_token, args.enable)
    print("Started an initial dry run. Inspect https://github.com/" + REPO + "/actions/workflows/tome-refresh.yml")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", type=Path, default=Path.home() / ".pytome" / "client.json")
    parser.add_argument("--enable", action="store_true", help="Enable scheduled publication after connecting")
    args = parser.parse_args()
    if not args.client.is_file():
        parser.error("Supply --client with a dedicated Google desktop OAuth client JSON.")
    try:
        connect(args)
    except Exception as exc:
        sys.exit(f"Setup stopped ({type(exc).__name__}). Check Google authorization, Picker, gh and Actions settings.")
