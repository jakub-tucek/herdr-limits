import json
import unittest
import urllib.error
from unittest.mock import MagicMock, Mock, patch

import probe

TOKEN = "sk-ant-oat-secret"
CREDENTIALS = json.dumps({"claudeAiOauth": {"accessToken": TOKEN, "account": {
    "email_address": "person@example.com", "uuid": "account-secret"}}}).encode()


def keychain(stdout=CREDENTIALS, returncode=0):
    return Mock(stdout=stdout, returncode=returncode)


class ReadTokenTests(unittest.TestCase):
    def test_reads_token(self):
        with patch("probe.subprocess.run", return_value=keychain()) as run:
            self.assertEqual(probe.read_token(), TOKEN)
        self.assertIn("find-generic-password", run.call_args[0][0])

    def test_missing_entry(self):
        with patch("probe.subprocess.run", return_value=keychain(b"", 44)):
            with self.assertRaisesRegex(RuntimeError, "Sign in with claude"):
                probe.read_token()

    def test_unparsable_body_is_not_echoed(self):
        with patch("probe.subprocess.run", return_value=keychain(b"raw-token-blob")):
            with self.assertRaises(RuntimeError) as caught:
                probe.read_token()
        self.assertNotIn("raw-token-blob", str(caught.exception))


class FetchTests(unittest.TestCase):
    def fetch(self, payload):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps(payload).encode()
        with patch("probe.urllib.request.urlopen", return_value=response) as urlopen:
            result = probe.fetch_usage(TOKEN)
        return result, urlopen.call_args[0][0]

    def test_sends_oauth_headers(self):
        _, request = self.fetch({"limits": []})
        self.assertEqual(request.full_url, probe.USAGE_URL)
        self.assertEqual(request.get_header("Authorization"), f"Bearer {TOKEN}")
        self.assertEqual(request.get_header("Anthropic-beta"), "oauth-2025-04-20")

    def test_expired_session_is_not_retryable(self):
        error = urllib.error.HTTPError(probe.USAGE_URL, 401, "Unauthorized", {}, None)
        with patch("probe.urllib.request.urlopen", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "session expired") as caught:
                probe.fetch_usage(TOKEN)
        self.assertNotIsInstance(caught.exception, probe.Retryable)

    def test_rate_limit_is_retryable(self):
        error = urllib.error.HTTPError(probe.USAGE_URL, 429, "Too Many Requests", {}, None)
        with patch("probe.urllib.request.urlopen", side_effect=error):
            with self.assertRaisesRegex(probe.Retryable, "rate-limited"):
                probe.fetch_usage(TOKEN)

    def test_server_error_does_not_leak_body(self):
        error = urllib.error.HTTPError(probe.USAGE_URL, 500, "secret body", {}, None)
        with patch("probe.urllib.request.urlopen", side_effect=error):
            with self.assertRaises(RuntimeError) as caught:
                probe.fetch_usage(TOKEN)
        self.assertEqual(str(caught.exception), "Claude usage request failed (500)")

    def test_unreachable(self):
        with patch("probe.urllib.request.urlopen", side_effect=urllib.error.URLError("down")):
            with self.assertRaisesRegex(RuntimeError, "unreachable"):
                probe.fetch_usage(TOKEN)


class LimitsTests(unittest.TestCase):
    def read(self, payload):
        with patch("probe.read_token", return_value=TOKEN), \
                patch("probe.fetch_usage", return_value=payload):
            return probe.read_limits()

    def test_limits_array_is_whitelisted(self):
        result = self.read({
            "account": {"email_address": "person@example.com", "uuid": "account-secret"},
            "limits": [
                {"kind": "session", "group": "session", "percent": 49, "severity": "normal",
                 "resets_at": "2026-11-10T18:39:59.643022+00:00", "scope": None, "is_active": True},
                {"kind": "weekly_scoped", "group": "weekly", "percent": 0, "severity": "normal",
                 "resets_at": "2026-11-16T14:00:00+00:00", "is_active": False,
                 "scope": {"model": {"id": None, "display_name": "Fable"}}},
            ],
            "extra_usage": {"is_enabled": False, "utilization": 0.0, "currency": "USD"},
        })
        self.assertEqual([w["kind"] for w in result["windows"]], ["session", "weekly_scoped"])
        self.assertEqual(result["windows"][0]["usedPercent"], 49)
        self.assertEqual(result["windows"][0]["resetsAt"], 1794335999)
        self.assertTrue(result["windows"][0]["active"])
        self.assertEqual(result["windows"][1]["model"], "Fable")
        self.assertEqual(result["credits"], {"enabled": False, "usedPercent": 0.0, "currency": "USD"})
        self.assertNotIn("secret", json.dumps(result))
        self.assertNotIn("example.com", json.dumps(result))

    def test_falls_back_to_summaries(self):
        result = self.read({
            "five_hour": {"utilization": 12.0, "resets_at": "2026-11-10T18:39:59Z"},
            "seven_day": {"utilization": 7.0, "resets_at": "2026-11-16T13:59:59+00:00"},
            "seven_day_opus": None, "seven_day_sonnet": {"utilization": 3.0, "resets_at": None},
            "limits": [],
        })
        self.assertEqual([w["kind"] for w in result["windows"]],
                         ["session", "weekly_all", "weekly_scoped"])
        self.assertEqual(result["windows"][0]["resetsAt"], 1794335999)
        self.assertEqual(result["windows"][2]["model"], "Sonnet")
        self.assertIsNone(result["windows"][2]["resetsAt"])

    def test_windows_without_percent_are_dropped(self):
        result = self.read({"limits": [{"kind": "session", "percent": None}]})
        self.assertEqual(result["windows"], [])

    def test_unexpected_shape(self):
        with patch("probe.read_token", return_value=TOKEN), \
                patch("probe.fetch_usage", return_value=["not", "a", "dict"]):
            with self.assertRaisesRegex(RuntimeError, "Unexpected"):
                probe.read_limits()


