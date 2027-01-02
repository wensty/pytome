"""Exercise the two Feishu projections without credentials or a network."""
from copy import deepcopy
import unittest
from unittest.mock import Mock, patch

from tools import feishu_catalog as c
from tools.feishu_check import ProbeError


class Store:
    def __init__(self):
        self.ids = {t: "tbl" + str(i) for i, t in enumerate(c.KEYS)}
        self.tables = {t: [] for t in c.KEYS}
        self.writes = []

    def pages(self, table, kind):
        if kind == "fields":
            return [{"field_name": k, "type": v, "property":
                     {"table_id": self.ids[c.LIB], "multiple": table == c.MATRIX}}
                    for k, v in c.schema()[table].items()]
        return deepcopy(self.tables[table])

    def write(self, table, create, rows):
        self.writes.append((table, create, len(rows)))
        for row in rows:
            fields = deepcopy(row["fields"])
            if create:
                new_id = "rec" + str(len(self.tables[table]) + 1)
                self.tables[table].append({"fields": fields, "record_id": new_id})
            else:
                target = next(r for r in self.tables[table] if r["record_id"] == row["record_id"])
                target["fields"].update(fields)


def sample():
    return {c.LIB: {"PT-00001": {"配方编号": "PT-00001", "名称": "治疗 III", "原表备注": "Keep"}},
            c.RESULTS: {"A": {"位置": "A", c.REF: ["PT-00001"]}},
            c.MATRIX: {"B": {"组合": "B", c.REF: ["PT-00001"], "数量": 1}}}


