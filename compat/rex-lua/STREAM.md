# rex's plugin protocol, as dactyl speaks it

_what a `rex.plugin{ command = ... }` program written for rex and dactyl say to each other_

- reconstructed from observation: a program of ours run under rex 1.1.0-preview.4, and what public plugins send and expect. rex has not published it, so this may trail rex
- a plugin has full permissions, on rex and here. only add one you trust
- the code: `pluginhost.py` (the program's side), `pluginpane.py` (the pane's side), `rexplugin.py` (the contract), `openclaims.py` (opening files)
- tests: [tests/streams.py](tests/streams.py) with the stand-in [tests/stream_plugin.py](tests/stream_plugin.py)

## processes

- one process runs the program and serves every block of that plugin on that dactyl-core
  - the first block starts it. it ends 2 seconds after the last block leaves
  - it is separate from the panes, so closing the first block leaves the others running
- each pane runs a small client. it gets the open stream itself, so what the program draws is copied to the pane byte for byte, but for [pictures in shared memory](#the-terminal-stream)
- what the program prints goes to `$XDG_STATE_HOME/dactyl/plugin-logs/<name>.log` (`~/.local/state` when unset), at most 1 MB and one `.old`
- [the probe](API.md#the-probe) also starts the program once, without a block, to read its `welcome`. after the program or its entry changes, that run overlaps the one still serving blocks

## what the program is given

| variable | value |
| --- | --- |
| `REX_PLUGIN_PIPES` | `3,4`: read descriptor 3, write descriptor 4 |
| `REX_SERVER` | `unix://` and dactyl-core's socket. the `rex` below accepts it. it does not speak rex's http api, for that see [rex-serve](../rex-serve) |
| `REX_RUNTIME_DIR` | dactyl's folder for running plugins |
| `REX_BIN_DIR` | a folder whose `rex` is dactyl's |
| `PATH` | starts with that folder, so a plugin that runs `rex split` or `rex api call` reaches dactyl |
| `TERM` | `dumb`. the terminal's own comes with `terminal.open` |

- the working folder is the plugin's state folder
- one json object per line, each with a `type`
- a request has an `id`, and its answer is `{"type":"reply","id":...}` with `result` or `error` (`code`, `message`). no `result` reads as an empty one

## messages to the program

| message | carries | when, and how long it may take |
| --- | --- | --- |
| `hello` | `api_revision` (69), `rex_version`, `name`, `state_dir`, `scratch_dir`, `host_id`, `sessions_saved`, `data_endpoint`, `settings` when the entry has any | first. `welcome` within 10 s |
| `block.create` | `session_id`, `block_id`, `creator`, `flavor` (short name), `options`, `caller` | 30 s |
| `block.restore` | as create, with `dir` in place of `caller` | after a restart of the plugin or server, 30 s |
| `block.snapshot` | `block_id`, `dir` to write into | 0.3 s after create, every 10 minutes, on `checkpoint`, and before a stop. 10 s, or 2 s when the server stops |
| `terminal.open` | `block_id`, `stream_id`, `token`, `size`, `env` | when the pane is ready, and again after a stream ended. 5 s |
| `block.call` | `block_id`, `method`, `args`, `caller` | no limit. `args` are checked against `input_schema` first |
| `block.close` | `block_id` | when the block is closed for good, 3 s. not sent when the server stops |
| `ping` | | every 15 s, answered within 10 s |
| `block.event` | `block_id`, `seq`, `event` (`type`, `payload`) | wants an `ack` with the `seq` within 5 s |
| `cancel` | `id`, `cause` | a request ran out of time (`deadline`) or its caller left (`abandoned`) |
| `data.cancel` | `block_id`, `stream_id`, `cause` | dactyl gave a stream up |
| `stopping` | | the server is stopping |
| `shutdown` | `grace_ms`: 5000 for a restart, 1000 when the server stops | the program answers `bye` and exits. it is killed after that time |

events sent: `session_attached`, `focus` (`action` is `in` or `out`), `block_event` (another block of the plugin in the same session emitted something), `api_response`.

## messages from the program

| message | what dactyl does |
| --- | --- |
| `welcome` (`api_revision`, `version`, `creators`) | reads the block types. a revision above 69 stops the plugin for good, a missing one reads as 0 |
| `reply`, `ack`, `bye` | as above. an `ack` also covers the events before it |
| `ping` | answers |
| `block.action` (`block_id`, `seq`, `action`) | sends `ack` with the `seq`, then acts on the `type` |
| -> `event` (`name`, `payload`) | passes it to whoever subscribed to the block, and to the plugin's other blocks in the session |
| -> `api` (`method`, `args`, `id`) | runs `rex api call` in the block's folder, and answers with the event `api_response` (`id`, `result` or `error`) |
| -> `close`, `checkpoint` | closes the block, or takes a snapshot |
| `block.fault` (`block_id`, `message`, `stack`) | that block shows the message and takes no calls until the plugin restarts. the others go on |
| `data.closed` (`block_id`, `stream_id`, `count`, `terminal_result`, `message`) | see [the end of a stream](#the-end-of-a-stream) |
| any other request | the error `unsupported`. this includes `data.open`, `host.issue_ticket` and `net.*` |

## block types

- a creator has `name`, `title`, `description`, `flavors` and `api`. a flavor has `name`, `title`, `description`, `ui`, `options_schema`, `methods`, `open`
- `ui`
  - with `terminal` in it, the block draws in its pane
  - with other kinds only, creating the block fails with `ui_unsupported` and names the kind
  - without one, the pane shows what the program prints, and `q` or `ctrl+c` closes it
- `methods` in a flavor limits it to those of the creator's methods
- a running block keeps the methods it was created with until the plugin's process ends

## the terminal stream

- the program connects to the unix socket at `data_endpoint`, before or after it replies to `terminal.open`
- it sends one byte `1` and the 16 bytes of the `token`, which is base64url without padding. dactyl sends nothing back
- then terminal output, as it is, from the program
- to the program, frames: one byte for the type, the payload's length as a big-endian u32, the payload

  | type | payload |
  | --- | --- |
  | 1, input | what the terminal sent: keys, mouse, paste, answers to queries |
  | 2, resize | columns, rows, cell width, cell height, each a big-endian u32 |

- not sent: `watched` (3), `context` (4) and `bound` (5), which rex also has
- the cell size is 0 by 0 when the terminal does not say it
- mouse, bracketed paste, the kitty keyboard and focus reports work as in any terminal: the program turns them on
- kitty pictures pass through both ways. whether one shows, and whether a query is answered, is up to the program that shows the pane
  - the window takes pictures in the stream only (`t=d`). one in shared memory (`t=s`) is read by the pane, removed, and sent in the stream, compressed. so it also reaches a second window, and a window on another machine
    - one that cannot be read, has no valid size or is larger than 400 MB is passed on as it came, and the window refuses it
    - memory the pane had not been told of when it closed stays until the program removes it
    - a query (`a=q`) with a picture larger than one part (4096 bytes once packed) is sent in parts too, and may get no answer
  - pictures in files (`t=f`, `t=t`) do not show
  - dactyl-core drops a picture sent while no window has the pane open, so a new block waits up to 2 s for a connected window to show it before `terminal.open`. a tab in the background keeps its pictures
  - after a program has sent a picture, each window that comes to the pane makes dactyl resize the program to one row less and back, so it draws again
  - a program that does not draw its pictures again after a resize shows none until it next sends them

## the end of a stream

| `terminal_result` | what happens |
| --- | --- |
| `done` | the block closes |
| `stopped` | the block stays, and the next key opens a new stream |
| anything else | the pane shows the failure and `message`. a key opens a new stream |
| no `data.closed` within 2 s of the socket closing | the pane says so. a key opens a new stream |

- output is read up to `count` bytes first

## crashes and restarts

- a crash: the program exits, closes its pipe, misses a ping or does not ack an event. all its blocks show the reason and wait
- it is started again after 1, 2, 4, 8 and 16 seconds, then dactyl gives up. each block is restored from its last snapshot
- `rex.plugin.restart("name")` in lua, or `rex api call server.plugin_restart '{"name":"name"}'`, snapshots, stops and starts it
- after dactyl-core restarts, the blocks run again in their panes and are restored under the same id
- `rex server status` has the last error and the number of restarts
- `rex.set("dactyl.plugin_ping", "15,10")` sets the seconds between pings and the wait for an answer. dactyl's own

## files

- `open` in a flavor lists claims: `types` (`text/*`, `image/png`, `*/*`), `rank` (`default`, `fallback` or none) and `many`
- `session.open_items` with `items`, `index` and `direction` opens files in blocks, for scripts and plugins
  - it creates the block, then calls its method `open` with `items` (`kind`, `name`, `mime`, `path`, `size`) and `index`
  - with `many`, one block gets all the files it claims
  - an error or `{"declined":true}` closes the block and tries the next one
- which block is tried first
  - the one `rex.set("open.handlers.text/csv", FLAVOR)` names. `open.handlers.image/*` works too, which is dactyl's own
  - then claims by rank: `default`, none, `fallback`
  - in one rank the closest type: `image/png`, then `image/*`, then `*/*`
  - after that the plugin named first in `init.lua`
- `rex open FILE` never asks a claim. it uses the desktop's default app, as [rex's docs](https://www.superlogical.com/rex/docs/reference/cli) say
- to open a file in a block of your choice: `rex block new FLAVOR`, then `rex block call open '{"items":[...],"index":0}' -b BLOCK`
- drops: a file dropped on a pane is typed as its path. the window keeps drops on a terminal to itself, so it never calls `drag` or `drop`. `rex block call drop '{"items":[...]}'` works

## where sources disagree

- actions other than `event`: one report saw rex 1.1.0-preview.2 ack them and do nothing, while a public plugin relies on `api` and `close`. dactyl acts on them
- `terminal.open` before a size is known: rex waits until a client shows the block. dactyl opens it at once, with the pane's size

## missing

- `watched` frames, so a program cannot tell a hidden pane from a shown one
- `keys` and `bound_actions`: rex tells the block which action a key is bound to. here the key is only typed
- the events `session_view_changed`, `owner_changed`, `size_changed`, `client_connected` and `client_disconnected`
- a program that finds the server by the path of its parent process finds python
