"""Compute the English Tome from native library rows, with no desktop database writes."""
import json
import sys
from dataclasses import replace
from decimal import Decimal
from math import ceil

from . import legendary
from .common import BATCH_PRODUCTION_COST_RATE, BATCH_PRODUCTION_RATE
from .effects import Effects, PotionBases
from .ingredients import Ingredients, Salts
from .master_catalog import LEGENDARY, family
from .recipe_tables import RecipeTables, grains_per_input
from .recipes import IngredientNumList, Potion, Recipe, SaltGrainList, infer_dull_lowlander_recipes
from .salty_skirt_optimizer import _build_order_vector, solve_salt_recipes
from .sheet_preview import checked_rates, _effects


def sparse(vector):
    return [[i, n] for i, n in enumerate(vector) if n]


def schema():
    return dict(effects=[e.effect_name for e in Effects], herbs=[h.ingredient_name for h in Ingredients],
                legendary=[[code, sparse(tiers)] for tiers, code in LEGENDARY.items()])


def dense(pairs, size, limit=2**53 - 1):
    values = [0] * size
    for i, n in pairs:
        if (type(i) is not int or not 0 <= i < size or values[i] or
                type(n) is not int or not 0 < n <= limit):
            raise ValueError("Invalid or repeated recipe quantity")
        values[i] = n
    return values


def unpack(entry):
    uid, tab, _, _, _, base, tiers, herbs, salts = entry[:9]
    recipe = Recipe(PotionBases(base), Potion(dense(tiers, 41, 3)),
                    IngredientNumList(dense(herbs, 58)), SaltGrainList(dense(salts, 5)))
    # Four historical Salty X routes have an unknown base. Preserve these in
    # the existing pool. The submission parser requires a known map for new rows.
    # Other also holds named variants. Their effects still participate in
    # the same optimization as the two automatically grouped libraries.
    if (not tiers or (tab != "Other" and family(recipe) != tab) or
            not (herbs or recipe.salt_grain_list[4])):
        raise ValueError(f"Invalid master record {uid}")
    return recipe


def preserve_order(order, ids, by_id, prices, *, baseline, added_ids=()):
    """Keep published slots only when the full rounded batch remains equivalent."""
    weights = tuple(prices) if prices else (1,) * len(order.ingredient_consumption)
    old = []
    changes = {}
    for i, (choice, uid) in enumerate(zip(order.choices, ids, strict=True)):
        recipe = by_id.get(uid)
        if recipe is None or any(t < n for t, n in zip(recipe.effect_tier_list, choice.potion_signature, strict=True)):
            raise ValueError("Invalid published salt slot")
        old.append(replace(choice, recipe=recipe))
        if recipe != choice.recipe:
            changes.setdefault((recipe, choice.recipe), []).append(i)
    if not changes:
        return order

    def cost(batch):
        # Compare exact input costs as well as every salt, not floating-point LP values.
        return (sum(n * w for n, w in zip(batch.ingredient_consumption, weights, strict=True)),
                batch.salt_consumption)

    target = cost(order)
    previous = _build_order_vector(order.target_salt, old, weights)
    if cost(previous) == target:
        return previous
    if baseline:
        raise ValueError("Published salt batch differs from the calculated baseline")
    # A solver can exchange ingredients between different slots. Restoring
    # just one slot can violate the rounded optimum even when restoring the
    # whole group is free. First keep only the newly selected submissions.
    new_recipes = {by_id[uid] for uid in added_ids}
    unrelated = [i for (_, new), indices in changes.items() if new not in new_recipes for i in indices]
    for indices in [unrelated, *changes.values()]:
        if not indices or all(order.choices[i].recipe == old[i].recipe for i in indices):
            continue
        trial = list(order.choices)
        for i in indices:
            trial[i] = old[i]
        candidate = _build_order_vector(order.target_salt, trial, weights)
        if cost(candidate) == target:
            order = candidate
    return order


def solve(sources, prices, published=None, *, baseline=False, added_ids=()):
    ordered = sorted(sources, key=lambda r: (_effects(r.effect_tier_list), r.base,
                                            tuple(r.ingredient_num_list), tuple(r.salt_grain_list)))
    report = solve_salt_recipes(ordered, ingredient_prices=prices)
    rates = checked_rates(report)
    by_id = {uid: recipe for recipe, uid in sources.items()}
    if published is not None and len(published) != len(Salts):
        raise ValueError("Missing salt orders")
    unit = float(prices[Ingredients.Lifeleaf]) if prices else 1
    orders = []
    for salt in Salts:
        order = report.order_vectors[salt]
        if published is not None:
            order = preserve_order(order, published[int(salt)], by_id, prices, baseline=baseline, added_ids=added_ids)
        slots = []
        for choice in order.choices:
            r = choice.recipe
            if any(t < want for t, want in zip(r.effect_tier_list, choice.potion_signature, strict=True)):
                raise ValueError("Solver selected a recipe below the required tier")
            slots.append([choice.component_group, sources[r], sparse(choice.potion_signature)])
        for field, totals in [('ingredient_num_list', order.ingredient_consumption),
                              ('salt_grain_list', order.salt_consumption)]:
            for i, total in enumerate(totals):
                combined = sum(getattr(c.recipe, field)[i] for c in order.choices)
                if total != ceil(combined * BATCH_PRODUCTION_RATE * BATCH_PRODUCTION_COST_RATE):
                    raise ValueError("Incorrect batch rounding")
        orders.append(dict(units=order.produced_units, raw=order.ingredient_cost,
                           total=order.produced_units * rates[salt], slots=slots,
                           herbs=sparse(order.ingredient_consumption), salts=sparse(order.salt_consumption)))
    return dict(orders=orders, yields=grains_per_input(rates, unit), iterations=report.iteration_count)


