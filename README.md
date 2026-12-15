# herdr-tools

Tools for working with coding agents in [Herdr](https://herdr.dev).

## Herdr App / Core

[Session recovery](recovery/) resumes Claude Code and Codex in their existing
kept terminals after holder loss or a cold start. It's a standalone Linux/Bash
hook, not a TUI plugin. [Install or remove it](recovery/#install).

## Herdr TUI plugins

| Plugin | What it does |
|--------|--------------|
| [`restart-agent`](restart-agent) | Restart the focused pane's Claude agent in place, resuming the same session |
| [`reopen-tab`](reopen-tab) | Reopen the last closed tab — panes, layout, cwds and Claude sessions |
| [`focus-previous-tab`](focus-previous-tab) | Closing the focused tab returns to the tab you were on before it, not its left neighbour; a key jumps back to the last tab |
| [`tag-pane`](tag-pane) | Toggle a tag dot on the focused pane, shown in the agent sidebar |
| [`open-pr`](open-pr) | Open the focused pane's pull request in the browser |
| [`session-jump`](session-jump) | Search the Claude prompt history and jump to that prompt's session — focus its pane, or resume it in a tab |

Each is an independent plugin with its own manifest; install any of them on its own.

```sh
herdr plugin install ezet/herdr-tools/restart-agent
herdr plugin install ezet/herdr-tools/reopen-tab
herdr plugin install ezet/herdr-tools/focus-previous-tab
herdr plugin install ezet/herdr-tools/tag-pane
herdr plugin install ezet/herdr-tools/open-pr
herdr plugin install ezet/herdr-tools/session-jump
```

A herdr plugin cannot declare its own keybinding, so after installing, add the
key to `~/.config/herdr/config.toml` yourself — see each plugin's README.

herdr runs a plugin's `[[startup]]` process only when the server starts. After
installing a plugin into a running server, start its watcher by hand (`setsid nohup
python3 scripts/watcher.py` in the plugin's directory); after the next server
restart, SIGTERM the copy whose parent is not `herdr server`, or two watchers will
race on the same state.

Requires herdr 0.7.0+ (0.8.0+ for `tag-pane` and `open-pr`, 0.9.0+ for `session-jump`) and Linux or macOS.
`restart-agent` and `reopen-tab` need `claude` on `PATH`, plus `jq` and
`python3` respectively; `focus-previous-tab` needs `python3` and `jq`; and
`tag-pane` needs `jq`; `open-pr` needs `jq`, `git` and `gh`; `session-jump` needs `python3`, `fzf`
and `git`.
