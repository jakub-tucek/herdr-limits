# GitHub Copilot Limits

Herdr mod showing GitHub Copilot monthly quota (`premium_interactions`, plus `chat`/`completions` if limited) as percentage remaining.

## Data source

`probe.py` reads the local GitHub Copilot OAuth token (from OpenCode DB/auth, Pi auth, `~/.config/github-copilot/{apps,oauth}.json`, or `GITHUB_COPILOT_TOKEN`) and queries `GET https://api.github.com/copilot_internal/user`. Credentials and account identifiers stay out of the output.

## Checks

```sh
cd ~/.config/herdr-app/mods/copilot-limits
node test_model.mjs
/usr/bin/python3 -m unittest test_probe
herdr-app check "$PWD"
```
