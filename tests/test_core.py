import json
import unittest
from pathlib import Path
from unittest.mock import patch

from _support import recipe
from pytome.effects import Compatibility, Effects, PotionBases
from pytome.ingredients import Ingredients, Salts, set_salty_skirt_gold_per_grain, set_salty_skirt_material_scalar_per_grain
from pytome.profit import Difficulty, ProfitStat, calculate_profit, settle_deal
from pytome import requirements as req
from pytome.recipe_metrics import recipe_material_unit_total, recipe_preset_gold_total, scaled_per_product_unit
from pytome.recipe_database import get_recipe_hash
from pytome.legendary import LegendarySubstance, get_legendary_salt_components
from pytome import single_effect


class RecipeTests(unittest.TestCase):
    def test_recipe_equality_and_stable_hash(self):
        a = recipe(ingredients={"Lifeleaf": 1}, salts={"Moon": 2})
        b = recipe(ingredients={"Lifeleaf": 1.0}, salts={"Moon": 2.0})
        self.assertEqual(a, b)
        self.assertEqual(hash(a), hash(b))
        self.assertEqual(get_recipe_hash(a), get_recipe_hash(b))
        self.assertNotEqual(get_recipe_hash(a), get_recipe_hash(recipe(hidden=True)))

    def test_valid_and_exact_tiers(self):
        for tiers, valid, exact in [
            ({"Healing": 3}, True, True),
            ({"Healing": 3, "Fire": 3}, True, False),
            ({"Healing": 4}, False, False),
            ({"Healing": -1}, False, False),
        ]:
            with self.subTest(tiers=tiers):
                r = recipe(effects=tiers)
                self.assertEqual(r.is_valid, valid)
                self.assertEqual(r.is_exact_recipe, exact)

    def test_base_price_tier_multipliers(self):
        for tier, multiplier in [(0, 0), (1, 0.4), (2, 0.7), (3, 1)]:
            with self.subTest(tier=tier):
                self.assertAlmostEqual(recipe(effects={"Healing": tier}).base_price(), Effects.Healing.base_price * multiplier)

    def test_incompatible_effects_cancel_price_and_acceptance(self):
        effect, other = next((a, b) for a in Effects for b in Effects if a != b and Compatibility[a][b] == 0)
        r = recipe(effects={effect.name: 3, other.name: 2})
        self.assertAlmostEqual(r.base_price([effect]), effect.base_price * 0.4)
        self.assertTrue(req.Accepted([effect], exact=True).is_satisfied(r))
        r = recipe(effects={effect.name: 2, other.name: 3})
        self.assertEqual(r.base_price([effect]), 0)
        self.assertFalse(req.Accepted([effect], exact=True).is_satisfied(r))

    def test_legendary_components_preserve_parent_order_and_duplicates(self):
        parent = LegendarySubstance("parent", single_effect.Healing)
        child = LegendarySubstance("child", single_effect.Fire, single_effect.Fire, required_substance=parent)
        parts = child.get_legendary_components()
        self.assertEqual([p.group for p in parts], ["parent", "child", "child"])
        self.assertEqual(len(get_legendary_salt_components()), 5)
        for components in get_legendary_salt_components().values():
            self.assertTrue(components)
            self.assertTrue(all(sum(c.potion) <= 5 for c in components))


