"""Read-only Feishu checks with an optional Windows login. Never persist access tokens."""
from __future__ import annotations

import argparse
from functools import partial
from getpass import getpass
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

if __package__:
    from . import feishu_login, feishu_verify
    from .build_mirror import GUIDE_TITLES, MIRROR_TITLES, ZH_REQUIRED
else:
    import feishu_login
    import feishu_verify
    from build_mirror import GUIDE_TITLES, MIRROR_TITLES, ZH_REQUIRED

EXPECTED_TABS = frozenset(MIRROR_TITLES.values()).union(GUIDE_TITLES)
LIVE_NAMES = {'制盐·材料':'制盐·材料（盐裙）', '制盐·金币':'制盐·金币（盐X）'}
BASE = "https://open.feishu.cn/open-apis"
TOKEN = re.compile(r"[a-zA-Z0-9_-]{8,128}")


class ProbeError(Exception):
    request_id = None
    throttled = False
    retry_after = 0
    code = None


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ProbeError("Unexpected redirect. No credentials were forwarded.")


def refusal(stage, data, status=None, *, headers=None):
    # Do not echo error messages. Even a failing API call can reflect input.
    code = data.get("code") if isinstance(data, dict) else None
    code = code if type(code) is int else None
    reason = f"returned HTTP {status}" if status else "refused the request"
    error = f"{stage} {reason} (code {code if code is not None else 'unknown'})."
    throttled = code in (90217, 1310217, 99991400) or (status == 429 and code is None)
    if code == 99991403:
        error += " Monthly app API quota exhausted. Check tenant usage before retrying."
    elif throttled:
        error += " Request rate limited."
    elif code == 90226:
        error += " Request exceeds a size or count limit. Split it before retrying."
    elif code in (90218, 1310218):
        error += " A protected range prevents this operation. Keep protections in place."
    elif code == 21001:
        message = str(data.get("msg", "")).casefold()
        if "access control policy" in message:
            error += " Feishu reports an access control policy denial."
        elif "platform policy" in message:
            error += " Feishu reports a platform policy denial."
        else:
            error += " Check for an access policy denial in the Feishu server logs."
        if stage == "App authentication":
            error += (" No document request was made. Check the app's organization identity"
                      " and access policy before changing credentials or sheet permissions.")
    elif code == 1069603 and stage in ("Subscribe to mirror", "Subscription check"):
        error += " Check document management rights for this app and the organization's access-record policy."
    elif code == 99991672:
        details = data.get("error")
        violations = details.get("permission_violations") if isinstance(details, dict) else None
        subjects = [v.get("subject") for v in violations if isinstance(v, dict)] if isinstance(violations, list) else []
        scope = next((s for s in ("wiki:node:read", "sheets:spreadsheet:readonly", "sheets:spreadsheet")
                      if s in subjects), None)
        error += " Missing application scope" + (f" ({scope})." if scope else ".")
        error += " Publish the updated app permissions before retrying."
    elif stage == "App authentication":
        error += " Check the app type and the App ID / App Secret pair. No document request was made."
    else:
        error += " Check the app scopes and document access."
    failure = ProbeError(error)
    failure.code = code
    failure.throttled = throttled
    if throttled and headers:
        for name in ("x-ogw-ratelimit-reset", "Retry-After"):
            value = headers.get(name)
            if isinstance(value, str) and re.fullmatch(r"[0-9]{1,8}", value):
                failure.retry_after = max(failure.retry_after, int(value))
    # Only accept the two diagnostic headers supported by Feishu log search.
    for name in ("X-Tt-Logid", "X-Request-Id"):
        value = headers.get(name) if headers else None
        if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{12,128}", value):
            failure.request_id = (name, value)
            break
    return failure


def target(url):
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        raise ProbeError("Invalid Feishu link.") from None
    path = re.fullmatch(r"/(wiki|sheets)/([^/]+)/?", parts.path)
    if (parts.scheme != "https" or not re.fullmatch(r"[a-zA-Z0-9-]+\.feishu\.cn", parts.netloc)
            or not path or not TOKEN.fullmatch(path[2])):
        raise ProbeError("Use a Feishu /wiki/ or /sheets/ HTTPS link.")
    return path.groups()


def mirror_url(url):
    """Save only the document location and optional tab, never incidental share parameters."""
    kind, key = target(url)
    parts = urlsplit(url.strip())
    selected = parse_qs(parts.query, keep_blank_values=True).get("sheet", [])
    result = f"https://{parts.netloc.lower()}/{kind}/{key}"
    if selected:
        if len(selected) != 1 or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", selected[0]):
            raise ProbeError("Expected one valid sheet ID in the Feishu link.")
        result += "?sheet=" + selected[0]
    return result


