"""Community challenge permissions, from narrowest to broadest within a field.

The values of a rule are allowed cases, not observations about how a potion
was made. The intersection of any two rules is named. A union may need to
be rounded up to the smallest named rule that contains it.
"""
from __future__ import annotations

from functools import lru_cache


# Keep a visible distinction between a known lack of restrictions and a
# missing observation. Older route lists used the em dash for missing data.
UNRESTRICTED = "–"

# Keep storage codes separate from English display names. The last rule of
# each field permits all cases. Cases are local to that field.
_RULES = {
    "Amount": {
        "Z": ("Zero", "zero"),
        "B": ("Mono", "zero one"),
        "H": ("Highlander", "zero one distinct"),
        "L": ("Lowlander", "zero one repeated"),
        "A": (UNRESTRICTED, "zero one distinct repeated mixed"),
    },
    "Type": {
        "P": ("Salt-only", ""),
        "CaH": ("Card. herbs", "cardinal-herb"),
        "CaF": ("Card. fungi", "cardinal-fungus"),
        "Ca": ("Cardinal", "cardinal-herb cardinal-fungus"),
        "H": ("Herbs", "cardinal-herb herb"),
        "F": ("Fungi", "cardinal-fungus fungus"),
        "Cr": ("Crystals", "crystal"),
        "O": ("Organic", "cardinal-herb cardinal-fungus herb fungus"),
        "M": (UNRESTRICTED, "cardinal-herb cardinal-fungus herb fungus crystal"),
    },
    "Heat": {
        "C": ("Cold", "none"),
        "L": ("Whirl", "none travel"),
        "T": ("Teleport", "none teleport"),
        "H": (UNRESTRICTED, "none travel teleport"),
    },
    "Base use": {
        "D": ("Dry", "none"),
        "W": (UNRESTRICTED, "none pour"),
    },
    "Grind": {
        "P": ("Salt-only", ""),
        "W-": ("Whole", "whole"),
        "F": ("Full", "full"),
        # "crack" denotes this ingredient's own stable wall-crack limit.
        # There is no universal grindPercent for this state.
        "C": ("Crack", "crack"),
        "W+": ("Whole+", "whole crack"),
        "CF": ("Crack & Full", "crack full"),
        "E-": ("Extreme", "whole full"),
        "E+": ("Extreme+", "whole full crack"),
        "A": (UNRESTRICTED, "whole full crack partial"),
    },
    "Salt": {
        "Du": ("None", ""),
        "De": ("Void", "void"),
        "I": ("Life", "life"),
        "So": ("Sun", "sun"),
        "L": ("Moon", "moon"),
        "Sc": ("Philo", "philosopher"),
        "G": ("Moon & Sun", "moon sun"),
        "R": (UNRESTRICTED, "void moon sun life philosopher"),
    },
    "Stir": {
        "W": ("Wasteless", "finished"),
        "N": (UNRESTRICTED, "finished unfinished"),
    },
}

PERMISSIONS = {
    field: {code: frozenset(cases.split()) for code, (_, cases) in rules.items()}
    for field, rules in _RULES.items()
}
DEFAULTS = {field: next(reversed(rules)) for field, rules in _RULES.items()}
CHALLENGES = {
    field: {code: name for code, (name, _) in rules.items()}
    for field, rules in _RULES.items()
}
# These two historical values were outside the original specification. Keep
# them available for literal search, without inventing an additional rule.
for _field in ("Type", "Stir"):
    CHALLENGES[_field]["A"] = "Legacy A"

