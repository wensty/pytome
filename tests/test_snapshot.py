from contextlib import closing
"""Integration checks against the bundled workbook; no online sheet required."""
import contextlib
import io
import sqlite3

from _support import DatabaseTestCase
from pytome.effects import Effects
from pytome.ingredients import Ingredients, Salts
from pytome.recipe_database import build_database_from_tome, load_recipes, load_recipe_comments, load_recipe_links, load_dull_lowlander_statuses
from pytome.customer_database import build_customer_database, load_customer_requests


class SnapshotTests(DatabaseTestCase):
    def test_workbook_import_and_relational_integrity(self):
        with contextlib.redirect_stdout(io.StringIO()):
            count = build_database_from_tome(self.db)
            customer_count = build_customer_database(self.db)
        recipes = load_recipes(self.db)
        self.assertGreater(count, 100)
        self.assertEqual(len(recipes), len(set(recipes)))
        self.assertEqual(len(recipes), count)
        self.assertEqual(sum(r.hidden for r in recipes), 9)
        variants = [r.salt_grain_list[Salts.Sun] for r in recipes
                    if r.effect_tier_list[Effects.Slowness] == 3
                    and r.ingredient_num_list[Ingredients.PhantomSkirt] == 1
                    and r.salt_grain_list[Salts.Sun] in (424, 425)]
        self.assertEqual(variants, [425])
        self.assertGreater(customer_count, 100)
        self.assertEqual(len(load_customer_requests(self.db)), customer_count)
        self.assertTrue(load_recipe_comments(self.db))
        self.assertTrue(load_recipe_links(self.db))
        self.assertTrue(load_dull_lowlander_statuses(self.db))
        with closing(sqlite3.connect(self.db)) as conn, conn:
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
