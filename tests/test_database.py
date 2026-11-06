from contextlib import closing
import sqlite3
from unittest.mock import patch

from _support import DatabaseTestCase, recipe
from pytome import recipe_database as db
from pytome import customer_database as customers
from pytome.effects import Effects, PotionBases
from pytome.ingredients import Ingredients
from pytome.read_tome_customers import CustomerRequest
from pytome.recipes import Comment, CommentType, DullLowlanderStatus, LinkType, RecipeLink


class RecipeDatabaseTests(DatabaseTestCase):
    def test_roundtrip_fractional_quantities_hidden_and_duplicate(self):
        a = recipe(ingredients={"Lifeleaf": .5}, salts={"Moon": 1.5}, hidden=True)
        identifier = db.add_recipe(a, self.db)
        self.assertEqual(db.add_recipe(a, self.db), identifier)
        self.assertEqual(db.load_recipes(self.db), [a])
        self.assertTrue(db.recipe_hash_exists(db.get_recipe_hash(a), self.db))

    def test_update_to_existing_recipe_merges_metadata(self):
        a, b = recipe(), recipe(effects={"Fire": 3})
        db.save_recipes([a, b], [Comment(a, CommentType.Note, "A", "first"), Comment(b, CommentType.Note, "B", "second")],
                        [RecipeLink(a, LinkType.Plotter, "https://example.com/a", "dataset")], self.db)
        result = db.update_recipe_by_hash(db.get_recipe_hash(a), b, self.db)
        self.assertEqual(result, db.get_recipe_id_by_hash(db.get_recipe_hash(b), self.db))
        self.assertEqual(db.load_recipes(self.db), [b])
        self.assertEqual(len(db.load_recipe_comments(self.db)[db.get_recipe_hash(b)]), 2)
        self.assertEqual(db.load_recipe_links(self.db)[db.get_recipe_hash(b)][0].plotter_tool_dataset_id, "dataset")

    def test_replacement_deduplicates_and_delete_cascades(self):
        r = recipe()
        db.add_recipe(r, self.db)
        key = db.get_recipe_hash(r)
        link = db.RecipeLinkRecord(LinkType.Discord, "https://example.com")
        comment = db.RecipeCommentRecord(CommentType.Note, "Tester", "note")
        db.replace_recipe_links_by_hash(key, [link, link], self.db)
        db.replace_recipe_comments_by_hash(key, [comment, comment], self.db)
        self.assertEqual(db.load_recipe_links(self.db)[key], [link])
        self.assertEqual(db.load_recipe_comments(self.db)[key], [comment])
        self.assertTrue(db.delete_recipe_by_hash(key, self.db))
        self.assertFalse(db.delete_recipe_by_hash(key, self.db))
        with closing(sqlite3.connect(self.db)) as conn, conn:
            for table in ("recipe_effects", "recipe_ingredients", "recipe_salts", "recipe_comments", "recipe_links"):
                self.assertEqual(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)

    def test_bulk_save_without_metadata_preserves_links(self):
        r = recipe()
        db.save_recipes([r], links=[RecipeLink(r, LinkType.Discord, "https://example.com")], db_path=self.db)
        db.save_recipes([r], db_path=self.db)
        self.assertEqual(len(db.load_recipe_links(self.db)[db.get_recipe_hash(r)]), 1)
        db.save_recipes([r], links=[], db_path=self.db)
        self.assertEqual(db.load_recipe_links(self.db), {})

    def test_failed_import_keeps_previous_database(self):
        r = recipe()
        db.add_recipe(r, self.db)
        with patch("pytome.read_tome_recipes.read_tome_recipes", side_effect=ValueError("invalid workbook")):
            with self.assertRaises(ValueError):
                db.build_database_from_tome(self.db, "invalid.xlsx")
        self.assertEqual(db.load_recipes(self.db), [r])

    def test_bulk_write_rolls_back_on_error(self):
        r = recipe()
        db.add_recipe(r, self.db)
        def broken():
            yield recipe(effects={"Fire": 3})
            raise ValueError("interrupted")
        with self.assertRaises(ValueError):
            db.save_recipes(broken(), db_path=self.db)
        self.assertEqual(db.load_recipes(self.db), [r])

    def test_import_write_failure_rolls_back_all_replacements(self):
        r = recipe()
        db.save_recipes([r], links=[RecipeLink(r, LinkType.Discord, "https://example.com")], db_path=self.db)
        with patch("pytome.read_tome_recipes.read_tome_recipes", return_value=([recipe(effects={"Fire": 3})], [], [])), \
             patch("pytome.read_tome_recipes.read_tome_dull_lowlander_comments", return_value=([], [])), \
             patch("pytome.read_tome_recipes.read_tome_dull_lowlander_statuses", return_value=[]), \
             patch.object(db, "replace_dull_lowlander_statuses", side_effect=ValueError("write failed")):
            with self.assertRaises(ValueError):
                db.build_database_from_tome(self.db)
        self.assertEqual(db.load_recipes(self.db), [r])
        self.assertEqual(len(db.load_recipe_links(self.db)[db.get_recipe_hash(r)]), 1)

    def test_loading_many_recipes_uses_constant_query_count(self):
        records = [recipe(ingredients={"Lifeleaf": n}) for n in range(1, 21)]
        db.save_recipes(records, db_path=self.db)
        statements = []
        connect = sqlite3.connect
        def traced_connection(path):
            connection = connect(path)
            connection.set_trace_callback(statements.append)
            return connection
        with patch("pytome._sqlite.sqlite3.connect", side_effect=traced_connection):
            self.assertEqual(db.load_recipes(self.db), records)
        self.assertEqual(len([s for s in statements if s.lstrip().upper().startswith("SELECT")]), 4)

    def test_dull_lowlander_comments_and_statuses_roundtrip(self):
        key = (PotionBases.Water, Effects.Healing, Ingredients.Lifeleaf)
        comment = db.DullLowlanderCommentRecord(*key, "Tester", "useful")
        status = db.DullLowlanderStatusRecord(*key, DullLowlanderStatus.CHECKED)
        db.initialize_database(self.db)
        db.replace_dull_lowlander_comments([comment, comment], self.db)
        db.replace_dull_lowlander_statuses([status], self.db)
        self.assertEqual(db.load_dull_lowlander_comments(self.db)[key], [comment])
        self.assertEqual(db.load_dull_lowlander_statuses(self.db)[key], DullLowlanderStatus.CHECKED)
        db.replace_dull_lowlander_statuses([db.DullLowlanderStatusRecord(*key, None)], self.db)
        self.assertIsNone(db.load_dull_lowlander_statuses(self.db)[key])

    def test_legacy_links_table_gets_dataset_column(self):
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("CREATE TABLE recipe_links (id INTEGER PRIMARY KEY, recipe_id INTEGER, link_type INTEGER, url TEXT)")
        db.initialize_database(self.db)
        with closing(sqlite3.connect(self.db)) as conn, conn:
            self.assertIn("plotter_tool_dataset_id", [row[1] for row in conn.execute("PRAGMA table_info(recipe_links)")])


class CustomerDatabaseTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        customers.save_customer_requests([
            CustomerRequest(1, "Alice", [Effects.Healing, Effects.Fire], "Need warmth", 1, "story"),
            CustomerRequest(2, "Bob", [Effects.Fire], "Fire please", -1, ""),
            CustomerRequest(3, "Carol", [Effects.Poison], "Quiet", 0, "story"),
        ], self.db)

    def test_combined_text_effect_carma_and_story_filters(self):
        rows = customers.load_customer_requests(self.db, text_query="WARM", effects=[Effects.Healing, Effects.Fire], carma_filter="nonnegative", story_lines=["story"])
        self.assertEqual([r["source_idx"] for r in rows], [1])
        self.assertEqual(customers.load_story_lines(self.db), ["", "story"])
        self.assertEqual([r["source_idx"] for r in customers.load_customer_requests(self.db, carma_filter="nonpositive")], [2, 3])

    def test_upsert_replaces_effects(self):
        customers.save_customer_requests([CustomerRequest(1, "Changed", [Effects.Poison], "new", 0)], self.db)
        self.assertEqual(len(customers.load_customer_requests(self.db)), 3)
        self.assertEqual(customers.load_customer_requests(self.db, text_query="Changed")[0]["effects"], [Effects.Poison])
        self.assertEqual(customers.load_customer_requests(self.db, effects=[Effects.Healing]), [])

    def test_duplicate_requested_effects_are_idempotent(self):
        rows = customers.load_customer_requests(self.db, effects=[Effects.Healing, Effects.Healing])
        self.assertEqual([r["source_idx"] for r in rows], [1])
        customers.save_customer_requests([CustomerRequest(4, "Duplicate", [Effects.Fire, Effects.Fire], "new", 0)], self.db)
        self.assertEqual(customers.load_customer_requests(self.db, text_query="Duplicate")[0]["effects"], [Effects.Fire])
