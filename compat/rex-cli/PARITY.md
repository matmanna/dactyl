# rex cli parity

_every `rex` command and flag in rex's cli reference, and what `compat/rex-cli/rex` does with it_

- source: the cli reference, the cli page and the shell scripting page under https://www.superlogical.com/rex/docs, read 2026-12-20
- states
  - `works`: ran in `test.sh` against a throwaway dactyl-core and behaves as rex's docs describe
  - `partial`: ran, and differs in the way the note says
  - `not possible yet`: not built; the note says what is missing
- a command with no flag rows has no flags in rex's reference beyond the global ones
- "the window" is the dactyl window (herdr-app)
  - commands that go to it were checked against a stand-in that records what it is sent, never against a real window
  - those rows say `stand-in`
- "the lua runner" is `compat/rex-lua/dactyl-lua`, which is separate work; only the handoff to it was run here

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
| `--autostart` | dcore starts a missing server by itself | partial | `--autostart=false` refuses when the socket file is missing. the path comes from `DC_SOCKET`, `XDG_RUNTIME_DIR` and `DC_SESSION`; a socket set in `config.toml` is not seen |
| `-C, --client` | the window | partial | one client exists. `dactyl`, `app`, `window` or its id name it; any other value exits 3 |
| `--color` | none | partial | the value is checked; output is never colored |
| `-S, --server` | `DC_SOCKET`, or a machine name | partial | takes a socket path, a `unix://` path or a machine name. a machine name limits lists and new terminals to that machine (ran against a second throwaway core reached through a stand-in ssh). host:port and https addresses are not possible: dactyl-core has no such listener |
| `--timeout` | reply deadline | partial | default 10s. applies to short requests and calls to the window, not to send, send-key, kill, run or api call |
| `-v, --verbose` | notes on stderr | works | says what was sent to the window and which flags were not applied |
| `REX_BLOCK` | also falls back to `DC_TERMINAL_ID` | works | |
| `REX_SERVER` | same as `-S` | works | |
| `REX_SESSION` | default session | works | |
| `REX_CLIENT` | same as `-C` | partial | as `-C` |
| `REX_BIN_DIR` and the `PATH` entry | none | not possible yet | dactyl-core does not add a folder to the `PATH` of its terminals. `install.sh` links the command into `~/.local/bin` |
| `--json` | same | works | one line when piped, indented on a terminal |
| exit status 0, 1, 2, 3, 4 | same | works | |
| exit status 130 | same | partial | ran by sending TERM to a forward; ctrl+c itself was not run |
| targets: full id, label, position, id suffix | same | works | a bare terminal address such as `t7` also counts as a full id. only windows have positions |
| ambiguous target exits 3 and lists matches | same | works | short ids are printed without a leading ellipsis |
| `rex help`, `rex help <command>`, `--help` | same | works | own text |

## common commands

