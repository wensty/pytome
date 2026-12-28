"""Checks on the published V3.1 reference data. No network access required."""
import unittest

from tools.build_site import load_data


class SiteDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_data()

    def test_reference_tables_share_valid_indices(self):
        effects, items = self.data["effects"], self.data["items"]
        self.assertEqual((len(effects), len(items), len(self.data["elements"])), (41, 63, 8))
        self.assertEqual(len(self.data["compatibility"]), len(effects))
        for i, row in enumerate(self.data["compatibility"]):
            self.assertEqual(len(row), len(effects))
            self.assertEqual(row[i], -1)
            self.assertTrue(set(row) <= {-1, 0, 1})
        for entry in self.data["customers"] + self.data["quests"]:
            self.assertTrue(entry["effects"], entry["name"])
            self.assertTrue(all(i in range(len(effects)) for i in entry["effects"]), entry["name"])
        for item in items + effects:
            self.assertGreater(item["price"], 0, item["name"])

    def test_inventory_and_prices(self):
        stock = self.data["stock"]
        self.assertEqual((len(stock), len({x["vendor"] for x in stock})), (361, 11))
        herbs = [x for x in stock if x["ingredient"] is not None]
        self.assertEqual(len(herbs), 232)
        for row in herbs:
            scale = 120 if row["item"].endswith(" Seed") else 10
            self.assertAlmostEqual(row["price"], self.data["items"][row["ingredient"]]["price"] * scale)

    def test_requests_and_chapters(self):
        customers, quests = self.data["customers"], self.data["quests"]
        self.assertEqual((len(customers), len(quests)), (992, 67))
        self.assertEqual(len({c["name"] for c in customers}), 992)
        self.assertEqual(customers[176]["effects"], [0, 11])
        self.assertEqual([c["name"] for c in customers if not c["text"]], ["MagicalPowers"])
        self.assertEqual([c["name"] for c in customers if c["karma"] is None], ["RandomQuest_00525"])
        self.assertEqual(quests[0]["text"].count("Need a potion."), 1)
        self.assertEqual(sum(bool(q["alternate"]) for q in quests), 3)
        self.assertEqual(next(q["effects"] for q in quests if q["name"] == "DarkElfMerchantQuest_2"), [32])
        self.assertEqual(len(self.data["chapters"]), 10)
        tasks = [task for tasks in self.data["chapters"].values() for task in tasks]
        self.assertEqual(len(tasks), 112)
        self.assertEqual(sum(xp is None for _, xp in tasks), 2)

    def test_direction_and_element_column_identity(self):
        matrix = self.data["compatibility"]
        self.assertEqual((matrix[0][2], matrix[2][0]), (1, 0))
        self.assertEqual(sum(v == -1 for row in matrix for v in row), 41)
        for e in self.data["effects"]:
            strongest = e["weights"].index(max(e["weights"]))
            self.assertEqual(e["element"], self.data["elements"][strongest]["name"])
        for item in self.data["items"][:58]:
            for key in ("normal", "short"):
                self.assertEqual(len(item[key]), 8)
                self.assertAlmostEqual(sum(item[key]), 1, places=5)
        self.assertEqual(self.data["items"][53]["normal"][0], 0.257451)
        self.assertEqual(self.data["items"][54]["normal"][0], 0.2576264)
