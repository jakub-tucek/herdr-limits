"""Read Claude subscription limits. Read-only: never starts a session or turn.

The OAuth token stays in memory: it is never printed, logged, or written.
"""
import datetime
import json
import subprocess
import time
import urllib.error
import urllib.request

USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
KEYCHAIN_SERVICE = "Claude Code-credentials"
TIMEOUT = 20


class Retryable(RuntimeError):
    """A failure that the next poll can recover from; the UI keeps showing the
    last reading as stale instead of blanking it."""


def read_token():
    """The Claude Code OAuth access token from the macOS keychain."""
    try:
        proc = subprocess.run(
            ["/usr/bin/security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=TIMEOUT,
        )
    except FileNotFoundError:
        raise RuntimeError("macOS keychain not available")
    except subprocess.TimeoutExpired:
        raise RuntimeError("Keychain read timed out; allow access and refresh")
    if proc.returncode != 0:
        raise RuntimeError("Sign in with claude, then refresh")
    try:
        payload = json.loads(proc.stdout.decode())
    except ValueError:
        # Never include the keychain body in an error: it holds the token.
        raise RuntimeError("Unexpected Claude credentials; sign in again")
    token = (payload.get("claudeAiOauth") or {}).get("accessToken")
    if not token:
        raise RuntimeError("Sign in with claude, then refresh")
    return token


def fetch_usage(token):
    request = urllib.request.Request(USAGE_URL, headers={
        "Authorization": f"Bearer {token}",
        "anthropic-beta": "oauth-2025-04-20",
        "Content-Type": "application/json",
        "User-Agent": "herdr-claude-limits/0.1.0",
    })
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            body = response.read(2_000_000)
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            raise RuntimeError("Claude session expired; run claude and sign in")
        if error.code == 429:
            # The usage endpoint has its own limit; the 5-minute poll recovers.
            raise Retryable("Usage check rate-limited")
        # Do not expose backend error bodies.
        raise Retryable(f"Claude usage request failed ({error.code})")
    except urllib.error.URLError:
        raise Retryable("Claude unreachable")
    except TimeoutError:
        raise Retryable("Claude usage request timed out")
    try:
        return json.loads(body.decode())
    except ValueError:
        raise RuntimeError("Unexpected Claude usage response")


def reset_seconds(value):
    """ISO 8601 with offset to epoch seconds, or None."""
    if not isinstance(value, str):
        return None
    # Python 3.9's fromisoformat rejects a trailing Z.
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        stamp = datetime.datetime.fromisoformat(text)
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=datetime.timezone.utc)
    return int(stamp.timestamp())


def percent(value):
    return float(value) if isinstance(value, (int, float)) else None


def windows_from_limits(limits):
    windows = []
    for limit in limits:
        if not isinstance(limit, dict):
            continue
        used = percent(limit.get("percent"))
        if used is None:
            continue
        model = ((limit.get("scope") or {}).get("model") or {}).get("display_name")
        windows.append({
            "kind": limit.get("kind"),
            "group": limit.get("group"),
            "model": model if isinstance(model, str) else None,
            "severity": limit.get("severity"),
            "active": limit.get("is_active") is True,
            "usedPercent": used,
            "resetsAt": reset_seconds(limit.get("resets_at")),
        })
    return windows


def windows_from_summaries(payload):
    """Fallback for a response without the limits array."""
    windows = []
    for key, kind in (("five_hour", "session"), ("seven_day", "weekly_all"),
                      ("seven_day_opus", "weekly_scoped"), ("seven_day_sonnet", "weekly_scoped")):
        summary = payload.get(key)
        if not isinstance(summary, dict):
            continue
        used = percent(summary.get("utilization"))
        if used is None:
            continue
        windows.append({
            "kind": kind, "group": "session" if kind == "session" else "weekly",
            "model": {"seven_day_opus": "Opus", "seven_day_sonnet": "Sonnet"}.get(key),
            "severity": None, "active": kind == "session", "usedPercent": used,
            "resetsAt": reset_seconds(summary.get("resets_at")),
        })
    return windows


def read_limits():
    payload = fetch_usage(read_token())
    if not isinstance(payload, dict):
        raise RuntimeError("Unexpected Claude usage response")
    limits = payload.get("limits")
    # Whitelist usage fields. Never return the token, account id, or email.
    windows = windows_from_limits(limits) if isinstance(limits, list) else []
    if not windows:
        windows = windows_from_summaries(payload)
    extra = payload.get("extra_usage")
    credits = None
    if isinstance(extra, dict):
        credits = {
            "enabled": extra.get("is_enabled") is True,
            "usedPercent": percent(extra.get("utilization")),
            "currency": extra.get("currency") if isinstance(extra.get("currency"), str) else None,
        }
    return {"windows": windows, "credits": credits, "fetchedAt": int(time.time())}


if __name__ == "__main__":
    try:
        result = read_limits()
    except Retryable as error:
        result = {"error": str(error), "retryable": True}
    except RuntimeError as error:
        result = {"error": str(error)}
    except Exception:
        result = {"error": "Unable to read Claude limits"}
    print(json.dumps(result))
