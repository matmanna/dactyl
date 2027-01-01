# rex cli parity

_every `rex` command and flag in rex's cli reference, and what `compat/rex-cli/rex` does with it_

- source: the cli reference, the cli page and the shell scripting page under https://www.superlogical.com/rex/docs, read 2026-12-20, and the help text of rex 1.0.1 on linux
- states
  - `works`: behaves as rex's docs describe
  - `partial`: works, and differs in the way the note says
  - `not possible yet`: not built; the note says what is missing
- a command with no flag rows has no flags in rex's reference beyond the global ones
- rows that name a `hello.features` entry need a dactyl-core that has it; on an older core or herdr-core the command says so or keeps its old limits
- "the window" is the dactyl window (herdr-app)
- "the lua runner" is `compat/rex-lua/dactyl-lua`, covered by [its own table](../rex-lua/API.md)
- "the window's document" is the dactyl-core document `herdr-app`, which holds the window's spaces, tabs and pane sizes
  - layout commands edit it, with or without an open window
  - an open window applies the edits as they arrive

## how rex's nouns map

| rex | dactyl | id |
| --- | --- | --- |
| session | a space: terminals that share a `herdr.space` label | `session:<space id>` |
| window | a tab: terminals that share a `herdr.tab` label | `window:<tab id>` |
| block | a dactyl-core terminal | `block:<terminal address>`, for example `block:t7` |
| client | the dactyl window | `client:dactyl-window` |
| host | a machine from `dcore machine ls` | its name |

- labels
  - a session or window the window shows takes its name and order from the window's `herdr-app` document; otherwise the name is the `rex.session` or `rex.window` label on its terminals
  - a block's label is its `rex.label` label, else its dcore name
- a terminal that ended is closed for rex, unless it was started with `--keep-open`

## conventions and global options

| rex | dactyl | state | notes |
| --- | --- | --- | --- |
| `--autostart` | dcore starts a missing server by itself | partial | `--autostart=false` refuses when the socket file is missing, also after `do`. the path comes from `DC_SOCKET`, `socket` in dactyl-core's `config.toml`, or `XDG_RUNTIME_DIR` and `DC_SESSION` |
| `-C, --client` | the window | partial | one client exists. `dactyl`, `app`, `window` or its id name it; any other value exits 3 on every command that reaches the window |
| `--color` | none | partial | the value is checked; output is never colored |
| `-S, --server` | `DC_SOCKET`, or a machine name | partial | takes a socket path, a `unix://` path, a machine name, or a host with a rex server and no dactyl-core (see below). a machine name limits lists and new terminals to that machine, and `window move`, `window join`, `window restore`, `window inspect` and `block part` work on that machine's own layout document. host:port and https addresses are not possible: dactyl-core has no such listener |
| `--timeout` | reply deadline | works | default 10s. also ends send, send-key, kill and api call. run with `--timeout` ends too. `hosts add` has no default limit |
| `-v, --verbose` | notes on stderr | works | says what was sent to the window and which flags were not applied |
| `REX_BLOCK` | set in every terminal dactyl-core starts | works | also falls back to `DC_TERMINAL_ID`, for a terminal of an older core. the terminal's own block is not used when the command talks to another core |
| `REX_SERVER` | same as `-S` | works | |
| `REX_SESSION` | default session | works | |
| `REX_CLIENT` | same as `-C` | partial | as `-C` |
| `REX_BIN_DIR` and the `PATH` entry | none | not possible yet | dactyl-core does not add a folder to the `PATH` of its terminals. `install.sh` links the command into `~/.local/bin` |
| `--json` | same | works | one line when piped, indented on a terminal |
| exit status 0, 1, 2, 3, 4 | same | works | |
| exit status 130 | same | works | ctrl+c during `wait` |
| targets: full id, label, position, id suffix | same | works | a bare terminal address such as `t7` also counts as a full id. only windows have positions |
| ambiguous target exits 3 and lists matches | same | works | short ids are printed without a leading ellipsis |
| `rex help`, `rex help <command>`, `--help` | same | works | own text |

## common commands