class ResetTests(unittest.TestCase):
    def test_bad_values(self):
        self.assertIsNone(probe.reset_seconds(None))
        self.assertIsNone(probe.reset_seconds("tomorrow"))

    def test_naive_timestamp_is_utc(self):
        self.assertEqual(probe.reset_seconds("2026-11-10T18:39:59"), 1794335999)


class RefreshTests(unittest.TestCase):
    def test_proactive_refresh_when_expired(self):
        expired = {"claudeAiOauth": {"accessToken": "old-tok", "refreshToken": "ref-1", "expiresAt": 1000}}
        with patch("probe.read_credentials", return_value=expired), \
                patch("probe.refresh_session", return_value="new-tok") as refresh:
            self.assertEqual(probe.read_token(), "new-tok")
        refresh.assert_called_once_with(failed_token="old-tok")

    def test_reactive_refresh_on_401(self):
        with patch("probe.read_token", return_value="old-tok"), \
                patch("probe.fetch_usage", side_effect=[probe.AuthExpired("expired"), {"limits": []}]) as fetch, \
                patch("probe.refresh_session", return_value="new-tok") as refresh:
            result = probe.read_limits()
        self.assertEqual(result["windows"], [])
        refresh.assert_called_once_with(failed_token="old-tok")
        self.assertEqual([c.args[0] for c in fetch.call_args_list], ["old-tok", "new-tok"])

    def test_refresh_session_updates_keychain_with_rotated_token(self):
        stored = {"mcpOAuth": {}, "claudeAiOauth": {
            "accessToken": "old-tok", "refreshToken": "ref-1", "expiresAt": 1000,
        }}
        written = {}

        def capture_write(payload):
            written.update(payload)
            return True

        with patch("probe.read_credentials", return_value=stored), \
                patch("probe.refresh_oauth_token", return_value={
                    "access_token": "new-tok", "refresh_token": "ref-2", "expires_in": 28800,
                }), \
                patch("probe.write_credentials", side_effect=capture_write):
            token = probe.refresh_session(failed_token="old-tok")
        self.assertEqual(token, "new-tok")
        self.assertEqual(written["claudeAiOauth"]["accessToken"], "new-tok")
        self.assertEqual(written["claudeAiOauth"]["refreshToken"], "ref-2")
        self.assertGreater(written["claudeAiOauth"]["expiresAt"], 1000)

    def test_refresh_session_reuses_concurrently_refreshed_token(self):
        first = {"claudeAiOauth": {"accessToken": "old-tok", "refreshToken": "ref-1", "expiresAt": 1000}}
        second = {"claudeAiOauth": {"accessToken": "other-proc-tok", "refreshToken": "ref-2", "expiresAt": 9_999_999_999_000}}
        with patch("probe.read_credentials", side_effect=[first, second]), \
                patch("probe.refresh_oauth_token", side_effect=probe.AuthExpired("rotated")):
            self.assertEqual(probe.refresh_session(failed_token="old-tok"), "other-proc-tok")

    def test_write_credentials_uses_stdin_not_argv(self):
        with patch("probe.read_keychain_account", return_value="alice"), \
                patch("probe.subprocess.run", return_value=Mock(returncode=0)) as run:
            ok = probe.write_credentials({"claudeAiOauth": {"accessToken": "secret-val"}})
        self.assertTrue(ok)
        self.assertEqual(run.call_args[0][0], ["/usr/bin/security", "-i"])
        self.assertNotIn("secret-val", " ".join(run.call_args[0][0]))
        self.assertIn(b"-X ", run.call_args.kwargs["input"])

    def test_refresh_rate_limit_is_retryable(self):
        error = urllib.error.HTTPError(probe.TOKEN_URL, 429, "Too Many Requests", {}, None)
        with patch("probe.urllib.request.urlopen", side_effect=error):
            with self.assertRaises(probe.Retryable):
                probe.refresh_oauth_token("ref-1")


if __name__ == "__main__":
    unittest.main()