class CatalogueTest(unittest.TestCase):
    def setUp(self):
        self.store = Store()
        self.rows = sample()
        c.Catalogue(self.store, self.rows).apply()
        self.store.writes.clear()

    def test_interrupted_create_then_change_winner_and_replay(self):
        self.rows[c.LIB]["PT-00002"] = {"配方编号": "PT-00002", "名称": "治疗 III"}
        self.rows[c.RESULTS]["A"][c.REF] = ["PT-00002"]
        self.rows[c.MATRIX]["B"][c.REF].append("PT-00002")
        staged = c.Catalogue(self.store, self.rows)
        self.assertEqual(sum(staged.stats().values()), 3)
        self.assertEqual(self.store.writes, [])
        write = self.store.write
        def lost_ack(*args):
            write(*args)
            raise TimeoutError
        with patch.object(self.store, "write", side_effect=lost_ack), self.assertRaises(TimeoutError):
            staged.apply()
        resumed = c.Catalogue(self.store, self.rows)
        self.assertEqual(resumed.stats()["catalogueRecipes"], 0)
        resumed.apply()
        self.assertEqual(self.store.tables[c.RESULTS][0]["fields"][c.REF], ["rec2"])
        self.assertEqual(self.store.tables[c.MATRIX][0]["fields"][c.REF], ["rec1", "rec2"])
        self.assertEqual(self.store.writes, [(c.LIB, True, 1), (c.RESULTS, False, 1), (c.MATRIX, False, 1)])
        self.store.writes.clear()
        c.Catalogue(self.store, self.rows).apply()
        self.assertEqual(self.store.writes, [])

    def test_missing_target_and_duplicate_identity_never_write(self):
        self.rows[c.RESULTS]["A"][c.REF] = ["PT-99999"]
        with self.assertRaises(ProbeError):
            c.Catalogue(self.store, self.rows)
        self.store.tables[c.LIB].append(deepcopy(self.store.tables[c.LIB][0]))
        with self.assertRaises(ProbeError):
            c.Catalogue(self.store, sample())
        self.assertFalse(self.store.writes)

    def test_clearing_a_retired_combination_preserves_notes_and_id(self):
        row = self.store.tables[c.MATRIX][0]
        row["fields"]["原表备注"] = "history"
        self.rows[c.MATRIX] = {"C": {"组合": "C", c.REF: ["PT-00001"]}}
        c.Catalogue(self.store, self.rows).apply()
        self.assertEqual(row["record_id"], "rec1")
        self.assertEqual(row["fields"]["原表备注"], "history")
        self.assertIsNone(row["fields"][c.REF])
        self.assertIsNone(row["fields"]["数量"])
        self.assertEqual(sum(c.Catalogue(self.store, self.rows).stats().values()), 0)

    def test_raw_field_shapes_and_pt_flags(self):
        self.assertTrue(c.equal(18, [{"table_id": "tbl1", "type": "link", "text_arr": []}], None))
        self.assertTrue(c.equal(18, [{"record_ids": ["rec2", "rec1"]}], ["rec1", "rec2"]))
        self.assertTrue(c.equal(2, "1.000000000001", 1))
        self.assertFalse(c.equal(2, None, 0))
        self.assertTrue(c.equal(1, [{"text": "PT-00001"}], "PT-00001"))
        self.assertFalse(c.equal(15, {"text": "route", "link": "x"}, {"text": "route", "link": "y"}))
        self.assertEqual([len(k) for k in c.schema().values()], [132, 11, 11])

    def test_pagination_retries_readiness_only(self):
        client = object.__new__(c.BaseClient)
        client.root = "base"
        client.api = Mock()
        client.ids = self.store.ids
        wait = ProbeError("not ready")
        wait.code = 1254607
        client.api._read.side_effect = [wait, {"data": {"items": [1], "has_more": True, "page_token": "a+b"}},
                                      {"data": {"items": [2], "has_more": False}}]
        with patch.object(c.time, "sleep"):
            self.assertEqual(list(client.pages(c.LIB, "records")), [1, 2])
        self.assertIn("page_token=a%2Bb", client.api._read.call_args.args[1])

    def test_display_repairs_wrong_url_even_when_manifest_unchanged(self):
        from tools.feishu_publish import prepare_jumps
        pt = "PT-00001"
        api = Mock()
        wrong = {"type": "url", "text": pt, "link": "https://example.feishu.cn/wiki/demo?sheet=lib&range=QTY"}
        api.send.return_value = {"valueRanges": [{"range": "result!L5:L5", "values": [[[wrong]]]}]}
        changes = []
        records = {"2/5": (2, 5, {12: {"jump": pt}}, [])}
        base = "https://example.feishu.cn/wiki/demo"
        args = (api, {17: "lib", 2: "result"}, changes, {pt: [17, 5, ""]}, records, base)
        prepare_jumps(*args)
        self.assertEqual(changes[0][2][12]["link"], base + "?sheet=lib&range=QTU")
        wrong.update(changes[0][2][12])
        changes.clear()
        prepare_jumps(*args)
        self.assertEqual(changes, [])

    def test_shared_projection_keeps_two_pts_and_distinguishes_slot_from_library_row(self):
        layout = c.Layout()
        layout.matrix = {5: ("水", "治疗")}
        layout.batches = {3: {13: "风之花"}, 4: {13: "风之花"}}
        layout.slots = {(3, 11): "月之盐 · 白化 3"}
        matrix = dict.fromkeys(range(6, 64))
        matrix[6] = "1 III"
        records = {
            "1/5": (1, 5, matrix, []),
            "3/11": (3, 11, {10: "治疗 III", 11: "水", 12: {"jump": "PT-00002"}, 13: 40}, []),
        }
        state = {}
        for i in (1, 2):
            pt = f"PT-{i:05d}"
            values = dict.fromkeys(range(1, 131))
            values.update({1: pt, 2: "治疗 III", 12: "水", 14: 46388, 27: 1, 90: 3})
            records[pt] = (17, 30-i, values, ["#B79BD4", "#F5E4C4", "#F5E4C4", "#EB8F41"])
            state[pt] = [17, 100+i, "digest"]
        data = c.projection(records, state, {17: "单效果配方", 3: "批量"}, layout)
        self.assertEqual(data[c.LIB]["PT-00001"]["原表位置"], "单效果配方 A101")
        self.assertEqual(data[c.LIB]["PT-00001"]["精细搅拌"], "是")
        self.assertEqual(data[c.LIB]["PT-00001"]["记录日期"], 1798732800000)
        self.assertEqual(data[c.MATRIX]["水 · 治疗 · 风之花"][c.REF], list(state))
        winner = data[c.RESULTS]["批量 · 月之盐 · 白化 3"]
        self.assertEqual(winner["用量"], "风之花 × 40")
        self.assertEqual(winner[c.REF], ["PT-00002"])

    def test_failure_before_display_does_not_advance_manifest(self):
        import os
        from tools import feishu_publish as p
        pt = "PT-00001"
        old = {pt: (17, 5, {1: pt, 2: "old"}, [])}
        new = {pt: (17, 5, {1: pt, 2: "new"}, [])}
        api = Mock()
        api.sheets.return_value = [{"sheet_id": str(i), "title": name,
                                    "grid_properties": {"row_count": 6}}
                                   for i, name in p.NAMES.items()]
        google = Mock()
        google.read.return_value = [[""]*17 + [s] for s in p.pack(p.manifest(old, {}))]
        config = {"TOME_FEISHU_CATALOG": "{}", "TOME_FEISHU_MIRROR": '{"url":"https://test.feishu.cn/wiki/demo"}'}
        with patch.dict(os.environ, config), patch.object(p, "read_book", return_value=new), \
                patch.object(p, "rows", side_effect=[[[(pt,)]], [[]], [[]]]), \
                patch.object(c, "projection", return_value=sample()), patch.object(c, "BaseClient"), \
                patch.object(c, "Catalogue") as job, patch.object(p, "write_changes") as write:
            job.return_value.apply.side_effect = TimeoutError
            with self.assertRaises(TimeoutError):
                p.refresh(api, google, "source", True)
            write.assert_not_called()
            google.commit.assert_not_called()