def resolve_login(args):
    url = args.url or os.getenv("TOME_FEISHU_URL")
    app_id = os.getenv("TOME_FEISHU_APP_ID")
    secret = os.getenv("TOME_FEISHU_APP_SECRET")
    if args.remember:
        feishu_login.location()  # Check platform support before prompting.
    elif not (args.fresh or app_id or secret):
        saved = feishu_login.load()
        if saved is not None:
            original = mirror_url(saved.url)
            requested = mirror_url(url) if url and not args.auth_only else original
            if requested.partition("?")[0] != original.partition("?")[0]:
                raise ProbeError("The saved login belongs to another mirror. Use --fresh for this run "
                                 "or --remember to replace the saved login.")
            return feishu_login.Login(requested, saved.app_id, saved.secret)
    if not args.auth_only:
        url = mirror_url(url or input("Feishu spreadsheet URL: ").strip())
    app_id = app_id or input("App ID: ").strip()
    if not secret:
        if not sys.stdin.isatty():
            raise ProbeError("Use an interactive console or supply a masked environment secret.")
        secret = getpass("App Secret (hidden): ").strip()
    if not app_id or not secret:
        raise ProbeError("The app ID and secret are required.")
    return feishu_login.Login(url or "", app_id, secret)


def call(stage, path, *, auth=None, credentials=None, direct=False):
    headers = {"Accept": "application/json"}
    body = None
    if credentials is not None:
        if path != "/auth/v3/tenant_access_token/internal" or auth is not None:
            raise ProbeError("Unexpected authorization request.")
        headers["Content-Type"] = "application/json"
        body = json.dumps(credentials).encode()
    elif auth:
        headers["Authorization"] = "Bearer " + auth
    else:
        raise ProbeError("Missing access token.")
    return _send(stage, path, headers, body, direct)


def _send(stage, path, headers, body, direct, *, method=None):
    try:
        request = Request(BASE + path, data=body, headers=headers, method=method)
        # Select a route for this invocation only. Keep TLS checks enabled and
        # never retry a credential-bearing request over a different route.
        opener = build_opener(NoRedirect(), ProxyHandler({})) if direct else build_opener(NoRedirect())
        with opener.open(request, timeout=25) as response:
            response_headers = response.headers
            result = json.loads(response.read(2_000_000))
    except HTTPError as error:
        # Feishu can send its diagnostic code inside an HTTP 400 response.
        # Suppress the URL and raw response, including tokens and request details.
        data = None
        with error:
            try:
                data = json.loads(error.read(65536))
            except (ValueError, OSError):
                pass
        raise refusal(stage, data, error.code, headers=error.headers) from None
    except (URLError, OSError, ValueError):
        raise ProbeError(f"{stage} failed. Check the network or response format.") from None
    if not isinstance(result, dict) or result.get("code") != 0:
        raise refusal(stage, result, headers=response_headers)
    return result


def authenticate(app_id, secret, request=call):
    response = request("App authentication", "/auth/v3/tenant_access_token/internal",
                       credentials={"app_id": app_id, "app_secret": secret})
    access = response.get("tenant_access_token")
    if not isinstance(access, str) or not access or not access.isprintable():
        raise ProbeError("The app did not receive a tenant token.")
    return access


def connect(link, app_id, secret, request=call):
    kind, key = target(link)
    access = authenticate(app_id, secret, request)
    if kind == "wiki":
        info = request("Wiki lookup", "/wiki/v2/spaces/get_node?token=" + key, auth=access)
        node = info.get("data", {}).get("node", {})
        if node.get("obj_type") != "sheet":
            raise ProbeError("Expected a spreadsheet node. Select the sheet itself.")
        key = node.get("obj_token")
        if not isinstance(key, str) or not TOKEN.fullmatch(key):
            raise ProbeError("The wiki node did not resolve to a spreadsheet token.")
    return key, access


def list_sheets(key, access, request=call):
    info = request("Sheet list", "/sheets/v3/spreadsheets/" + key + "/sheets/query", auth=access)
    pages = info.get("data", {}).get("sheets")
    if not isinstance(pages, list) or not pages:
        raise ProbeError("The target has no visible sheets.")
    return pages