| rex | dactyl | state | notes |
| --- | --- | --- | --- |
| `rex new [LABEL] [-- COMMAND...]` | `terminal.run` with new space and tab ids | works | prints the session id. `--json` has `session_id`, `label`, `window_id`, `block_ids`. with the window open the name is also sent as `space.rename` |
| `rex ls` | `terminal.list` and the window's document | works | `--json` is `{"sessions":[{"session_id","label"}]}`. ids, names and order are those of `herdr-app ls` |
| `rex run [flags] -- COMMAND...` | `terminal.run` with a new tab id | works | with `--split` it behaves as `split`. with no session at all it starts one |
| `rex split [flags] [-- COMMAND...]` | `terminal.run`, then an edit of the window's document | works | beside the anchor, right half by default, drawn in the window's document. `--json` has `anchor_block_id`, `block_ids`, `split_ids`, `revision`. a block on another machine only joins the window |
| `rex do (ACTION \| SCRIPT \| -e CODE) [KEY=VALUE...]` | `herdr-app do`, a terminal method, or the lua runner | partial | `KEY=VALUE` follows the type the action declares. takes rex's client action names that the lua runner maps, checks their arguments, dactyl's window commands and `com.superlogical.terminal.<method>`. other client actions are refused. a script, `-`, `-e` or a name without a dot is handed to the lua runner |
| `rex send [TEXT]` | raw bytes through an attach stream; `terminal.send` with `--submit` | works | |
| `rex send-key KEY...` | `terminal.write`; `terminal.keys` on an older core | partial | takes the key names `terminal.keys` accepts, and physical names such as `[KeyA]` read on a us layout |
| `rex capture` | `terminal.read` | works | see flags |
| `rex kill SESSION...` | `terminal.kill` then `terminal.rm` on each terminal | works | every session is found before any is ended |
| `rex open URL\|FILE...` | a pane for web links, or `xdg-open` for sites that `dactyl links` keeps out of panes and without a window; `xdg-open` on the machine where rex runs for the rest | partial | rex's docs name the default app for files, so no plugin's claim is asked, see [files](../rex-lua/STREAM.md#files). opens here, not on the window's machine. no localhost forward, no `-v` report. `rex-open` is on the `PATH` of terminals when the window started dactyl-core, not when it was already running. `BROWSER` is not set to it |
| `rex app [FOLDER]` | `clients/linux/setup/run-dactyl.sh`, or `tab.new` when the window is open | partial | with the window open, FOLDER is sent as `tab.new`. `REX_APP` names another launcher |
| `rex cp [-r] SOURCE... DEST` | a local copy, or `tar` over `machine.exec` | works | `:path` is on the server's machine, `label:path` or `-S label` on another one. paths there start at the home folder, and patterns are matched there. links given as a SOURCE are followed; fifos, sockets and devices in a folder are left out. a copy is gathered beside DEST and moved into place once all of it is there. a file never replaces a directory, or the other way round. a link already in DEST is never followed: a file replaces it, and a directory in its place is refused. the other machine needs `sh`, `tar` and `dd`. copying from a machine needs a python whose `tarfile` has filters |
| `rex transfers send`, `get`, `ls`, `stop` | `tar` over `machine.exec`, and `terminal.put` with `--drop` | works | dactyl's own: a copy to or from the machine named with `-S` that goes on in the background, with its state in a file under `~/.local/state/dactyl-rex/transfers`. nothing is replaced: a taken name gets a number. a lost connection is tried again for about a minute. `--type` types the paths into a terminal and never enter |
| `rex forward` | none | works | prints the group's commands |
| `rex forward new (-L\|-R) ...` | a tcp relay inside the rex process, or with `-S HOST` an `ssh` for each forward | partial | `-S` takes a machine dactyl-core reaches over ssh, a host of the bridge, or `ssh://[USER@]HOST[:PORT]`. a dropped one starts again after 1, 2, 4, 8, 16, 32 and then every 60 seconds, on the same port, and says so on stderr. it stops when ssh needs a person: an unknown or changed host key, a password. ports that your ssh config opens for the host (`LocalForward`) open with every forward too, and one of those that is taken does not matter. the same forward run again takes the place of one whose rex was killed. tcp ports and unix sockets, but a socket on the other machine needs its full path (no `~/`), and ssh leaves its file there after a stop or a drop, so the same forward opens again only once it is removed, or when its sshd has `StreamLocalBindUnlink yes`. a Herdr Network machine takes `-L` with ports only, through `dcore forward` |
| `rex forward open [flags] (URL \| [host:]port \| BLOCK)` | the same as `forward new -L` | partial | BLOCK finds the port with `ss` among the terminal's processes, on this machine only: on another one, name the port |
| `rex forward share [flags] (URL \| [host:]port)` | the same as `forward new -R` | works | |
| `rex forward ssh-agent` | none | not possible yet | needs a per-terminal `SSH_AUTH_SOCK` owned by dactyl-core that can be pointed at another agent. flags `--agent`, `-s` |
| `rex forward ls` | state files under `~/.local/state/dactyl-rex/forwards` | works | lists the forwards of this user on this computer, to every machine; `-S HOST` limits it to one. states are `active`, `away` (it is trying again) and `orphaned`, and dactyl's own `starting` and `failed`. the `MACHINE` column and the reason on stderr are dactyl's own, as are `machine`, `target`, `error` and `retry_ms` in `--json` |
| `rex forward close [FORWARD...]` | removes the state file; the forward's process sees it and stops | works | returns once the ports are free. also ends the ssh that a killed rex left behind |

flags

| rex | state | notes |
| --- | --- | --- |
| `new -H, --host` | works | |
| `new -c, --cwd` | works | default is the folder rex runs in |
| `new --keep-open` | works | the ended terminal stays listed and readable, and its pane stays in the window. not the pane of one on another machine |
| `new --shell` | works | takes `sh`, `bash`, `zsh` and `fish`. `none` starts COMMAND directly. another shell name starts COMMAND directly |
| `new --interactive` | partial | adds `-i` to the shell |
| `new --env` | works | `NAME=VALUE` and `NAME` |
| `new --window` | works | |
| `new --json` | works | |
| `ls --json`, `-q`, `--short` | works | |
| `run --split`, `--ratio` | works | all four directions. refused on another machine |
| `run -b, --block` | works | the anchor |
| `run -s`, `-w` | works | |
| `run -H`, `-c`, `--keep-open`, `--shell`, `--interactive`, `--env` | works | as for `new` |
| `run --label` | works | |
| `run --focus` | works | window. the new block is focused when it is in the session the window shows, unless `--focus=false`. in another session only an explicit `--focus` switches to it. rex's docs do not cover that case |
| `run --json` | works | `block_ids`, `window_id`, `session_id` |
| `run --wait` | works | prints the result, then exits with the program's status |
| `split` flags | works | same flags and states as `run` |
| `do --args` | works | object, `@FILE` or `-` |
| `do -s`, `-b` | works | for terminal methods and window pane commands |
| `do --json` | works | prints what the window answered |
| `do --origin`, `-e`, `-a`, `--all`, `--for`, `--fail-fast` | partial | passed to the lua runner untouched; ignored for window commands |
| `send -b`, `--submit`, `-s`, `-w` | works | stdin without TEXT; `--submit` drops one trailing newline |
| `send-key -b`, `-s`, `-w` | works | |
| `send-key --action` | works | press, release or repeat; without it a press and a release. a release reaches only a program using the kitty keyboard protocol. needs `terminal_write` |
| `send-key` physical keys such as `[Slash]` | partial | letters, digits, function keys and the common named keys. a key with no name here, or shifted punctuation, is refused |
| `capture -b`, `-s`, `-w` | works | |
| `capture --format text` | works | output ends with a newline |
| `capture --format vt` | works | screen and history with styles, from ghostty. on an older core, the paint sent to a new viewer |
| `capture --format html` | works | screen and history with styles, from ghostty. only http, https and mailto links stay links. needs `read_formats` |
| `capture --trim` | works | |
| `capture --unwrap` | works | without it rows are as the screen wraps them. an older core always joins them |
| `cp -r, --recursive` | works | |
| `cp --progress` | partial | lines on stderr: percent or bytes for another machine, then one line per file |
| `cp -s, --session` | partial | accepted, unused: no block is made |
| `forward new -L`, `-R` | partial | see the command |
| `forward new -s` | works | recorded with the forward |
| `forward new`, `open`, `share` with `--detach` | works | dactyl's own: returns once the forward is open, or prints why it could not be, and leaves it running. `--json` prints its entry. one that fails later stays in `forward ls` with the reason until it is closed |
| `forward open -b`, `-p`, `-s`, `--url-only` | works | |
| `forward share -b`, `-p`, `-s` | works | `-b '*'` prints a note that every network interface is open, or on another machine that its ssh server decides (`GatewayPorts`) |
| `forward ls -s`, `--json`, `-q`, `--short` | works | |
| `forward ls -A, --all` | partial | accepted; every forward is listed unless `-s` is given |
| `forward close --orphaned`, `--all` | works | `--orphaned` also removes those that failed |
| `forward close -s` | partial | accepted, unused |

## layout

| rex | dactyl | state | notes |
| --- | --- | --- | --- |
| `rex focus TARGET\|DIRECTION` | `pane.go`, `pane.focus`, `tab.select` | works | window. left, right, up, down, `next`, `prev`, a block or a window, with `--wrap` |
| `rex zoom [BLOCK]` | `pane.zoom` | works | window. `--on` and `--off` read the zoom state from the window's `view.json`. a window with one block does not zoom |
| `rex move [BLOCK] DIRECTION ANCHOR` | an edit of the window's document | works | all four directions, `--ratio`, within one session. an open window applies the change |
| `rex swap BLOCK OTHER` | `pane.swap`, or an edit of the window's document | works | window. within or across windows of one session |
| `rex resize [BLOCK]` | none | not possible yet | rex 1.0.1 has not built it either: it prints an error and exits 1. the window has `pane.resize` with a direction and pixels |

flags

| rex | state | notes |
| --- | --- | --- |
| `focus -s`, `-w` | works | window. a name that a block and a window share is refused, a full id is not |
| `focus --wrap` | works | |
| `zoom -b`, `-s`, `-w`, `--on`, `--off` | works | |
| `swap -s`, `-w` | works | |

## resources

| rex | dactyl | state | notes |
| --- | --- | --- | --- |
| `rex session` | none | works | prints the group's commands, as for `window`, `block`, `client`, `forward`, `api`, `server` |
| `rex session new [LABEL] [-- COMMAND...]` | same as `rex new` | works | |
| `rex session ls` | same as `rex ls` | works | |
| `rex session inspect [SESSION]` | `terminal.list` | works | `--json` has the session, its windows and the clients; rex's reference gives no shape to match |
| `rex session rename [SESSION] LABEL` | `terminal.label`, and `space.rename` when the window shows the session | works | |
| `rex session move [SESSION] (--before S \| --after S \| --index N)` | `space.move`, or an edit of the window's document | works | window. `space.move` for a session an open window shows, else the order in the window's document |
| `rex session kill SESSION...` | same as `rex kill` | works | |
| `rex window` | none | works | prints the group's commands |
| `rex window new [-s SESSION] [LABEL] [-- COMMAND...]` | `terminal.run` with a new tab id | works | prints the window id |
| `rex window ls` | `terminal.list` and the window's document | works | |
| `rex window inspect [WINDOW]` | same | works | `--json` has `layers` with the tiled layout, as rects and splits. floating layers are not listed there |
| `rex window focus [WINDOW\|next\|prev]` | `tab.select` | works | window. `next` and `prev` follow the session's order and stop at the end without `--wrap` |
| `rex window move [WINDOW] (--before W \| --after W \| --index N \| --to SESSION)` | `tab.move`, or an edit of the window's document | works | window. positions use `tab.move` for a window an open window shows. `--to` and unshown windows are edits of the document. with `--to`, a session that gives its last window closes, and `--json` has an `undo` that `rex window restore` reads. it is null when the window stays in its session. `rex window restore --json` names the sessions that closed |
| `rex window rename [WINDOW] LABEL` | `terminal.label`, and `tab.rename` when the window shows it | works | |
| `rex window close WINDOW...` | `terminal.kill` then `terminal.rm` | works | |
| `rex block` | none | works | prints the group's commands |
| `rex block new [flags] FLAVOR [OPTIONS]` | `terminal.run` | partial | rex 1.0.1 lists it and has not built it. `com.superlogical.terminal.shell` with options `argv`, `cwd`, `env`, and the lua and plugin block types of the configuration file. placed like `rex split` |
| `rex block ls` | `terminal.list` | works | also `rex block list`. the flavor is read from the block's command line |
| `rex block inspect [BLOCK]` | `terminal.list`, the lua block's socket | works | lists the methods `block call` takes, a lua block's own included |
| `rex block focus [BLOCK]` | `pane.focus` | works | |
| `rex block types` | fixed list, `dactyl-block types` and the plugins | partial | columns as rex preview.4 prints them. names with a `-`, and types that a plugin's module adds to after `rex.block_type`, are listed. `--json` has `block_types`, with the default `keys` of lua block types, and `creators` and `generation` as `block_creator.list` does. `managed` names the plugin that `dactyl plugin` added it with |
| `rex block send [TEXT]` | same as `rex send` | works | |
| `rex block send-key KEY...` | same as `rex send-key` | partial | |
| `rex block capture` | same as `rex capture` | works | |
| `rex block zoom [BLOCK]` | same as `rex zoom` | works | as `rex zoom` |
| `rex block move [BLOCK] DIRECTION ANCHOR` | same as `rex move` | works | as `rex move` |
| `rex block swap BLOCK OTHER` | same as `rex swap` | works | as `rex swap` |
| `rex block stream BLOCK [DATA_REF]` | none | not possible yet | rex 1.0.1 has not built it either; dactyl-core has attach streams only |
| `rex block call METHOD [ARGS]` | the lua runner's terminal methods, and a lua block's methods | partial | `format`, `process`, `pwd`, `title`, `size`, `write`, `input`, `reset`, `clear`, `resize`, `set_theme`, `modes`, `program_status`, `program_resume_records`, `ports`, with the lua api's result shapes. a lua block is reached on this machine only |
| `rex block rename [BLOCK] LABEL` | `terminal.label` | works | the window's pane header is not renamed |
| `rex block close BLOCK...` | `terminal.kill` then `terminal.rm` | works | |
| `rex client` | none | works | prints the group's commands |
| `rex client ls` | `herdr-app status` and `viewer.list` | partial | lists the window when it is open; `--all` adds the connections attached to terminals, the window's own included |
| `rex client inspect [CLIENT]` | `herdr-app commands` | partial | lists the window's commands as actions |

flags

| rex | state | notes |
| --- | --- | --- |
| `session new` flags | works | as `new` |
| `session ls --json`, `-q`, `--short` | works | |
| `session inspect --json` | works | |
| `session move --index` | works |  |
| `session move --before`, `--after` | works |  |
| `window new -s`, `--json` | works | |
| `window new -H`, `-c`, `--keep-open`, `--shell`, `--interactive`, `--env` | partial | same code as `new` |
| `window new --focus` | works | |
| `window ls -s`, `-A`, `--json`, `-q`, `--short` | works | |
| `window inspect -s`, `--json` | works | |
| `window focus -s` | works | |
| `window focus --wrap` | works | |
| `window move --index`, `--after`, `-s` | works |  |
| `window move --before` | works |  |
| `window move --to`, `--focus` | works | window. `--before`, `--after` or `--index` with `--to` is a place in that session |
| `window rename -s`, `window close -s` | works | |
| `block new --label`, `--json`, `-b` | works | |
| `block new --print` | works | a dactyl addition: prints the block's program and arguments as json and starts nothing |
| `block new --split`, `--ratio`, `--focus` | works | as `run` |
| `block new -s`, `-w`, `-H` | partial | same code as `split` |
| `block ls -s`, `-w`, `-A`, `-H`, `--local`, `--json`, `-q`, `--short` | works | |
| `block inspect -s`, `-w`, `--json` | works | |
| `block focus -s`, `-w` | works | |
| `block send`, `block send-key`, `block capture`, `block zoom`, `block swap` flags | partial | the same flags and states as the short forms |
| `block call -b` | works | `-s` and `-w` are accepted |
| `block rename -s`, `-w`, `block close -s`, `-w` | works | |
| `client ls -s`, `--json`, `-q`, `--short` | partial | |
| `client ls --all` | partial | adds attached connections, with ids that last until the core restarts and no label or program name. needs `viewer_list` |
| `client inspect --json` | partial | |

## automation

| rex | dactyl | state | notes |
| --- | --- | --- | --- |
| `rex events` | `events.subscribe`, translated | partial | json lines have rex's `type` and `payload` wrapping. there are: session, window and block created and closed, session and window label changes, client joined, connected, disconnected and left, and terminal events `child_exited`, `process_changed`, `pwd_changed`, `title_changed`, `size_changed`, `bell`, `desktop_notification`, `progress_report`, `clipboard_written`, and what a plugin's block emits with `self:emit`. that takes `-s SESSION` or `--all`, and is heard for blocks on this machine, from up to 0.25 s after a block opens. `clipboard_written` is printed with an empty payload, unlike rex, unless dactyl's own `--clipboard-text` is given. `program_status_changed`, `program_status_removed` and `program_resume_changed` are translated too. window focus events do not exist |
| `rex wait TARGET` | `events.subscribe`; a window or session is also checked every 5 s, or every 0.5 s with `-S MACHINE` | works | a block's exit status is returned; a block that already closed exits 3. a program that a signal killed gives 1, as rex's docs say for a status it cannot tell, also when a shell has already taken its place (needs a core newer than 0.1.0-beta.11) |
| `rex api` | none | works | prints the group's commands |
| `rex api call METHOD [ARGS]` | the lua runner, or the same call on dactyl-core | partial | rex's `session.*`, `block.*`, `client.*`, `hosts.*`, `server.config_reload`, `server.version`, `server.whoami` and terminal methods go through the lua runner, others are dactyl-core's. methods the lua api lacks are refused |
| `rex api list` | the lua runner's list, then `rpc.discover` | works | two tables: rex's methods that work here, then dactyl-core's |
| `rex api describe METHOD` | the same lists | partial | a rex method has `args_schema`, with a type for each field and no nested fields. no `output_schema` |
| `rex actions` | terminal methods, or `herdr-app commands` with `-C` | partial | init.lua actions, terminal methods and the methods of lua block types, with their arguments, or `herdr-app commands` with `-C`, under dactyl's names |

flags

| rex | state | notes |
| --- | --- | --- |
| `events -s`, `--all`, `--json` | works | within the event list above |
| `wait -s`, `--for`, `--json` | works | `--json` prints `{"exit_code":N}` for a block, with `error` when it is not zero |
| `wait -w` | works | looks for the block in that window only |
| `api call -s` | works | adds `session_id` to rex methods and refuses another one |
| `api list -q`, `--json` | works | |
| `api describe --json` | works | |
| `actions --json` | works | |

## server

| rex | dactyl | state | notes |
| --- | --- | --- | --- |
| `rex server` | none | works | prints the group's commands |
| `rex server run` | none | not possible yet | `dcore server` has start, stop, status and restart; no foreground mode and none of the listen, limit, tailscale or log flags |
| `rex server start` | `dcore server start` | partial | starts or leaves a running server. flags: `--env` and `--json` only |
| `rex server status` | `server.status` | works | `--json` has `address`, `pid`, `version`, `instance_id`, `name`, `uptime_ms`, `blocks`, `finished`, `sessions`, and the fields plugins read: `rex_version`, `api_revision`, `host_id`, `session_count`, `started_at`, `config`, `listeners` |
| `rex server device-policy` | none | not possible yet | dactyl-core has no device policy. flags `--check`, `--json` |
| `rex server logs` | `core.log` in the server's state folder | works | the throwaway server's log was empty, so the test wrote lines into it |
| `rex server tailscale on`, `off`, `logout`, `login`, `rename NAME`, `pair` | none | not possible yet | dactyl-core has no tailscale node. its own remote access is the `network.*` api, which is a different model |
| `rex server stop` | `server.stop` | works | `--if-idle` stops only without sessions, live terminals and attached clients, and says which it found |
| `rex server install`, `rex server uninstall` | none | not possible yet | dactyl-core's installer (`core/distribution/install.sh`) and its systemd units are not driven by a command. flags `--user`, `--json`, `--package`, `--label`, `--channel`, `--yes` |
| `rex config`, `rex config check [PATH]`, `rex config reload` | `dactyl-lua config check`, `config reload` | partial | `config check` is the lua runner's report, with `plugins`, `plugins_incomplete` and `diagnostics` in `--json`. `reload` has running blocks and plugins read the file again |
| `rex keymap` | the window's `keys.json` | partial | lists the window's bindings as `keys`, `action`, `args`, `mode`. `rex.bind` in the configuration file is listed too, with its file and line, and under a `BLOCK TYPE` column on a lua block's method. empty when no window has run. no layering, no `problems` |
| `rex login-server` | none | not possible yet | dactyl-core has no multi-account server |
| `rex hosts`, `rex hosts list` | `machine.list` and the hosts the bridge reaches | works | the `WAY` column and `way` in `--json` are dactyl's own: `dactyl-core`, `rex` or `ssh` |
| `rex hosts add LABEL ENDPOINT...` | `machine.add`, else `compat/rex-bridge` | partial | one `ssh://` endpoint; other endpoint kinds are refused. a machine without dactyl-core is reached through its rex server, else over plain ssh |
| `rex hosts edit LABEL` | `machine.rename` | partial | `--label` only |
| `rex hosts remove LABEL` | `machine.rm` | works | |
| `rex hosts check [LABEL...]` | `machine.connect` | partial | reports `reachable` or `not reachable from here`, not `down`. it redials the machine |
| `rex whoami` | `server.status` and this process | works | user, server address, and the session, window and block of the terminal it runs in. `--json` has the three ids at the top level too |

on a rex server (`-S HOST` or `REX_SERVER`, where the host has a rex server and no dactyl-core, or `-S ssh://[USER@]HOST`), through `compat/rex-bridge`

- carried out there: `new`, `ls`, `kill`, `session ls`, `inspect`, `rename`, `window ls`, `inspect`, `new`, `rename`, `close`, `block ls`, `rename`, `close`, `send`, `capture`, `wait` and `api call`, with their `--json`
- `forward` goes over ssh itself and needs no rex server
- every other command is refused, `send-key` among them: `rex: 'block zoom' is not supported on cabin, which has no dactyl-core and is reached through its Rex server`. it is never run on this computer instead
- `new` and `window new` refuse `--interactive` and `--host`
- a host reached over plain ssh has no server to ask, and exits 4

flags

| rex | state | notes |
| --- | --- | --- |
| `server start --env` | works | a new server gets the variable; a running one prints that it was not applied |
| `server start --json` | works | |
| `server start` every other flag | not possible yet | no listeners, limits, tailscale or log settings to pass on; the flag is rejected with status 2 |
| `server status --json` | works | |
| `server logs --follow`, `--state-dir`, `-n`, `--all` | works | |
| `server stop --if-idle` | works | see the command. the attached clients need `viewer_list` |
| `server stop --discard` | works | ends and deletes every terminal of this machine, then stops. exits 1 when no server is running |
| `server stop --state-dir` | not possible yet | dactyl-core has one state folder; rejected with status 2 |
| `keymap --json` | partial | |
| `keymap --request` | not possible yet | no server-side keymap to resolve against |
| `hosts --json`, `hosts list --json` | works | |
| `hosts add --icon` | partial | accepted, unused |
| `hosts edit --label` | works | |
| `hosts edit --endpoint`, `--icon` | not possible yet | dactyl-core cannot change a machine's address in place |
| `whoami --json` | works | |

## other

| rex | dactyl | state | notes |
| --- | --- | --- | --- |
| `rex completion bash`, `zsh`, `fish` | generated script | partial | completes commands, subcommands and flags, not targets |
| `rex completion powershell`, `nu` | generated script | partial | completes command and subcommand names |
| `rex terminfo status`, `setup`, `remove`, `show`, `host install`, `host forget`, `host ls` | none | not possible yet | dactyl-core ships no terminfo entry of its own to install or guard |
| `rex skill show` | this program's own guide | works | prints the guide in `SKILL.md` |
| `rex skill status` | this program's skill and hooks | works | the states rex's help lists. `--project`, `--json`. agents are claude, codex, opencode, pi and omp. codex, pi and omp share `~/.agents/skills` |
| `rex skill setup` | writes `skills/rex/SKILL.md` and a session start hook | partial | hooks for claude and codex only. `--agent`, `--project`, `--dry-run`, `--force`, `--session-naming`, `--json`. a file without this program's mark is left alone |
| `rex skill remove` | removes what setup wrote | works | only marked files and hooks. `--agent`, `--project`, `--dry-run`, `--json` |
| `rex microphone status`, `send FILE`, `install`, `access` | none | not possible yet | dactyl-core has no audio |
| `rex speaker status`, `record FILE` | none | not possible yet | dactyl-core has no audio |
| `rex version` | this program's version and `dcore --version` | works | prints the rex version whose calls are followed and `api: revision 69`. `--json` has `version`, `major`, `minor`, `patch`, `dcore_version`, `rex_version`, `api_revision`. `--version` does the same |