| rex | dactyl | state | notes |
| --- | --- | --- | --- |
| `rex new [LABEL] [-- COMMAND...]` | `terminal.run` with new space and tab ids | works | prints the session id. `--json` has `session_id`, `label`, `window_id`, `block_ids`. with the window open the name is also sent as `space.rename` (stand-in) |
| `rex ls` | `terminal.list` and the window's document | works | `--json` is `{"sessions":[{"session_id","label"}]}`. also ran read-only against the real server: ids, names and order matched `herdr-app ls` |
| `rex run [flags] -- COMMAND...` | `terminal.run` with a new tab id | partial | `--ratio` and `--focus` are not applied (see flags). with no session at all it starts one |
| `rex split [flags] [-- COMMAND...]` | `terminal.run` with the anchor's space and tab ids | partial | the new block joins the anchor's window; the window decides where it sits. `--json` has `anchor_block_id`, `block_ids`, `split_ids` (always empty) and no `revision` |
| `rex do (ACTION \| SCRIPT \| -e CODE) [KEY=VALUE...]` | `herdr-app do`, a terminal method, or the lua runner | partial | an action with a dot is a window command under dactyl's names, such as `pane.split` (stand-in). `dev.dactyl.terminal.<method>` calls a terminal method. a script, `-`, `-e` or a name without a dot is handed to the lua runner |
| `rex send [TEXT]` | raw bytes through an attach stream; `terminal.send` with `--submit` | works | |
| `rex send-key KEY...` | `terminal.keys` | partial | takes the key names `terminal.keys` accepts, such as enter, esc, tab, up, f5, a, with ctrl, alt and shift. `enter` and `ctrl+c` were run |
| `rex capture` | `terminal.read` | partial | text only, see flags |
| `rex kill SESSION...` | `terminal.kill` then `terminal.rm` on each terminal | works | every session is found before any is ended |
| `rex open URL\|FILE...` | `xdg-open` on the machine where rex runs | partial | ran with a stand-in opener. opens here, not on the window's machine. no localhost forward, no `-v` report. `rex-open` works when the program is linked under that name; `install.sh` does not make that link |
| `rex app [FOLDER]` | `clients/linux/setup/run-dactyl.sh`, or `tab.new` when the window is open | partial | starting the window was not run. with the window open, FOLDER is sent as `tab.new` (stand-in). `REX_APP` names another launcher |
| `rex cp [-r] SOURCE... DEST` | a local copy | partial | only when the server is this machine: `:path` is a path under your home. a host label before the colon and `-S machine` are refused. copies in place, not all-or-nothing |
| `rex forward` | none | works | prints the group's commands |
| `rex forward new (-L\|-R) ...` | a tcp relay inside the rex process | partial | only when the server is this machine, where `-L` and `-R` are the same thing. tcp ports and unix sockets both ran. no reconnect and no takeover of a killed forward's block |
| `rex forward open [flags] (URL \| [host:]port \| BLOCK)` | the same relay | partial | same limit. BLOCK finds the port with `ss` among the terminal's processes. opening the url was run with `--url-only` only |
| `rex forward share [flags] (URL \| [host:]port)` | the same relay | partial | same limit |
| `rex forward ssh-agent` | none | not possible yet | needs a per-terminal `SSH_AUTH_SOCK` owned by dactyl-core that can be pointed at another agent. flags `--agent`, `-s` |
| `rex forward ls` | state files under `~/.local/state/dactyl-rex/forwards` | partial | lists forwards this program started on this machine. states are `active` and `orphaned`; there is no `away` |
| `rex forward close [FORWARD...]` | removes the state file; the forward's process sees it and stops | works | |

flags

| rex | state | notes |
| --- | --- | --- |
| `new -H, --host` | works | ran against the stand-in machine |
| `new -c, --cwd` | works | default is the folder rex runs in |
| `new --keep-open` | works | the ended terminal stays listed and readable |
| `new --shell` | works | `sh`, `bash`, `zsh` and `fish` ran. `none` starts COMMAND directly. another shell name starts COMMAND directly |
| `new --interactive` | partial | adds `-i` to the shell; that the shell then read its startup files was not checked |
| `new --env` | works | `NAME=VALUE` and `NAME` |
| `new --window` | works | |
| `new --json` | works | |
| `ls --json`, `-q`, `--short` | works | |
| `run --split`, `--ratio` | partial | `--split` puts the block in the anchor's window; direction and ratio are checked, then not applied |
| `run -b, --block` | works | the anchor |
| `run -s`, `-w` | works | |
| `run -H`, `-c`, `--keep-open`, `--shell`, `--interactive`, `--env` | works | as for `new` |
| `run --label` | works | |
| `run --focus` | partial | accepted; the window keeps its own focus |
| `run --json` | works | `block_ids`, `window_id`, `session_id` |
| `run --wait` | works | prints the result, then exits with the program's status |
| `split` flags | partial | same flags and states as `run` |
| `do --args` | works | object, `@FILE` or `-` |
| `do -s`, `-b` | works | for terminal methods |
| `do --json` | works | prints what the window answered |
| `do --origin`, `-e`, `-a`, `--all`, `--for`, `--fail-fast` | partial | passed to the lua runner untouched; ignored for window commands |
| `send -b`, `--submit`, `-s`, `-w` | works | stdin without TEXT; `--submit` drops one trailing newline |
| `send-key -b`, `-s`, `-w` | works | |
| `send-key --action` | not possible yet | `terminal.keys` sends whole key presses; needs separate press, release and repeat |
| `send-key` physical keys such as `[Slash]` | not possible yet | `terminal.keys` takes key names only |
| `capture -b`, `-s`, `-w` | works | |
| `capture --format text` | works | output ends with a newline |
| `capture --format vt` | partial | the paint dactyl-core sends a new viewer, with history; not rex's byte format |
| `capture --format html` | not possible yet | dactyl-core has no styled export of a screen |
| `capture --trim` | works | |
| `capture --unwrap` | partial | accepted; `terminal.read` always joins wrapped lines, so output without the flag is unwrapped too |
| `cp -r, --recursive` | works | |
| `cp --progress` | partial | one line per file on stderr |
| `cp -s, --session` | partial | accepted, unused: no block is made |
| `forward new -L`, `-R` | partial | see the command |
| `forward new -s` | works | recorded with the forward |
| `forward open -b`, `-p`, `-s`, `--url-only` | works | |
| `forward share -b`, `-p`, `-s` | partial | `-p` and the default ran; `-b '*'` was not run |
| `forward ls -s`, `--json`, `-q`, `--short` | works | |
| `forward ls -A, --all` | partial | accepted; every forward is listed unless `-s` is given |
| `forward close --orphaned`, `--all` | works | |
| `forward close -s` | partial | accepted, unused |

