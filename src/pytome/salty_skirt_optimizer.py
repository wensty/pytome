from __future__ import annotations

import gzip
import pickle
from collections.abc import Iterable
from dataclasses import dataclass
from math import ceil, isfinite
from pathlib import Path
from typing import Any

from .common import (
    BATCH_PRODUCTION_COST_RATE,
    BATCH_PRODUCTION_RATE,
    SALT_BATCH_SIZES,
    SALT_MASTERY_MULT,
)
from .ingredients import NUMBER_OF_INGREDIENTS, NUMBER_OF_SALTS, Ingredients, Salts
from .legendary import LegendaryComponent, get_legendary_salt_components
from .recipe_database import load_recipes
from .recipes import Potion, Recipe

OBJECTIVE_MATERIALS = "materials"
OBJECTIVE_PRICE = "price"
VALID_OBJECTIVES = frozenset({OBJECTIVE_MATERIALS, OBJECTIVE_PRICE})
CACHE_SCHEMA = 5


@dataclass(frozen=True)
class OrderRecipeChoice:
    component_group: str
    potion_signature: tuple[int, ...]
    recipe: Recipe


@dataclass(frozen=True)
class SaltOrderVector:
    target_salt: Salts
    produced_units: int
    ingredient_cost: float
    ingredient_consumption: tuple[int, ...]
    salt_consumption: tuple[int, ...]
    choices: tuple[OrderRecipeChoice, ...]


@dataclass(frozen=True)
class SaltOptimizationResult:
    target_salt: Salts
    ingredient_cost: float
    ingredient_cost_per_unit: float
    #: Ingredient-slot demand per ``target_units`` of ``target_salt`` (same MILP units as order vectors).
    ingredient_units_per_target_unit: tuple[float, ...] = ()


@dataclass(frozen=True)
class SaltySkirtReport:
    order_vectors: dict[Salts, SaltOrderVector]
    per_salt_optima: dict[Salts, SaltOptimizationResult]
    #: Non-negative shadow prices from ``produced_units * p_s >= ingredient + Σ consumed * p`` LP (tool-internal units).
    equilibrium_salt_prices: dict[Salts, float]
    iteration_count: int = 0
    from_cache: bool = False
    #: ``materials`` (unit weight per herb) or ``price`` (shop gold per herb).
    objective: str = OBJECTIVE_MATERIALS


def _potion_signature(potion: Potion) -> tuple[int, ...]:
    return tuple(int(v) for v in potion)


def _recipe_signature(recipe: Recipe) -> tuple[int, ...]:
    return tuple(int(v) for v in recipe.effect_tier_list)


def normalize_objective(objective: str | None) -> str:
    value = str(objective or OBJECTIVE_MATERIALS).strip().lower()
    if value not in VALID_OBJECTIVES:
        raise ValueError(f"Unknown salty-skirt objective: {objective!r}")
    return value


def ingredient_objective_weights(objective: str) -> tuple[float, ...]:
    """Non-negative linear weights on the ingredient table (one entry per herb slot)."""
    mode = normalize_objective(objective)
    if mode == OBJECTIVE_PRICE:
        return tuple(float(Ingredients(idx).price) for idx in range(NUMBER_OF_INGREDIENTS))
    return tuple(1.0 for _ in range(NUMBER_OF_INGREDIENTS))


def weighted_ingredient_total(amounts: Iterable[float], weights: tuple[float, ...]) -> float:
    return float(sum(float(amount) * float(weight) for amount, weight in zip(amounts, weights)))


def _sum_salts(recipe: Recipe) -> float:
    return sum(recipe.salt_grain_list)


def _build_requirement_pool() -> dict[Salts, list[LegendaryComponent]]:
    grouped = get_legendary_salt_components()
    return {
        Salts.Void: list(grouped["Void"]),
        Salts.Moon: list(grouped["Moon"]),
        Salts.Sun: list(grouped["Sun"]),
        Salts.Life: list(grouped["Life"]),
        Salts.Philosopher: list(grouped["Philosopher"]),
    }


def _recipe_satisfies_requirement(recipe: Recipe, potion_signature: tuple[int, ...]) -> bool:
    recipe_tiers = _recipe_signature(recipe)
    for idx, required_tier in enumerate(potion_signature):
        if required_tier > 0 and recipe_tiers[idx] < required_tier:
            return False
    return True


