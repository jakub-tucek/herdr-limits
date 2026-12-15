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
    def test_windows_from_payload_whitelists_and_splits_unlimited(self):
        payload = {
            "login": "secret-user",
            "id": 12345,
            "quota_reset_date_utc": "2027-01-01T00:00:00.000Z",
            "quota_snapshots": {
                "chat": {"unlimited": True, "percent_remaining": 100.0},
                "completions": {"unlimited": True, "percent_remaining": 100.0},
                "premium_interactions": {
                    "unlimited": False,
                    "percent_remaining": 91.5,
                    "remaining": 1373,
                    "entitlement": 1500,
                    "overage_count": 0,
                    "overage_permitted": False,
                    "quota_reset_at": 0,
                },
            },
        }
        windows, unlimited = probe.windows_from_payload(payload)
        self.assertEqual(unlimited, ["chat", "completions"])
        self.assertEqual(len(windows), 1)
        w = windows[0]
        self.assertEqual(w["kind"], "premium")
        self.assertEqual(w["usedPercent"], 8.5)
        self.assertEqual(w["remaining"], 1373)
        self.assertEqual(w["entitlement"], 1500)
        self.assertIsInstance(w["resetsAt"], int)
        self.assertNotIn("login", w)

    def test_read_token_prefers_refresh_from_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "opencode.db")
            con = sqlite3.connect(db_path)
            con.execute(
                "CREATE TABLE credential ("
                "id TEXT PRIMARY KEY, integration_id TEXT, value TEXT, active INTEGER, time_updated INTEGER)"
            )
            con.execute(
                "INSERT INTO credential VALUES (?, ?, ?, ?, ?)",
                ("1", "github-copilot", json.dumps({"refresh": "gho_ref", "access": "jwt_acc"}), 1, 100),
            )
            con.commit()
            con.close()
            self.assertEqual(probe.read_token_from_opencode_db(db_path), "gho_ref")

    def test_read_token_from_copilot_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = os.path.join(tmp, "apps.json")
            with open(cfg, "w", encoding="utf-8") as handle:
                json.dump({"github.com:client": {"oauth_token": "ghu_cfg"}}, handle)
            self.assertEqual(probe.read_token_from_copilot_config(cfg), "ghu_cfg")

    def test_fetch_usage_classifies_errors_without_leaking_body(self):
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


if __name__ == "__main__":
    unittest.main()
