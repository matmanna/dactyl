# rex-lua

_runs lua scripts written for rex's scripting api against dactyl-core_

rex scripts are lua 5.1 files that call one global table, `rex`. `dactyl-lua` gives a script that table, backed by dactyl-core, so a script or `init.lua` written for rex can run on dactyl. it is for people moving from rex, or sharing scripts with someone who uses it. [API.md](API.md) lists every rex function, event and config point with its state here.

## what it does

- runs a script: a file, inline code, or stdin
  - `rex.args`, a json result on stdout, `Error: ...` and status 1 on failure, `rex.stop(code)`
- has what rex's lua adds to 5.1: `bit`, `utf8`, `buffer`, `string.pack`, `table.pack`, `table.unpack`, `table.move`
- runs actions from a configuration file
  - an action is stopped after 30 seconds, a function bound to a key after 5
  - `rex.action`, typed arguments, `rex.invoke`
  - `rex.bind`, `rex.unbind`, `rex.mode` set keys in the window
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

`dactyl-block` runs a lua block (`rex.block_type`) in an ordinary dactyl terminal and draws it there. rex has not documented this api. [API.md](API.md#custom-blocks) says which shapes match rex 1.1.0-preview.4 and which are dactyl's own.

a block is a program with your full permissions: it can read and write your files and run commands ([safety](#safety)). only run files you have read. blocks are loaded from local files only.

- try the file browser, from this folder: `./dactyl-block run examples/files.lua`
  - arrows or `j` `k`, `enter` opens a folder, `h` goes up, `/` filters, `.` shows dot files, `q` quits
  - it reopens in the folder it was left in
  - a file is named by a path with a `/` or a name ending in `.lua`. any other word is a block type from your configuration
  - to type `dactyl-block` anywhere: `ln -s /path/to/dactyl/compat/rex-lua/dactyl-block ~/.local/bin/dactyl-block`
  - the installer puts a copy in `<app home>/dactyl/lua/`
- try the reading list: `./dactyl-block run examples/reading.lua`
  - `a` adds an item and `r` renames one, both ask on the bottom row. `space` marks, `d` removes, `q` quits
  - its methods carry their own keys (`keys`, `title`), it asks with `self:input`, and `draw` prints into a frame
- change a block's keys in `init.lua`: `rex.bind("n", "dactyl.examples.reading.add")`, `rex.unbind("d", "dactyl.examples.reading.remove")`
  - a running block reads the file again when it changes
- open one from your configuration: `dofile("/path/to/files.lua")` in `init.lua`, then
  - `rex.session.new_window{ layout = rex.layout.block{ flavor = "dactyl.files" } }`
  - or `rex block new dactyl.files`
  - or, in the window, `Open Files` in the command palette or `Files` under `Blocks` in a pane's menu (split right), or under `New tab with` in a tab's menu
  - `Options` on that row opens it as a split right, split down or new tab
- try the notes, with a text field, a text view, paste and copy: `./dactyl-block run examples/notes.lua`
- drive a running block: `rex block call -b BLOCK METHOD`, or `dactyl-block list`, `call`, `send`, `events`
  - over `$XDG_RUNTIME_DIR/dactyl-block/<id>.sock`, readable by you only, one json line per message
    - when that is unset, `/run/user/<uid>` is used if it is there, else `~/.local/state/dactyl/run` (`$XDG_STATE_HOME/dactyl/run` when that is set), made for you only. macos is the second case
- a block that stops answering is ended a second after `ctrl+c` or after its terminal closes
- what does not work yet
  - a block's `on_key` or `key` can return true for `ctrl+c` to keep it, then close its terminal instead
  - commands started with `rex.exec.start` get `SIGTERM` when the block closes. one that ignores it, or its own children, can stay
  - a block is not opened on another machine
- `DACTYL_BLOCK_LOAD_LIMIT` is the number of seconds `dactyl-block types` waits for a file to load, 20 by default
- saved state: `$XDG_STATE_HOME/dactyl/blocks/<id>.json`, with errors and `rex.log` lines in `<id>.log` beside it
  - `--id` picks the state. the default is the type's name

## block plugins (experimental)

`rex.plugin` in `init.lua` adds blocks written in any language. each block runs the program in its terminal, so a shell script, python, go or rust program that draws a terminal ui works.

- the declaration follows rex. a `command` program can draw a terminal (dactyl's own contract)
- a plugin written for rex draws its terminal blocks too. rex has not published its protocol, so this is experimental. [STREAM.md](STREAM.md) says what works and what is missing
- a `command` entry without `flavors` is started once, without a terminal, before you open its block, to see if it was written for rex
  - `probe = false` in the entry turns that off, `rex.set("dactyl.plugin_probe", false)` does for all entries. the program is then taken for one that draws a terminal. [details](API.md#the-probe)
- [API.md](API.md#block-plugins-experimental) has the fields, the environment, states and what differs
- blocks and lua blocks restart in place when their files change
- in the window: a flavor's `options_schema` becomes a form, and a crashed or stopped plugin is listed as `Restart <title>`
- if a plugin stopped after the window read its list, the `did not open` toast restarts it and opens the block when clicked
- examples: [examples/plugins](examples/plugins)
  - `clock.sh` (posix shell): a world clock
  - `meter.py` (python): disk and memory
  - `logtail.go` (go): follow and filter a log. build it first: `go build -o logtail logtail.go`
  - add `dofile("/full/path/to/examples/plugins/init.lua")` to your `init.lua`, then `rex block new example.demo.clock` from a dactyl terminal

## plugins from a repository

`dactyl plugin add owner/repo` installs lua plugins written for rex. [how to use it and write one](../../site/content/docs/plugins.mdx)

- `pluginstore.py` says where plugins are and which file of a repository is loaded. `compat/rex-cli/pluginmanager.py` is the command
- they load before the configuration file, each on its own: one that raises, calls `os.exit` or runs for more than 5 s is a warning, and the rest go on
- only with your own configuration file. a file named on the command line is loaded without them
- one that needs a build: `dactyl plugin add`, in a terminal, asks for the command its readme gives and shows it. it runs only after you say yes, in a new copy of the plugin's folder, which is then moved into place. a full path that the build writes into a file is the copy's, and wrong after that
  - a build that fails adds nothing. `plugin update` shows the command and asks again
  - with `--yes` or `--json` nothing is built, and an update of a built plugin is refused. adding one again whose files are gone keeps its command for the next update
- the steps of amber, lazy.rex and clutch.rex that a configuration file goes through are in [tests/managers.py](tests/managers.py), with stand-ins for the managers

## safety

`dactyl-lua` and `dactyl-block` run lua in its own process, with limits. they catch accidents and careless scripts. they are not a guarantee against a hostile script: only run files you have read.

what a script can still do

- anything the api permits
  - `rex.exec` runs any command as you, with your whole environment and none of the limits below
  - `io` and `rex.fs` read and write your files, `lua.conf` and `/proc` included
  - `rex.session` and `rex.block` open terminals and type into them
- whatever a bug in the interpreter allows. `debug` stays, apart from `debug.getregistry` and the upvalues of the loaders below, so a script that sets out to get past this list may manage it

off inside lua

- loading native code: `package.loadlib`, c modules in `require`, and under luajit `ffi`, `string.buffer` and `jit.util`
- precompiled bytecode in `load`, `loadstring`, `loadfile`, `dofile` and `require`
- `io.popen` and `os.execute`, as in rex
- rex 1.0.1 and 1.1.0-preview.4 have no `ffi` or `debug.getregistry`, and their `package.loadlib` raises
- `native = on` allows all but `io.popen` and `os.execute`

the lua process

- environment: `LUA_INIT` is removed. everything else is passed through, as rex did with a `GH_TOKEN` in the same trial
  - `clean_env = on` also removes variables whose names look like secrets (`TOKEN`, `SECRET`, `PASSW`, `API_KEY`, `..._KEY`, `_AUTH` and similar)
  - `os.getenv` of a removed one returns nil and says why on stderr
  - commands run by `rex.exec` get the whole environment either way
- descriptors: stdin, stdout, stderr and the two pipes to the host
- `no_new_privs`, no core dumps, and it is killed if the host dies
- no forking: `RLIMIT_NPROC` of 0, or the scope's task limit
  - skipped without a scope when `DACTYL_LUA_BIN` is a `#!` script, which has to fork to start lua
- its own process group, unless stdin is a terminal (a script that reads from one would be stopped)
- commands the script started get `SIGTERM` when it ends, and so do the processes under them
  - of a command that has exited already: the processes that still hold its output
  - detached ones and daemons (a process group of their own) are left. one that ignores `SIGTERM` stays

limits, and what happens at each

| name | default | when a script passes it |
| --- | --- | --- |
| `memory_mb` | 1024 | lua raises `not enough memory`, or the scope kills it |
| `cpu_seconds` | 60 | ended: cpu time without a call to the host. sleeping and waiting do not count |
| `calls` | 200000 | ended: host calls within 10 seconds |
| `opens` | 200 | ended: terminals asked for within 10 seconds. each block of a layout counts, and a layout that would pass the limit opens none |
| `processes` | 256 | `rex.exec.start` returns nil and a message while this many commands run |
| `file_mb` | 4096 | ended: writing a file past this size |
| `tasks` | 16 | the scope's `TasksMax`. 0 also allows forking |
| `cpu_percent` | off | the scope's `CPUQuota` |

- a script that is ended exits 1 and prints `Error: <script> was ended: ...`. a block writes it to its log too
- not caught: a script that waits forever without using cpu

cgroup

- when `systemd-run` and a user systemd manager are there, lua runs in a transient scope with `MemoryMax`, `MemorySwapMax=0` and `TasksMax`
- otherwise the other limits apply and nothing is printed
- not on macos
- `cpu_percent` is off by default: one lua thread cannot pass 100%, and asking for a quota makes each start slower
- the first run asks whether a scope works and keeps a yes in `$XDG_RUNTIME_DIR/dactyl-lua.scope`

change them

- every run: `~/.config/dactyl/lua.conf`, one `name = value` a line, `#` starts a comment
- one run: `DACTYL_LUA_<NAME>`, such as `DACTYL_LUA_CPU_SECONDS=600`
- `0` or `off` turns a limit off
- switches: `sandbox` (off removes everything in this section), `cgroup`, `clean_env`, `native`

start-up time

- `dactyl-lua` and `dactyl-block` are small launchers for `luahost.py` and `luablock.py`, so python caches their bytecode in `__pycache__` beside them
  - a folder that cannot be written runs without the cache
  - the nix package compiles it at build time
- `python3 tests/startup.py ./dactyl-lua /path/to/another/dactyl-lua`
- one laptop, luajit, no user systemd manager, median of 40 runs, five times over

| `config check` on a one line file | ms per run |
| --- | --- |
| compiled on every run | 55 to 57 |
| cached bytecode | 27 to 28 |

- with a user systemd manager, each run also starts `systemd-run` for the scope. that added roughly 10 to 20 ms when last measured, before the cache
- `cgroup = off` drops the scope's share
- the first run after login takes one more `systemd-run`

## how it differs from rex

- client events and `list_clients` name attached connections only by an id that lasts until dactyl-core restarts
- block types outside `rex.plugin` have a process for each block. blocks of a plugin share one, see [API.md](API.md#one-lua-state-for-each-plugin)
- on a dactyl-core without `terminal_write`, text is typed as a paste followed by enter, and without a final return only letters, digits, spaces and control keys can be pressed
- the rest is in the state columns of [API.md](API.md)

## changed from earlier versions

- a session is a space, not the whole dactyl-core. its id is `session:<space id>`, and calls and events stay in the script's own session
- block ids are `block:t7`, as in the command line. a bare `t7` is still accepted
- windows made with the earlier `rex.window` label are not listed; windows are the window's tabs
- `format` returns `{ content, format }`, where it returned `text`
- a `command` runs through a login shell, where it was started directly. `shell = "none"` starts it directly
- the creator name is `com.superlogical.terminal`

## speed

- measured with `bench/lua/run.sh`; the table is in [bench](../../bench/README.md#lua-scripts)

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
5. for `resume.trust` settings: `dactyl-lua resume-rules` prints them as rules. add those you want to `~/.config/dactyl-core/config.toml`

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

- [examples/tasks.lua](examples/tasks.lua): a custom block, a task board over made-up data: selection, done marks, filter, grouping by project, sort orders, and a timer that updates tasks

  ```
  $ ./dactyl-block run examples/tasks.lua --options '{"count": 4000}'
  ```

  - `count`: tasks to make (40). `every`: seconds between background updates (3, 0 for none)
  - it uses dactyl's virtual list, and keeps the filtered and sorted rows until one of them changes
  - timed by [bench/blocks.py](../../bench/blocks.py)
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
- key bindings: the window runs `dactyl-lua sync-keys` when `init.lua` changes, which writes them to the app's `keys.json`
  - a key the window already uses is left alone and listed in Settings > Keyboard, where you can give it to the plugin
  - a key for an action the window does not have is not written. `dactyl/rex-actions.json` lists it under `lacking`, and the window says so once
  - `dactyl/rex-keys.json` in the app home records what was written, so a binding you remove from `init.lua` goes away again
  - `dactyl-lua keymap --keys-json` prints the bindings without writing them
- floating layers: `session.new_layer` draws a pane over the tab, which `clients/linux/shared/dactyl-layers.js` keeps in place
- prompts: `rex.ui.pick` and `rex.ui.input` open `clients/linux/mods/dactyl-rex-ask/`

## config reference

| variable | meaning |
| --- | --- |
| `DACTYL_LUA_SCRIPTS` | scripts folder, in place of `~/.config/dactyl/scripts` |
| `DACTYL_LUA_CONFIG` | configuration file. `REX_CONFIG` is read after it |
| `DACTYL_LUA_BIN` | lua interpreter |
| `DACTYL_LUA_DCORE` | `dcore` binary. when set, calls go through its `connect` and not straight to the socket |
| `DACTYL_LUA_WINDOW` | `1` is the same as `--window` |
| `DACTYL_LUA_ACTION_LIMIT` | seconds an action may run, 30 by default |
| `DACTYL_LUA_KEY_LIMIT` | seconds a key function may run, 5 by default |
| `DACTYL_LUA_HERDR_APP` | program run in place of `herdr-app` |
| `DACTYL_LUA_<NAME>` | a limit or switch for one run, see [safety](#safety) |
| `DC_SESSION` | which dactyl-core session to talk to, as for `dcore` |

## tests

- `sh tests/smoke.sh`
  - checks `rexlayout.py` on documents alone (`tests/layout.py`), what `dactyl-block` draws (`tests/draw.py`), and which way `coreconn.py` takes to a core (`tests/connect.py`)
  - checks rex's key names (`tests/keyevent.py`), the plugin reader (`tests/plugincheck.py`) and that setup installs every module (`tests/installed.py`)
  - checks how pictures in shared memory are read, and which are refused (`tests/sharedpictures.py`)
  - checks how a command is waited for, with and without `pidfd_open` (`tests/waiting.py`)
  - checks `ext.lua` (`tests/ext/run.sh`, which also runs without a dactyl-core)
  - starts its own dactyl-core in a temporary folder, runs `tests/api.lua`, `tests/events.lua`, `tests/more.lua`, `tests/calls.lua`, `tests/askers.py`, `tests/window.lua`, `tests/layers.lua`, `tests/clients.lua`, `tests/cli.py`, `tests/asks.py`, `examples/checks.lua`, `tests/blocks.py`, `tests/rex_blocks.py`, `tests/plugin_state.py`, `tests/sandbox.py` and `tests/plugin_blocks.py`, then stops that server by pid
  - set `TMPDIR` to a short path when the default makes the socket path longer than 107 bytes

## code map

- `luahost.py`: the host, python, started by `dactyl-lua`. arguments, the dactyl-core connection, events, timers, child processes, the rex-to-dactyl mapping
- `sandbox.py`, `sandbox.lua`: the limits on the lua process and what is off inside it
- `rexlayout.py`: sessions, windows and layouts, shared with `compat/rex-cli/rex`
- `plugins.py`: block plugins, their states, and file watching
- `rexplugin.py`: starts a `command` plugin written for rex and reads the block types it offers
- `pluginhost.py`: the one process that runs such a plugin and serves its blocks
- `pluginpane.py`: what runs in the pane of each of those blocks
- `sharedpictures.py`: puts pictures that a program left in shared memory into its terminal stream
- `openclaims.py`: opens files in the block types that claim them
- `ext.lua`: what rex's lua has on top of 5.1
- `helpers.lua`: `rex.text`, `rex.time`, `rex.lock` and the width of text
- `rex.lua`: the `rex` table, lua. json, handles, actions, bindings, the script and event loop
  - the two talk over a pair of pipes, one json line per request
- `luablock.py`: the block host, python, started by `dactyl-block`. the terminal, drawing, keys, saved state and the socket, on top of `luahost.py`
  - a redraw writes only the rows that changed, inside synchronized output; a new screen or size writes them all
- `sharedhost.py`: the process behind all open blocks of one lua plugin. it starts with the first and ends with the last
  - `shared.lua`: its lua side, which runs each block's callbacks in a coroutine
  - `sharedpane.py`: one of those blocks in its terminal, on top of `luablock.py`
- `hostos.py`: what linux and macos do differently: the folder for sockets, who is at the other end of one, the program that opens links
- `macproc.py`: what linux reads from `/proc`, on macos
- `coreconn.py`: the connection to dactyl-core, shared with `compat/rex-cli`, `compat/rex-serve` and `compat/rex-bridge`
  - opens the socket `dcore connect` would open, on linux, when the socket, its folder and the program behind it belong to the user and no one else can write to the folder
  - everything else runs `dcore connect`: no core yet, `socket` in `config.toml`, a `dcore` that is a script
- `blockapi.py`: what a running block shares with the programs that call it: how to reach its socket, and the checks on what goes in
- `clientactions.py`: the window's actions, the arguments each takes, and the list of clients
- `viewstate.py`: what the window shows, and the events that come from it
- `rexhosts.py`: rex's hosts. the machines dactyl-core reaches over ssh, and those without it, through `compat/rex-bridge`
- `termstate.py`: processes, status records and input mode in rex's shape, and long results in parts
- `serverinfo.py`: the rex version and revision whose calls are followed, and the server's status
- `remoteserver.py`: `rex.server`, over dactyl-core's own connection to a machine
- `keyevent.py`: a rex key event as a dactyl-core key
- `plugincheck.py`: reads a plugin and lists the calls dactyl lacks, see [API.md](API.md#checking-a-plugin)
- `API.md`: the mapping table
- `examples/`, `tests/`
