"""Compare recorded Plotter actions locally, without visiting a route or simulating it."""

from __future__ import annotations

import base64
import json
import math
import re
import struct
import zlib
from itertools import zip_longest
from urllib.parse import parse_qs, urlsplit


def decode_binary_route(payload: bytes) -> dict:
    """Read the observed V2 binary layout after bounded zlib decompression.

    Only accept verified record shapes. Unknown extensions, including scripts,
    must not yield a partial route that looks like a complete ingredient list.
    """
    offset = 0

    def take(size: int) -> bytes:
        nonlocal offset
        if offset + size > len(payload):
            raise ValueError("Truncated Plotter V2 data")
        offset += size
        return payload[offset - size:offset]

    def uint(size: int) -> int:
        return int.from_bytes(take(size), "big")

    def number() -> float:
        value, = struct.unpack(">d", take(8))
        if not math.isfinite(value):
            raise ValueError("Invalid Plotter V2 measurement")
        return value

    dataset = take(uint(4)).decode("utf-8")
    base = take(uint(4)).decode("utf-8")
    if not dataset.strip() or base not in ("water", "oil", "wine") or take(8) != bytes(8):
        raise ValueError("Unsupported Plotter V2 header")
    ingredients = [take(uint(1)).decode("utf-8") for _ in range(uint(2))]
    if any(not name.strip() for name in ingredients):
        raise ValueError("Missing Plotter V2 ingredient name")
    count = uint(4)
    if count > 10000:
        raise ValueError("Too many Plotter V2 steps")
    distances = {(3, 2): "heat-vortex", (4, 1): "pour-solvent", (5, 1): "stir-cauldron"}
    steps = []
    for _ in range(count):
        kind, version = take(2)
        if (kind, version) == (0, 1):
            index, grind = uint(1), number()
            if index >= len(ingredients) or not 0 <= grind <= 1:
                raise ValueError("Invalid Plotter V2 ingredient")
            step = dict(type="add-ingredient", ingredientId=ingredients[index], grindPercent=grind, version=version)
        elif (kind, version) == (1, 1):
            salt = uint(1)
            if salt > 1:
                raise ValueError("Unknown Plotter V2 rotation salt")
            step = dict(type="add-rotation-salt", salt=("sun", "moon")[salt], grains=uint(2), version=version)
        elif (kind, version) in distances:
            step = dict(type=distances[kind, version], distance=number(), version=version)
        elif (kind, version) == (6, 0):
            step = dict(type="set-position", x=number(), y=number())
        else:
            raise ValueError("Unsupported Plotter V2 step")
        steps.append(step)
    if offset != len(payload):
        raise ValueError("Trailing Plotter V2 data")
    return dict(datasetId=dataset, potionBaseId=base, plotItems=steps)


def read_route(url: str) -> tuple[str, list[dict]] | None:
    """Return the recorded map and actions. Old V0 shares omit the map."""
    # Links in public workbooks can contain arbitrary payloads. Preview only known
    # share versions, with the same input and expansion limits as the sheet editor.
    if len(url) > 48_000:
        return None
    try:
        parsed = urlsplit(url)
        if (parsed.scheme not in ("http", "https") or parsed.netloc not in ("potionous.app", "beta.potionous.app")
                or parsed.path.rstrip("/") != "/plotter"):
            return None
        (data,) = parse_qs(parsed.query, keep_blank_values=True).get("data", [])
        token = data.rstrip(".=")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", token) or len(data) - len(token) > 2:
            return None
        raw = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
        if not raw or raw[0] not in (0, 1, 2):
            return None
        inflater = zlib.decompressobj()
        decoded = inflater.decompress(raw[1:], 512 * 1024 + 1)
        if not inflater.eof or inflater.unused_data or len(decoded) > 512 * 1024:
            return None
        route = decode_binary_route(decoded) if raw[0] == 2 else json.loads(decoded.decode("utf-8"))
        base = ""
        if raw[0] in (1, 2):
            if not isinstance(route, dict):
                return None
            base = route.get("potionBaseId", "")
            if not isinstance(base, str):
                return None
            steps = route.get("plotItems")
        else:
            steps = route
        if isinstance(steps, list) and all(
            isinstance(s, dict) and isinstance(s.get("type"), str)
            and all(not isinstance(v, (dict, list)) or k == "position" for k, v in s.items())
            and ("position" not in s or (isinstance(s["position"], dict)
                 and all(type(v) in (int, float) for v in s["position"].values())))
            for s in steps
        ):
            return base, steps
    except (ValueError, RecursionError, zlib.error):
        pass
    return None


def _read_steps(url: str) -> list[dict] | None:
    route = read_route(url)
    return route[1] if route else None


def _action(step: dict | None) -> str:
    if step is None:
        return "End of route"
    kind = step["type"]
    label = {"pour-solvent": "Pour", "stir-cauldron": "Stir", "heat-vortex": "Heat",
             "set-rotation": "Rotate", "void-salt": "Void", "set-position": "Position"}.get(kind, "Other action")
    field = "distance"
    if kind == "add-ingredient":
        ingredient = step.get("ingredientId")
        label = ingredient if isinstance(ingredient, str) and re.fullmatch(r"[a-zA-Z' ]{1,32}", ingredient) else "Grind"
        field = "grindPercent"
    elif kind in ("add-rotation-salt", "void-salt"):
        if kind == "add-rotation-salt":
            label = "Sun" if step.get("salt") == "sun" else "Moon" if step.get("salt") == "moon" else "Salt"
        field = "grains"
    elif kind == "set-rotation":
        field = "angle"
    value = step.get(field)
    if type(value) not in (int, float) or not -1e9 <= value <= 1e9:
        return label
    return f"{label} {value * 100:.8g}%" if field == "grindPercent" else f"{label} {value:.8g}"


def compare_routes(urls: list[str]) -> tuple[str, list[str]]:
    """Return a shared comparison heading and one short label per URL in original order."""
    routes = [_read_steps(url) for url in urls]
    heading = "Recorded steps"
    labels = ["Preview unavailable" if steps is None else f"{len(steps)} steps" for steps in routes]
    valid = [steps for steps in routes if steps is not None]
    if len(valid) > 1:
        for n, actions in enumerate(zip_longest(*valid), 1):
            if any(action != actions[0] for action in actions[1:]):
                heading = f"First difference at step {n}"
                summaries = iter(map(_action, actions))
                labels = [next(summaries) if steps is not None else "Preview unavailable" for steps in routes]
                break
        else:
            heading = "Same recorded steps"
    for i, url in enumerate(urls):
        if url.startswith(("https://beta.potionous.app/", "http://beta.potionous.app/")):
            labels[i] += " · Beta"
    return heading, labels
