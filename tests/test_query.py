import contextlib
import inspect
import io

from _support import DatabaseTestCase, recipe
from pytome.effects import Effects, PotionBases
from pytome.ingredients import Ingredients, Salts
from pytome.recipe_database import save_recipes
from pytome.recipes import LinkType, RecipeLink
from pytome.gui.filter_tab import filter_recipes
from pytome.query_tome import run_filters, run_query, _parse_enum_list, _parse_ranges, _parse_tristate


def defaults(function):
    values = {}
    for name in inspect.signature(function).parameters:
        if name in {"db_path"}:
            continue
        if name.endswith("ranges"):
            values[name] = {}
        elif name in {"required_effects", "ingredients_required", "ingredients_forbidden", "base_list", "not_base_list", "extra_effects"}:
            values[name] = []
        elif name.startswith("require_") or name == "exact_mode":
            values[name] = False
        else:
            values[name] = None
    if "show_no_links" in values:
        values["show_no_links"] = True
    if "show" in values:
        values["show"] = 0
    return values


class QueryTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.a = recipe(ingredients={"Lifeleaf": 1})
        self.b = recipe(effects={"Fire": 1}, ingredients={"Lifeleaf": 1, "Firebell": 2}, base=PotionBases.Oil)
        self.c = recipe(effects={"Healing": 1}, ingredients={"Firebell": 1}, salts={"Moon": 10}, hidden=True)
        save_recipes([self.a, self.b, self.c], links=[RecipeLink(self.a, LinkType.Plotter, "https://example.com/plotter"), RecipeLink(self.b, LinkType.Discord, "https://example.com/discord")], db_path=self.db)

    def gui(self, **overrides):
        return filter_recipes(str(self.db), **(defaults(filter_recipes) | overrides))

    def cli(self, **overrides):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            run_filters(str(self.db), **(defaults(run_filters) | overrides))
        return stream.getvalue()

    def test_multiple_required_ingredients_check_every_item(self):
        for items in ([Ingredients.Lifeleaf, Ingredients.Firebell], [Ingredients.Firebell, Ingredients.Lifeleaf]):
            with self.subTest(items=items):
                self.assertEqual(self.gui(ingredients_required=items), [self.b])
                self.assertIn("Matched 1 recipes.", self.cli(ingredients_required=items))

    def test_multiple_forbidden_ingredients_check_every_item(self):
        items = [Ingredients.Windbloom, Ingredients.Firebell]
        self.assertEqual(self.gui(ingredients_forbidden=items), [self.a])
        self.assertIn("Matched 1 recipes.", self.cli(ingredients_forbidden=items))

    def test_ranges_hidden_base_and_exact_requirements(self):
        cases = [({"effect_ranges": {Effects.Healing: (2, 3)}}, [self.a]),
                 ({"ingredient_ranges": {Ingredients.Firebell: (2, None)}}, [self.b]),
                 ({"salt_ranges": {Salts.Moon: (1, 10)}}, [self.c]),
                 ({"hidden_filter": False}, [self.a, self.b]),
                 ({"base_list": [PotionBases.Oil]}, [self.b]),
                 ({"required_effects": [Effects.Healing], "require_strong": True, "exact_mode": True}, [self.a]),
                 ({"required_effects": [Effects.Healing], "require_weak": True, "exact_mode": True}, [self.c])]
        for options, expected in cases:
            with self.subTest(options=options):
                self.assertEqual(self.gui(**options), expected)
                self.assertIn(f"Matched {len(expected)} recipes.", self.cli(**options))

    def test_link_presence_and_unspecified_materials(self):
        self.assertEqual(self.gui(show_no_links=False), [self.a, self.b])
        self.assertEqual(self.gui(plotter_filter=True), [self.a])
        self.assertEqual(self.gui(discord_filter=True), [self.b])
        self.assertEqual(self.gui(ingredient_ranges={Ingredients.Lifeleaf: (1, 1)}, require_zero_unspecified_ingredients=True), [self.a])
        self.assertEqual(self.gui(require_zero_unspecified_salts=True), [self.a, self.b])

    def test_cli_sql_and_recipe_display(self):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            run_query(str(self.db), "SELECT COUNT(*) AS total FROM recipes")
        self.assertIn("'total': 3", stream.getvalue())
        result = self.cli(show=1)
        self.assertIn("base=Water", result)
        self.assertIn("Healing:3", result)
        self.assertIn("plotter_links(1)", result)

    def test_parser_accepts_names_and_rejects_bad_input(self):
        self.assertEqual(_parse_enum_list("life leaf,Firebell", Ingredients, "ingredient_name"), [Ingredients.Lifeleaf, Ingredients.Firebell])
        self.assertEqual(_parse_ranges("Healing:1-3", Effects), {Effects.Healing: (1, 3)})
        self.assertIsNone(_parse_tristate("any"))
        self.assertFalse(_parse_tristate("no"))
        for call in [lambda: _parse_ranges("Healing:3-1", Effects), lambda: _parse_enum_list("missing", Effects), lambda: _parse_tristate("maybe")]:
            with self.assertRaises(ValueError):
                call()
