"""Read GitHub Copilot subscription limits. Read-only: never starts a session or turn.

The OAuth token stays in memory: it is never printed, logged, or written.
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

USAGE_URL = "https://api.github.com/copilot_internal/user"
TIMEOUT = 20

SNAPSHOT_ORDER = ("premium_interactions", "chat", "completions")
SNAPSHOT_KINDS = {
    "premium_interactions": "premium",
    "chat": "chat",
    "completions": "completions",
}


class Retryable(RuntimeError):
    """Transient failure: UI keeps last reading as stale instead of blanking it."""


def data_dir():
    xdg = os.environ.get("XDG_DATA_HOME")
    return xdg if xdg else os.path.join(os.path.expanduser("~"), ".local", "share")


def config_dir():
    xdg = os.environ.get("XDG_CONFIG_HOME")
    return xdg if xdg else os.path.join(os.path.expanduser("~"), ".config")


def token_from_entry(entry):
    if not isinstance(entry, dict):
        return None
    # Prefer refresh (long-lived GitHub OAuth ghu_/gho_) over short-lived Copilot JWTs.
    for field in ("refresh", "oauth_token", "access", "token"):
        value = entry.get(field)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def read_token_from_opencode_db(db_path):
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
            "WHERE integration_id = 'github-copilot' "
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
        token = token_from_entry(payload)
        if token:
            return token
    return None


def read_token_from_auth_json(path):
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    return token_from_entry(payload.get("github-copilot"))


def read_token_from_copilot_config(path):
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    for entry in payload.values():
        token = token_from_entry(entry)
        if token:
            return token
    return None


def read_token():
    base_data = data_dir()
    base_cfg = config_dir()
    home = os.path.expanduser("~")
    readers = (
        (read_token_from_opencode_db, os.path.join(base_data, "opencode", "opencode.db")),
        (read_token_from_auth_json, os.path.join(base_data, "opencode", "auth.json")),
        (read_token_from_auth_json, os.path.join(home, ".pi", "agent", "auth.json")),
        (read_token_from_copilot_config, os.path.join(base_cfg, "github-copilot", "apps.json")),
        (read_token_from_copilot_config, os.path.join(base_cfg, "github-copilot", "oauth.json")),
    )
    for reader, path in readers:
        token = reader(path)
        if token:
            return token
    env_token = os.environ.get("GITHUB_COPILOT_TOKEN", "").strip()
    if env_token:
        return env_token
    raise RuntimeError("Sign in to GitHub Copilot, then refresh")


def fetch_usage(token):
    request = urllib.request.Request(USAGE_URL, headers={
        "Authorization": f"token {token}",
        "Accept": "application/json",
        "Editor-Version": "vscode/1.96.2",
        "Editor-Plugin-Version": "copilot-chat/0.26.7",
        "User-Agent": "GitHubCopilotChat/0.26.7",
        "X-Github-Api-Version": "2025-04-01",
    })
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            body = response.read(2_000_000)
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            raise RuntimeError("GitHub Copilot session expired; sign in again")
        if error.code == 429:
            raise Retryable("Usage check rate-limited")
        raise Retryable(f"GitHub Copilot usage request failed ({error.code})")
    except urllib.error.URLError:
        raise Retryable("GitHub Copilot unreachable")
    except TimeoutError:
        raise Retryable("GitHub Copilot usage request timed out")
    try:
        return json.loads(body.decode("utf-8"))
    except ValueError:
        raise RuntimeError("Unexpected GitHub Copilot usage response")


def reset_seconds(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        seconds = int(value)
        return seconds if seconds > 0 else None
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    if len(raw) == 10 and raw[4] == "-" and raw[7] == "-":
        raw = f"{raw}T00:00:00+00:00"
    elif raw.endswith("Z"):
        # Python 3.9's fromisoformat rejects a trailing Z.
        raw = raw[:-1] + "+00:00"
    try:
        stamp = datetime.datetime.fromisoformat(raw)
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
    rem = max(0.0, min(100.0, float(value)))
    return round(100.0 - rem, 4)


def clean_int(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    return int(round(value))


def windows_from_payload(payload):
    snapshots = payload.get("quota_snapshots")
    if not isinstance(snapshots, dict):
        return [], []
    default_reset = reset_seconds(payload.get("quota_reset_date_utc") or payload.get("quota_reset_date"))
    ordered = [key for key in SNAPSHOT_ORDER if key in snapshots]
    for key in snapshots:
        if key not in ordered:
            ordered.append(key)
    windows = []
    unlimited = []
    for key in ordered:
        entry = snapshots.get(key)
        if not isinstance(entry, dict):
            continue
        kind = SNAPSHOT_KINDS.get(key, key)
        if entry.get("unlimited") is True:
            unlimited.append(kind)
            continue
        used = remaining_to_used(entry.get("percent_remaining"))
        if used is None:
            entitlement = clean_int(entry.get("entitlement"))
            remaining_val = clean_int(entry.get("remaining"))
            if entitlement and entitlement > 0 and remaining_val is not None:
                used = remaining_to_used((remaining_val / entitlement) * 100.0)
        if used is None:
            continue
        resets_at = reset_seconds(entry.get("quota_reset_at")) or default_reset
        entitlement = clean_int(entry.get("entitlement"))
        remaining_val = clean_int(entry.get("remaining"))
        overage = clean_int(entry.get("overage_count")) or 0
        windows.append({
            "kind": kind,
            "window": key,
            "active": used > 0 or overage > 0,
            "usedPercent": used,
            "remaining": remaining_val if entitlement and entitlement > 0 else None,
            "entitlement": entitlement if entitlement and entitlement > 0 else None,
            "overageCount": overage,
            "overagePermitted": entry.get("overage_permitted") is True,
            "resetsAt": resets_at,
        })
    return windows, unlimited


def read_limits():
    payload = fetch_usage(read_token())
    if not isinstance(payload, dict):
        raise RuntimeError("Unexpected GitHub Copilot usage response")
    if not isinstance(payload.get("quota_snapshots"), dict):
        raise RuntimeError("Unexpected GitHub Copilot usage response")
    windows, unlimited = windows_from_payload(payload)
    # Whitelist quota fields only; never return login, id, orgs, or token.
    return {
        "windows": windows,
        "unlimited": unlimited,
        "fetchedAt": int(time.time()),
    }


if __name__ == "__main__":
    try:
        result = read_limits()
    except Retryable as error:
        result = {"error": str(error), "retryable": True}
    except RuntimeError as error:
        result = {"error": str(error)}
    except Exception:
        result = {"error": "Unable to read GitHub Copilot limits"}
    print(json.dumps(result))
