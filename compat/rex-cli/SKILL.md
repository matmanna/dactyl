---
name: dactyl-rex
description: drive dactyl terminals with rex's command line (the `dactyl` command, or `rex` when it is linked). use to start, type into, read and wait on programs in sessions, windows and blocks.
---

# dactyl's rex command line

`dactyl` takes rex's commands and runs them on dactyl-core. use `rex` in place of `dactyl` when that is the installed link.

## model

- a session holds windows, a window holds blocks, a block is a terminal
- `$DC_TERMINAL_ID` is the block you are in; `dactyl whoami --json` prints its ids
- targets: a full id, a label, a window position, or the last four or more characters of an id

## start things

- `dactyl split --label logs -- tail -f app.log`: a new block beside yours, prints its id
- `dactyl run --label tests --focus=false -- make test`: a new window
- `dactyl run --wait -- make`: exits with the program's status
- `dactyl new api --cwd ~/src/api`: a new session
- add `--keep-open` to read the output after the program ends

## type and read

- `dactyl send --submit -b logs 'make test'`: paste text and press enter
- `dactyl send-key -b logs ctrl+c`
- `dactyl capture -b logs --trim`

## wait

- `dactyl wait --for 10m tests`: exits with the block's status, 1 on timeout
- `dactyl events --json`: one event per line

## show the person a small tool

when they have to choose, review or compare, write a `NAME.block.json` and run `dactyl block new ./NAME.block.json`. the window draws it beside you, and each save of the file shows at once.

```json
{ "title": "Icon review",
  "parts": [
    { "part": "picture", "of": "icons" },
    { "part": "text", "of": "icons", "text": "{name}\n{file}\n{state}" },
    { "part": "row", "parts": [
      { "part": "button", "label": "Approve", "key": "a", "strong": true, "mark": { "in": "icons", "as": "approved" } },
      { "part": "button", "label": "Reject", "key": "r", "mark": { "in": "icons", "as": "rejected" } } ] },
    { "part": "grid", "id": "icons", "filter": true,
      "states": [ { "id": "approved", "label": "Approved", "tone": "good" }, { "id": "rejected", "label": "Rejected", "tone": "bad" } ],
      "items": [ { "name": "Harbor", "file": "icons/harbor.png" } ] } ],
  "foot": [ { "part": "button", "label": "Send rejected", "key": "s", "send": { "text": "Draw these again:\n{icons:rejected}" } } ] }
```

- parts: `text`, `picture`, `button`, `check`, `field`, `list`, `grid`, `bars`, `numbers`, `row`, `column`, `line`
- `list`: `id`, `ticks`, `add` (the hint of a field for new items), `items` with `text`, `note`, `ticked`, `done`, `plus`, `minus`
- `bars`: `label`, `unit`, `limit` (`value`, `label`), `items` with `label`, `value`, `tone`
- `numbers`: `unit`, `better` (`lower` or `higher`), `items` with `label`, `value`, `points`, `change` in percent
- `field` and `check`: `id`, `label`. tones: `good`, `bad`, `warn`, `accent`, `dim`
- a `send` button puts its text in your input, and the person presses enter. `to` names one agent, such as `"claude"`. `{ID}` is what was ticked or typed in that part
- put the list or grid last in `parts`: it takes the room that is left
- `dactyl block check FILE` names what is wrong, with the fields a part has. `dactyl block answers FILE` prints what the person ticked, typed and marked

## clean up

- `dactyl block close logs`
- `dactyl kill api`

## more

- `dactyl help`, `dactyl help split`
- `dactyl do -e 'return rex.session.view{}'`: rex's lua api
- exit status: 0 ok, 1 failed, 2 bad command line, 3 target not found, 4 server unreachable
- a command that is not built exits 1 and says so
