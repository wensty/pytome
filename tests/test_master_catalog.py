import unittest

from _support import recipe
from pytome.effects import PotionBases
from pytome.master_catalog import Address, assign_addresses, collect_discussions, family, identity


class MasterCatalogTests(unittest.TestCase):
    def test_classification_uses_the_exact_tier_pattern(self):
        self.assertEqual(family(recipe()), "Single")
        self.assertEqual(family(recipe(effects={"Swiftness": 3, "Dexterity": 2})), "Legendary")
        self.assertEqual(family(recipe(effects={"Swiftness": 2, "Dexterity": 3})), "Other")

    def test_reorder_remove_and_return_preserve_ids_and_locations(self):
        a, b = recipe(), recipe(base=PotionBases.Wine)
        c = recipe(salts={"Sun": 5})
        d = recipe(effects={"Healing": 3, "Fire": 1})
        initial = assign_addresses([a, b, a, recipe(hidden=True, salts={"Moon": 3})], {})
        self.assertEqual(len(initial), 2)
        changed = assign_addresses([c, d, b], initial)
        self.assertEqual(changed[identity(a)], initial[identity(a)])
        self.assertEqual(changed[identity(b)], initial[identity(b)])
        self.assertEqual(changed[identity(c)], Address("PT-00003", "Single", 7))
        self.assertEqual(changed[identity(d)], Address("PT-00004", "Other", 5))
        self.assertEqual(assign_addresses([b, a], changed), changed)
        self.assertEqual(identity(a), identity(recipe(ingredients={"Lifeleaf": 1.0})))

    def test_address_conflicts_are_rejected(self):
        for d in (Address("PT-00001", "Other", 5), Address("PT-00002", "Single", 5)):
            with self.assertRaises(ValueError):
                assign_addresses([], {"x": Address("PT-00001", "Single", 5), "y": d})

    def test_comment_binding_requires_an_exact_id_or_a_previous_match(self):
        ledger = assign_addresses([recipe(), recipe(salts={"Sun": 1})], {})
        threads = [
            {"id": "new", "quotedFileContent": {"value": "PT-00001"}},
            {"id": "known", "anchor": "opaque"},
            {"id": "ambiguous", "quotedFileContent": {"value": "37"}},
            {"id": "conflict", "quotedFileContent": {"value": "PT-00002"}},
            {"id": "gone", "deleted": True},
        ]
        old = {"known": "PT-00002", "conflict": "PT-00001"}
        matches, review = collect_discussions(threads, ledger, old)
        self.assertEqual(matches, {**old, "new": "PT-00001"})
        self.assertEqual(review, ["ambiguous", "conflict"])