def ranking_key(price, uid, current):
    """Preserve a published winner only for an exact tie at the minimum cost."""
    return price, uid not in current, int(uid[3:])


def calculate(entries, prices, rates, reuse=None, incumbents=None, published=None, baseline=False, added_ids=()):
    sources = {unpack(row): row[0] for row in entries}
    if len(sources) != len(entries) or len(set(sources.values())) != len(entries):
        raise ValueError("Duplicate master recipe or ID")
    catalog = RecipeTables(sources)
    prices = [Decimal(str(p)) for p in prices]
    rates = [[Decimal(str(p)) for p in row] for row in rates]
    if len(prices) != 58 or len(rates) != 5 or any(len(row) != 2 for row in rates):
        raise ValueError("Missing ingredient or salt rates")
    values = {}
    for r in sources:
        herbs, salt = sparse(r.ingredient_num_list), sparse(r.salt_grain_list)
        values[r] = (sum(r.ingredient_num_list) + sum(q * rates[i][1] for i, q in salt),
                     sum(q * prices[i] for i, q in herbs) + sum(q * rates[i][0] for i, q in salt))

    def pick(target, mode, metric, current):
        pool = catalog.candidates(target, mode)
        if pool is None:
            return None
        if not pool:
            raise ValueError(f"Missing {mode} recipe for {_effects(target)}")
        winner = min(pool, key=lambda r: ranking_key(values[r][metric], sources[r], current))
        return [sources[winner], len(pool)]

    stages = [legendary.Nigredo, legendary.Albedo, legendary.Citrinitas, legendary.Rubedo,
              legendary.PhilosopherStone, *legendary.LEGENDARY_SALT_SUBSTANCES.values()]
    tables = {}
    for mode in ('Normal', 'Dull', 'Highlander'):
        for metric, label in enumerate(('Ing', 'Cost')):
            current = set((incumbents or {}).get(mode + label, ()))
            strong = [pick([3 if e == x else 0 for e in Effects], mode, metric, current) for x in Effects]
            machine, missing = [], []
            for stage in stages:
                choices = []
                for target in stage.required_potions:
                    selected = pick(target, mode, metric, current)
                    if selected is None:
                        missing.append(tuple(target))
                    choices.append(selected)
                parent = stages.index(stage.required_substance) if stage.required_substance else None
                machine.append([stage.name, parent, choices])
            expected = [tuple(legendary.SunSalt_3), tuple(legendary.LifeSalt_2)] if mode == 'Dull' else []
            if missing != expected or not all(strong):
                raise ValueError("Unexpected impossible slot")
            tables[mode + label] = dict(strong=strong, machine=machine)
    low = {}
    for (base, effect, herb), r in infer_dull_lowlander_recipes(sources).items():
        tier = r.effect_tier_list[effect]
        if not effect.exists_in_base(base) or tier > effect.dull_reachable_tier(base):
            raise ValueError(f"Check salt-free tiers on {sources[r]}")
        low[f'{int(base)},{int(effect)},{int(herb)}'] = [sources[r], r.ingredient_num_list[herb], tier]
    salts = reuse or [solve(sources, weights, slots, baseline=baseline, added_ids=added_ids)
                      for weights, slots in zip((None, prices), published if published is not None else (None, None),
                                                strict=True)]
    return dict(tables=tables, low=low, salts=salts,
                values={sources[r]: list(map(float, cost)) for r, cost in values.items()})


def refresh(payload):
    rows, added = payload['entries'], payload['added']
    args = payload['prices'], payload['rates']
    conflicts = []
    for entry in added:
        recipe = unpack(entry)
        if any(recipe.salt_grain_list):
            continue
        for effect in Effects:
            tier = recipe.effect_tier_list[effect]
            if not tier:
                continue
            cap = effect.dull_reachable_tier(recipe.base) if effect.exists_in_base(recipe.base) else 0
            if tier > cap:
                conflicts.append(f"{entry[4][0]} {recipe.base.base_name} {effect.effect_name} {tier} (limit {cap})")
    if conflicts:
        raise ValueError("Review salt-free tiers and salt inputs for " + ", ".join(conflicts))
    current = payload.get('incumbents')
    published = payload.get('publishedSalts')
    before = calculate(rows, *args, incumbents=current, published=published, baseline=True)
    # The solver accepts every superset of a required tier list, including
    # multi-effect recipes which do not occur in the exact-match rankings.
    requirements = {tuple(c.potion) for stage in legendary.LEGENDARY_SALT_SUBSTANCES.values()
                    for c in stage.get_legendary_components()}
    changed = any(all(t >= n for t, n in zip(r.effect_tier_list, target, strict=True))
                  for r in map(unpack, added) for target in requirements)
    after = calculate(rows + added, *args, reuse=None if changed else before['salts'],
                      incumbents=current, published=published, added_ids=[row[0] for row in added]) if added else before
    return dict(before=before, after=after, reranSolver=changed)


if __name__ == '__main__':
    result = schema() if '--schema' in sys.argv else refresh(json.load(sys.stdin))
    print(json.dumps(result, allow_nan=False, separators=(',', ':')))
