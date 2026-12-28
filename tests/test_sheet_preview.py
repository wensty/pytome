import json
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook

from _support import DatabaseTestCase, recipe
from pytome import salty_skirt_optimizer as opt
from pytome import sheet_preview as preview
from pytome.ingredients import Ingredients, Salts
from pytome.legendary import LegendaryComponent
from pytome.recipes import Potion


class SheetPreviewTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.output = Path(self.directory.name) / "preview"
        self.prices = (10.0,) * len(Ingredients)
        requirements = {s: [LegendaryComponent("test", Potion.from_name(Healing=1))] for s in Salts}
        pool = patch.object(opt, "_build_requirement_pool", return_value=requirements)
        pool.start()
        self.addCleanup(pool.stop)

    def test_prices_in_snapshot_are_in_ingredient_order(self):
        prices = preview.ingredient_prices(preview.ASSET_DATA_DIR / "tome.xlsx")
        self.assertEqual(prices, tuple(i.price for i in Ingredients))

    def test_totals_include_salts_and_per_ingredient_batch_rounding(self):
        r = recipe(salts={"Sun": 3})
        rates = ((0.2,) * len(Salts), (0.1,) * len(Salts))
        single = preview.recipe_totals(r, self.prices, *rates, "single")
        batch = preview.recipe_totals(r, self.prices, *rates, "batch")
        self.assertAlmostEqual(single[0], 10.6)
        self.assertAlmostEqual(single[1], 1.3)
        self.assertAlmostEqual(batch[0], 6.32)
        self.assertAlmostEqual(batch[1], 0.76)

    def test_unchanged_at_iteration_limit_succeeds_but_unconverged_fails(self):
        report = opt.solve_salt_recipes([recipe()], max_iterations=1)
        self.assertEqual(report.iteration_count, 1)
        with patch.object(opt, "_solve_salt_price_lp", return_value={s: 1.0 for s in Salts}):
            with self.assertRaisesRegex(RuntimeError, "did not converge"):
                opt.solve_salt_recipes([recipe()], max_iterations=1)
        with self.assertRaises(ValueError):
            opt.solve_salt_recipes([recipe()], max_iterations=0)

    def test_reject_unbalanced_or_invalid_rates(self):
        report = opt.solve_salt_recipes([recipe()])
        for bad in (0, -1, float("nan"), float("inf"), 10):
            with self.subTest(rate=bad), self.assertRaises(ValueError):
                optima = dict(report.per_salt_optima)
                optima[Salts.Sun] = replace(optima[Salts.Sun], ingredient_cost_per_unit=bad)
                preview.checked_rates(replace(report, per_salt_optima=optima))

    def test_static_workbook_excludes_hidden_and_uses_both_objectives(self):
        raw = {recipe(), recipe(ingredients={"Firebell": 2}), recipe(hidden=True)}
        prices = list(self.prices)
        prices[Ingredients.Firebell] = 1
        with patch.object(preview, "ingredient_prices", return_value=prices), \
                patch.object(preview, "read_tome_recipes", return_value=(raw, [], [])):
            preview.generate(self.output)
        book = load_workbook(self.output / "tome-preview.xlsx", read_only=True)
        self.addCleanup(book.close)
        metadata = json.loads((self.output / "report.json").read_text(encoding="utf-8"))
        self.assertTrue(metadata["solver"].startswith("PySCIPOpt "))
        self.assertEqual(metadata["rows"], {"盐价": 5, "配方成本": 2, "无盐单材": 2, "炼盐订单": 10, "炼盐选方": 10})
        self.assertEqual(set(metadata["runs"]), {"price", "materials"})
        for sheet in book:
            self.assertEqual(sheet.max_row - 1, metadata["rows"][sheet.title])
            self.assertFalse(any(c.data_type == "f" for row in sheet for c in row))
        choices = list(book["炼盐选方"].values)
        self.assertIn(Ingredients.Firebell.ingredient_name, choices[1][-1])
        self.assertIn(Ingredients.Lifeleaf.ingredient_name, choices[-1][-1])
        self.assertIn("隐藏 1 条", (self.output / "summary.md").read_text(encoding="utf-8"))

    def test_failed_second_solve_leaves_no_preview(self):
        first = opt.solve_salt_recipes([recipe()], ingredient_prices=self.prices)
        with patch.object(preview, "ingredient_prices", return_value=self.prices), \
                patch.object(preview, "read_tome_recipes", return_value=([recipe()], [], [])), \
                patch.object(preview, "solve_salt_recipes", side_effect=[first, RuntimeError("failed")]):
            with self.assertRaisesRegex(RuntimeError, "failed"):
                preview.generate(self.output)
        self.assertFalse(self.output.exists())
