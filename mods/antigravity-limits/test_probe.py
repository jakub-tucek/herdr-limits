import json
import subprocess
import unittest
from unittest.mock import Mock, patch

import probe

SAMPLE_USAGE = {
    "conversation_id": "",
    "status": "SUCCESS",
    "response": "Gemini Models\tWeekly Limit Remaining\t94%\t2026-12-03T09:47:37Z\n",
    "duration_seconds": 0,
    "num_turns": 0,
    "usage": {"total_tokens": 0},
    "command": {
        "name": "usage",
        "data": {
            "account": {"email": "person@example.com"},
            "groups": [
                {
                    "name": "Gemini Models",
                    "buckets": [
                        {
                            "id": "gemini-weekly",
                            "name": "Weekly Limit Remaining",
                            "window": "weekly",
                            "remaining_fraction": 0.943081259727478,
                            "reset_time": "2026-12-03T09:47:37Z",
                        },
                        {
                            "id": "gemini-5h",
                            "name": "Five Hour Limit Remaining",
                            "window": "5h",
                            "remaining_fraction": 0.826232373714447,
                            "reset_time": "2026-11-26T14:47:37Z",
                        },
                    ],
                },
                {
                    "name": "Claude and GPT models",
                    "buckets": [
                        {
                            "id": "3p-weekly",
                            "name": "Weekly Limit Remaining",
                            "window": "weekly",
                            "remaining_fraction": 1,
                            "reset_time": "1970-01-01T00:00:00Z",
                        },
                        {
                            "id": "3p-5h",
                            "name": "Five Hour Limit Remaining",
                            "window": "5h",
                            "remaining_fraction": 1,
                            "reset_time": "1970-01-01T00:00:00Z",
                        },
                    ],
                },
            ],
        },
    },
}


def run_result(stdout=b"", stderr=b"", returncode=0):
    return Mock(stdout=stdout, stderr=stderr, returncode=returncode)


class FetchTests(unittest.TestCase):
    def test_invokes_agy_print_usage_json(self):
        with patch("probe.subprocess.run", return_value=run_result(json.dumps(SAMPLE_USAGE).encode())) as run:
            payload = probe.fetch_usage("/opt/homebrew/bin/agy")
        self.assertEqual(payload["status"], "SUCCESS")
        self.assertEqual(
            run.call_args[0][0],
            ["/opt/homebrew/bin/agy", "--print", "/usage", "--output-format", "json", "--print-timeout", "20s"],
        )

    def test_auth_error_is_not_retryable_and_hides_body(self):
        with patch("probe.subprocess.run", return_value=run_result(stderr=b"401 Unauthorized secret-token", returncode=1)):
            with self.assertRaisesRegex(RuntimeError, "Sign in with agy") as caught:
                probe.fetch_usage("agy")
        self.assertNotIsInstance(caught.exception, probe.Retryable)
        self.assertNotIn("secret-token", str(caught.exception))

    def test_rate_limit_is_retryable(self):
        with patch("probe.subprocess.run", return_value=run_result(stderr=b"429 RESOURCE_EXHAUSTED", returncode=1)):
            with self.assertRaisesRegex(probe.Retryable, "rate-limited"):
                probe.fetch_usage("agy")

    def test_timeout_is_retryable(self):
        with patch("probe.subprocess.run", side_effect=subprocess.TimeoutExpired("agy", 25)):
            with self.assertRaisesRegex(probe.Retryable, "timed out"):
                probe.fetch_usage("agy")

    def test_bad_json(self):
        with patch("probe.subprocess.run", return_value=run_result(stdout=b"not-json")):
            with self.assertRaisesRegex(RuntimeError, "Unexpected"):
                probe.fetch_usage("agy")


class LimitsTests(unittest.TestCase):
    def test_parses_and_whitelists_groups(self):
        with patch("probe.find_cli", return_value="/opt/homebrew/bin/agy"), \
                patch("probe.fetch_usage", return_value=SAMPLE_USAGE):
            result = probe.read_limits()
        windows = result["windows"]
        self.assertEqual([w["id"] for w in windows], ["gemini-5h", "gemini-weekly", "3p-5h", "3p-weekly"])
        self.assertEqual(windows[0]["group"], "Gemini")
        self.assertEqual(windows[0]["groupKey"], "gemini")
        self.assertEqual(windows[0]["kind"], "session")
        self.assertAlmostEqual(windows[0]["usedPercent"], 17.3768, places=3)
        self.assertEqual(windows[0]["resetsAt"], 1795704457)
        self.assertTrue(windows[0]["active"])
        self.assertEqual(windows[2]["group"], "Claude & GPT")
        self.assertEqual(windows[2]["usedPercent"], 0.0)
        self.assertIsNone(windows[2]["resetsAt"])
        self.assertFalse(windows[2]["active"])
        self.assertNotIn("example.com", json.dumps(result))

    def test_missing_cli(self):
        with patch("probe.shutil.which", return_value=None), patch("probe.FALLBACK_PATHS", ()):
            with self.assertRaisesRegex(RuntimeError, "Antigravity CLI"):
                probe.read_limits()

    def test_non_success_status(self):
        with patch("probe.find_cli", return_value="agy"), \
                patch("probe.fetch_usage", return_value={"status": "ERROR", "error": "connection refused"}):
            with self.assertRaisesRegex(probe.Retryable, "unreachable"):
                probe.read_limits()

    def test_reset_seconds_edge_cases(self):
        self.assertIsNone(probe.reset_seconds(None))
        self.assertIsNone(probe.reset_seconds(""))
        self.assertIsNone(probe.reset_seconds("1970-01-01T00:00:00Z"))
        self.assertEqual(probe.reset_seconds("2026-11-26T14:47:37"), 1795704457)

    def test_remaining_to_used_bounds(self):
        self.assertEqual(probe.remaining_to_used(1), 0.0)
        self.assertEqual(probe.remaining_to_used(0), 100.0)
        self.assertEqual(probe.remaining_to_used(1.5), 0.0)
        self.assertEqual(probe.remaining_to_used(-0.2), 100.0)
        self.assertIsNone(probe.remaining_to_used(True))
        self.assertIsNone(probe.remaining_to_used(float("nan")))


if __name__ == "__main__":
    unittest.main()
