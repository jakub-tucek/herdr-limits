"""Read Claude subscription limits. Read-only: never starts a session or turn.

The OAuth token stays in memory: it is never printed, logged, or written to logs.
Expired access tokens are refreshed via Anthropic's OAuth token endpoint and
saved back to the macOS keychain so the session stays alive between claude runs.
"""
import datetime
import fcntl
import getpass
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
TOKEN_URL = "https://platform.claude.com/v1/oauth/token"
OAUTH_CLIENT_ID = "9d1c250a-e61b-44d9-88ed-5944d1962f5e"
KEYCHAIN_SERVICE = "Claude Code-credentials"
TIMEOUT = 20
REFRESH_SKEW_MS = 60_000


class Retryable(RuntimeError):
    """A failure that the next poll can recover from; the UI keeps showing the
    last reading as stale instead of blanking it."""


class AuthExpired(RuntimeError):
    """Access token was rejected or refresh token is no longer valid."""


def read_credentials():
    """Read the full Claude Code credentials payload from the macOS keychain."""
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
    if not isinstance(payload, dict):
        raise RuntimeError("Unexpected Claude credentials; sign in again")
    return payload


def read_keychain_account():
    try:
        proc = subprocess.run(
            ["/usr/bin/security", "find-generic-password", "-s", KEYCHAIN_SERVICE],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=TIMEOUT,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return getpass.getuser()
    if proc.returncode == 0:
        match = re.search(r'"acct"<blob>="([^"]+)"', proc.stdout.decode(errors="replace"))
        if match:
            return match.group(1)
    return getpass.getuser()


def write_credentials(payload):
    """Update the existing keychain item via stdin so secrets never appear in argv."""
    account = read_keychain_account().replace("\\", "\\\\").replace('"', '\\"')
    service = KEYCHAIN_SERVICE.replace("\\", "\\\\").replace('"', '\\"')
    hex_body = json.dumps(payload, separators=(",", ":")).encode("utf-8").hex()
    command = f'add-generic-password -U -a "{account}" -s "{service}" -X {hex_body}\n'
    try:
        proc = subprocess.run(
            ["/usr/bin/security", "-i"],
            input=command.encode("utf-8"),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=TIMEOUT,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False
    return proc.returncode == 0


def is_expired(oauth, now_ms=None):
    expires_at = oauth.get("expiresAt") if isinstance(oauth, dict) else None
    if isinstance(expires_at, bool) or not isinstance(expires_at, (int, float)):
        return False
    current = int(time.time() * 1000) if now_ms is None else now_ms
    return expires_at <= current + REFRESH_SKEW_MS


def refresh_oauth_token(refresh_token):
    body = json.dumps({
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": OAUTH_CLIENT_ID,
    }).encode("utf-8")
    request = urllib.request.Request(TOKEN_URL, data=body, method="POST", headers={
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "herdr-claude-limits/0.1.0",
    })
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            raw = response.read(2_000_000)
    except urllib.error.HTTPError as error:
        if error.code in (400, 401, 403):
            raise AuthExpired("Claude session expired; run claude and sign in")
        if error.code == 429:
            raise Retryable("Claude token refresh rate-limited")
        raise Retryable(f"Claude token refresh failed ({error.code})")
    except urllib.error.URLError:
        raise Retryable("Claude unreachable")
    except TimeoutError:
        raise Retryable("Claude token refresh timed out")
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError:
        raise Retryable("Unexpected Claude token refresh response")
    if not isinstance(data, dict) or not isinstance(data.get("access_token"), str) or not data["access_token"]:
        raise Retryable("Unexpected Claude token refresh response")
    return data


def refresh_session(failed_token=None):
    """Serialize refreshes across concurrent probes and coordinate with Claude Code."""
    lock_path = os.path.join(tempfile.gettempdir(), f"herdr-claude-limits-{os.getuid()}.lock")
    with open(lock_path, "a+") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            payload = read_credentials()
            oauth = payload.get("claudeAiOauth")
            if not isinstance(oauth, dict):
                return None
            current_token = oauth.get("accessToken")
            if current_token and current_token != failed_token and not is_expired(oauth):
                return current_token
            refresh_token = oauth.get("refreshToken")
            if not isinstance(refresh_token, str) or not refresh_token:
                return None
            try:
                refreshed = refresh_oauth_token(refresh_token)
            except AuthExpired:
                # Claude Code may have rotated the refresh token concurrently; re-check keychain.
                latest_oauth = (read_credentials().get("claudeAiOauth") or {})
                latest_token = latest_oauth.get("accessToken")
                if latest_token and latest_token != current_token and latest_token != failed_token:
                    return latest_token
                raise
            oauth["accessToken"] = refreshed["access_token"]
            if isinstance(refreshed.get("refresh_token"), str) and refreshed["refresh_token"]:
                oauth["refreshToken"] = refreshed["refresh_token"]
            expires_in = refreshed.get("expires_in")
            if isinstance(expires_in, (int, float)) and not isinstance(expires_in, bool) and expires_in > 0:
                oauth["expiresAt"] = int((time.time() + expires_in) * 1000)
            payload["claudeAiOauth"] = oauth
            write_credentials(payload)
            return oauth["accessToken"]
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def read_token():
    """The Claude Code OAuth access token from the macOS keychain."""
    payload = read_credentials()
    oauth = payload.get("claudeAiOauth") or {}
    token = oauth.get("accessToken")
    if not token:
        raise RuntimeError("Sign in with claude, then refresh")
    if is_expired(oauth) and oauth.get("refreshToken"):
        refreshed = refresh_session(failed_token=token)
        if refreshed:
            return refreshed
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
            raise AuthExpired("Claude session expired; run claude and sign in")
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
    token = read_token()
    try:
        payload = fetch_usage(token)
    except AuthExpired:
        refreshed = refresh_session(failed_token=token)
        if not refreshed:
            raise
        payload = fetch_usage(refreshed)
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
