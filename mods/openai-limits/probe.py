"""Read subscription limits through Codex. Never starts a thread or turn."""
import json
import selectors
import shutil
import subprocess
import time


def read_limits():
    binary = shutil.which("codex")
    if not binary:
        return {"error": "Codex CLI not found"}
    proc = subprocess.Popen(
        [binary, "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    selector = selectors.DefaultSelector()
    selector.register(proc.stdout, selectors.EVENT_READ)
    buffer = b""
    deadline = time.monotonic() + 25

    def send(message):
        proc.stdin.write((json.dumps(message) + "\n").encode())
        proc.stdin.flush()

    def response(request_id):
        nonlocal buffer
        while True:
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                message = json.loads(line)
                if message.get("id") == request_id:
                    if "error" in message:
                        # Do not expose backend error bodies or credentials to UI/logs.
                        raise RuntimeError("Sign in with ChatGPT using codex login, then refresh")
                    return message["result"]
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not selector.select(remaining):
                raise RuntimeError("Limits request timed out")
            chunk = proc.stdout.read1(65536)
            if not chunk:
                raise RuntimeError("Codex disconnected")
            buffer += chunk
            if len(buffer) > 2_000_000:
                raise RuntimeError("Unexpected Codex response")

    try:
        send({"id": 1, "method": "initialize", "params": {
            "clientInfo": {"name": "herdr_limits", "version": "0.1.0"}}})
        response(1)
        send({"method": "initialized"})
        send({"id": 2, "method": "account/rateLimits/read"})
        result = response(2)
        # Whitelist usage fields. Never return account IDs, email, or auth tokens.
        snapshots = result.get("rateLimitsByLimitId") or {"codex": result.get("rateLimits")}
        buckets = []
        for key, snapshot in snapshots.items():
            if not snapshot:
                continue
            windows = []
            for slot in ("primary", "secondary"):
                window = snapshot.get(slot)
                if window:
                    windows.append({field: window.get(field) for field in
                                    ("usedPercent", "windowDurationMins", "resetsAt")})
            credits = snapshot.get("credits")
            buckets.append({"id": key, "name": snapshot.get("limitName") or key,
                            "plan": snapshot.get("planType"), "windows": windows,
                            "credits": {field: credits.get(field) for field in
                                        ("balance", "unlimited", "hasCredits")} if credits else None})
        return {"buckets": buckets, "fetchedAt": int(time.time())}
    finally:
        selector.close()
        proc.stdin.close()
        if proc.poll() is None:
            proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        proc.stdout.close()


if __name__ == "__main__":
    try:
        result = read_limits()
    except RuntimeError as error:
        result = {"error": str(error)}
    except Exception:
        result = {"error": "Unable to read Codex limits"}
    print(json.dumps(result))
