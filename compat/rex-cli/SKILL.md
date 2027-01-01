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

- parts: `text` (`size`: `title` or `small`), `picture` (`file` or `of`, `height` in pixels, 200 without one), `button`, `check`, `field`, `list`, `grid`, `bars`, `numbers`, `row`, `column`, `line`
- `list`: `id`, `label`, `ticks`, `add` (the placeholder of a field for new items), `empty`, `items` with `id`, `text`, `note`, `ticked`, `done`, `plus`, `minus`. `ticked` is a tick set in advance. `done` is your own state: the item shows as done, cannot be ticked, and is left out of `{ID}`
- `grid`: `id`, `label`, `size` of a picture in pixels, `filter`, `empty`, `states`, `items` with `id`, `name`, `file`, `note`, `state`
- `bars`: `label`, `unit`, `height` (140 pixels without one), `limit` (`value`, `label`), `items` with `label`, `value`, `tone`
- `numbers`: `unit`, `better` (`lower` or `higher`), `items` with `label`, `value`, `points`, `change` in percent
- `field`: `id`, `label`, `text`, `hint` (its placeholder). `check`: `id`, `label`, `on`. tones: `good`, `bad`, `warn`, `accent`, `dim`
- a `send` button, `"send": { "text": "Build:\n{ideas}", "to": "claude" }`, puts its text in your input, and the person presses enter. that is how you learn that they are finished. without `to` the nearest agent gets it
- `{ID}` in that text: a line `- text` for each ticked item of a list, the words of a field, `yes` or `no` for a check, a line `- name (file)` for each picture of a grid, or with `{ID:STATE}` for those with that mark. an empty one is `(none)`, and nothing is sent when all are empty
- an svg may contain shapes, paths, text, gradients, `use`, `symbol`, clips, masks, markers, blurs and shadows. leave out other pictures, `pattern`, `textPath`, `feTurbulence`, `feMorphology` and xml entities. when `block check` says `Too much to draw`, use fewer clips, masks, filters and `opacity` on groups, or shorter paths
- an `id` is letters, digits, `-` and `_`. an item without one has its text or name as its id, and `block answers` prints the ids. give items ids of their own when you read the answers
- answers are kept by the path of the file. typed text and added items stay with the `id` of the part. a tick goes with the text of its item, a check with its label, a mark with that version of the picture. write a tool for another question to a new path
- put the list or grid last in `parts`: it takes the room that is left
- `dactyl block check FILE` names what is wrong, with the fields a part has. `dactyl block answers FILE` prints the answers so far as json by `id`, with the values of the file for the rest: `{"ideas": {"ticked": [IDS], "added": [TEXTS]}, "note": TEXT, "ok": true, "icons": {STATE: [IDS]}}`
- the focus stays with you. `--focus` gives it to the block. `dactyl block close NAME` closes it

## clean up

- `dactyl block close logs`
- `dactyl kill api`

## more

- `dactyl help`, `dactyl help split`
- `dactyl do -e 'return rex.session.view{}'`: rex's lua api
- exit status: 0 ok, 1 failed, 2 bad command line, 3 target not found, 4 server unreachable
- a command that is not built exits 1 and says so
