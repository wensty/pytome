import json
import unittest
from unittest.mock import Mock

from tools.tome_actions import REPO, SCOPE, publish, run_job
from tools.connect_tome_actions import install


class ScheduledRefreshTests(unittest.TestCase):
    def setUp(self):
        self.env = dict(GITHUB_REPOSITORY=REPO, GITHUB_REF="refs/heads/main", TOME_REFRESH_MODE="apply",
                        GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_ACTOR="owner", GITHUB_TRIGGERING_ACTOR="owner",
                        GITHUB_REPOSITORY_OWNER="owner", TOME_PUBLISH="false", TOME_GOOGLE_CLIENT_ID="client",
                        TOME_GOOGLE_CLIENT_SECRET="secret", TOME_GOOGLE_REFRESH_TOKEN="test",
                        TOME_SHEET_ID="private-test-workbook-0000000001")

    def test_schedule_and_dispatch(self):
        self.assertFalse(publish(self.env))
        self.assertTrue(publish(dict(self.env, GITHUB_EVENT_NAME="schedule")))
        self.assertFalse(publish(dict(self.env, GITHUB_EVENT_NAME="schedule", TOME_REFRESH_MODE="dry-run")))
        self.assertTrue(publish(dict(self.env, TOME_PUBLISH="true")))
        for change in (dict(GITHUB_TRIGGERING_ACTOR="editor"), dict(GITHUB_ACTOR="editor"),
                       dict(GITHUB_REF="refs/heads/dev"), dict(GITHUB_EVENT_NAME="pull_request"),
                       dict(GITHUB_REPOSITORY="other/fork"), dict(TOME_REFRESH_MODE="dry-run")):
            with self.assertRaises(PermissionError):
                publish(dict(self.env, TOME_PUBLISH="true", **change))

    def test_setup_rotates_secrets_through_stdin_and_dispatches_a_read_only_check(self):
        launch = Mock()
        install(self.env["TOME_SHEET_ID"], dict(client_id="id", client_secret="fake-secret"),
                "fake-refresh", True, launch)
        commands = [call.args[0] for call in launch.call_args_list]
        self.assertIn("off", commands[0])
        self.assertNotIn("fake-secret", str(commands))
        self.assertNotIn("fake-refresh", str(commands))
        self.assertNotIn(self.env["TOME_SHEET_ID"], str(commands))
        self.assertEqual(launch.call_args_list[4].kwargs["input"], "fake-refresh")
        self.assertIn("apply", commands[-2])
        self.assertIn("publish=false", commands[-1])

    def test_only_per_file_owner_token_reaches_node(self):
        get, post, launch = Mock(), Mock(), Mock()
        get.return_value.status_code = post.return_value.status_code = 200
        post.return_value.json.return_value = dict(access_token="short", scope=SCOPE)
        meta = dict(id=self.env["TOME_SHEET_ID"], ownedByMe=True, capabilities={"canEdit": True},
                    trashed=False, mimeType="application/vnd.google-apps.spreadsheet")
        get.return_value.json.return_value = meta
        launch.return_value.returncode = 0
        launch.return_value.stdout = json.dumps(dict(accepted=1, Filed=1, applied=False, private="private input"))
        msg = run_job(self.env, get, post, launch)
        self.assertIn("Dry run", msg)
        self.assertNotIn("private", msg)
        self.assertEqual(launch.call_args.args[0][-1], "--dry-run")
        env = launch.call_args.kwargs["env"]
        self.assertEqual(env["TOME_ACCESS_TOKEN"], "short")
        self.assertFalse(any(k.startswith("TOME_GOOGLE_") for k in env))
        self.assertFalse(post.call_args.kwargs["allow_redirects"])
        launch.reset_mock()
        meta["ownedByMe"] = False
        with self.assertRaises(PermissionError):
            run_job(self.env, get, post, launch)
        meta["ownedByMe"] = True
        post.return_value.json.return_value["scope"] += " other"
        with self.assertRaises(PermissionError):
            run_job(self.env, get, post, launch)
        launch.assert_not_called()