## layout

| rex | dactyl | state | notes |
| --- | --- | --- | --- |
| `rex focus TARGET\|DIRECTION` | `pane.go`, `pane.focus`, `tab.select` | partial | stand-in. left, right, up, down, a block or a window. `next` and `prev` are refused: the window has no command for the next pane. `--wrap` is accepted and not applied |
| `rex zoom [BLOCK]` | `pane.zoom` | partial | stand-in. `--on` and `--off` read the zoom state from the window's `view.json` |
| `rex move [BLOCK] DIRECTION ANCHOR` | none | not possible yet | the window can swap panes but has no command that moves a pane beside another. flags `--ratio`, `-s`, `-w` |
| `rex swap BLOCK OTHER` | `pane.swap` | partial | stand-in. both blocks must be in one window |
| `rex resize [BLOCK]` | none | not possible yet | rex's reference lists no arguments to map. the window has `pane.resize` with a direction and pixels |

flags

| rex | state | notes |
| --- | --- | --- |
| `focus -s`, `-w` | partial | `-s` ran (stand-in); `-w` is accepted |
| `focus --wrap` | not possible yet | the window's `pane.go` does not wrap |
| `zoom -b`, `-s`, `-w`, `--on`, `--off` | partial | stand-in |
| `swap -s`, `-w` | partial | stand-in |

## resources

| rex | dactyl | state | notes |
| --- | --- | --- | --- |
| `rex session` | none | works | prints the group's commands, as for `window`, `block`, `client`, `forward`, `api`, `server` |
| `rex session new [LABEL] [-- COMMAND...]` | same as `rex new` | works | |
| `rex session ls` | same as `rex ls` | works | |
| `rex session inspect [SESSION]` | `terminal.list` | works | `--json` has the session, its windows and the clients; rex's reference gives no shape to match |
| `rex session rename [SESSION] LABEL` | `terminal.label`, and `space.rename` when the window shows the session | works | the label path ran; the window path is stand-in |
| `rex session move [SESSION] (--before S \| --after S \| --index N)` | `space.move` | partial | stand-in, `--index` only was run. refused for a session the window does not show: order lives in the window's document |
| `rex session kill SESSION...` | same as `rex kill` | works | |
| `rex window` | none | works | prints the group's commands |
| `rex window new [-s SESSION] [LABEL] [-- COMMAND...]` | `terminal.run` with a new tab id | works | prints the window id. `--focus` is accepted and not applied |
| `rex window ls` | `terminal.list` and the window's document | works | |
| `rex window inspect [WINDOW]` | same | works | |
| `rex window focus [WINDOW\|next\|prev]` | `tab.select`, `tab.next`, `tab.prev` | partial | stand-in. `--wrap` is accepted and not applied |
| `rex window move [WINDOW] (--before W \| --after W \| --index N \| --to SESSION)` | `tab.move` | partial | stand-in. `--to` is refused: the window has no command that moves a tab to another space |
| `rex window rename [WINDOW] LABEL` | `terminal.label`, and `tab.rename` when the window shows it | works | the label path ran; the window path is stand-in |
| `rex window close WINDOW...` | `terminal.kill` then `terminal.rm` | works | |
| `rex block` | none | works | prints the group's commands |
| `rex block new [flags] FLAVOR [OPTIONS]` | `terminal.run` | partial | `dev.dactyl.terminal.shell`, with options `argv`, `cwd`, `env`, and the lua block types of the configuration file. placed like `rex split` |
| `rex block ls` | `terminal.list` | works | |
| `rex block inspect [BLOCK]` | `terminal.list` | works | lists four methods: `process`, `write`, `format`, `ports` |
| `rex block focus [BLOCK]` | `pane.focus` | partial | stand-in |
| `rex block types` | fixed list, plus `dactyl-block types` | partial | the terminal and the lua block types of the configuration file |
| `rex block send [TEXT]` | same as `rex send` | works | |
| `rex block send-key KEY...` | same as `rex send-key` | partial | |
| `rex block capture` | same as `rex capture` | partial | |
| `rex block zoom [BLOCK]` | same as `rex zoom` | partial | stand-in |
| `rex block move [BLOCK] DIRECTION ANCHOR` | none | not possible yet | as `rex move` |
| `rex block swap BLOCK OTHER` | same as `rex swap` | partial | stand-in |
| `rex block stream BLOCK [DATA_REF]` | none | not possible yet | rex's reference does not describe it; dactyl-core has attach streams only |
| `rex block call METHOD [ARGS]` | `terminal.read`, attach, `/proc` | partial | four methods with their own result shapes: `process`, `write {data}`, `format {trim}`, `ports` |
| `rex block rename [BLOCK] LABEL` | `terminal.label` | works | the window's pane header is not renamed |
| `rex block close BLOCK...` | `terminal.kill` then `terminal.rm` | works | |
| `rex client` | none | works | prints the group's commands |
| `rex client ls` | `herdr-app status` | partial | lists the window when it is open. also ran read-only against the real window |
| `rex client inspect [CLIENT]` | `herdr-app commands` | partial | lists the window's commands as actions. also ran read-only against the real window |

