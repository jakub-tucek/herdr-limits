# OpenAI limits

Personal Herdr badge in `layouts/task-groups.json`, beside the agent count in
the bottom status bar. `openai-status` is a personal clone of `workspace-status`
that fetches the read-only snapshot and opens this mod as a details popup.
Shows one muted line, `OpenAI 97% · resets in 6d 20h`, for the local Codex ChatGPT account,
even when the selected workspace is remote. Click it for a popup with remaining
allowance, reset times, plan, credits, and last refresh time. Click ↻ in the popup
to refresh. Automatic badge refresh: five minutes. The popup starts from the
badge's in-memory snapshot and does not poll.

Requires `codex` on Herdr's PATH, Python 3 at `/usr/bin/python3`, and an existing
ChatGPT login (`codex login`). OpenCode and Codex logins can be different accounts.

`probe.py` starts a short-lived `codex app-server` and sends only `initialize`,
`initialized`, and `account/rateLimits/read`. Codex handles its own saved login.
No model turns, purchases, credit resets, or billing writes. No credentials are
read by the panel or written into its files. Backend account IDs and raw errors
are excluded from panel output. Process lifetime is bounded; failures clear old
usage rather than presenting stale account data. Limits stay in memory only.

Validation:

```sh
python3 -m unittest discover -s ~/.config/herdr-app/mods/openai-limits -p 'test_*.py'
node ~/.config/herdr-app/mods/openai-limits/test_model.mjs
herdr-app check ~/.config/herdr-app/mods/openai-limits
herdr-app status
```

Change the status block's mod back to `workspace-status` to hide/stop the badge.
Shipped mods, layouts, terminals, and key bindings are unchanged.
