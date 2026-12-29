"""Run the native Tome publisher locally as the owner of the configured copy."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
GOOGLE = "https://www.googleapis.com/"


def bound_copy(project):
    """Use the same locally pinned document as the owner's review trigger."""
    match = re.search(r"^const TOME_COPY = '([\w-]{25,100})';$", project, re.MULTILINE | re.ASCII)
    if not match:
        raise ValueError("Generate build/TomePilot.gs for your private copy first.")
    return match[1]


def authorize(path, apply):
    from google_auth_oauthlib.flow import InstalledAppFlow

    config = json.loads(path.read_text(encoding="utf-8"))
    client = config.get("installed", {})
    if (client.get("auth_uri") != "https://accounts.google.com/o/oauth2/auth"
            or client.get("token_uri") != "https://oauth2.googleapis.com/token"):
        raise ValueError("Use a Google desktop OAuth client downloaded from Cloud Console.")
    sheets = "spreadsheets" if apply else "spreadsheets.readonly"
    flow = InstalledAppFlow.from_client_config(
        config, [GOOGLE + "auth/" + scope for scope in ("drive.metadata.readonly", sheets)],
        autogenerate_code_verifier=True,
    )
    # Only a loopback callback. Never save the returned credentials to the project.
    credentials = flow.run_local_server(
        host="127.0.0.1", port=0, access_type="online", prompt="select_account",
        timeout_seconds=240, authorization_prompt_message="Sign in as the owner in your browser.",
    )
    if not credentials.token:
        raise PermissionError("No Google access token.")
    return credentials.token


def verify_owner(book, token, get):
    if not re.fullmatch(r"[\w-]{25,100}", book, re.ASCII):
        raise ValueError("Expected a spreadsheet ID.")
    response = get(
        GOOGLE + "drive/v3/files/" + book,
        params={"fields": "id,mimeType,ownedByMe,trashed,capabilities(canEdit)"},
        headers={"Authorization": "Bearer " + token},
        timeout=30, allow_redirects=False,
    )
    if response.status_code != 200:
        raise PermissionError(f"Cannot verify the file owner. Drive returned {response.status_code}.")
    meta = response.json()
    if (meta.get("id") != book or meta.get("mimeType") != "application/vnd.google-apps.spreadsheet"
            or meta.get("ownedByMe") is not True or meta.get("trashed") is not False
            or meta.get("capabilities", {}).get("canEdit") is not True):
        raise PermissionError("Use the owner account of the configured personal spreadsheet.")


def run(book, token, apply, get, launch=subprocess.run):
    verify_owner(book, token, get)
    return launch(
        ["node", str(ROOT / "tools" / "tome_refresh.cjs"), "--apply" if apply else "--dry-run"],
        cwd=ROOT, check=False,
        env={**os.environ, "PYTHON": sys.executable, "TOME_SHEET_ID": book, "TOME_ACCESS_TOKEN": token,
             "TOME_SHOW_RECEIPTS": "1"},
    ).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", type=Path, default=Path.home() / ".pytome" / "client.json",
                        help="Google desktop OAuth client JSON stored outside the repository")
    parser.add_argument("--apply", action="store_true", help="Publish all currently approved recipes")
    args = parser.parse_args()
    try:
        book = bound_copy((ROOT / "build" / "TomePilot.gs").read_text(encoding="utf-8"))
        if not args.client.is_file():
            parser.error("Supply --client with your Google desktop OAuth client JSON.")
        if args.client.resolve().is_relative_to(ROOT):
            parser.error("Keep OAuth credentials outside the project directory.")
        import requests

        mode = "Publish approved submissions" if args.apply else "Dry run"
        print(f"{mode} for https://docs.google.com/spreadsheets/d/{book}/edit", flush=True)
        token = authorize(args.client, args.apply)
        return run(book, token, args.apply, requests.get)
    except ImportError:
        parser.error('Install the owner tools with python -m pip install -e ".[admin]"')
    except PermissionError as error:
        parser.error(str(error))
    except Exception as error:
        # OAuth exceptions can contain private callback parameters.
        parser.error(f"Owner update failed ({type(error).__name__}). Check the project, client and account.")


if __name__ == "__main__":
    sys.exit(main())