def _ceil_batch_cost(total_cost: float) -> int:
    return ceil(float(total_cost) * BATCH_PRODUCTION_RATE * BATCH_PRODUCTION_COST_RATE)


def _produced_units(salt: Salts) -> int:
    return int(SALT_BATCH_SIZES[int(salt)] * SALT_MASTERY_MULT * BATCH_PRODUCTION_RATE)


def _is_dominated(lhs: Recipe, rhs: Recipe) -> bool:
    # lhs dominated by rhs if rhs is componentwise <= lhs
    # on both ingredient and salt vectors, with at least one strict.
    lhs_ing = lhs.ingredient_num_list
    rhs_ing = rhs.ingredient_num_list
    lhs_salt = lhs.salt_grain_list
    rhs_salt = rhs.salt_grain_list
    leq_ing = all(rhs_value <= lhs_value for lhs_value, rhs_value in zip(lhs_ing, rhs_ing))
    leq_salt = all(rhs_value <= lhs_value for lhs_value, rhs_value in zip(lhs_salt, rhs_salt))
    if not (leq_ing and leq_salt):
        return False
    strict_ing = any(rhs_value < lhs_value for lhs_value, rhs_value in zip(lhs_ing, rhs_ing))
    strict_salt = any(rhs_value < lhs_value for lhs_value, rhs_value in zip(lhs_salt, rhs_salt))
    return strict_ing or strict_salt


def _prune_dominated(candidates: list[Recipe]) -> list[Recipe]:
    kept: list[Recipe] = []
    for idx, candidate in enumerate(candidates):
        dominated = False
        for jdx, other in enumerate(candidates):
            if idx == jdx:
                continue
            if _is_dominated(candidate, other):
                dominated = True
                break
        if not dominated:
            kept.append(candidate)
    return kept or candidates


def _build_candidate_pool(
    recipes: Iterable[Recipe],
    requirement_pool: dict[Salts, list[LegendaryComponent]],
) -> dict[tuple[Salts, int], tuple[tuple[int, ...], list[Recipe]]]:
    pool: dict[tuple[Salts, int], tuple[tuple[int, ...], list[Recipe]]] = {}
    all_recipes = list(recipes)
    for salt, requirements in requirement_pool.items():
        for potion_idx, requirement in enumerate(requirements):
            sig = _potion_signature(requirement.potion)
            candidates = [recipe for recipe in all_recipes if _recipe_satisfies_requirement(recipe, sig)]
            if not candidates:
                raise ValueError(f"No recipe found for required potion signature in {salt.salt_name}.")
            pool[(salt, potion_idx)] = (sig, _prune_dominated(candidates))
    return pool


def _build_order_vector(
    salt: Salts,
    choices: list[OrderRecipeChoice],
    weights: tuple[float, ...],
) -> SaltOrderVector:
    ingredient_consumption = [0] * NUMBER_OF_INGREDIENTS
    salt_consumption = [0] * NUMBER_OF_SALTS
    for choice in choices:
        recipe = choice.recipe
        for idx, amount in enumerate(recipe.ingredient_num_list):
            ingredient_consumption[idx] += amount
        for idx, amount in enumerate(recipe.salt_grain_list):
            salt_consumption[idx] += amount
    rounded_ingredients = tuple(_ceil_batch_cost(value) for value in ingredient_consumption)
    rounded_salts = tuple(_ceil_batch_cost(value) for value in salt_consumption)
    return SaltOrderVector(
        target_salt=salt,
        produced_units=_produced_units(salt),
        ingredient_cost=weighted_ingredient_total(rounded_ingredients, weights),
        ingredient_consumption=rounded_ingredients,
        salt_consumption=rounded_salts,
        choices=tuple(choices),
    )


