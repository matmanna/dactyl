# bob status hook

_makes ibm bob shell tell the terminal what it is doing_

a hook for [bob shell](https://bob.ibm.com/docs/shell) that sends `OSC 7501` status reports. dactyl-core (and herdr-core, which speaks the same protocol) stores them, and the window shows them as dots on the pane, tab and session.

## what it reports

| bob event | report |
| --- | --- |
| `SessionStart` | `idle` |
| `UserPromptSubmit` | `working` |
| `PreToolUse` | `working`, with the tool name as the message |
| approval prompt on screen | `blocked`, kind `permission` |
| `PostToolUse` | `working` |
| `Stop` | `done` |
| `SessionEnd` | clears the record |

- every report carries `app=bob`, so the pane gets the bob icon from the report as well as from the process name
- bob has no hook for its approval prompt
  - after `PreToolUse` the hook reads the pane with `dcore read` twice a second, for up to 2 minutes, and reports `blocked` when the text `Approve Once` is on screen
  - it stops when `PostToolUse`, `Stop` or the next prompt arrives
  - needs `HC_TERMINAL_ID` (set by core in every terminal it starts) and `dcore` on `PATH`. `DACTYL_CORE` names another binary, for example `hc`
- bob's follow-up question form has no hook either. it is not reported
- does nothing outside a terminal started by dactyl-core or herdr-core
- prints nothing and always exits 0, because exit code 2 would block bob's prompt or tool

## resume

- the background reporter in [../agents/](../agents/README.md) reports `bob chat --resume <task id>` when the id is on bob's command line, else `bob chat --resume latest`
- with two bob panes that both started without an id, `latest` reopens the same task in both

## set it up

- `clients/linux/setup/install.sh` copies the hook to `~/.local/share/dactyl/` and adds it to `~/.bob/settings/settings.json` when `~/.bob` exists
- by hand, in `~/.bob/settings/settings.json` or a trusted project's `.bob/settings.json`, with the real path:

```json
{
  "hooks": {
    "SessionStart": [{ "hooks": [{ "type": "command", "command": "/path/to/dactyl-bob-hook.sh start" }] }],
    "UserPromptSubmit": [{ "hooks": [{ "type": "command", "command": "/path/to/dactyl-bob-hook.sh prompt" }] }],
    "PreToolUse": [{ "hooks": [{ "type": "command", "command": "/path/to/dactyl-bob-hook.sh pre" }] }],
    "PostToolUse": [{ "hooks": [{ "type": "command", "command": "/path/to/dactyl-bob-hook.sh post" }] }],
    "Stop": [{ "hooks": [{ "type": "command", "command": "/path/to/dactyl-bob-hook.sh stop" }] }],
    "SessionEnd": [{ "hooks": [{ "type": "command", "command": "/path/to/dactyl-bob-hook.sh end" }] }]
  }
}
```

## what was checked

- with a stand-in for bob (a script named `bob` that runs each hook through `sh -c` with the documented json on stdin) in a test pty, and a stand-in `dcore` that prints `Approve Once` for the first tool: the reports arrive in the order idle, working, working with the tool name, blocked, working, working, working, done, clear, and no marker file is left behind
- not checked: a real bob shell. it is not installed here
- not checked: that dactyl-core accepts these reports. the field layout follows `core/crates/dactyl-core/src/status.rs`
- the event names, settings shape, stdin fields, exit codes and the `Approve Once` label come from bob's docs (lifecycle hooks, interactive mode and changelog pages), read 2026-12-22
  - `SessionEnd` is in the 2.1.0 changelog only. its stdin fields are not documented, so the hook falls back to bob's pid when `session_id` is missing

## needs

- `sh`, `ps`, `sed`, `base64`, `grep`, a `sleep` that takes fractions
