import unittest
from decimal import Decimal
from unittest.mock import patch

from _support import recipe
from pytome.master_catalog import LEGENDARY
from pytome.ingredients import Ingredients, Salts
from pytome.salty_skirt_optimizer import OrderRecipeChoice, _build_order_vector
from pytome.tome_refresh import preserve_order, ranking_key, refresh, sparse, unpack


def entry(item, tab="Single", ticket="SUB-005"):
    return ["PT-00001", tab, 5, None, [ticket], int(item.base),
            sparse(item.effect_tier_list), sparse(item.ingredient_num_list), sparse(item.salt_grain_list)]


class RefreshTests(unittest.TestCase):
    def test_keep_equivalent_published_salt_slots_without_losing_an_improvement(self):
        first = recipe(ingredients={"Windbloom": 1})
        other = recipe(ingredients={"Lifeleaf": 1})
        old = recipe(ingredients={"Waterbloom": 1}, salts={"Sun": 10})
        new = recipe(ingredients={"Waterbloom": 1}, salts={"Sun": 6})
        books = {"first": first, "old": old, "new": new}
        weights = (1,) * len(Ingredients)

        def batch(*items):
            return _build_order_vector(Salts.Void, [
                OrderRecipeChoice("test", tuple(first.effect_tier_list), item) for item in items
            ], weights)

        prior = ["first", "first", "old"]
        # Substituting only one of the two tied slots would cost an extra
        # ingredient after rounding (3 + 3 instead of 5).
        baseline = preserve_order(batch(other, other, old), prior, books, None, baseline=True)
        self.assertEqual(baseline, batch(first, first, old))
        updated = preserve_order(batch(other, other, new), prior, books, None, baseline=False)
        self.assertEqual(updated, batch(first, first, new))
        # Two distinct published recipes share a rounded ingredient total.
        # Restoring either slot in isolation changes that total.
        variant = recipe(ingredients={"Windbloom": 1}, effects={"Healing": 3, "Poison": 1})
        mixed = preserve_order(batch(other, other, new), ["first", "variant", "old"],
                               {**books, "variant": variant}, None, baseline=False, added_ids=["new"])
        self.assertEqual(mixed, batch(first, variant, new))
        with self.assertRaisesRegex(ValueError, "baseline"):
            preserve_order(batch(other, other, new), prior, books, None, baseline=True)
        prices = [Decimal("1.00")] * len(Ingredients)
        prices[Ingredients.Windbloom] = Decimal("1.01")
        selected = preserve_order(batch(other), ["first"], books, prices, baseline=False)
        self.assertEqual(selected.choices[0].recipe, other)
        for uid in ("missing", "weak"):
            with self.assertRaisesRegex(ValueError, "slot"):
                preserve_order(batch(first), [uid], {"weak": recipe(effects={"Healing": 2})}, None, baseline=True)

    def test_tie_uses_current_id_only_at_the_best_cost(self):
        current = {"PT-00012"}
        self.assertLess(ranking_key(9, "PT-00025", current), ranking_key(10, "PT-00012", current))
        self.assertLess(ranking_key(10, "PT-00012", current), ranking_key(10, "PT-00001", current))
        self.assertLess(ranking_key(10, "PT-99999", current), ranking_key(10, "PT-100000", current))

    def test_invalid_salt_free_input_names_every_ticket_before_solving(self):
        from pytome.effects import PotionBases
        conflicts = [
            entry(recipe(effects={"PoisonProtection": 3}), ticket="SUB-003"),
            entry(recipe(base=PotionBases.Wine, effects={"Rage": 3}), ticket="SUB-039"),
        ]
        with patch("pytome.tome_refresh.calculate") as calculate:
            with self.assertRaisesRegex(ValueError, r"SUB-003 .*SUB-039 "):
                refresh(dict(entries=[], added=conflicts, prices=[], rates=[]))
            calculate.assert_not_called()

    def test_custom_superset_can_trigger_batch_optimization(self):
        # A route can cover a machine slot without having the exact preset label.
        item = recipe(effects={"Healing": 3, "Poison": 3}, salts={"Moon": 10})
        self.assertNotIn(tuple(item.effect_tier_list), LEGENDARY)
        with patch("pytome.tome_refresh.calculate", return_value={"salts": ["previous"]}) as calc:
            result = refresh(dict(entries=[], added=[entry(item, "Other")], prices=[], rates=[]))
            self.assertTrue(result["reranSolver"])
            self.assertIsNone(calc.call_args.kwargs["reuse"])

    def test_low_tier_recipe_reuses_both_salt_solutions(self):
        with patch("pytome.tome_refresh.calculate", return_value={"salts": [1, 2]}) as calc:
            result = refresh(dict(entries=[], added=[entry(recipe(effects={"Healing": 1}))], prices=[], rates=[]))
            self.assertFalse(result["reranSolver"])
            self.assertEqual(calc.call_args.kwargs["reuse"], [1, 2])

    def test_zero_ordinary_ingredients_require_philosophers_salt(self):
        test = entry(recipe())
        test[7] = []
        test[8] = [[1, 100]]
        with self.assertRaisesRegex(ValueError, "Invalid master"):
            unpack(test)
        test[8].append([4, 1])
        self.assertEqual(unpack(test).salt_grain_list[4], 1)

    def test_vector_type_and_family_checks(self):
        self.assertEqual(tuple(unpack(entry(recipe(), "Other")).effect_tier_list),
                         tuple(unpack(entry(recipe())).effect_tier_list))
        for invalid in ([[0, True]], [[0, -1]], [[0, 4]], [[41, 1]], [[0, 1], [0, 2]]):
            row = entry(recipe())
            row[6] = invalid
            with self.assertRaises(ValueError):
                unpack(row)
        with self.assertRaises(ValueError):
            unpack(entry(recipe(), "Legendary"))
