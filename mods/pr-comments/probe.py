"""Read unresolved GitHub PR review threads via a single GraphQL query (`gh`).

Read-only: zero git commands, zero worktree scanning. Never prints tokens or raw error bodies.
"""
import json
import os
import re
import shutil
import subprocess
import time

TIMEOUT = 25
FALLBACK_PATHS = ("/opt/homebrew/bin/gh", "/usr/local/bin/gh")

AUTH_HINTS = ("not logged into", "gh auth login", "authentication", "bad credentials", "401", "403")
RATE_LIMIT_HINTS = ("429", "rate limit", "secondary rate limit")
NETWORK_HINTS = ("could not resolve", "connection", "timeout", "timed out", "network", "eof", "tls")

QUERY = """
query {
  search(query: "is:open is:pr author:@me sort:updated-desc", type: ISSUE, first: 50) {
    nodes {
      ... on PullRequest {
        number
        title
        url
        headRefName
        isDraft
        repository { nameWithOwner }
        reviewThreads(first: 100) {
          nodes {
            isResolved
            isOutdated
            path
            line
            originalLine
            comments(first: 1) {
              nodes {
                author { login }
                body
                url
              }
            }
          }
        }
      }
    }
  }
}
"""


class Retryable(RuntimeError):
    """Transient failure: UI keeps last reading as stale instead of blanking it."""


def find_cli():
    binary = shutil.which("gh")
    if binary:
        return binary
    for candidate in FALLBACK_PATHS:
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def classify_failure(returncode, detail):
    lower = detail.lower()
    if any(hint in lower for hint in AUTH_HINTS):
        return RuntimeError("Sign in with gh auth login, then refresh")
    if any(hint in lower for hint in RATE_LIMIT_HINTS):
        return Retryable("GitHub API rate-limited")
    if any(hint in lower for hint in NETWORK_HINTS):
        return Retryable("GitHub unreachable")
    return Retryable(f"GitHub PR query failed ({returncode})")


def fetch_graphql(binary):
    try:
        proc = subprocess.run(
            [binary, "api", "graphql", "-f", f"query={QUERY}"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=TIMEOUT,
        )
    except FileNotFoundError:
        raise RuntimeError("GitHub CLI (gh) not found")
    except subprocess.TimeoutExpired:
        raise Retryable("GitHub PR query timed out")
    stdout = proc.stdout[:4_000_000].decode("utf-8", errors="replace")
    stderr = proc.stderr[:200_000].decode("utf-8", errors="replace")
    if proc.returncode != 0:
        raise classify_failure(proc.returncode, f"{stderr}\n{stdout}")
    try:
        return json.loads(stdout)
    except ValueError:
        raise RuntimeError("Unexpected GitHub GraphQL response")


def clean_snippet(body, limit=96):
    if not isinstance(body, str):
        return ""
    collapsed = re.sub(r"\s+", " ", body).strip()
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[: limit - 1].rstrip() + "…"


def safe_url(value):
    if isinstance(value, str) and (value.startswith("https://") or value.startswith("http://")):
        return value
    return None


def parse_response(payload):
    if not isinstance(payload, dict):
        raise RuntimeError("Unexpected GitHub GraphQL response")
    if payload.get("errors") and not payload.get("data"):
        detail = json.dumps(payload["errors"])[:500]
        raise classify_failure(1, detail)
    nodes = ((payload.get("data") or {}).get("search") or {}).get("nodes")
    if not isinstance(nodes, list):
        raise RuntimeError("Unexpected GitHub GraphQL response")

    prs = []
    total_unresolved = 0
    total_outdated = 0
    open_pr_count = 0

    for node in nodes:
        if not isinstance(node, dict) or not isinstance(node.get("number"), int):
            continue
        open_pr_count += 1
        raw_threads = ((node.get("reviewThreads") or {}).get("nodes")) or []
        unresolved_threads = []
        outdated_count = 0
        for thread in raw_threads:
            if not isinstance(thread, dict) or thread.get("isResolved") is True:
                continue
            outdated = thread.get("isOutdated") is True
            if outdated:
                outdated_count += 1
            comments = ((thread.get("comments") or {}).get("nodes")) or []
            first = comments[0] if comments and isinstance(comments[0], dict) else {}
            author = (first.get("author") or {}).get("login") if isinstance(first.get("author"), dict) else None
            line = thread.get("line") if isinstance(thread.get("line"), int) else thread.get("originalLine")
            unresolved_threads.append({
                "path": thread.get("path") if isinstance(thread.get("path"), str) else None,
                "line": line if isinstance(line, int) else None,
                "outdated": outdated,
                "author": author if isinstance(author, str) else None,
                "snippet": clean_snippet(first.get("body")),
                "url": safe_url(first.get("url")) or safe_url(node.get("url")),
            })
        count = len(unresolved_threads)
        total_unresolved += count
        total_outdated += outdated_count
        if count > 0:
            repo = (node.get("repository") or {}).get("nameWithOwner") if isinstance(node.get("repository"), dict) else None
            prs.append({
                "number": node["number"],
                "title": node.get("title") if isinstance(node.get("title"), str) else f"PR #{node['number']}",
                "url": safe_url(node.get("url")),
                "branch": node.get("headRefName") if isinstance(node.get("headRefName"), str) else None,
                "repo": repo if isinstance(repo, str) else None,
                "draft": node.get("isDraft") is True,
                "unresolvedCount": count,
                "outdatedCount": outdated_count,
                "threads": unresolved_threads,
            })

    prs.sort(key=lambda pr: (-pr["unresolvedCount"], -pr["number"]))
    return {
        "prs": prs,
        "totalUnresolved": total_unresolved,
        "totalOutdated": total_outdated,
        "prCount": len(prs),
        "openPrCount": open_pr_count,
        "fetchedAt": int(time.time()),
    }


def read_comments():
    binary = find_cli()
    if not binary:
        raise RuntimeError("GitHub CLI (gh) not found")
    return parse_response(fetch_graphql(binary))


if __name__ == "__main__":
    try:
        result = read_comments()
    except Retryable as error:
        result = {"error": str(error), "retryable": True}
    except RuntimeError as error:
        result = {"error": str(error)}
    except Exception:
        result = {"error": "Unable to read GitHub PR comments"}
    print(json.dumps(result))
