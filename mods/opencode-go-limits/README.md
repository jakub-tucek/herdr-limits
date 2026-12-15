# OpenCode Go Limits

Herdr mod showing OpenCode Go subscription limit windows (`5h`, `wk`, `mo`) as percentage remaining.

## Data source

`probe.py` reads the active OpenCode credential from `~/.local/share/opencode/opencode.db` (read-only SQLite, falling back to `~/.local/share/opencode/auth.json` and `OPENCODE_API_KEY`) and queries `GET https://opencode.ai/zen/go/v1/usage`. Credentials stay in memory and are never printed or logged.

## Checks

```sh
cd ~/.config/herdr-app/mods/opencode-go-limits
node test_model.mjs
/usr/bin/python3 -m unittest test_probe
herdr-app check "$PWD"
```
