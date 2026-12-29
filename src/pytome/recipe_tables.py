"""Selection rules shared by the strong potion and alchemy machine tables."""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from math import isfinite

from .effects import Effects, PotionBases
from .recipes import Recipe


def salt_free_bases(target: Sequence[int]) -> tuple[PotionBases, ...]:
    """All target tiers must be attainable together on the same map."""
    required = [(effect, tier) for effect, tier in zip(Effects, target, strict=True) if tier]
    return tuple(
        base for base in PotionBases if base != PotionBases.Unknown
        and all(tier <= effect.dull_reachable_tier(base) for effect, tier in required)
    )


class RecipeTables:
    """Index a merged library by exact effect tiers, keeping the first record on ties."""

    def __init__(self, recipes: Iterable[Recipe]) -> None:
        self._by_tier: dict[tuple[int, ...], list[Recipe]] = defaultdict(list)
        for recipe in dict.fromkeys(recipes):
            if not recipe.hidden:
                self._by_tier[tuple(recipe.effect_tier_list)].append(recipe)

    def candidates(self, target: Sequence[int], mode: str) -> list[Recipe] | None:
        """Return None for an impossible target and an empty list for missing data."""
        pool = self._by_tier.get(tuple(target), [])
        if mode == "Normal":
            return list(pool)
        if mode == "Highlander":
            return [r for r in pool if max(r.ingredient_num_list) <= 1]
        if mode == "Dull":
            bases = salt_free_bases(target)
            if not bases:
                return None
            return [r for r in pool if r.base in bases and not any(r.salt_grain_list)]
        raise ValueError(f"Unknown recipe mode {mode!r}")


def grains_per_input(rates: Iterable[float], input_value: float = 1.0) -> tuple[float, ...]:
    """Convert balanced per-grain costs into yield per ingredient or Lifeleaf price."""
    rates = tuple(rates)
    if any(not isfinite(v) or v <= 0 for v in (*rates, input_value)):
        raise ValueError("Salt rates and the input value must be finite and positive")
    return tuple(input_value / rate for rate in rates)
