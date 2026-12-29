import unittest
from unittest.mock import Mock

from tools.tome_admin import bound_copy, run


class OwnerRefreshTest(unittest.TestCase):
    def setUp(self):
        self.book = "private-test-workbook-0000000001"
        self.meta = dict(id=self.book, mimeType="application/vnd.google-apps.spreadsheet",
                         ownedByMe=True, trashed=False, capabilities=dict(canEdit=True))
        self.get = Mock()
        self.get.return_value.status_code = 200
        self.get.return_value.json.return_value = self.meta
        self.launch = Mock()
        self.launch.return_value.returncode = 0

    def test_read_only_and_publish(self):
        self.assertEqual(bound_copy(f"const TOME_COPY = '{self.book}';\n"), self.book)
        with self.assertRaises(ValueError):
            bound_copy("const TOME_COPY = '__PRIVATE_COPY_ID__';")
        for apply in (False, True):
            self.assertEqual(run(self.book, "private-token", apply, self.get, self.launch), 0)
            self.assertFalse(self.get.call_args.kwargs["allow_redirects"])
            cmd = self.launch.call_args.args[0]
            self.assertEqual(cmd[-1], "--apply" if apply else "--dry-run")
            self.assertNotIn("private-token", str(cmd))
            env = self.launch.call_args.kwargs["env"]
            self.assertEqual(env["TOME_SHEET_ID"], self.book)
            self.assertEqual(env["TOME_ACCESS_TOKEN"], "private-token")
            self.assertEqual(env["TOME_SHOW_RECEIPTS"], "1")

    def test_rejects_editor_and_unknown_owner(self):
        for patch in [dict(ownedByMe=False), dict(ownedByMe=None), dict(trashed=True),
                      dict(id="other"), dict(mimeType="other"), dict(capabilities={})]:
            self.get.return_value.json.return_value = {**self.meta, **patch}
            with self.assertRaises(PermissionError):
                run(self.book, "unused", True, self.get, self.launch)
        self.get.return_value.status_code = 302
        with self.assertRaises(PermissionError):
            run(self.book, "unused", True, self.get, self.launch)
        self.launch.assert_not_called()
