import gzip
import pickle
from unittest.mock import patch

from _support import DatabaseTestCase, recipe
from pytome import salty_skirt_optimizer as opt
from pytome.effects import Effects
from pytome.ingredients import Ingredients, Salts, NUMBER_OF_INGREDIENTS
from pytome.legendary import LegendaryComponent
from pytome.recipes import Potion
from pytome.recipe_database import add_recipe


class OptimizerTests(DatabaseTestCase):
    def test_fractional_materials_survive_aggregation_and_pruning(self):
        low = recipe(ingredients={"Lifeleaf": .5}, salts={"Moon": .5})
        high = recipe(ingredients={"Lifeleaf": .9}, salts={"Moon": .9})
        self.assertEqual(opt._prune_dominated([high, low]), [low])
        choice = opt.OrderRecipeChoice("test", tuple(low.effect_tier_list), low)
        vector = opt._build_order_vector(Salts.Void, [choice], (1.0,) * NUMBER_OF_INGREDIENTS)
        self.assertEqual(vector.ingredient_consumption[Ingredients.Lifeleaf], 2)
        self.assertEqual(vector.salt_consumption[Salts.Moon], 2)
        self.assertEqual(vector.ingredient_cost, 2)

    def test_milp_selects_recipe_using_objective_weights(self):
        signature = tuple(Potion.from_name(Healing=1))
        a = recipe(ingredients={"Lifeleaf": 2})
        b = recipe(ingredients={"Firebell": 1})
        pool = {(Salts.Void, 0): (signature, [a, b])}
        requirements = {Salts.Void: [LegendaryComponent("test", Potion(signature))]}
        zero_prices = {s: 0.0 for s in Salts}
        unit_weights = (1.0,) * NUMBER_OF_INGREDIENTS
        vector = opt._solve_single_salt_milp(Salts.Void, pool, requirements, zero_prices, unit_weights)
        self.assertEqual(vector.choices[0].recipe, b)
        prices = list(unit_weights)
        prices[Ingredients.Firebell] = 10
        vector = opt._solve_single_salt_milp(Salts.Void, pool, requirements, zero_prices, tuple(prices))
        self.assertEqual(vector.choices[0].recipe, a)
        self.assertEqual(vector.ingredient_cost, 5)

    def vectors(self):
        ingredients = [0] * NUMBER_OF_INGREDIENTS
        ingredients[Ingredients.Lifeleaf] = 2
        vectors = {s: opt.SaltOrderVector(s, 10, 3.0, tuple(ingredients), (0, 0, 0, 0, 0), ()) for s in Salts}
        vectors[Salts.Void] = opt.SaltOrderVector(Salts.Void, 10, 2.0, tuple(ingredients), (0, 2, 0, 0, 0), ())
        return vectors

    def test_lp_accounts_for_salt_dependency_and_target_units(self):
        result = opt.solve_for_target_salt(self.vectors(), Salts.Void, 10)
        self.assertAlmostEqual(result.ingredient_cost, 2.6)
        self.assertAlmostEqual(result.ingredient_cost_per_unit, .26)
        self.assertAlmostEqual(result.ingredient_units_per_target_unit[Ingredients.Lifeleaf], .24)
        doubled = opt.solve_for_target_salt(self.vectors(), Salts.Void, 20)
        self.assertAlmostEqual(doubled.ingredient_cost, 5.2)
        self.assertAlmostEqual(doubled.ingredient_cost_per_unit, .26)
        prices = opt._solve_salt_price_lp(self.vectors())
        self.assertAlmostEqual(prices[Salts.Void], .26)
        self.assertAlmostEqual(prices[Salts.Moon], .3)

    def test_invalid_targets_and_infeasible_cycle(self):
        with self.assertRaises(ValueError):
            opt.solve_for_target_salt(None, Salts.Void)
        with self.assertRaises(ValueError):
            opt.solve_for_target_salt(self.vectors(), Salts.Void, 0)
        vectors = self.vectors()
        vector = vectors[Salts.Void]
        vectors[Salts.Void] = opt.SaltOrderVector(Salts.Void, 10, 2, vector.ingredient_consumption, (10, 0, 0, 0, 0), ())
        with self.assertRaises(RuntimeError):
            opt.solve_for_target_salt(vectors, Salts.Void)

    def test_complete_report_cache_and_invalidation_for_both_objectives(self):
        add_recipe(recipe(ingredients={"Lifeleaf": .5}), self.db)
        requirements = {salt: [LegendaryComponent("test", Potion.from_name(Healing=1))] for salt in Salts}
        with patch.object(opt, "_build_requirement_pool", return_value=requirements):
            for objective in ("materials", "price"):
                with self.subTest(objective=objective):
                    report = opt.build_salty_skirt_report(self.db, max_iterations=3, objective=objective)
                    self.assertFalse(report.from_cache)
                    self.assertEqual(set(report.per_salt_optima), set(Salts))
                    self.assertGreaterEqual(report.iteration_count, 1)
                    self.assertTrue(all(v.ingredient_cost > 0 for v in report.per_salt_optima.values()))
                    with patch.object(opt, "load_recipes", side_effect=AssertionError("cache should avoid reading recipes")):
                        cached = opt.build_salty_skirt_report(self.db, max_iterations=3, objective=objective)
                    self.assertTrue(cached.from_cache)
                    self.assertEqual(cached.per_salt_optima, report.per_salt_optima)
                    if objective == "price":
                        with patch.object(opt, "ingredient_objective_weights", return_value=(1.0,) * NUMBER_OF_INGREDIENTS):
                            self.assertIsNone(opt._load_cached_report(
                                self.db, opt._requirements_signature(requirements), 3, objective))
                    add_recipe(recipe(effects={"Fire": 3}, hidden=True), self.db)
                    sig = opt._requirements_signature(requirements)
                    # Ensure the database changes even when the duplicate recipe was already added.
                    self.db.touch()
                    self.assertIsNone(opt._load_cached_report(self.db, sig, 3, objective))

    def test_cache_rejects_corrupt_and_old_schema(self):
        add_recipe(recipe(), self.db)
        opt.cache_path(self.db).write_bytes(b"not gzip")
        self.assertIsNone(opt._load_cached_report(self.db, (), None, "materials"))
        with gzip.open(opt.cache_path(self.db), "wb") as stream:
            pickle.dump({"schema": 3}, stream)
        self.assertIsNone(opt._load_cached_report(self.db, (), None, "materials"))
        self.assertNotEqual(opt.cache_path(self.db, "price"), opt.cache_path(self.db, "materials"))
        with self.assertRaises(ValueError):
            opt.normalize_objective("missing")

    def test_in_memory_solve_uses_workbook_prices_and_skips_hidden(self):
        visible = recipe(ingredients={"Lifeleaf": 2})
        hidden = recipe(ingredients={"Lifeleaf": 1}, hidden=True)
        requirements = {salt: [LegendaryComponent("test", Potion.from_name(Healing=1))] for salt in Salts}
        with patch.object(opt, "_build_requirement_pool", return_value=requirements):
            material = opt.solve_salt_recipes([hidden, visible])
            price = opt.solve_salt_recipes([hidden, visible], ingredient_prices=[7] * NUMBER_OF_INGREDIENTS)
        for salt in Salts:
            self.assertEqual(material.order_vectors[salt].choices[0].recipe, visible)
            self.assertAlmostEqual(price.per_salt_optima[salt].ingredient_cost_per_unit,
                                   7 * material.per_salt_optima[salt].ingredient_cost_per_unit)
        for bad in ([1], [0] * NUMBER_OF_INGREDIENTS, [float("nan")] * NUMBER_OF_INGREDIENTS):
            with self.assertRaises(ValueError):
                opt.solve_salt_recipes([visible], ingredient_prices=bad)

    def test_missing_candidate_reports_error(self):
        with self.assertRaisesRegex(ValueError, "No recipe"):
            opt._build_candidate_pool([], {Salts.Void: [LegendaryComponent("test", Potion.from_name(Healing=3))]})
