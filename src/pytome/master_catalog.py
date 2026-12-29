"""Stable recipe identities for the community workbook.

The ledger is append-only. Store it with the workbook, across publications.
Sheet coordinates are locations, never recipe identities.
"""
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal

from . import legendary
from .recipes import Potion, Recipe

Family = Literal["Single", "Legendary", "Other"]
LEGENDARY = {tuple(v): k.replace("_", "-") for k, v in vars(legendary).items()
             if isinstance(v, Potion)}


def family(recipe: Recipe) -> Family:
    tiers = tuple(recipe.effect_tier_list)
    if sum(t > 0 for t in tiers) == 1:
        return "Single"
    return "Legendary" if tiers in LEGENDARY else "Other"


def identity(recipe: Recipe) -> str:
    """Use canonical game IDs and quantities. Source rows, prices and routes can change."""
    parts = [str(int(recipe.base))]
    for vector in (recipe.effect_tier_list, recipe.ingredient_num_list, recipe.salt_grain_list):
        parts.append(",".join(f"{i}={int(n) if int(n) == n else n}" for i, n in enumerate(vector) if n))
    return "|".join(parts)


@dataclass(frozen=True)
class Address:
    uid: str
    tab: Family
    row: int


def assign_addresses(recipes: Iterable[Recipe], previous: Mapping[str, Address]) -> dict[str, Address]:
    """Allocate a new cell once, leaving discontinued IDs and rows reserved."""
    ledger = dict(previous)
    occupied = {(a.tab, a.row) for a in ledger.values()}
    ids = {a.uid for a in ledger.values()}
    if len(occupied) != len(ledger) or len(ids) != len(ledger):
        raise ValueError("Duplicate address or ID in the master catalog")
    if any(a.row < 5 or not a.uid.startswith("PT-") or not a.uid[3:].isdigit()
           or a.tab not in ("Single", "Legendary", "Other") for a in ledger.values()):
        raise ValueError("Invalid master catalog entry")
    last = max((int(uid[3:]) for uid in ids), default=0)
    ends = {tab: max((a.row for a in ledger.values() if a.tab == tab), default=4)
            for tab in ("Single", "Legendary", "Other")}
    for recipe in recipes:
        if recipe.hidden:
            continue
        key = identity(recipe)
        if key in ledger:
            continue
        tab = family(recipe)
        last += 1
        ends[tab] += 1
        ledger[key] = Address(f"PT-{last:05d}", tab, ends[tab])
    return ledger


def collect_discussions(comments: Iterable[dict], ledger: Mapping[str, Address],
                        previous: Mapping[str, str]) -> tuple[dict[str, str], list[str]]:
    """Index native Drive threads by the exact quoted ID. Keep uncertain matches for review.

    Reply text and identities stay with the original thread. A Drive anchor is opaque.
    """
    ids = {a.uid for a in ledger.values()}
    bindings = dict(previous)
    review = []
    for thread in comments:
        tid = thread["id"]
        if thread.get("deleted"):
            continue
        quoted = ((thread.get("quotedFileContent") or {}).get("value") or "").strip()
        existing = bindings.get(tid)
        if existing in ids and (not quoted or quoted == existing):
            continue
        if existing is None and quoted in ids:
            bindings[tid] = quoted
        else:
            review.append(tid)
    return bindings, review