class RequirementTests(unittest.TestCase):
    def test_acceptance_weak_strong_and_exact_mode(self):
        for cls, weak, strong in [(req.Accepted, True, True), (req.WeakRecipe, True, True), (req.StrongRecipe, False, True)]:
            with self.subTest(requirement=cls.__name__):
                self.assertEqual(cls([Effects.Healing]).is_satisfied(recipe(effects={"Healing": 1})), weak)
                self.assertEqual(cls([Effects.Healing]).is_satisfied(recipe()), strong)
                self.assertFalse(cls([]).is_satisfied(recipe()))
        self.assertFalse(req.WeakRecipe([Effects.Healing], exact=True).is_satisfied(recipe()))
        self.assertFalse(req.Accepted([Effects.Healing], exact=True).is_satisfied(recipe(effects={"Healing": 3, "Fire": 3})))

    def test_ingredient_and_salt_requirements(self):
        r = recipe(ingredients={"Lifeleaf": 1, "Firebell": 1})
        self.assertTrue(req.DullRecipe().is_satisfied(r))
        self.assertFalse(req.DullRecipe().is_satisfied(recipe(salts={"Moon": 1})))
        self.assertTrue(req.LowlanderRecipe(2).is_satisfied(r))
        self.assertFalse(req.LowlanderRecipe(1).is_satisfied(r))
        self.assertTrue(req.AddOneIngredient(Ingredients.Lifeleaf).is_satisfied(r))
        self.assertTrue(req.AddHalfIngredient(Ingredients.Lifeleaf).is_satisfied(r))
        self.assertFalse(req.AddHalfIngredient(Ingredients.Lifeleaf).is_satisfied(recipe(ingredients={"Lifeleaf": 1, "Firebell": 2})))
        self.assertTrue(req.ExcludeIngredient(Ingredients.Windbloom).is_satisfied(r))

    def test_half_ingredient_requires_some_ingredient(self):
        self.assertFalse(req.AddHalfIngredient(Ingredients.Lifeleaf).is_satisfied(recipe(ingredients={})))

    def test_base_requirements_reject_unknown(self):
        self.assertTrue(req.IsCertainBase(PotionBases.Water).is_satisfied(recipe()))
        self.assertTrue(req.IsNotCertainBase(PotionBases.Oil).is_satisfied(recipe()))
        self.assertFalse(req.IsNotCertainBase(PotionBases.Oil).is_satisfied(recipe(base=PotionBases.Unknown)))

    def test_extra_effect_multiplier_resets_for_next_recipe(self):
        a, b = next((a, b) for a in Effects for b in Effects if a != b and Compatibility[a][b] == 1)
        requirement = req.ExtraEffects([a], exact=True)
        self.assertTrue(requirement.is_satisfied(recipe(effects={a.name: 3, b.name: 1})))
        self.assertEqual(requirement.mult, 1.25)
        self.assertFalse(requirement.is_satisfied(recipe(effects={})))
        self.assertEqual(requirement.mult, 1)


class ProfitTests(unittest.TestCase):
    def test_desktop_and_web_share_material_prices(self):
        path = Path(__file__).resolve().parents[1] / "web" / "data" / "items.json"
        items = json.loads(path.read_text(encoding="utf-8"))
        expected = [(ingredient.ingredient_name, ingredient.price) for ingredient in Ingredients]
        expected.extend((salt.salt_name, round(salt.gold_per_grain, 2)) for salt in Salts)
        self.assertEqual([(item["name"], item["price"]) for item in items], expected)

    def test_haggle_applies_to_unrounded_turnover_and_floored_net(self):
        self.assertEqual([settle_deal(42.75, haggle=i) for i in range(6)], [42, 50, 54, 59, 61, 63])
        self.assertEqual([settle_deal(0, 77.2, haggle=i) for i in range(6)], [-78, -63, -55, -48, -44, -40])
        self.assertEqual(settle_deal(20.75, 8.875, haggle=2), 19)
        self.assertEqual(settle_deal(3, haggle=1), 3)
        self.assertEqual(settle_deal(10, haggle=2), 13)
        self.assertEqual(settle_deal(10000, haggle=1), 11999)
        with self.assertRaises(ValueError):
            settle_deal(100, haggle=-1)

    def test_haggle_on_batch_purchase_excludes_salt(self):
        stats = ProfitStat(Difficulty.Classic, trading=20)
        r = recipe(ingredients={"HealersHeather": 1}, salts={"Sun": 1})
        self.assertAlmostEqual(stats.material_cost(r, bulk=7, half_price=True, haggle=5), (30 + 3 * 0.18) / 5)
        self.assertAlmostEqual(stats.material_cost(r, bulk=7, half_price=False, haggle=0), (116 + 3 * 0.18) / 5)

    def test_customer_and_merchant_prices(self):
        r = recipe()
        stats = ProfitStat(difficulty=Difficulty.Classic)
        self.assertAlmostEqual(calculate_profit(r, stats), Effects.Healing.base_price * 0.05)
        self.assertAlmostEqual(calculate_profit(r, stats, required_effects=[Effects.Healing]), Effects.Healing.base_price * 0.25)
        self.assertAlmostEqual(
            calculate_profit(r, stats, required_effects=[Effects.Healing], requests=[req.DullRecipe(), req.LowlanderRecipe(1)]),
            Effects.Healing.base_price * 0.25 * 1.5 * 3,
        )

    def test_request_limits(self):
        with self.assertRaises(ValueError):
            calculate_profit(recipe(), ProfitStat(), requests=[])
        with self.assertRaises(ValueError):
            calculate_profit(recipe(), ProfitStat(), required_effects=[Effects.Healing], requests=[req.DullRecipe()] * 5)

    def test_difficulty_and_popularity_boundaries(self):
        for difficulty, expected in [(Difficulty.Explorer, 0.5), (Difficulty.Classic, 0.25), (Difficulty.Grandmaster, 0.1), (Difficulty.Suffering, 0.025)]:
            self.assertAlmostEqual(ProfitStat(difficulty).mult_customers, expected)
        for level, expected in [(1, 1), (2, 1.1), (15, 1.6), (16, 1.61)]:
            self.assertAlmostEqual(ProfitStat(popularity=level)._mult_popularity, expected, places=6)
        self.assertTrue(ProfitStat.fully_talented_stat().is_valid)

    def test_floor_base_once_and_settle_the_net_deal(self):
        stats = ProfitStat(Difficulty.Classic)
        fire = recipe(effects={"Fire": 2})
        self.assertEqual(fire.base_price([Effects.Fire, Effects.Fire]), 171)
        self.assertEqual(recipe(effects={"Fire": 2, "Explosion": 2}).base_price(), 476)
        offer = calculate_profit(fire, stats, required_effects=[Effects.Fire])
        self.assertEqual(offer, 42.75)
        self.assertEqual(settle_deal(offer), 42)
        self.assertEqual(settle_deal(offer * 2, 86), -1)
        # The single-precision seller bonus puts this just below 40.
        stats = ProfitStat(Difficulty.Classic, talented_potion_seller=60)
        self.assertEqual(settle_deal(calculate_profit(recipe(), stats, required_effects=[Effects.Healing])), 39)

    def test_trade_and_yesterdays_sales(self):
        r = recipe()
        stats = ProfitStat(Difficulty.Classic, trading=10)
        self.assertEqual(calculate_profit(r, stats, required_effects=[Effects.Healing]), 33.333335876464844)
        self.assertEqual(calculate_profit(r, stats), 6.6666669845581055)
        stats = ProfitStat(
            Difficulty.Classic, trading=3, popularity=16, talented_potion_seller=3, potion_promotion=5,
            sell_potions_to_merchant=2, great_potion_demand=2, potions_sold_yesterday=18,
        )
        self.assertEqual(calculate_profit(r, stats, required_effects=[Effects.Healing]), 60.81080627441406)
        self.assertEqual(calculate_profit(r, stats), 8.108107566833496)

    def test_quality_uses_original_tiers_and_exclusion_is_rewarded(self):
        stats = ProfitStat(Difficulty.Classic)
        r = recipe(effects={"Healing": 1, "Frost": 3})
        wanted = [Effects.Frost]
        self.assertEqual(calculate_profit(r, stats, required_effects=wanted, requests=[req.StrongRecipe(wanted)]), 52.5)
        self.assertEqual(calculate_profit(r, stats, required_effects=wanted, requests=[req.WeakRecipe(wanted)]), 35)
        self.assertEqual(calculate_profit(r, stats, required_effects=wanted, requests=[req.ExcludeIngredient(Ingredients.Windbloom)]), 52.5)