flags

| rex | state | notes |
| --- | --- | --- |
| `session new` flags | works | as `new` |
| `session ls --json`, `-q`, `--short` | works | |
| `session inspect --json` | works | |
| `session move --index` | partial | stand-in |
| `session move --before`, `--after` | partial | same arithmetic as `window move`, which ran; not run for sessions |
| `window new -s`, `--json` | works | |
| `window new -H`, `-c`, `--keep-open`, `--shell`, `--interactive`, `--env` | partial | same code as `new`; not run through `window new` |
| `window new --focus` | partial | accepted, not applied |
| `window ls -s`, `-A`, `--json`, `-q`, `--short` | works | |
| `window inspect -s`, `--json` | works | |
| `window focus -s` | partial | stand-in |
| `window focus --wrap` | partial | accepted, not applied |
| `window move --index`, `--after`, `-s` | partial | stand-in |
| `window move --before` | partial | same code as `--after`; not run |
| `window move --to`, `--focus` | not possible yet | see the command |
| `window rename -s`, `window close -s` | works | |
| `block new --label`, `--json`, `-b` | works | |
| `block new --split`, `--ratio`, `--focus` | partial | as `run` |
| `block new -s`, `-w`, `-H` | partial | same code as `split`; not run through `block new` |
| `block ls -s`, `-w`, `-A`, `-H`, `--local`, `--json`, `-q`, `--short` | works | |
| `block inspect -s`, `-w`, `--json` | works | |
| `block focus -s`, `-w` | partial | stand-in |
| `block send`, `block send-key`, `block capture`, `block zoom`, `block swap` flags | partial | the same flags and states as the short forms |
| `block call -b` | works | `-s` and `-w` are accepted |
| `block rename -s`, `-w`, `block close -s`, `-w` | works | |
| `client ls -s`, `--json`, `-q`, `--short` | partial | stand-in |
| `client ls --all` | partial | accepted; command line clients are never listed |
| `client inspect --json` | partial | stand-in and the real window |

## automation

| rex | dactyl | state | notes |
| --- | --- | --- | --- |
| `rex events` | `events.subscribe`, translated | partial | json lines have rex's `type` and `payload` wrapping. seen in a run: `session_created`, `session_destroyed`, `window_created`, `window_closed`, `block_created`, `block_closed`, and terminal events `child_exited`, `process_changed`, `pwd_changed`. written but not seen in a run: `session_label_changed`, `title_changed`, `size_changed`, `program_status_changed`. not sent: client, view, bell, ports, clipboard and the rest. `creator_name` is `dev.dactyl.terminal` |
| `rex wait TARGET` | `events.subscribe` for a block, polling for a window or session | works | a block's exit status is returned; a block that already closed exits 3 |
| `rex api` | none | works | prints the group's commands |
| `rex api call METHOD [ARGS]` | the same call on dactyl-core | partial | methods are dactyl-core's (`terminal.list`, `server.status`, ...), not rex's (`session.view`, ...) |
| `rex api list` | `rpc.discover` | partial | dactyl-core's methods; one table |
| `rex api describe METHOD` | `rpc.discover` | partial | dactyl-core's methods |
| `rex actions` | terminal methods, or `herdr-app commands` with `-C` | partial | there are no init.lua actions in the list; the lua runner has its own `actions` |

flags