def _solve_single_salt_milp(
    salt: Salts,
    candidate_pool: dict[tuple[Salts, int], tuple[tuple[int, ...], list[Recipe]]],
    requirement_pool: dict[Salts, list[LegendaryComponent]],
    salt_prices: dict[Salts, float],
    weights: tuple[float, ...],
) -> SaltOrderVector:
    try:
        from pyscipopt import Model, quicksum
    except Exception as exc:
        raise RuntimeError("PySCIPOpt is required for Salty Skirt optimization.") from exc

    requirements = requirement_pool[salt]
    model = Model(f"salty_skirt_milp_{salt.name}")
    model.hideOutput()
    batch_scale = float(BATCH_PRODUCTION_RATE * BATCH_PRODUCTION_COST_RATE)

    x_vars: dict[tuple[int, int], Any] = {}
    for potion_idx in range(len(requirements)):
        _sig, candidates = candidate_pool[(salt, potion_idx)]
        for recipe_idx in range(len(candidates)):
            x_vars[(potion_idx, recipe_idx)] = model.addVar(
                name=f"x_{potion_idx}_{recipe_idx}",
                vtype="BINARY",
            )
        model.addCons(quicksum(x_vars[(potion_idx, recipe_idx)] for recipe_idx in range(len(candidates))) == 1)

    y_vars: dict[int, Any] = {}
    z_vars: dict[int, Any] = {}
    for ing_idx in range(NUMBER_OF_INGREDIENTS):
        y_var = model.addVar(name=f"y_{ing_idx}", vtype="INTEGER", lb=0)
        y_vars[ing_idx] = y_var
        terms: list[Any] = []
        for potion_idx in range(len(requirements)):
            _sig, candidates = candidate_pool[(salt, potion_idx)]
            for recipe_idx, recipe in enumerate(candidates):
                terms.append(float(recipe.ingredient_num_list[ing_idx]) * x_vars[(potion_idx, recipe_idx)])
        model.addCons(y_var >= batch_scale * quicksum(terms))

    for salt_idx in range(NUMBER_OF_SALTS):
        z_var = model.addVar(name=f"z_{salt_idx}", vtype="INTEGER", lb=0)
        z_vars[salt_idx] = z_var
        terms = []
        for potion_idx in range(len(requirements)):
            _sig, candidates = candidate_pool[(salt, potion_idx)]
            for recipe_idx, recipe in enumerate(candidates):
                terms.append(float(recipe.salt_grain_list[salt_idx]) * x_vars[(potion_idx, recipe_idx)])
        model.addCons(z_var >= batch_scale * quicksum(terms))

    objective = quicksum(float(weights[idx]) * y_vars[idx] for idx in range(NUMBER_OF_INGREDIENTS)) + quicksum(
        float(salt_prices[Salts(idx)]) * z_vars[idx] for idx in range(NUMBER_OF_SALTS)
    )
    model.setObjective(objective, "minimize")
    model.optimize()
    if str(model.getStatus()).lower() != "optimal":
        raise RuntimeError(f"SCIP did not find an optimal MILP reaction plan for {salt.salt_name}.")

    choices: list[OrderRecipeChoice] = []
    for potion_idx, requirement in enumerate(requirements):
        sig, candidates = candidate_pool[(salt, potion_idx)]
        selected_recipe_idx = max(
            range(len(candidates)),
            key=lambda recipe_idx: float(model.getVal(x_vars[(potion_idx, recipe_idx)])),
        )
        choices.append(OrderRecipeChoice(component_group=requirement.group, potion_signature=sig, recipe=candidates[selected_recipe_idx]))
    return _build_order_vector(salt, choices, weights)


def _solve_salt_price_lp(order_vectors: dict[Salts, SaltOrderVector]) -> dict[Salts, float]:
    try:
        from pyscipopt import Model, quicksum
    except Exception as exc:
        raise RuntimeError("PySCIPOpt is required for Salty Skirt optimization.") from exc

    model = Model("salty_skirt_price_lp")
    model.hideOutput()
    price_vars = {salt: model.addVar(name=f"p_{salt.name}", vtype="CONTINUOUS", lb=0.0) for salt in Salts}

    for salt in Salts:
        vector = order_vectors[salt]
        lhs = float(vector.produced_units) * price_vars[salt]
        rhs = float(vector.ingredient_cost) + quicksum(float(vector.salt_consumption[idx]) * price_vars[Salts(idx)] for idx in range(NUMBER_OF_SALTS))
        model.addCons(lhs >= rhs)

    model.setObjective(quicksum(price_vars[salt] for salt in Salts), "minimize")
    model.optimize()
    if str(model.getStatus()).lower() != "optimal":
        raise RuntimeError("SCIP did not find an optimal salt-price LP solution.")

    return {salt: float(model.getVal(price_vars[salt])) for salt in Salts}


