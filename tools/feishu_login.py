"""Optional per-user Feishu mirror login on Windows. No plaintext fallback."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile


class LoginError(Exception):
    pass


@dataclass(frozen=True, repr=False)
class Login:
    url: str
    app_id: str
    secret: str


def location() -> Path:
    root = Path(os.getenv("LOCALAPPDATA", ""))
    if sys.platform != "win32" or not root.is_absolute():
        raise LoginError("Saved logins require Windows and a local user profile.")
    return root / "pyTome" / "feishu" / "mirror.dpapi"


def _dpapi(data: bytes, *, decrypt: bool) -> bytes:
    """Use Windows DPAPI with the current user's profile, never machine scope."""
    import ctypes as ct
    from ctypes import wintypes as wt

    class Blob(ct.Structure):
        _fields_ = [("size", wt.DWORD), ("data", ct.c_void_p)]

    crypt = ct.WinDLL("crypt32.dll", winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
    free = ct.WinDLL("kernel32.dll", winmode=0x800).LocalFree
    free.argtypes = [ct.c_void_p]
    free.restype = ct.c_void_p
    operation = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    # Optional description, entropy, reserved pointer and UI prompt are all NULL.
    operation.argtypes = [ct.POINTER(Blob), ct.c_void_p, ct.c_void_p, ct.c_void_p,
                          ct.c_void_p, wt.DWORD, ct.POINTER(Blob)]
    operation.restype = wt.BOOL
    buf = ct.create_string_buffer(data)
    source = Blob(len(data), ct.addressof(buf))
    result = Blob()
    try:
        if not operation(ct.byref(source), None, None, None, None, 1, ct.byref(result)):  # UI_FORBIDDEN
            raise LoginError("Windows could not protect or unlock the Feishu login. "
                             "Use --fresh for a temporary login or --remember to replace it.")
        return ct.string_at(result.data, result.size)
    finally:
        ct.memset(ct.addressof(buf), 0, len(buf))
        if result.data:
            ct.memset(result.data, 0, result.size)
            free(result.data)


def load() -> Login | None:
    if sys.platform != "win32" or not os.getenv("LOCALAPPDATA"):
        return None
    path = location()
    try:
        with path.open("rb") as f:
            data = f.read(65537)
    except FileNotFoundError:
        return None
    except OSError:
        raise LoginError("Cannot read the saved Feishu login. Try --fresh.") from None
    try:
        if not data or len(data) > 65536:
            raise ValueError
        obj = json.loads(_dpapi(data, decrypt=True))
        if not isinstance(obj, dict) or obj.get("version") != 1:
            raise ValueError
        fields = (obj["url"], obj["app_id"], obj["secret"])
        if not all(isinstance(x, str) and x.strip() for x in fields):
            raise ValueError
        return Login(*fields)
    except (ValueError, KeyError, OSError):
        raise LoginError("Cannot decode the saved Feishu login. Use --remember to replace it.") from None


def save(login: Login) -> None:
    path = location()
    data = json.dumps(dict(version=1, url=login.url, app_id=login.app_id, secret=login.secret)).encode()
    temp = None
    try:
        encrypted = _dpapi(data, decrypt=False)
        if not encrypted or len(encrypted) > 65536:
            raise LoginError("Cannot save this Feishu login.")
        path.parent.mkdir(parents=True, exist_ok=True)
        # Only ciphertext ever reaches disk. A failed update leaves the old file intact.
        with NamedTemporaryFile(dir=path.parent, delete=False, suffix=".dpapi") as output:
            temp = Path(output.name)
            output.write(encrypted)
        temp.replace(path)
    except OSError:
        raise LoginError("Could not store the Feishu login in the Windows user profile.") from None
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def forget() -> None:
    try:
        location().unlink(missing_ok=True)
    except OSError:
        raise LoginError("Could not remove the saved Feishu login.") from None
