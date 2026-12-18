# PR Comments

Herdr mod showing unresolved GitHub PR review threads across your open PRs, highlighting threads on the active workspace's branch.

## Data source

`probe.py` runs one `gh api graphql` query (`is:open is:pr author:@me sort:updated-desc`) every 5 minutes. Zero `git` commands and zero per-worktree calls.

## Checks

```sh
cd ~/.config/herdr-app/mods/pr-comments
node test_model.mjs
/usr/bin/python3 -m unittest test_probe
herdr-app check "$PWD"
```
