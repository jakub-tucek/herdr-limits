import io
import json
import unittest
from unittest.mock import Mock, patch

from probe import read_limits


class ProbeTests(unittest.TestCase):
    def probe(self, messages, readable=True):
        proc = Mock()
        proc.stdin = io.BytesIO()
        proc.stdout = io.BytesIO(b"".join(json.dumps(m).encode() + b"\n" for m in messages))
        proc.poll.return_value = None
        selector = Mock()
        selector.select.return_value = [True] if readable else []
        sent = []
        proc.stdin.close = lambda: sent.extend(
            json.loads(line) for line in proc.stdin.getvalue().splitlines())
        with patch("probe.shutil.which", return_value="codex"), \
                patch("probe.subprocess.Popen", return_value=proc), \
                patch("probe.selectors.DefaultSelector", return_value=selector):
            try:
                result = read_limits()
            finally:
                proc.terminate.assert_called_once()
                selector.close.assert_called_once()
        return result, sent

    def test_weekly_only_and_whitelisted_data(self):
        result, sent = self.probe([
            {"id": 1, "result": {}},
            {"method": "account/updated", "params": {}},
            {"id": 2, "result": {"accountId": "secret", "rateLimits": {
                "planType": "pro", "primary": {"usedPercent": 3,
                "windowDurationMins": 10080, "resetsAt": 123}, "secondary": None,
                "credits": {"balance": "62500", "unlimited": False}}}},
        ])
        self.assertEqual(result["buckets"][0]["windows"][0]["usedPercent"], 3)
        self.assertEqual(len(result["buckets"][0]["windows"]), 1)
        self.assertNotIn("secret", json.dumps(result))
        self.assertEqual([m["method"] for m in sent],
                         ["initialize", "initialized", "account/rateLimits/read"])

    def test_multi_bucket(self):
        result, _ = self.probe([{"id": 1, "result": {}}, {"id": 2, "result": {
            "rateLimitsByLimitId": {"codex": {"primary": {"usedPercent": 10}},
                                    "other": {"secondary": {"usedPercent": 20}}}}}])
        self.assertEqual(len(result["buckets"]), 2)

    def test_error_does_not_leak_backend_body(self):
        with self.assertRaisesRegex(RuntimeError, "Sign in with ChatGPT"):
            self.probe([{"id": 1, "result": {}},
                        {"id": 2, "error": {"message": "secret token"}}])

    def test_timeout(self):
        with self.assertRaisesRegex(RuntimeError, "timed out"):
            self.probe([], readable=False)

    def test_disconnect(self):
        with self.assertRaisesRegex(RuntimeError, "disconnected"):
            self.probe([])

    def test_missing_cli(self):
        with patch("probe.shutil.which", return_value=None):
            self.assertEqual(read_limits(), {"error": "Codex CLI not found"})


if __name__ == "__main__":
    unittest.main()
