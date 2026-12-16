# Agent rail for Herdr App

An App mod, not a `herdr plugin install` package. It replaces the Agents list, leaving Spaces, search, tabs and the terminal view to Herdr. Pinned agents come first, then agents in space and tab order. Click a row to focus it or hover to pin it. `agent.next` and `agent.prev` follow the displayed order. The clock measures time in the reported state. Blocked agents show the reported question; hover for the full message. This may make a question visible in a screen share even when its terminal is in another space.

## Install

Tested with Herdr App 0.1.21 and Core 0.1.23 on Linux. With the App open, run from the repo root:

```sh
python3 -I sidebar/install.py
```

This clones `main` to a personal `agent-rail` layout on first install. To use the mod in an existing `core-tools` layout instead, run `python3 -I sidebar/install.py --layout core-tools`. The installer prints a backup directory, installs the mod and checks it. Switch with `herdr-app do layout.switch --name agent-rail` or use `--name main` for the shipped layout. To revert an in-place install, restore the saved layout JSON from the printed backup into the App's `layouts/` directory. No change to the TUI, shell launch settings or recovery hooks is needed.

## Optional local Claude Code metadata

The App provides the agent, title, status, question, workspace, pin and time. To add model, effort, repository and used context, source the publisher in your Bash status line after reading its JSON into `input` (requires `jq` and Git):

```bash
if [ -n "${HC_TERMINAL_ID:-}" ] && [ -r "$HOME/.config/herdr-app/mods/agent-rail/publish.bash" ]; then
  source "$HOME/.config/herdr-app/mods/agent-rail/publish.bash"
fi
```

Adjust that path for a custom `HERDR_APP_HOME`. The optional shell variables `model`, `effort`, `ctx_used` and `ctx_max` override the input fields. The publisher writes only display data to a private file per session in `${XDG_RUNTIME_DIR:-$HOME/.cache}/herdr-agent-rail`. The helper matches the terminal to the foreground process and session registry before showing values. It polls local Claude agents every five seconds. Remote agents and Codex show native fields only.

For a local Claude `--resume UUID`, the helper checks the last 64 KiB of that session's transcript. If the last conversational message asks an unanswered question, the idle row shows **Interrupted** and the first question. This is a reminder, not an active dialog. Ask the agent to present the question again. The sidebar neither submits a reply nor saves the question text.

Yellow dots work without the status-line publisher or a separate daemon. The bundled Linux helper checks `/proc` for live Claude tool shells. A socket indicates a monitor; an output file counts only if the corresponding session or subagent recorded its task ID as background work. This depends on Claude Code's internal file conventions. Only the count goes to the App, not the transcript or shell command.

## Checks

```sh
python3 -I sidebar/test_metrics.py
node --test sidebar/test.mjs
herdr-app check ~/.config/herdr-app/mods/agent-rail
```
