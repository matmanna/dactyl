# rex-lua

_runs lua scripts written for rex's scripting api against dactyl-core_

rex scripts are lua 5.1 files that call one global table, `rex`. `dactyl-lua` gives a script that table, backed by dactyl-core, so a script or `init.lua` written for rex can run on dactyl. it is for people moving from rex, or sharing scripts with someone who uses it. [API.md](API.md) lists every rex function, event and config point with its state here.

## what it does

- runs a script: a file, inline code, or stdin
  - `rex.args`, a json result on stdout, `Error: ...` and status 1 on failure, `rex.stop(code)`
- runs actions from a configuration file
  - `rex.action`, typed arguments, `rex.invoke`
  - `rex.bind`, `rex.unbind`, `rex.mode` are read and listed
- creates and drives terminals
  - `rex.session.new_window`, `new_split`, `new_block`, `close_window`, labels, `view`
  - `move_block`, `swap_blocks`, `resize_pane`, `move_window`
  - `rex.block(...)` handles: `write`, `input`, `format`, `title`, `pwd`, `close`
- reacts to events
  - `rex.on`, `rex.wait`, `rex.sleep`, `rex.after`, `rex.every`
  - from the script's own session; `--all` hears every one
  - terminal exits, titles, foreground programs, blocks and windows opening and closing
- files and data: `rex.fs` (read, write, list, stat, mkdir, remove, symlink), `rex.json`, `rex.profile`
  - `rex.fs.remove` takes a link itself and never follows one; a folder with contents needs `{ recursive = true }`
- runs commands
  - `rex.exec`, `rex.exec.start` with streamed output, `rex.exec.session`
- sends focus, zoom and client actions to the dactyl window with `--window`

## blocks (experimental)

`dactyl-block` runs a lua block (`rex.block_type`) in an ordinary dactyl terminal and draws its `rex.tui` there. rex has not documented this api, so the shapes are dactyl's own; [API.md](API.md#custom-blocks) says which.

a block is a program with your full permissions: it can read and write your files and run commands. only run files you have read. blocks are loaded from local files only.

- try the file browser, from this folder: `./dactyl-block run examples/files.lua`
  - arrows or `j` `k`, `enter` opens a folder, `h` goes up, `/` filters, `.` shows dot files, `q` quits
  - it reopens in the folder it was left in
  - a file is named by a path with a `/` or a name ending in `.lua`. any other word is a block type from your configuration
  - to type `dactyl-block` anywhere: `ln -s /path/to/dactyl/compat/rex-lua/dactyl-block ~/.local/bin/dactyl-block`
  - the installer puts a copy in `<app home>/dactyl/lua/`
- open one from your configuration: `dofile("/path/to/files.lua")` in `init.lua`, then
  - `rex.session.new_window{ layout = rex.layout.block{ flavor = "dactyl.files" } }`
  - or `rex block new dactyl.files`
- drive a running block: `dactyl-block list`, `call`, `send`, `events`
  - over `$XDG_RUNTIME_DIR/dactyl-block/<id>.sock`, readable by you only, one json line per message
- a block that stops answering is ended a second after `ctrl+c` or after its terminal closes
- what does not work yet
  - a block's `on_key` can take `ctrl+c` for itself, then close its terminal instead
  - `rex.on` inside a block file never fires, use the block's `events`
  - commands started with `rex.exec.start` get `SIGTERM` when the block closes. one that ignores it, or its own children, can stay
  - a block is not opened on another machine
- `DACTYL_BLOCK_LOAD_LIMIT` is the number of seconds `dactyl-block types` waits for a file to load, 20 by default
- saved state: `$XDG_STATE_HOME/dactyl/blocks/<id>.json`, with errors and `rex.log` lines in `<id>.log` beside it
  - `--id` picks the state. the default is the type's name

## block plugins (experimental)

`rex.plugin` in `init.lua` adds blocks written in any language. each block runs the program in its terminal, so a shell script, python, go or rust program that draws a terminal ui works.

