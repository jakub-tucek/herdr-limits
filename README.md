# Herdr Limits

> **Moved to [herdr-watcher](https://github.com/jakub-tucek/herdr-watcher)**, with full history. This repo is archived.

Herdr mods for watching local AI subscription limits in the status bar and details popups:

- `openai-limits` — OpenAI Codex (`codex app-server`, read-only)
- `claude-limits` — Claude Code (macOS keychain OAuth -> Anthropic usage endpoint)
- `antigravity-limits` — Antigravity / Gemini (`agy --print /usage --output-format json`)
- `opencode-go-limits` — OpenCode Go (`opencode.db` / `auth.json` / `OPENCODE_API_KEY` -> `opencode.ai/zen/go/v1/usage`)
- `copilot-limits` — GitHub Copilot (local Copilot OAuth token -> `api.github.com/copilot_internal/user`)
- `openai-status` — Status bar mod combining all five badges

The status bar adapts to its width: it drops reset times first, then the branch, then every window except 5-hour, weekly and the tightest one. On very narrow windows it shortens names and shows only the tightest window. Agents that need you still show. Hover a badge for its full text or click it for details.

All probes are read-only, never start a turn, keep credentials in memory only, and whitelist usage fields so account IDs, emails, and raw error bodies are never printed or returned.

## Install

```sh
python3 -I scripts/install.py --dry-run
python3 -I scripts/install.py
```

Install specific mods only:

```sh
python3 -I scripts/install.py opencode-go-limits copilot-limits openai-status
```

Pass `--force` when replacing an existing manually installed mod (a timestamped backup is saved under `~/.local/share/herdr-limits/backups/`).

## Local provider config

To hide and stop polling specific providers without editing tracked files, create `~/.config/herdr-app/limits.json` (outside this repo):

```json
{ "disabled": ["copilot"] }
```

Or whitelist only the providers you want:

```json
{ "enabled": ["openai", "claude", "antigravity", "opencode-go"] }
```

Valid provider IDs: `openai`, `claude`, `antigravity`, `opencode-go`, `copilot`. The file is re-read on each refresh cycle (every 5 minutes) and on reload.

## Checks

```sh
python3 scripts/test_all.py
```

Or run `herdr-app check` directly on any mod directory under `mods/`.
