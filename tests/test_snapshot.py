from contextlib import closing
"""Integration checks against the bundled workbook; no online sheet required."""
import contextlib
import io
import sqlite3

from _support import DatabaseTestCase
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
        self.assertGreater(customer_count, 100)
        self.assertEqual(len(load_customer_requests(self.db)), customer_count)
        self.assertTrue(load_recipe_comments(self.db))
        self.assertTrue(load_recipe_links(self.db))
        self.assertTrue(load_dull_lowlander_statuses(self.db))
        with closing(sqlite3.connect(self.db)) as conn, conn:
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
