import base64
import json
import unittest
import zlib

from _support import recipe
from pytome.common import (PlotterPayloadError, decode_plotter_data, extract_plotter_encoded_segment_from_url,
                           parse_potionous_plotter_decoded_text, plotter_tool_dataset_id_from_url)
from pytome.effects import Compatibility, Effects, PotionBases
from pytome.ingredients import Ingredients
from pytome.gui.dull_lowlander_tab import _infer_dull_lowlander_recipes, _build_cells_from_db
from pytome.gui.shared import _parse_amounts, _parse_effect_tiers, _upsert_pair_csv, _validate_exact_requirements
from pytome.utility import convert_to_column_letter, convert_to_column_number


class HelperTests(unittest.TestCase):
    def test_plotter_roundtrip_and_dataset(self):
        payload = {"datasetId": "test-version", "plotItems": [], "potionBaseId": "Oil"}
        raw = json.dumps(payload)
        encoded = base64.urlsafe_b64encode(b"\x00" + zlib.compress(raw.encode())).decode()
        url = "https://beta.potionous.app/plotter?data=" + encoded
        self.assertEqual(decode_plotter_data(encoded.rstrip("=")), raw)
        self.assertEqual(decode_plotter_data(encoded.replace("=", ".")), raw)
        self.assertEqual(extract_plotter_encoded_segment_from_url(url), encoded)
        self.assertEqual(parse_potionous_plotter_decoded_text(raw)[:2], ("oil", "test-version"))
        self.assertEqual(plotter_tool_dataset_id_from_url(url), "test-version")

    def test_plotter_invalid_payloads(self):
        self.assertIsNone(decode_plotter_data("invalid"))
        self.assertIsNone(extract_plotter_encoded_segment_from_url("https://example.com/plotter?data=x"))
        for value in ["", "[]", "{}", '{"datasetId":"","plotItems":[],"potionBaseId":"water"}', '{"datasetId":"x","plotItems":[],"potionBaseId":"lava"}']:
            with self.subTest(value=value), self.assertRaises(PlotterPayloadError):
                parse_potionous_plotter_decoded_text(value)

    def test_excel_columns_roundtrip(self):
        for index in (1, 26, 27, 52, 702, 703, 16384):
            self.assertEqual(convert_to_column_number(convert_to_column_letter(index)), index)

    def test_gui_recipe_editor_parsers(self):
        self.assertEqual(_parse_amounts("Lifeleaf:0.5", Ingredients, "ingredient_name"), {Ingredients.Lifeleaf: .5})
        self.assertEqual(_parse_effect_tiers("Healing:3"), {Effects.Healing: 3})
        self.assertEqual(_upsert_pair_csv("Lifeleaf:1, Firebell:2", "life leaf", .5), "life leaf:0.5, Firebell:2")
        with self.assertRaises(ValueError):
            _validate_exact_requirements({Effects.Healing: 3, Effects.Fire: 3})

    def test_compatibility_dimensions_and_values(self):
        self.assertEqual(len(Compatibility), len(Effects))
        for row in Compatibility:
            self.assertEqual(len(row), len(Effects))
            self.assertTrue(set(row) <= {-1, 0, 1})


class DullLowlanderTests(unittest.TestCase):
    def test_ranking_prefers_tier_then_fewer_effects_then_lower_amount(self):
        weak = recipe(effects={"Healing": 1}, ingredients={"Lifeleaf": 1})
        mixed = recipe(effects={"Healing": 3, "Fire": 1}, ingredients={"Lifeleaf": 1})
        costly = recipe(ingredients={"Lifeleaf": 4})
        best = recipe(ingredients={"Lifeleaf": 2})
        key = (PotionBases.Water, Effects.Healing, Ingredients.Lifeleaf)
        selected = _infer_dull_lowlander_recipes([weak, mixed, costly, best])
        self.assertEqual(selected[key], best)

    def test_fractional_amounts_are_ranked_and_displayed(self):
        expensive = recipe(ingredients={"Lifeleaf": 1.9})
        cheap = recipe(ingredients={"Lifeleaf": 1.5})
        key = (PotionBases.Water, Effects.Healing, Ingredients.Lifeleaf)
        selected = _infer_dull_lowlander_recipes([expensive, cheap])
        self.assertEqual(selected[key], cheap)
        cells = _build_cells_from_db(selected, {}, {})
        self.assertTrue(cells[key[0]][key[1]][key[2]].value_text.startswith("1.5"))

    def test_salted_multi_ingredient_and_unknown_base_are_excluded(self):
        candidates = [recipe(salts={"Moon": 1}), recipe(ingredients={"Lifeleaf": 1, "Firebell": 1}), recipe(base=PotionBases.Unknown)]
        self.assertEqual(_infer_dull_lowlander_recipes(candidates), {})
