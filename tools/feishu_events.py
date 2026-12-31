"""Receive only file-change hints for the configured Feishu mirror."""
from __future__ import annotations

import argparse
from collections import deque
import logging
import os
import sys
from threading import Event, Lock, Thread
from time import monotonic, sleep

from . import feishu_check as check, feishu_login


def configuration():
    settings = [os.environ.get("TOME_FEISHU_" + field, "").strip()
                for field in ("URL", "APP_ID", "APP_SECRET")]
    if any(settings):
        if not all(settings):
            raise check.ProbeError("Set all three Feishu service variables or use the saved Windows login.")
        return feishu_login.Login(check.mirror_url(settings[0]), *settings[1:])
    login = feishu_login.load()
    if not login:
        raise check.ProbeError("Save a verified mirror login or supply all three service variables.")
    return login


class Changes:
    """Acknowledge promptly. Coalesce bursts and avoid accumulating documents or editor IDs."""

    def __init__(self, app, sheet, *, reconcile=False):
        self.app = app
        self.sheet = sheet
        self.pending = Event()
        self.ready = Event()
        self.failed = Event()
        self.reconcile = reconcile
        self._mutex = Lock()
        self._seen = deque(maxlen=256)

    def receive(self, data):
        header, event = getattr(data, "header", None), getattr(data, "event", None)
        key = getattr(header, "event_id", None)
        if (not isinstance(key, str) or not 1 <= len(key) <= 256
                or getattr(header, "app_id", None) != self.app
                or getattr(header, "event_type", None) != "drive.file.edit_v1"
                or getattr(event, "file_type", None) != "sheet"
                or getattr(event, "file_token", None) != self.sheet):
            return
        with self._mutex:
            if key not in self._seen:
                self._seen.append(key)
                self.pending.set()

    def wait(self, timeout):
        if not self.pending.wait(timeout):
            return False
        with self._mutex:
            self.pending.clear()
        return True


class Status(logging.Handler):
    """The SDK's default logs include the full connection URL. Never forward it."""
    def __init__(self, changes):
        super().__init__()
        self.changes = changes

    def emit(self, record):
        if "disconnected to " in record.getMessage():
            self.changes.ready.clear()
            print("Feishu WebSocket disconnected.", flush=True)
        elif "connected to wss://" in record.getMessage():
            self.changes.ready.set()
            print("Feishu WebSocket connected.", flush=True)
        elif record.levelno >= logging.ERROR:
            print("Feishu SDK connection or dispatch error.", file=sys.stderr, flush=True)


def listen(login, changes):
    try:
        import lark_oapi as lark
        from lark_oapi.core.log import logger
    except ImportError:
        raise check.ProbeError("Install the official lark-oapi package for long connections.") from None
    logger.handlers[:] = [Status(changes)]
    logger.propagate = False
    listener = (lark.EventDispatcherHandler.builder("", "")
                .register_p2_drive_file_edit_v1(changes.receive).build())
    client = lark.ws.Client(login.app_id, login.secret, event_handler=listener)
    if changes.reconcile:
        client.on_reconnected = changes.pending.set
    client.start()


def start_listener(login, key, *, reconcile=False):
    changes = Changes(login.app_id, key, reconcile=reconcile)

    def connect():
        try:
            listen(login, changes)
        except Exception as error:
            print("Could not run the Feishu SDK.", type(error).__name__, file=sys.stderr, flush=True)
        finally:
            changes.failed.set()
            changes.pending.set()

    Thread(target=connect, daemon=True, name="FeishuEvents").start()
    deadline = monotonic() + 150
    while not changes.ready.wait(0.3):
        if changes.failed.is_set() or monotonic() >= deadline:
            raise check.ProbeError("WebSocket unavailable. Check SDK, connection and app settings.")
    return changes


