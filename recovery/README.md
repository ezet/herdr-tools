# Session recovery for Herdr App and Core

Resume Claude Code and Codex in the same terminal when Core replaces a lost
process with a shell. Core owns the layout and keeps the terminal address.
This hook supplies the missing session ID. It doesn't need a running App window,
a TUI plugin, a background service or a proxy.

## Install

Requires Linux with `/proc`, Bash 5.1+, Python 3.10+, `ps`, `hc` and the clients
you use on `PATH`. Developed with Core 0.1.23, App 0.1.21, Claude Code 2.1.347
and Codex CLI 0.177.4. The clients' local session formats are version-dependent.

From a checkout of this repository, as your own user:

```sh
python3 -I recovery/install.py
```

Open a **new** Core terminal. Launch `claude` or `codex --no-daemon` from its
interactive Bash prompt. App panes already have keep enabled. With Core alone,
start a kept shell with `hc run --bg --keep` and attach to the returned address.
A direct `hc run --keep -- claude` bypasses Bash and gets only native recovery.

The installer copies two files to `~/.local/share/herdr-tools/recovery/` and adds
a marked block at the end of `~/.bashrc`. Run it again to update. To remove:

```sh
python3 -I recovery/install.py --uninstall
```

Removal takes effect for new shells. It preserves session data and modified
files. Set `HERDR_RECOVERY_DISABLE=1` before the block to skip the hook, or
prefix a launch with it to skip tracking that command. Use shell functions or
executables, not aliases named `claude` or `codex`.

## What gets restored

- A healthy server restart keeps the client process. If the holder is lost,
  Core can start a new shell in place, including when Core next starts after a
  reboot. The hook runs at its first prompt, before Bash reads input. It does
  not start Core at login, send keystrokes, recreate panes or submit prompts.
- Only the root interactive Bash shell participates. A helper observes the
  foreground client until it returns to Bash. It identifies Claude by PID and
  process start time, and Codex by its exclusive thread-writer lock. It never
  guesses by folder or picks the most recent conversation.
- A normal exit disarms the hook. Closing a terminal can leave an inert record:
  recovery requires the same Core session, address and creation time but a new
  process scope. Explicit startup commands take precedence. A live Claude
  registry entry or Codex writer lock prevents a second automatic launch.
- The hook passes the saved UUID, directory, model, effort and Codex profile
  when available. Missing model and effort can come from the local transcript.
  It does **not** replay permission flags, unsent text or interrupted actions.
  Keep the same client config directories and provider settings across boots.
- Recovery needs a published session identity and saved transcript. A loss
  before capture, unavailable folder, ambiguous thread or changed profile can
  leave a shell instead. Nested shells, headless jobs, remote providers with
  custom launch flags and already-running sessions aren't covered.

Private JSON files in `${XDG_STATE_HOME:-$HOME/.local/state}/herdr-agent-recovery`
contain terminal and session identifiers, paths and launch settings. They don't
contain the prompt, full command line, API keys or transcript. The helper reads
local process metadata, the client registries and the matching transcript.

## Optional Claude routing

Default recovery calls `claude --resume UUID` with no custom routing switches.
If your `claude` Bash function accepts `--direct` and `--via-proxy`, export
`HERDR_RECOVERY_PROXY_PORT` with your loopback proxy's port **before** the
installed block. Only `http://127.0.0.1:PORT` is supported for proxied launches.
The hook waits up to a minute for the proxy and does not fall back to direct.
Other custom `ANTHROPIC_BASE_URL` values aren't tracked.

## Test

```sh
python3 -I -B -m unittest discover -s recovery/tests -v
```

The tests use real Core and Bash with offline fixture clients. Each test starts
and stops only its own random `HC_SESSION` with disposable home, XDG paths and
`HERDR_APP_HOME` under `~/.cache/agent-work/`.