def _initial_salt_prices(order_vectors: dict[Salts, SaltOrderVector]) -> dict[Salts, float]:
    prices: dict[Salts, float] = {}
    for salt in Salts:
        vector = order_vectors[salt]
        prices[salt] = float(vector.ingredient_cost) / max(1.0, float(vector.produced_units))
    return prices


def _requirements_signature(
    requirement_pool: dict[Salts, list[LegendaryComponent]],
) -> tuple[tuple[int, tuple[tuple[str, tuple[int, ...]], ...]], ...]:
    return tuple(
        (
            int(salt),
            tuple((item.group, tuple(int(v) for v in item.potion)) for item in requirements),
        )
        for salt, requirements in requirement_pool.items()
    )


def cache_path(db_path: Path, objective: str = OBJECTIVE_MATERIALS) -> Path:
    mode = normalize_objective(objective)
    if mode == OBJECTIVE_PRICE:
        return db_path.parent / "salty_skirt_cache_price.pkl.gz"
    return db_path.parent / "salty_skirt_cache.pkl.gz"


def _cache_path(db_path: Path, objective: str = OBJECTIVE_MATERIALS) -> Path:
    return cache_path(db_path, objective)


def _report_with_objective(report: SaltySkirtReport, objective: str, *, from_cache: bool) -> SaltySkirtReport:
    return SaltySkirtReport(
        order_vectors=report.order_vectors,
        per_salt_optima=report.per_salt_optima,
        equilibrium_salt_prices=report.equilibrium_salt_prices,
        iteration_count=int(getattr(report, "iteration_count", 0)),
        from_cache=from_cache,
        objective=objective,
    )


def _load_cached_report(
    db_path: Path,
    requirement_sig: tuple[tuple[int, tuple[tuple[str, tuple[int, ...]], ...]], ...],
    max_iterations: int | None,
    objective: str,
) -> SaltySkirtReport | None:
    mode = normalize_objective(objective)
    path = _cache_path(db_path, mode)
    if not path.exists():
        return None
    try:
        with gzip.open(path, "rb") as f:
            payload = pickle.load(f)
        if not isinstance(payload, dict):
            return None
        schema = payload.get("schema")
        if schema != CACHE_SCHEMA or payload.get("objective") != mode:
            return None
        if mode == OBJECTIVE_PRICE and payload.get("ingredient_prices") != ingredient_objective_weights(mode):
            return None
        if payload.get("db_mtime_ns") != db_path.stat().st_mtime_ns:
            return None
        if payload.get("db_size") != db_path.stat().st_size:
            return None
        if payload.get("requirement_sig") != requirement_sig:
            return None
        if payload.get("max_iterations") != max_iterations:
            return None
        report = payload.get("report")
        if not isinstance(report, SaltySkirtReport):
            return None
        return _report_with_objective(report, mode, from_cache=True)
    except Exception:
        return None


def _save_cached_report(
    db_path: Path,
    requirement_sig: tuple[tuple[int, tuple[tuple[str, tuple[int, ...]], ...]], ...],
    max_iterations: int | None,
    report: SaltySkirtReport,
    objective: str,
) -> None:
    mode = normalize_objective(objective)
    path = _cache_path(db_path, mode)
    payload = {
        "schema": CACHE_SCHEMA,
        "objective": mode,
        "db_mtime_ns": db_path.stat().st_mtime_ns,
        "db_size": db_path.stat().st_size,
        "requirement_sig": requirement_sig,
        "max_iterations": max_iterations,
        "report": _report_with_objective(report, mode, from_cache=False),
    }
    if mode == OBJECTIVE_PRICE:
        payload["ingredient_prices"] = ingredient_objective_weights(mode)
    with gzip.open(path, "wb") as f:
        pickle.dump(payload, f)