def inspect_tabs(link, pages):
    kind, _ = target(link)
    titles = {page.get("title") for page in pages if isinstance(page, dict)}
    titles = {LIVE_NAMES.get(name,name) for name in titles}
    selected = parse_qs(urlsplit(link.strip()).query).get("sheet", [])
    found = any(isinstance(p, dict) and p.get("sheet_id") == selected[0] for p in pages) if selected else None
    required = ZH_REQUIRED if '配方投稿' in titles else EXPECTED_TABS
    if required is EXPECTED_TABS and MIRROR_TITLES[22] not in titles:
        required = EXPECTED_TABS - {MIRROR_TITLES[22]}
    result = {"tabs": len(pages), "missing": sorted(required - titles), "wiki": kind == "wiki",
              "linked_tab": found}
    if required is not EXPECTED_TABS:
        result["required"] = len(required)
    return result


def probe(link, app_id, secret, request=call, *, reference=None):
    key, access = connect(link, app_id, secret, request)
    pages = list_sheets(key, access, request)
    result = inspect_tabs(link, pages)
    if reference is not None:
        if result["missing"] or result["linked_tab"] is False:
            raise ProbeError("Target tabs do not match the mirror. No cell data read.")
        result["verification"] = feishu_verify.verify(reference, pages, key, partial(request, auth=access))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?")
    login_options = parser.add_mutually_exclusive_group()
    login_options.add_argument("--remember", action="store_true",
                               help="Save or replace the verified mirror login for this Windows user.")
    login_options.add_argument("--forget", action="store_true",
                               help="Remove the local Windows login without contacting Feishu.")
    login_options.add_argument("--fresh", action="store_true",
                               help="Ignore the saved login for this invocation without replacing it.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--auth-only", action="store_true",
                      help="Test token issuance only. No document link or document access needed.")
    mode.add_argument("--verify", type=Path, metavar="MIRROR.xlsx",
                      help="Compare A:B and L:O in all three libraries with the local imported mirror.")
    parser.add_argument("--show-log-id", action="store_true",
                        help="On refusal, show the request ID for Feishu log search if available.")
    parser.add_argument("--direct", action="store_true",
                        help="Use a direct HTTPS connection without urllib proxies for this run only.")
    args = parser.parse_args()
    if args.forget and (args.url or args.verify or args.auth_only):
        parser.error("Run --forget on its own.")
    if args.remember and args.auth_only:
        parser.error("--remember requires a mirror check. Omit --auth-only.")
    app_id = secret = None
    try:
        if args.forget:
            feishu_login.forget()
            print("No saved Feishu mirror login remains on this profile.")
            return 0
        reference = feishu_verify.snapshot(args.verify) if args.verify else None
        login = resolve_login(args)
        app_id, secret = login.app_id, login.secret
        request = partial(call, direct=args.direct)
        if args.auth_only:
            authenticate(app_id, secret, request)
            print("App authentication OK. No document request was made.")
            return 0
        result = probe(login.url, app_id, secret, request, reference=reference)
        if args.remember:
            if result["missing"] or result["linked_tab"] is False:
                raise ProbeError("Mirror tabs do not match. The saved login was not changed.")
            if "verification" not in result or not result["verification"][1]:
                feishu_login.save(login)
                print("Mirror URL and app credentials saved for this Windows user.")
            else:
                print("Verification found differences. The saved login was not changed.")
    except (feishu_verify.VerificationError, feishu_login.LoginError) as error:
        print(error, file=sys.stderr)
        return 1
    except ProbeError as error:
        print(error, file=sys.stderr)
        if args.show_log_id and error.request_id:
            name, value = error.request_id
            if value not in (app_id, secret):
                print(f"{name}: {value}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        return 1
    print("Read-only connection OK. Tabs:", result["tabs"])
    required = result.get('required', len(EXPECTED_TABS))
    print(f"Mirror tabs matched: {required - len(result['missing'])}/{required}")
    if result["missing"]:
        print("Missing mirror tabs:", ", ".join(result["missing"]))
    if result["linked_tab"] is not None:
        print("Linked tab found." if result["linked_tab"] else "The linked tab was not found in the sheet list.")
    if "verification" in result:
        counts, issues, examples = result["verification"]
        print(f"PT rows: {counts['matched']}/{counts['recipes']}")
        for name in ("Plotter", "Bilibili"):
            print(f"{name} URLs: {counts[name + '_matched']}/{counts[name]}")
        if issues:
            print("Review:", ", ".join(f"{key} ({count})" for key, count in sorted(issues.items())))
            print("Examples:", " | ".join(examples))
            return 2
        print("Library check passed (A:B, L:O). No cells written.")
    else:
        print("No cell data read. Write access and reviewer protections have not been tested.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
