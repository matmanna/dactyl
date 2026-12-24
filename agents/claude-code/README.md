# claude code resume hook

_makes claude code tell the terminal how to bring a session back_

a claude code hook that sends `OSC 7577` with `claude --resume <session id>`. dactyl-core (and herdr-core, which speaks the same protocol) then starts that command again in a kept terminal after the program is lost, for example after a reboot.

## what it does

- on `SessionStart`: reads `session_id` from the hook's json and reports `claude --resume <id>`
  - fires again after `/clear`, so the report follows the current session
- on `SessionEnd`: sends a clear, so a session you closed is not started again
  - not when the reason is `other`: claude says that when it is killed, as on a core stop, and the report has to stay
- does nothing when `OSC7577_TOKEN` is not set (a terminal that does not speak the protocol)
- prints nothing, because a `SessionStart` hook's stdout is added to the conversation

## how it reaches the terminal

- claude code runs hooks without a controlling terminal, so `/dev/tty` is not available (its hooks docs say so)
- the hook walks up from its parent to the first process that is not a shell (claude), asks `ps` for that process's terminal, and writes the report to that device
- the report names claude's pid, not the hook's: core drops a record 2 seconds after its reporting process is gone

## set it up

`clients/linux/setup/install.sh` (also run by the one-line installer) adds it to `~/.claude/settings.json` when `~/.claude` exists. to try it by hand in one project, add this to that project's `.claude/settings.local.json`, with the real path:

```json
{
  "hooks": {
    "SessionStart": [
      { "hooks": [{ "type": "command", "command": "/path/to/dactyl/agents/claude-code/osc7577-hook.sh start" }] }
    ],
    "SessionEnd": [
      { "hooks": [{ "type": "command", "command": "/path/to/dactyl/agents/claude-code/osc7577-hook.sh end" }] }
    ]
  }
}
```

- the same block works in `~/.claude/settings.json` for every project
- `OSC7577_CLAUDE` overrides the command name `claude` (a bare name or an absolute path)
- the terminal must be a kept one: `dcore run --keep -- claude`

## what was checked

- claude code 2.1.358 in an isolated dactyl-core 0.1.23, against a fake model server, with [../resume/real-test.py](../resume/README.md)
  - after a core stop and start the terminal runs `claude --resume <id>`, and the next request carries the earlier prompt
  - two sessions in one folder each get their own back
  - after `/clear` the later session comes back
  - `/exit` takes the report back
- `SessionEnd` reasons seen: `clear` on `/clear`, `prompt_input_exit` on `/exit`, `other` on a core stop
- not checked: a real reboot, `/resume` and `/logout` inside claude, a real model
- not checked: macos. `ps -o tty=` prints `ttys003` there and the script prepends `/dev/`; i'm guessing that is enough
- the docs also describe a `terminalSequence` hook output for sending escape sequences. this hook does not use it; it was not tried

## needs

- `sh`, `ps`, `sed`, `base64`, `date`, and `sha256sum` or `shasum`