def _iterative_joint_vectors(
    candidate_pool: dict[tuple[Salts, int], tuple[tuple[int, ...], list[Recipe]]],
    requirement_pool: dict[Salts, list[LegendaryComponent]],
    initial_prices: dict[Salts, float],
    weights: tuple[float, ...],
    max_iter: int | None = None,
    tol: float = 1e-4,
    require_convergence: bool = False,
) -> tuple[dict[Salts, SaltOrderVector], dict[Salts, float], int]:
    prices = dict(initial_prices)
    vectors: dict[Salts, SaltOrderVector] = {}
    iterations = 0
    while True:
        vectors = {
            salt: _solve_single_salt_milp(
                salt=salt,
                candidate_pool=candidate_pool,
                requirement_pool=requirement_pool,
                salt_prices=prices,
                weights=weights,
            )
            for salt in Salts
        }
        new_prices = _solve_salt_price_lp(vectors)
        diff = max(abs(float(new_prices[s]) - float(prices[s])) for s in Salts)
        prices = new_prices
        iterations += 1
        if diff <= tol:
            break
        if max_iter is not None and iterations >= max_iter:
            if require_convergence:
                raise RuntimeError(f"Salt prices did not converge in {iterations} iterations (delta {diff:g}).")
            break
    return vectors, prices, iterations


def build_salt_order_vectors(db_path: Path, objective: str = OBJECTIVE_MATERIALS) -> dict[Salts, SaltOrderVector]:
    recipes = [recipe for recipe in load_recipes(db_path=db_path) if not bool(recipe.hidden)]
    requirement_pool = _build_requirement_pool()
    candidate_pool = _build_candidate_pool(recipes, requirement_pool)
    weights = ingredient_objective_weights(objective)

    return _initial_order_vectors(candidate_pool, requirement_pool, weights)


def _initial_order_vectors(
    candidate_pool: dict[tuple[Salts, int], tuple[tuple[int, ...], list[Recipe]]],
    requirement_pool: dict[Salts, list[LegendaryComponent]],
    weights: tuple[float, ...],
) -> dict[Salts, SaltOrderVector]:
    vectors: dict[Salts, SaltOrderVector] = {}
    for salt, requirements in requirement_pool.items():
        choices: list[OrderRecipeChoice] = []
        for potion_idx, requirement in enumerate(requirements):
            sig, candidates = candidate_pool[(salt, potion_idx)]
            best = min(
                candidates,
                key=lambda recipe: (
                    weighted_ingredient_total(recipe.ingredient_num_list, weights),
                    _sum_salts(recipe),
                    sum(int(v) for v in recipe.effect_tier_list),
                ),
            )
            choices.append(OrderRecipeChoice(component_group=requirement.group, potion_signature=sig, recipe=best))
        vectors[salt] = _build_order_vector(salt, choices, weights)
    return vectors


def solve_for_target_salt(
    order_vectors: dict[Salts, SaltOrderVector] | None,
    target_salt: Salts,
    target_units: int | None = None,
) -> SaltOptimizationResult:
    if order_vectors is None:
        raise ValueError("order_vectors is required for LP solve.")
    if target_units is None:
        target_units = int(order_vectors[target_salt].produced_units)
    if target_units <= 0:
        raise ValueError("Target units must be > 0.")

    try:
        from pyscipopt import Model, quicksum
    except Exception as exc:
        raise RuntimeError("PySCIPOpt is required for Salty Skirt optimization.") from exc

    model = Model(f"salty_skirt_lp_{target_salt.name}")
    model.hideOutput()
    t_vars = {salt: model.addVar(name=f"t_{salt.name}", vtype="CONTINUOUS", lb=0.0) for salt in Salts}

    for balance_salt in Salts:
        lhs = quicksum(
            (float(order_vectors[s].produced_units if s == balance_salt else 0) - float(order_vectors[s].salt_consumption[int(balance_salt)])) * t_vars[s]
            for s in Salts
        )
        if balance_salt == target_salt:
            model.addCons(lhs >= float(target_units))
        else:
            model.addCons(lhs >= 0.0)

    objective = quicksum(float(order_vectors[salt].ingredient_cost) * t_vars[salt] for salt in Salts)
    model.setObjective(objective, "minimize")

    model.optimize()
    if str(model.getStatus()).lower() != "optimal":
        raise RuntimeError(f"SCIP did not find an optimal LP mixing solution for {target_salt.salt_name}.")

    ingredient_cost = 0.0
    ing_acc = [0.0] * NUMBER_OF_INGREDIENTS
    for salt in Salts:
        value = float(model.getVal(t_vars[salt]))
        count = max(0.0, value)
        ingredient_cost += float(order_vectors[salt].ingredient_cost) * float(count)
        vec = order_vectors[salt].ingredient_consumption
        for i in range(NUMBER_OF_INGREDIENTS):
            ing_acc[i] += float(count) * float(vec[i])

    tu = float(target_units)
    ing_per_unit = tuple(float(x) / tu for x in ing_acc)

    return SaltOptimizationResult(
        target_salt=target_salt,
        ingredient_cost=float(ingredient_cost),
        ingredient_cost_per_unit=float(ingredient_cost) / tu,
        ingredient_units_per_target_unit=ing_per_unit,
    )