# Earlier English exports use these longer labels. Keep them out of menus.
_OLD_LABELS = {
    "Amount": {"At most one": "B", "Up to 1": "B", "Any amount": "A"},
    "Type": {
        "No ordinary items": "P", "Cardinal herbs": "CaH", "Cardinal fungi": "CaF", "Crystalline": "Cr",
        "Herbal": "H", "Fungal": "F", "Any type": "M",
    },
    "Heat": {"Lukewarm": "L", "Any heat": "H"},
    "Base use": {"Pour allowed": "W"},
    "Grind": {
        "No ordinary items": "P", "Whole only": "W-", "Full grind": "F", "Crack only": "C",
        "Whole or crack": "W+", "Crack or full": "CF", "Whole or full": "E-", "Stable only": "E+",
        "Any grind": "A", "Full+": "CF", "Crack/Full": "CF",
    },
    "Salt": {
        "Salt-free": "Du", "Void only": "De", "Life only": "I", "Sun only": "So", "Moon only": "L",
        "Philosopher’s only": "Sc", "Moon or Sun": "G", "Moon/Sun": "G", "Any salt": "R",
    },
    "Stir": {"Any stirring": "N"},
}
_CODES = {
    field: {part.casefold(): code for code, label in choices.items() for part in (code, label)}
    for field, choices in CHALLENGES.items()
}

for _field, _labels in _OLD_LABELS.items():
    _CODES[_field].update({label.casefold(): code for label, code in _labels.items()})
    _CODES[_field]["any"] = DEFAULTS[_field]
    for _code, _label in CHALLENGES[_field].items():
        if " & " in _label:
            for _separator in ("&", " and "):
                _CODES[_field][_label.casefold().replace(" & ", _separator)] = _code

MONO_HINT = (
    "Mono means one unit of one ordinary ingredient. Regular searches include Zero. "
    "Select Exact codes for exactly one unit. Lowlander allows any quantity of one kind."
)
HEAT_HINT = (
    "Whirl allows heating only to move along a whirlpool. Teleport allows heating only to teleport. "
    "Cold meets both limits. Choose – if both uses are allowed."
)
GRIND_HINT = (
    "Crack is the ingredient’s own wall-crack limit, usually a very light grind. "
    "Crack & Full allows either level per portion. Both may appear in one brew. "
    "Extreme allows whole or fully ground ingredients. Whole+ and Extreme+ also allow Crack."
)


def normalize_code(field: str, value: str) -> str:
    """Read a field-specific label or code. Legacy blanks remain unknown."""
    if not isinstance(value, str):
        raise ValueError(f"Expected text for {field}.")
    token = value.strip().replace("−", "-")
    if not token:
        return ""
    if token in ("-", "–", "—"):
        return DEFAULTS[field]
    try:
        return _CODES[field][token.casefold()]
    except KeyError:
        raise ValueError(f"Unknown {field} challenge.") from None


def qualifies(field: str, code: str, want: str, *, exact: bool = False) -> bool:
    """Check one allowance. The empty selector also admits unknown values."""
    if not want:
        return True
    if code == want:
        return code in CHALLENGES[field]
    if exact or not code:
        return False
    rules = PERMISSIONS[field]
    if code not in rules or want not in rules:
        return code in CHALLENGES[field] and want == DEFAULTS[field]
    return rules[code] <= rules[want]


def _bound(field: str, cases: frozenset[str]) -> str:
    rules = PERMISSIONS[field]
    candidates = [code for code, allowed in rules.items() if cases <= allowed]
    smallest = min(candidates, key=lambda code: len(rules[code]))
    if not all(rules[smallest] <= rules[code] for code in candidates):
        raise ValueError(f"No unique upper bound for {field}.")
    return smallest


def grind_rule(levels) -> str:
    """Narrowest allowance for verified portions of ONE brew, never across routes.

    Supply 'whole', 'crack', 'full' or 'partial' for each portion. An unknown
    level cannot be inferred from a percentage without an ingredient reference.
    An empty sequence represents a confirmed brew with no ordinary ingredients.
    """
    observed = frozenset(levels)
    if not observed <= PERMISSIONS["Grind"]["A"]:
        raise ValueError("Unknown grind level.")
    return _bound("Grind", observed)


@lru_cache(maxsize=512)
def meet(field: str, left: str, right: str) -> str:
    """The rule satisfying both restrictions, ordered by set inclusion."""
    rules = PERMISSIONS[field]
    intersection = rules[left] & rules[right]
    result = _bound(field, intersection)
    if rules[result] != intersection:
        raise ValueError(f"Missing intersection for {field}.")
    return result


@lru_cache(maxsize=512)
def join(field: str, left: str, right: str) -> str:
    """The least named relaxation covering both rules."""
    rules = PERMISSIONS[field]
    return _bound(field, rules[left] | rules[right])
