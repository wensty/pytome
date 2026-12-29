import unittest

from _support import recipe
from pytome import legendary
from pytome.recipe_tables import RecipeTables, grains_per_input, salt_free_bases


class RecipeTableTests(unittest.TestCase):
    def test_three_modes_use_the_same_tier_key(self):
        single = recipe()
        salted = recipe(salts={"Moon": 15})
        repeated = recipe(ingredients={"Lifeleaf": 2})
        extra = recipe(effects={"Healing": 3, "Fire": 1})
        index = RecipeTables([single, repeated, single, salted, extra, recipe(hidden=True)])
        target = single.effect_tier_list
        self.assertEqual(index.candidates(target, "Normal"), [single, repeated, salted])
        self.assertEqual(index.candidates(target, "Dull"), [single, repeated])
        self.assertEqual(index.candidates(target, "Highlander"), [single, salted])

    def test_salt_free_exceptions_are_not_empty_search_results(self):
        requirements = [p for group in legendary.LEGENDARY_SALT_SUBSTANCES.values()
                        for p in group.required_potions]
        self.assertEqual([p for p in requirements if not salt_free_bases(p)],
                         [legendary.SunSalt_3, legendary.LifeSalt_2])
        empty = RecipeTables([])
        self.assertIsNone(empty.candidates(legendary.SunSalt_3, "Dull"))
        self.assertEqual(empty.candidates(legendary.VoidSalt_1, "Dull"), [])

    def test_yield_uses_the_current_price_in_the_same_units_as_the_rate(self):
        self.assertEqual(grains_per_input([0.025]), (40.0,))
        self.assertEqual(grains_per_input([0.5], 24), (48.0,))
        self.assertEqual(grains_per_input([0.125], 6), (48.0,))
        self.assertEqual(grains_per_input([0.5], 30), (60.0,))
        for bad in (0, -1, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                grains_per_input([bad])