def build_salty_skirt_report(
    db_path: Path,
    max_iterations: int | None = None,
    force_refresh: bool = False,
    objective: str = OBJECTIVE_MATERIALS,
) -> SaltySkirtReport:
    mode = normalize_objective(objective)
    weights = ingredient_objective_weights(mode)
    requirement_pool = _build_requirement_pool()
    requirement_sig = _requirements_signature(requirement_pool)
    if not force_refresh:
        cached = _load_cached_report(
            db_path=db_path,
            requirement_sig=requirement_sig,
            max_iterations=max_iterations,
            objective=mode,
        )
        if cached is not None:
            return cached
    report = _solve_recipes(load_recipes(db_path=db_path), requirement_pool, mode, weights, max_iterations)
    _save_cached_report(
        db_path=db_path,
        requirement_sig=requirement_sig,
        max_iterations=max_iterations,
        report=report,
        objective=mode,
    )
    return report


def solve_salt_recipes(
    recipes: Iterable[Recipe], *, ingredient_prices: Iterable[float] | None = None,
    max_iterations: int = 10,
) -> SaltySkirtReport:
    """Solve a workbook in memory without reading or writing the desktop database or cache."""
    if max_iterations < 1:
        raise ValueError("Expected a positive iteration limit")
    if ingredient_prices is None:
        mode = OBJECTIVE_MATERIALS
        weights = ingredient_objective_weights(mode)
    else:
        mode = OBJECTIVE_PRICE
        weights = tuple(float(price) for price in ingredient_prices)
        if len(weights) != NUMBER_OF_INGREDIENTS or any(not isfinite(w) or w <= 0 for w in weights):
            raise ValueError("Expected one positive price per ingredient")
    return _solve_recipes(recipes, _build_requirement_pool(), mode, weights, max_iterations,
                          require_convergence=True)


def _solve_recipes(recipes, requirement_pool, mode, weights, max_iterations, *, require_convergence=False):
    candidate_pool = _build_candidate_pool((recipe for recipe in recipes if not recipe.hidden), requirement_pool)
    initial_vectors = _initial_order_vectors(candidate_pool, requirement_pool, weights)
    initial_prices = _initial_salt_prices(initial_vectors)
    vectors, eq_prices, iteration_count = _iterative_joint_vectors(
        candidate_pool,
        requirement_pool,
        initial_prices=initial_prices,
        weights=weights,
        max_iter=max_iterations,
        require_convergence=require_convergence,
    )
    per_salt_optima = {salt: solve_for_target_salt(vectors, salt) for salt in Salts}
    return SaltySkirtReport(
        order_vectors=vectors,
        per_salt_optima=per_salt_optima,
        equilibrium_salt_prices=dict(eq_prices),
        iteration_count=iteration_count,
        from_cache=False,
        objective=mode,
    )


def ingredient_material_scalar_per_grain_from_report(report: SaltySkirtReport) -> list[float]:
    """Sum of MILP ingredient-slot demand per grain of each salt (for comparing recipes to preset scalars)."""
    scalars: list[float] = []
    for salt in Salts:
        tup = report.per_salt_optima[salt].ingredient_units_per_target_unit
        scalars.append(float(sum(tup)) if tup else 0.0)
    return scalars


def gold_per_grain_from_report(report: SaltySkirtReport) -> list[float]:
    """Gold per produced grain from a price-mode report (LP mix ``ingredient_cost_per_unit``)."""
    return [float(report.per_salt_optima[salt].ingredient_cost_per_unit) for salt in Salts]
