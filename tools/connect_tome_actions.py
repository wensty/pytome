"""Authorize only the selected workbook and install GitHub Actions secrets locally."""
import argparse
from getpass import getpass
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
import webbrowser

if __package__:
    from .tome_actions import REPO, SCOPE, TOKEN_URL
    from .tome_admin import ROOT, bound_copy, verify_owner
else:
    from tome_actions import REPO, SCOPE, TOKEN_URL
    from tome_admin import ROOT, bound_copy, verify_owner


def picker(book, project, key, token):
    """Serve a one-use Picker page on loopback. Only the selected ID comes back."""
    path = "/" + secrets.token_urlsafe(32)
    config = json.dumps(dict(project=project, key=key, token=token, book=book)).replace("<", r"\u003c")
    page = """<!doctype html><meta charset=utf-8><title>Tome · Google authorization</title>
<body style="font:18px system-ui;margin:4em;color:#492717;background:#f2dfbe">
<h2>Choose the V3.11 workbook you own</h2><p id="info">Opening Google Picker…</p>
<script src="https://apis.google.com/js/api.js"></script>
<script>
const config = CONFIG;
const info = document.getElementById('info');
gapi.load('picker', () => {
  const view = new google.picker.DocsView(google.picker.ViewId.SPREADSHEETS)
    .setOwnedByMe(true).setQuery("Alchemist's Tome V3.11");
  new google.picker.PickerBuilder().setAppId(config.project)
    .setDeveloperKey(config.key).setOAuthToken(config.token)
    .setOrigin(location.origin).addView(view).setCallback(async data => {
      if (data.action === google.picker.Action.CANCEL) {
        await fetch(location.pathname, {method:'POST',body:'cancel'});
        info.textContent = 'Cancelled. Close this tab.'; return;
      }
      if (data.action !== google.picker.Action.PICKED) return;
      const valid = data.docs.length === 1 && data.docs[0].id === config.book;
      await fetch(location.pathname, {method:'POST',body:valid ? config.book : 'cancel'});
      info.textContent = valid ? 'Return to your terminal for verification.' :
        'Unexpected file. No credentials sent to GitHub. Revoke this grant in your Google account.';
    }).build().setVisible(true);
});
</script>""".replace("CONFIG", config).encode("utf-8")
    result = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path != path or self.headers.get("Host") != "127.0.0.1:8765":
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "strict-origin")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(page)

        def do_POST(self):
            if self.path != path or self.headers.get("Origin") != "http://127.0.0.1:8765":
                self.send_error(403)
                return
            selected = self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 120))
            result.append(selected == book.encode("ascii"))
            self.send_response(204)
            self.end_headers()

    with HTTPServer(("127.0.0.1", 8765), Handler) as server:
        server.timeout = 1
        deadline = time.monotonic() + 240
        if not webbrowser.open("http://127.0.0.1:8765" + path):
            raise RuntimeError("Picker unavailable")
        while not result and time.monotonic() < deadline:
            server.handle_request()
    if result != [True]:
        raise RuntimeError("No matching selection")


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
    from google_auth_oauthlib.flow import InstalledAppFlow
    import requests

    book = bound_copy((ROOT / "build" / "TomePilot.gs").read_text(encoding="utf-8"))
    if args.client.resolve().is_relative_to(ROOT):
        raise ValueError("Store the desktop client outside the repository")
    cfg = json.loads(args.client.read_text(encoding="utf-8"))
    client = cfg["installed"]
    if (client["auth_uri"] != "https://accounts.google.com/o/oauth2/auth"
            or client["token_uri"] != TOKEN_URL or "web" in cfg):
        raise ValueError("Use a Google desktop client")
    project = client["client_id"].split("-")[0]
    if not re.fullmatch(r"[0-9]+", project):
        raise ValueError("Missing project number")
    login = subprocess.check_output(["gh", "api", "user", "--jq", ".login"], text=True, timeout=30).strip()
    if login != REPO.split("/")[0]:
        raise PermissionError("Sign in as the repository owner")
    print(f"Target https://docs.google.com/spreadsheets/d/{book}/edit")
    print(f"Repository {REPO}. Use a dedicated Google Cloud project with only this file authorized.")
    key = getpass("Google Picker API key (used on this computer only): ").strip()
    if not key:
        raise ValueError("Missing Picker API key")
    flow = InstalledAppFlow.from_client_config(cfg, [SCOPE], autogenerate_code_verifier=True)
    creds = flow.run_local_server(host="127.0.0.1", port=0, access_type="offline", prompt="consent select_account",
                                  timeout_seconds=240, authorization_prompt_message="Sign in in your browser.")
    if not creds.refresh_token or not creds.token or set(creds.granted_scopes or creds.scopes) != {SCOPE}:
        raise PermissionError("A dedicated per-file refresh grant is required")
    picker(book, project, key, creds.token)
    verify_owner(book, creds.token, requests.get)
    headers = {"Authorization": "Bearer " + creds.token}
    response = requests.get("https://sheets.googleapis.com/v4/spreadsheets/" + book,
                            params={"fields": "spreadsheetId,sheets(properties(sheetId,title))"},
                            headers=headers, timeout=30, allow_redirects=False)
    response.raise_for_status()
    meta = response.json()
    tabs = {s["properties"]["sheetId"]: s["properties"]["title"] for s in meta["sheets"]}
    if meta["spreadsheetId"] != book or tabs.get(722406340) != "Submission" or tabs.get(722406341) != "Custom Effects":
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
