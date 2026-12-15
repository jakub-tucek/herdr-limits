"""Read OpenCode Go subscription limits. Read-only: never starts a session or turn.

The credential stays in memory: it is never printed, logged, or written.
"""
import datetime
import json
import math
import os
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request

USAGE_URL = "https://opencode.ai/zen/go/v1/usage"
TIMEOUT = 20

WINDOW_ORDER = ("rolling", "weekly", "monthly")
WINDOW_KINDS = {"rolling": "session", "weekly": "weekly", "monthly": "monthly"}


class Retryable(RuntimeError):
    """Transient failure: UI keeps last reading as stale instead of blanking it."""


def data_dir():
    xdg = os.environ.get("XDG_DATA_HOME")
    base = xdg if xdg else os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "opencode")


def token_from_payload(payload):
    if not isinstance(payload, dict):
        return None
    for field in ("access", "key"):
        value = payload.get(field)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def read_token_from_db(db_path):
    if not os.path.isfile(db_path):
        return None
    uri = f"file:{urllib.parse.quote(db_path)}?mode=ro"
    try:
        con = sqlite3.connect(uri, uri=True, timeout=5)
    except sqlite3.Error:
        return None
    try:
        rows = con.execute(
            "SELECT value FROM credential "
            "WHERE integration_id IN ('opencode-go', 'opencode') "
            "ORDER BY COALESCE(active, 0) DESC, time_updated DESC"
        ).fetchall()
    except sqlite3.Error:
        return None
    finally:
        con.close()
    for (raw,) in rows:
        if not isinstance(raw, str):
            continue
        try:
            payload = json.loads(raw)
        except ValueError:
            continue
        token = token_from_payload(payload)
        if token:
            return token
    return None


def read_token_from_auth_json(auth_path):
    if not os.path.isfile(auth_path):
        return None
    try:
        with open(auth_path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    for key in ("opencode-go", "opencode"):
        token = token_from_payload(payload.get(key))
        if token:
            return token
    return None


def read_token():
    base = data_dir()
    token = read_token_from_db(os.path.join(base, "opencode.db"))
    if token:
        return token
    token = read_token_from_auth_json(os.path.join(base, "auth.json"))
    if token:
        return token
    env_key = os.environ.get("OPENCODE_API_KEY", "").strip()
    if env_key:
        return env_key
    raise RuntimeError("Sign in with opencode, then refresh")


def fetch_usage(token):
    request = urllib.request.Request(USAGE_URL, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "herdr-opencode-go-limits/0.1.0",
    })
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            body = response.read(2_000_000)
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            raise RuntimeError("OpenCode session expired; sign in with opencode")
        if error.code == 429:
            raise Retryable("Usage check rate-limited")
        raise Retryable(f"OpenCode Go usage request failed ({error.code})")
    except urllib.error.URLError:
        raise Retryable("OpenCode Go unreachable")
    except TimeoutError:
        raise Retryable("OpenCode Go usage request timed out")
    try:
        return json.loads(body.decode("utf-8"))
    except ValueError:
        raise RuntimeError("Unexpected OpenCode Go usage response")


def reset_seconds(value):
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


def used_percent(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    return round(max(0.0, min(100.0, float(value))), 4)


def windows_from_usage(usage):
    if not isinstance(usage, dict):
        return []
    ordered_keys = [key for key in WINDOW_ORDER if key in usage]
    for key in usage:
        if key not in ordered_keys:
            ordered_keys.append(key)
    windows = []
    for key in ordered_keys:
        entry = usage.get(key)
        if not isinstance(entry, dict):
            continue
        used = used_percent(entry.get("percent"))
        if used is None:
            continue
        status = entry.get("status") if isinstance(entry.get("status"), str) else None
        resets_at = reset_seconds(entry.get("resetsAt"))
        windows.append({
            "kind": WINDOW_KINDS.get(key, key),
            "window": key,
            "status": status,
            "active": used > 0 or status == "rate-limited",
            "usedPercent": used,
            "resetsAt": resets_at,
        })
    return windows


def read_limits():
    payload = fetch_usage(read_token())
    if not isinstance(payload, dict):
        raise RuntimeError("Unexpected OpenCode Go usage response")
    usage = payload.get("usage")
    if not isinstance(usage, dict):
        raise RuntimeError("Unexpected OpenCode Go usage response")
    return {"windows": windows_from_usage(usage), "fetchedAt": int(time.time())}


if __name__ == "__main__":
    try:
        result = read_limits()
    except Retryable as error:
        result = {"error": str(error), "retryable": True}
    except RuntimeError as error:
        result = {"error": str(error)}
    except Exception:
        result = {"error": "Unable to read OpenCode Go limits"}
    print(json.dumps(result))