| rex | state | notes |
| --- | --- | --- |
| `events -s`, `--all`, `--json` | works | within the event list above |
| `wait -s`, `--for`, `--json` | works | `--json` prints `{"exit_code":N}` for a block, with `error` when it is not zero |
| `wait -w` | partial | accepted, unused |
| `api call -s` | partial | accepted, unused: dactyl-core's methods take no session |
| `api list -q`, `--json` | works | |
| `api describe --json` | works | |
| `actions --json` | works | |

## server

| rex | dactyl | state | notes |
| --- | --- | --- | --- |
| `rex server` | none | works | prints the group's commands |
| `rex server run` | none | not possible yet | `dcore server` has start, stop, status and restart; no foreground mode and none of the listen, limit, tailscale or log flags |
| `rex server start` | `dcore server start` | partial | starts or leaves a running server. flags: `--env` and `--json` only |
| `rex server status` | `server.status` | works | `--json` has `address`, `pid`, `version`, `instance_id`, `name`, `uptime_ms`, `blocks`, `finished`, `sessions`; rex's reference gives no shape to match |
| `rex server device-policy` | none | not possible yet | dactyl-core has no device policy. flags `--check`, `--json` |
| `rex server logs` | `core.log` in the server's state folder | works | the throwaway server's log was empty, so the test wrote lines into it |
| `rex server tailscale on`, `off`, `logout`, `login`, `rename NAME`, `pair` | none | not possible yet | dactyl-core has no tailscale node. its own remote access is the `network.*` api, which is a different model |
| `rex server stop` | `server.stop` | partial | `--if-idle` looks at live terminals only, not at other clients |
| `rex server install`, `rex server uninstall` | none | not possible yet | dactyl-core's installer (`core/distribution/install.sh`) and its systemd units are not driven by a command. flags `--user`, `--json`, `--package`, `--label`, `--channel`, `--yes` |
| `rex config`, `rex config check [PATH]`, `rex config reload` | none | not possible yet | dactyl-core reads `config.toml` and has no init.lua. the lua runner has its own `config check`, which this program does not call |
| `rex keymap` | the window's `keys.json` | partial | lists the window's bindings as `keys`, `action`, `args`, `mode`. no layering, no `problems` |
| `rex login-server` | none | not possible yet | dactyl-core has no multi-account server |
| `rex hosts`, `rex hosts list` | `machine.list` | works | ran with the stand-in machine and, read-only, against the real server |
| `rex hosts add LABEL ENDPOINT...` | `machine.add` | partial | one `ssh://` endpoint; other endpoint kinds are refused |
| `rex hosts edit LABEL` | `machine.rename` | partial | `--label` only |
| `rex hosts remove LABEL` | `machine.rm` | works | |
| `rex hosts check [LABEL...]` | none | not possible yet | dactyl-core's only probe, `machine.connect`, also redials the machine. the state from `machine.list` is in `rex hosts --json` |
| `rex whoami` | `server.status` and this process | works | user, server address, and the session, window and block of the terminal it runs in |

flags

| rex | state | notes |
| --- | --- | --- |
| `server start --env` | works | a new server gets the variable; a running one prints that it was not applied |
| `server start --json` | works | |
| `server start` every other flag | not possible yet | no listeners, limits, tailscale or log settings to pass on; the flag is rejected with status 2 |
| `server status --json` | works | |
| `server logs --follow`, `--state-dir`, `-n`, `--all` | works | |
| `server stop --if-idle` | partial | see the command |
| `server stop --discard`, `--state-dir` | not possible yet | no command deletes saved terminals; rejected with status 2 |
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
| `rex completion bash`, `zsh`, `fish` | generated script | partial | completes command and subcommand names, not flags or targets. each script was parsed by its shell, not tried at a prompt |
| `rex completion powershell`, `nu` | none | not possible yet | not written |
| `rex terminfo status`, `setup`, `remove`, `show`, `host install`, `host forget`, `host ls` | none | not possible yet | dactyl-core ships no terminfo entry of its own to install or guard |
| `rex skill show` | `dcore --skill` | partial | prints dactyl-core's guide for agents, which teaches `dcore`, not this command |
| `rex skill status`, `setup`, `remove` | none | not possible yet | no installer that puts a skill or hook into each agent. flags `--agent`, `--project`, `--dry-run`, `--force`, `--session-naming`, `--json` |
| `rex microphone status`, `send FILE`, `install`, `access` | none | not possible yet | dactyl-core has no audio |
| `rex speaker status`, `record FILE` | none | not possible yet | dactyl-core has no audio |
| `rex version` | this program's version and `dcore --version` | works | `--json` has `version`, `major`, `minor`, `patch`, `dcore_version` |