class MetricTests(unittest.TestCase):
    def tearDown(self):

        set_salty_skirt_gold_per_grain(None)
        set_salty_skirt_material_scalar_per_grain(None)

    def test_batch_rounds_each_material_before_dividing(self):
        for count, expected in [(0, 0), (1, 0.6), (2, 1), (0.5, 0.4)]:
            self.assertAlmostEqual(scaled_per_product_unit(count, production_scale="batch"), expected)
        r = recipe(ingredients={"Lifeleaf": 1, "Firebell": 1})
        self.assertAlmostEqual(recipe_material_unit_total(r, salt_material_source="preset", production_scale="batch"), 1.2)

    def test_costs_use_presets_and_solver_values(self):
        r = recipe(ingredients={"Lifeleaf": 2}, salts={"Moon": 10})
        self.assertAlmostEqual(recipe_preset_gold_total(r), 2 * Ingredients.Lifeleaf.price + 10 * Salts.Moon.gold_per_grain)
        self.assertAlmostEqual(recipe_material_unit_total(r, salt_material_source="preset"), 2 + 10 * Salts.Moon.ingredient_per_grain())
        set_salty_skirt_gold_per_grain([1, 2, 3, 4, 5])
        set_salty_skirt_material_scalar_per_grain([0.1, 0.2, 0.3, 0.4, 0.5])
        self.assertAlmostEqual(recipe_preset_gold_total(r, salt_price_source="salty_skirt"), 2 * Ingredients.Lifeleaf.price + 20)
        self.assertAlmostEqual(recipe_material_unit_total(r, salt_material_source="salty_skirt"), 4)

    def test_missing_solver_values_fall_back_to_presets(self):
        r = recipe(salts={"Moon": 10})
        self.assertEqual(recipe_preset_gold_total(r), recipe_preset_gold_total(r, salt_price_source="salty_skirt"))
        with self.assertRaises(ValueError):
            set_salty_skirt_gold_per_grain([1])
