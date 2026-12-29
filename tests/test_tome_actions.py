import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from tools.tome_actions import REPO, SCOPE, publish, run_job
from tools.connect_tome_actions import AUTH_URL, authorize, install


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

    def test_desktop_picker_limits_selection_and_checks_callback_before_exchange(self):
        try:
            from google_auth_oauthlib.flow import InstalledAppFlow
        except ImportError:
            self.skipTest("Desktop OAuth is installed in the refresh workflow")
        book = self.env["TOME_SHEET_ID"]
        cfg = dict(installed=dict(client_id="desktop", client_secret="test", token_uri="https://oauth2.googleapis.com/token",
                                  auth_uri="https://accounts.google.com/o/oauth2/auth"))
        creds = SimpleNamespace(refresh_token="test", token="test", granted_scopes=[SCOPE])

        def simulate(flow, host, port, timeout_seconds, authorization_prompt_message, success_message, **kwargs):
            self.assertEqual((host, port), ("127.0.0.1", 0))
            flow.redirect_uri = "http://127.0.0.1:12345/"
            url, _ = flow.authorization_url(**kwargs)
            self.assertEqual(url.split("?")[0], AUTH_URL)
            query = parse_qs(urlsplit(url).query)
            for key, expected in dict(scope=SCOPE, file_ids=book, trigger_onepick="true", access_type="offline",
                                      prompt="consent", code_challenge_method="S256").items():
                self.assertEqual(query[key], [expected])
            callback = "https://127.0.0.1:12345/?code=test&"
            with patch.object(InstalledAppFlow, "fetch_token") as exchange:
                for suffix in ("", "picked_file_ids=other", f"picked_file_ids={book},other",
                               f"picked_file_ids={book}&picked_file_ids=", f"error=denied&picked_file_ids={book}"):
                    with self.assertRaises(PermissionError):
                        flow.fetch_token(authorization_response=callback + suffix)
                exchange.assert_not_called()
                flow.fetch_token(authorization_response=callback + "picked_file_ids=" + book)
                exchange.assert_called_once()
            return creds

        with patch.object(InstalledAppFlow, "run_local_server", simulate):
            self.assertIs(authorize(cfg, book), creds)
            creds.granted_scopes.append("unexpected")
            with self.assertRaises(PermissionError):
                authorize(cfg, book)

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
