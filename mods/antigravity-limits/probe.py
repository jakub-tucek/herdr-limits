"""Read Antigravity / Gemini subscription limits via `agy`. Read-only: zero turns.

Never prints or returns credentials, account identifiers, or raw error bodies.
"""
import datetime
import json
import math
import os
import shutil
import subprocess
import time

TIMEOUT = 25
CLI_TIMEOUT = "20s"
FALLBACK_PATHS = ("/opt/homebrew/bin/agy", "/usr/local/bin/agy")

AUTH_HINTS = ("not logged in", "sign in", "login", "unauthorized", "unauthenticated", "401", "403")
RATE_LIMIT_HINTS = ("429", "rate limit", "rate_limit", "resource_exhausted")
NETWORK_HINTS = ("unreachable", "connection", "network", "timeout", "timed out", "deadline", "unavailable", "dns")


class Retryable(RuntimeError):
    """Transient failure: UI keeps last reading as stale instead of blanking it."""


def find_cli():
    binary = shutil.which("agy")
    if binary:
        return binary
    for candidate in FALLBACK_PATHS:
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def classify_failure(returncode, detail):
    lower = detail.lower()
    if any(hint in lower for hint in AUTH_HINTS):
        return RuntimeError("Sign in with agy, then refresh")
    if any(hint in lower for hint in RATE_LIMIT_HINTS):
        return Retryable("Usage check rate-limited")
    if any(hint in lower for hint in NETWORK_HINTS):
        return Retryable("Antigravity unreachable")
    return Retryable(f"Antigravity usage request failed ({returncode})")


def fetch_usage(binary):
    try:
        proc = subprocess.run(
            [binary, "--print", "/usage", "--output-format", "json", "--print-timeout", CLI_TIMEOUT],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=TIMEOUT,
        )
    except FileNotFoundError:
        raise RuntimeError("Antigravity CLI (agy) not found")
    except subprocess.TimeoutExpired:
        raise Retryable("Antigravity usage request timed out")
    stdout = proc.stdout[:2_000_000].decode("utf-8", errors="replace")
    stderr = proc.stderr[:200_000].decode("utf-8", errors="replace")
    if proc.returncode != 0:
        raise classify_failure(proc.returncode, f"{stderr}\n{stdout}")
    try:
        return json.loads(stdout)
    except ValueError:
        raise RuntimeError("Unexpected Antigravity usage response")


def reset_seconds(value):
    """ISO 8601 timestamp to epoch seconds, or None for missing / epoch-zero values."""
    if not isinstance(value, str) or not value.strip():
        return None
    # Python 3.9's fromisoformat rejects a trailing Z.
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        stamp = datetime.datetime.fromisoformat(text)
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=datetime.timezone.utc)
    seconds = int(stamp.timestamp())
    return seconds if seconds > 0 else None


def remaining_to_used(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    fraction = max(0.0, min(1.0, float(value)))
    return round((1.0 - fraction) * 100.0, 4)


def group_key(group_name, bucket_id):
    bid = (bucket_id or "").lower()
    name = (group_name or "").lower()
    if bid.startswith("gemini") or "gemini" in name:
        return "gemini"
    if bid.startswith("3p") or "claude" in name or "gpt" in name:
        return "3p"
    return name.strip() or "other"


def group_label(key, group_name):
    if key == "gemini":
        return "Gemini"
    if key == "3p":
        return "Claude & GPT"
    return group_name.strip() if isinstance(group_name, str) and group_name.strip() else "Other"


def window_kind(raw_window):
    if raw_window == "5h":
        return "session"
    if raw_window == "weekly":
        return "weekly"
    return raw_window if isinstance(raw_window, str) and raw_window else None


def windows_from_groups(groups):
    grouped = []
    for index, group in enumerate(groups):
        if not isinstance(group, dict):
            continue
        group_name = group.get("name") if isinstance(group.get("name"), str) else ""
        buckets = group.get("buckets")
        if not isinstance(buckets, list):
            continue
        entries = []
        primary_key = None
        for bucket in buckets:
            if not isinstance(bucket, dict):
                continue
            used = remaining_to_used(bucket.get("remaining_fraction"))
            if used is None:
                continue
            bucket_id = bucket.get("id") if isinstance(bucket.get("id"), str) else None
            key = group_key(group_name, bucket_id)
            if primary_key is None:
                primary_key = key
            raw_window = bucket.get("window") if isinstance(bucket.get("window"), str) else None
            kind = window_kind(raw_window)
            resets_at = reset_seconds(bucket.get("reset_time"))
            entries.append({
                "id": bucket_id,
                "group": group_label(key, group_name),
                "groupKey": key,
                "kind": kind,
                "window": raw_window,
                "active": used > 0 or resets_at is not None,
                "usedPercent": used,
                "resetsAt": resets_at,
            })
        entries.sort(key=lambda w: (0 if w["kind"] == "session" else 1 if w["kind"] == "weekly" else 2))
        if entries:
            grouped.append((0 if primary_key == "gemini" else 1, index, entries))
    grouped.sort(key=lambda item: (item[0], item[1]))
    return [window for _, _, entries in grouped for window in entries]


def read_limits():
    binary = find_cli()
    if not binary:
        raise RuntimeError("Antigravity CLI (agy) not found")
    payload = fetch_usage(binary)
    if not isinstance(payload, dict):
        raise RuntimeError("Unexpected Antigravity usage response")
    status = payload.get("status")
    if status != "SUCCESS":
        detail = str(payload.get("error") or payload.get("response") or "")
        raise classify_failure(1, detail)
    command = payload.get("command")
    data = command.get("data") if isinstance(command, dict) else None
    groups = data.get("groups") if isinstance(data, dict) else None
    if not isinstance(groups, list):
        raise RuntimeError("Unexpected Antigravity usage response")
    return {"windows": windows_from_groups(groups), "fetchedAt": int(time.time())}


if __name__ == "__main__":
    try:
        result = read_limits()
    except Retryable as error:
        result = {"error": str(error), "retryable": True}
    except RuntimeError as error:
        result = {"error": str(error)}
    except Exception:
        result = {"error": "Unable to read Antigravity limits"}
    print(json.dumps(result))
