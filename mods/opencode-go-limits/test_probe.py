import io
import json
import os
import sqlite3
import tempfile
import unittest
import urllib.error
from unittest import mock

import probe


class ProbeTests(unittest.TestCase):
    def test_windows_from_usage_orders_and_whitelists(self):
        usage = {
            "monthly": {"status": "ok", "percent": 25, "resetsAt": "2027-01-14T15:17:24.000Z", "extra": "ignored"},
            "weekly": {"status": "ok", "percent": 51, "resetsAt": "2026-12-21T00:00:00.000Z"},
            "rolling": {"status": "rate-limited", "percent": 100, "resetsAt": "2026-12-15T11:43:54.000Z"},
        }
        windows = probe.windows_from_usage(usage)
        self.assertEqual([w["kind"] for w in windows], ["session", "weekly", "monthly"])
        self.assertEqual(windows[0]["usedPercent"], 100.0)
        self.assertTrue(windows[0]["active"])
        self.assertEqual(windows[0]["status"], "rate-limited")
        self.assertIsInstance(windows[0]["resetsAt"], int)
        self.assertNotIn("extra", windows[2])

    def test_windows_from_usage_ignores_invalid_entries(self):
        usage = {
            "rolling": {"percent": True},
            "weekly": {"percent": float("nan")},
            "monthly": {"percent": 120, "status": "ok"},
            "bad": "nope",
        }
        windows = probe.windows_from_usage(usage)
        self.assertEqual(len(windows), 1)
        self.assertEqual(windows[0]["kind"], "monthly")
        self.assertEqual(windows[0]["usedPercent"], 100.0)

    def test_read_token_from_db_prefers_active_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "opencode.db")
            con = sqlite3.connect(db_path)
            con.execute(
                "CREATE TABLE credential ("
                "id TEXT PRIMARY KEY, integration_id TEXT, value TEXT, active INTEGER, time_updated INTEGER)"
            )
            con.execute(
                "INSERT INTO credential VALUES (?, ?, ?, ?, ?)",
                ("1", "opencode", json.dumps({"access": "old-token"}), 0, 200),
            )
            con.execute(
                "INSERT INTO credential VALUES (?, ?, ?, ?, ?)",
                ("2", "opencode", json.dumps({"access": "active-token"}), 1, 100),
            )
            con.commit()
            con.close()
            self.assertEqual(probe.read_token_from_db(db_path), "active-token")

    def test_read_token_falls_back_to_auth_json_and_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            opencode_dir = os.path.join(tmp, "opencode")
            os.makedirs(opencode_dir)
            auth_path = os.path.join(opencode_dir, "auth.json")
            with open(auth_path, "w", encoding="utf-8") as handle:
                json.dump({"opencode": {"key": "file-key"}}, handle)
            with mock.patch.dict(os.environ, {"XDG_DATA_HOME": tmp}, clear=False):
                self.assertEqual(probe.read_token(), "file-key")
            os.unlink(auth_path)
            with mock.patch.dict(os.environ, {"XDG_DATA_HOME": tmp, "OPENCODE_API_KEY": "env-key"}, clear=False):
                self.assertEqual(probe.read_token(), "env-key")

    def test_fetch_usage_classifies_http_errors(self):
        err_401 = urllib.error.HTTPError(probe.USAGE_URL, 401, "Unauthorized", {}, io.BytesIO(b"secret"))
        with mock.patch.object(urllib.request, "urlopen", side_effect=err_401):
            with self.assertRaises(RuntimeError) as ctx:
                probe.fetch_usage("tok")
            self.assertNotIsInstance(ctx.exception, probe.Retryable)
            self.assertNotIn("secret", str(ctx.exception))

        err_429 = urllib.error.HTTPError(probe.USAGE_URL, 429, "Too Many Requests", {}, io.BytesIO(b"secret"))
        with mock.patch.object(urllib.request, "urlopen", side_effect=err_429):
            with self.assertRaises(probe.Retryable):
                probe.fetch_usage("tok")

        err_500 = urllib.error.HTTPError(probe.USAGE_URL, 500, "Server Error", {}, io.BytesIO(b"secret"))
        with mock.patch.object(urllib.request, "urlopen", side_effect=err_500):
            with self.assertRaises(probe.Retryable) as ctx:
                probe.fetch_usage("tok")
            self.assertNotIn("secret", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