- the declaration follows rex. the way dactyl talks to a `command` program is dactyl's own, because rex's is unpublished: a plugin binary built for rex will not run here
- [API.md](API.md#block-plugins-experimental) has the fields, the environment, states and what differs
- blocks and lua blocks restart in place when their files change
- examples: [examples/plugins](examples/plugins)
  - `clock.sh` (posix shell): a world clock
  - `meter.py` (python): disk and memory
  - `logtail.go` (go): follow and filter a log. build it first: `go build -o logtail logtail.go`
  - add `dofile("/full/path/to/examples/plugins/init.lua")` to your `init.lua`, then `rex block new example.demo.clock` from a dactyl terminal

## how it differs from rex

- a session is a space and a window is a tab, the same ones `compat/rex-cli/rex` and the dactyl window show
  - layouts are written to the window's document `herdr-app`; an open window draws them
- there are no floating layers or block owners
- client events and `list_clients` name attached connections only by an id that lasts until dactyl-core restarts
- `rex.text`, `rex.time` and `rex.lock` are missing: rex has not published their function names
- on a dactyl-core without `terminal_write`, text is typed as a paste followed by enter, and without a final return only letters, digits, spaces and control keys can be pressed
- the configuration file is loaded on each call, never by the server. running blocks load it again when it changes
- prompts (`rex.ui.input`, `rex.ui.pick`) always answer `unsupported`
- focus and zoom ran against a real window (`compat/rex-cli/window-test.py`); client actions only against a stand-in

## changed from earlier versions

- a session is a space, not the whole dactyl-core. its id is `session:<space id>`, and calls and events stay in the script's own session
- block ids are `block:t7`, as in the command line. a bare `t7` is still accepted
- windows made with the earlier `rex.window` label are not listed; windows are the window's tabs
- `format` returns `{ content, format }`, where it returned `text`
- the creator name is `com.superlogical.terminal`

## what you need

- linux (lua gets its pipes to the host as `/dev/fd` paths)
- python 3 (standard library only)
- `luajit` or `lua5.1` on `PATH`
  - `lua` 5.4 is used as a last resort, with a note on stderr
  - `DACTYL_LUA_BIN` names another interpreter
  - nothing is bundled or installed
- `dcore` on `PATH` or at `~/.local/bin/dcore` (`DACTYL_LUA_DCORE` names another)

## set it up

1. link the runner somewhere on `PATH`: `ln -s /path/to/dactyl/compat/rex-lua/dactyl-lua ~/.local/bin/dactyl-lua`
2. put scripts in `~/.config/dactyl/scripts/`
3. put actions and key bindings in `~/.config/dactyl/init.lua`
   - when that file is absent, `~/.config/rex/init.lua` is read, so one file can serve both
4. check the file: `dactyl-lua config check`

## use it

- a script by path: `dactyl-lua do ./layout.lua name=web n=2`
- a script from the scripts folder: `dactyl-lua run layout name=web`
- inline: `dactyl-lua do -e 'return rex.session.view{}'`
- stdin: `dactyl-lua do - < layout.lua`
- an action from the configuration file: `dactyl-lua do greet name=rex`
- an action from another file: `dactyl-lua do ./init.lua --action greet name=rex`
- arguments as json: `dactyl-lua do greet --args '{"name": "true"}'`
- a session to act on: `dactyl-lua do -s api -e 'return rex.session.view{}'`
- a block to act on: `dactyl-lua do -b block:t7 -e 'return rex.block():title{}'`
- listen for a while: `dactyl-lua run exits --for 10m`
- list things: `dactyl-lua scripts`, `dactyl-lua actions`, `dactyl-lua keymap`, `dactyl-lua palette`
- `dactyl-lua --help` prints every option

## examples

- [examples/checks.lua](examples/checks.lua): runs shell lines in one window, waits for each, returns exit codes and the screen of any that failed

  ```
  $ dactyl-lua run examples/checks.lua --args '{"cmds": ["true", "false"], "keep": false}'
  {"checks":[{"cmd":"true","exit_code":0},{"cmd":"false","exit_code":1,"output":""}],"failed":1,"window_id":"window:tb515940ef348d"}
  ```

  - `cmds`: one line or a list. `timeout`: seconds per line. `keep=false`: close the window even when a line failed
- [examples/exits.lua](examples/exits.lua): appends a line to a log each time a terminal's program exits, and a count on a timer
  - it hears its own session; add `--all` to watch every one

  ```
  $ dactyl-lua run examples/exits.lua count=2 every=0.4 log=exits.log
  running: 2 event names, 1 timer; ctrl-c stops it
  $ cat exits.log
  13:13:52 watching, 0 exits so far, 0 failed
  13:13:53 watching, 0 exits so far, 0 failed
  13:13:53 job-a (block:t2t) exited with 0
  13:13:53 watching, 1 exits so far, 0 failed
  13:13:53 job-b (block:t2v) exited with 5
  ```

  - `count`: stop after this many exits, with status 1 when any failed. `notify=true`: also call `notify-send` for a failure

## actions in the window

- `clients/linux/mods/dactyl-scripts/` is a mod that lists the configuration file's actions in a dialog and runs the chosen one with `dactyl-lua do NAME --origin palette --window`
  - it adds "Run script action" to the app's palette
  - it looks for `dactyl-lua` on `PATH`, then at `~/.local/bin/dactyl-lua`
- key bindings: `dactyl-lua keymap --keys-json` prints a fragment for the app's `keys.json`
  - a binding to a custom action or a lua function becomes `dactyl-scripts:<id>`, which the mod runs with `dactyl-lua do --key <id>`
  - a binding to a mapped client action becomes that window command
  - bindings in a mode are left out
- checked: the mod passes `herdr-app check` and `node --check`
- run in a window: listing, filtering, running and failing actions from a test `init.lua`
- not done: the fragment has not been loaded by the app

## config reference

| variable | meaning |
| --- | --- |
| `DACTYL_LUA_SCRIPTS` | scripts folder, in place of `~/.config/dactyl/scripts` |
| `DACTYL_LUA_CONFIG` | configuration file. `REX_CONFIG` is read after it |
| `DACTYL_LUA_BIN` | lua interpreter |
| `DACTYL_LUA_DCORE` | `dcore` binary |
| `DACTYL_LUA_WINDOW` | `1` is the same as `--window` |
| `DACTYL_LUA_HERDR_APP` | program run in place of `herdr-app` |
| `DC_SESSION` | which dactyl-core session to talk to, as for `dcore` |

## tests

- `sh tests/smoke.sh`
  - checks `rexlayout.py` on documents alone (`tests/layout.py`)
  - starts its own dactyl-core in a temporary folder, runs `tests/api.lua`, `tests/events.lua`, `tests/more.lua`, `tests/window.lua`, `examples/checks.lua`, `tests/blocks.py` and `tests/plugin_blocks.py`, then stops that server by pid
  - set `TMPDIR` to a short path when the default makes the socket path longer than 107 bytes
- last run: 146 script checks and 70 block checks passed, on luajit 2.1, lua 5.1 and lua 5.5

## code map

- `dactyl-lua`: the host, python. arguments, the dactyl-core connection, events, timers, child processes, the rex-to-dactyl mapping
- `rexlayout.py`: sessions, windows and layouts, shared with `compat/rex-cli/rex`
- `plugins.py`: block plugins, their states, and file watching
- `rex.lua`: the `rex` table, lua. json, handles, actions, bindings, the script and event loop
  - the two talk over a pair of pipes, one json line per request
- `dactyl-block`: the block host, python. the terminal, drawing, keys, saved state and the socket, on top of `dactyl-lua`'s host
- `API.md`: the mapping table
- `examples/`, `tests/`
