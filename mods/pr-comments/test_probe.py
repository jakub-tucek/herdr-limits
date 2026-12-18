import unittest
from unittest.mock import Mock, patch

import probe


class ProbeTests(unittest.TestCase):
    def test_parse_response_filters_resolved_and_sorts(self):
        payload = {
            "data": {
                "search": {
                    "nodes": [
                        {
                            "number": 10,
                            "title": "Clean PR",
                            "url": "https://github.com/org/repo/pull/10",
                            "headRefName": "feat/clean",
                            "isDraft": False,
                            "repository": {"nameWithOwner": "org/repo"},
                            "reviewThreads": {"nodes": [{"isResolved": True, "isOutdated": False}]},
                        },
                        {
                            "number": 11,
                            "title": "Needs fixes",
                            "url": "https://github.com/org/repo/pull/11",
                            "headRefName": "feat/fixes",
                            "isDraft": False,
                            "repository": {"nameWithOwner": "org/repo"},
                            "reviewThreads": {
                                "nodes": [
                                    {
                                        "isResolved": False,
                                        "isOutdated": False,
                                        "path": "src/app/main.ts",
                                        "line": 42,
                                        "comments": {"nodes": [{"author": {"login": "alice"}, "body": "Fix   spacing\nplease", "url": "https://github.com/org/repo/pull/11#discussion_r1"}]},
                                    },
                                    {
                                        "isResolved": False,
                                        "isOutdated": True,
                                        "path": "src/old.ts",
                                        "line": None,
                                        "originalLine": 7,
                                        "comments": {"nodes": [{"author": {"login": "bob"}, "body": "Old note", "url": "javascript:alert(1)"}]},
                                    },
                                ]
                            },
                        },
                    ]
                }
            }
        }
        result = probe.parse_response(payload)
        self.assertEqual(result["openPrCount"], 2)
        self.assertEqual(result["prCount"], 1)
        self.assertEqual(result["totalUnresolved"], 2)
        self.assertEqual(result["totalOutdated"], 1)
        pr = result["prs"][0]
        self.assertEqual(pr["number"], 11)
        self.assertEqual(pr["threads"][0]["snippet"], "Fix spacing please")
        self.assertEqual(pr["threads"][0]["line"], 42)
        self.assertEqual(pr["threads"][1]["line"], 7)
        self.assertEqual(pr["threads"][1]["url"], "https://github.com/org/repo/pull/11")

    def test_classify_failure(self):
        auth_err = probe.classify_failure(1, "You are not logged into any GitHub hosts. Run gh auth login.")
        self.assertNotIsInstance(auth_err, probe.Retryable)
        rate_err = probe.classify_failure(1, "HTTP 429 API rate limit exceeded")
        self.assertIsInstance(rate_err, probe.Retryable)

    def test_fetch_graphql_handles_missing_cli(self):
        with patch("probe.find_cli", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "not found"):
                probe.read_comments()


if __name__ == "__main__":
    unittest.main()
