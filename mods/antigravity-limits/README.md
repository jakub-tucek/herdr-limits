# Antigravity Limits

Personal Herdr badge in `layouts/task-groups.json` via `openai-status`, showing
Antigravity / Gemini subscription quota windows beside OpenAI and Claude:

```
Gemini 5h 83% · wk 94% · 3P 100% · resets in 4h
```

Click the badge for a popup with every model group's 5-hour and weekly bars,
reset times, last refresh time, and a manual ↻ refresh button.

## How it works

`probe.py` runs `agy --print /usage --output-format json --print-timeout 20s`,
which queries the account's quota with zero model turns (`num_turns: 0`) using
the local `agy` login. Only whitelisted usage fields (`group`, `kind`,
`usedPercent`, `resetsAt`) are returned. Transient failures are marked
`retryable` so the UI keeps the last reading as `stale`; auth failures clear it.

Polling is every 5 minutes.

## Validation

```sh
cd ~/.config/herdr-app/mods/antigravity-limits
node test_model.mjs
/usr/bin/python3 -m unittest test_probe
/usr/bin/python3 probe.py
herdr-app check "$PWD"
```