def watch(login, api, direct, seconds, rescan, poll_only=False):
    from .feishu_pilot import Pilot
    from .feishu_trial import Session, inventory, require
    from .build_mirror import MIRROR_TITLES
    changes = (Changes(login.app_id, api._key) if poll_only else
               start_listener(login, api._key))
    titles = inventory(api.sheets())
    selected = [(sid, title) for n in (20,21) for sid,title in titles.items() if title == MIRROR_TITLES[n]]
    require(len(selected) == 2 and len(set(t for _,t in selected)) == 2, "Queue tabs not unique.")
    pilot = Pilot(api, selected)
    print("Watching paired tickets in preview mode:", len(pilot.previous), flush=True)
    started = refreshed = monotonic()
    while not seconds or monotonic()-started < seconds:
        timeout = max(0, seconds - (monotonic()-started)) if seconds else None
        if rescan:
            timeout = min(rescan, timeout) if seconds else rescan
        notified = changes.wait(timeout)
        if (not notified and not rescan) or (seconds and monotonic()-started >= seconds):
            break
        require(not changes.failed.is_set(), "Listener stopped.")
        if notified:
            sleep(1)
            changes.wait(0)
        if monotonic()-refreshed >= 3600:
            renewed = Session(login, direct)
            require(renewed._key == api._key, "Mirror changed.")
            pilot.api = renewed
            refreshed = monotonic()
        result = pilot.tick()
        print("Mirror notice." if notified else "Periodic check.", "Preview changes:", len(result), flush=True)
        for ticket, action in result:
            print(ticket, action, flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--direct", action="store_true", help="Direct REST calls, SDK controls WebSocket routing.")
    p.add_argument("--seconds", type=int, default=0, help="Stop the preview after this many seconds.")
    p.add_argument("--rescan", type=int, default=0, help="Optional diagnostic polling interval. Off by default.")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--subscribe", action="store_true", help="Subscribe this app to the saved mirror only.")
    mode.add_argument("--check", action="store_true", help="Read the subscription and validate both queue layouts.")
    mode.add_argument("--poll-only", action="store_true", help="Run a read-only preview without an SDK connection.")
    args = p.parse_args()
    if args.seconds < 0 or (args.rescan and not 10 <= args.rescan <= 1800) or (args.poll_only and not args.rescan):
        p.error("Check the preview duration and rescan interval.")
    try:
        from .feishu_trial import Session, require
        login = configuration()
        api = Session(login, args.direct)
        layout = check.inspect_tabs(login.url, api.sheets())
        require(not layout["missing"] and layout["linked_tab"] is not False, "Mirror mismatch.")
        if args.check:
            from .feishu_pilot import snapshot
            from .build_mirror import MIRROR_TITLES
            from .feishu_trial import inventory
            status = check.call("Subscription check", "/drive/v1/files/" + api._key +
                                "/get_subscribe?file_type=sheet", auth=api._auth, direct=args.direct)
            active = status.get("data", {}).get("is_subscribe") is True
            print("Subscribed:", active, flush=True)
            sheet_ids = {v:k for k,v in inventory(api.sheets()).items()}
            print("Paired tickets:", len(snapshot(api, [sheet_ids[MIRROR_TITLES[n]] for n in (20,21)])))
            return 0 if active else 2
        if args.subscribe:
            path = "/drive/v1/files/" + api._key + "/subscribe?file_type=sheet"
            check._send("Subscribe to mirror", path, {"Authorization": "Bearer " + api._auth,
                        "Content-Type": "application/json"}, b"{}", args.direct, method="POST")
            print("Mirror subscription confirmed. No cell changes.")
            return 0
        print("Target verified. Starting", "polling." if args.poll_only else "listener.", flush=True)
        watch(login, api, args.direct, args.seconds, args.rescan, args.poll_only)
        return 0
    except KeyboardInterrupt:
        print("Stopped.")
        return 0
    except (feishu_login.LoginError, check.ProbeError) as error:
        print(error, file=sys.stderr)
        return 1
    except Exception as error:
        print("Event client stopped.", type(error).__name__, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
