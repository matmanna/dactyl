# rex lua api in dactyl

_every function, event and config point of rex's lua scripting, and what `dactyl-lua` does with it_

- source: rex's public docs, read 2026-12-20
  - https://www.superlogical.com/rex/docs/automate/lua-scripts
  - https://www.superlogical.com/rex/docs/automate/lua-events
  - https://www.superlogical.com/rex/docs/reference/lua
  - https://www.superlogical.com/rex/docs/reference/events
  - https://www.superlogical.com/rex/docs/customize/config
  - https://www.superlogical.com/rex/docs/customize/actions
  - https://www.superlogical.com/rex/docs/customize/keyboard-shortcuts
  - https://www.superlogical.com/rex/docs/reference/cli (the `rex do` entry)
  - https://www.superlogical.com/rex/docs/reference/api (the `session.*` and `block.*` entries)
  - https://www.superlogical.com/rex/docs/reference/mac-actions (action names)
- states
  - `works`: ran against a throwaway dactyl-core and behaved as rex's docs describe
  - `partial`: ran, with the difference named in the row
  - `not possible yet`: the row says what dactyl lacks
- rows that use `terminal.write`, screen control, read formats, resume records, viewers or `extra` events need a dactyl-core that lists them in `hello.features`; on an older core or herdr-core the call says so or keeps its old limits
- "window" in the mapping column means dactyl's desktop window (herdr-app). calls that go to it need `--window`. focus and zoom ran against a real window in `compat/rex-cli/window-test.py`, other window calls only against a stand-in
- `rex do` adds `--window` by itself when a window answers
- layouts are written to the dactyl-core document `herdr-app`, with or without a window. an open window applies them as they arrive

  - https://www.superlogical.com/rex/changelog (read 2026-12-22, for custom blocks; 2026-12-24 for `rex.time_left`, `rex.exec.login_path` and `rex.sleep` in actions)
  - `rex do` of Rex 1.1.0-preview.4, run here against a throwaway server (2026-12-24), where the pages are silent
  - block files of our own loaded in a throwaway Rex 1.1.0-preview.4 (2026-12-24), for [custom blocks](#custom-blocks)

## how the models line up

| rex | dactyl | note |
| --- | --- | --- |
| server | one dactyl-core | reached over its socket, or with `dcore connect` |
| session | a space: terminals that share a `herdr.space` label | as the command line. id is `session:<space id>` |
| window | a tab: terminals that share a `herdr.tab` label | id is `window:<tab id>` |
| block | a terminal | id is `block:<address>`, such as `block:t7`. a bare address is accepted |
| block label | the label `rex.label` | a terminal name also resolves |
| layout | the window's document `herdr-app` | splits, ratios and order. an open window applies edits |
| client | the window | only with `--window` |
| configuration file | `~/.config/dactyl/init.lua`, else `~/.config/rex/init.lua` | loaded on each `dactyl-lua` call, never by the server |

## running and loading

| rex | dactyl | state |
| --- | --- | --- |
| `rex do FILE.lua` | `dactyl-lua do FILE.lua` | works |
| `rex do -e CODE` | `dactyl-lua do -e CODE` | works |
| `rex do - < FILE` | `dactyl-lua do - < FILE` | works |
| `rex do ACTION` | `dactyl-lua do ACTION` | works |
| `rex do ACTION` with a dotted client action | `dactyl-lua do pane.split direction=right --window` | partial: the names in the [client](#client) table, the rest are refused. an argument the action does not take is refused too |
| `KEY=VALUE` arguments | typed by what the action declares, else by how they are written | works |
| `--args JSON`, `--args @FILE`, `--args -` | same | works |
| `-s SESSION` | the label or id of the session calls default to | works |
| `-b BLOCK` | address, terminal name or `rex.label` | works |
| `-b` default (the block the script runs in) | `DC_TERMINAL_ID` when its socket is this core's | works |
| `-C CLIENT`, `REX_CLIENT` | none | not possible yet: there is one window, `client:dactyl-window` |
| `--origin` | same | works |
| `-a, --action NAME` on a file | same | works |
| `--all` | events from every session | works |
| `--for DURATION` | same (`ms`, `s`, `m`, `h`) | works |
| `--fail-fast` | same | works |
| `--json` | same | works |
| a returned value is printed as json | same | works |
| an error prints `Error: ...` and exits 1 | same | works |
| lua 5.1 with the standard library | `luajit`, else `lua5.1`, else `lua` | works, apart from [safety](#safety): the test script passed on luajit 2.1, lua 5.1 and lua 5.4 |
| `io.popen` and `os.execute` raise | same | works |
| `require` loads files beside the script or config | same | works |
| config at `~/.config/rex/init.lua` | read when `~/.config/dactyl/init.lua` is absent | works |
| `REX_CONFIG` | read, after `DACTYL_LUA_CONFIG` | works |
| `rex config reload` | `rex config reload`, `dactyl-lua config reload [--json]` | partial: running blocks read the file again. prints a generation and diagnostics. the window takes changed key bindings within a few seconds |
| `rex config check [PATH]` | `dactyl-lua config check [PATH]` | partial: prints path, exists, bindings, removals, modes, actions, settings, hosts, plugins and each mistake. no resume rule count. `--json` prints counts, plugins and issues |
| `rex actions` | `dactyl-lua actions [--json]` | works |
| `rex keymap` | `dactyl-lua keymap [--json]` | partial: lists the file's bindings and the dactyl command each maps to. it does not ask the window |
| a script folder | `~/.config/dactyl/scripts`, run with `dactyl-lua run NAME` | works: a dactyl addition, rex takes paths only |

## safety

lua runs in its own process with limits. they catch accidents and careless scripts, not a hostile one. a script can still do whatever this api permits.

- unchanged: `io`, `os` (apart from `os.execute`), `require` of lua files, `debug` (apart from `debug.getregistry` and the upvalues of `load` and the other loaders)
- off: `package.loadlib`, c modules, `ffi`, `string.buffer`, `jit.util`, precompiled bytecode
- with `clean_env = on`, `os.getenv` does not see variables that look like secrets. `rex.exec` commands do
- a script that loops, floods calls or opens terminals without end is ended
- defaults, the full list and how to turn each off: [README](README.md#safety)

## checking a plugin

`compat/rex-lua/plugincheck.py [--json] FOLDER...` reads a plugin's lua without running it and prints:

- the calls dactyl lacks, and the ones this page marks partial
- the programs it runs
- the mac tools it needs with no other program beside them (`osascript`, `pbcopy`, `pbpaste`, `open`, `defaults`)

what dactyl has is read from the code. names that a plugin builds while it runs are not seen.

## script values

| rex | dactyl | state |
| --- | --- | --- |
| `rex.args` | same | works |
| `rex.session_id` | `session:<space id>`, from `-s`, the current block, `REX_SESSION`, the window or the first session | works |
| `rex.block_id` | from `-b`, else the terminal the script runs in | works |
| `rex.client_id` | `client:dactyl-window` with `--window`, else nil | partial: a fixed value |

## calling

| rex | dactyl | state |
| --- | --- | --- |
| `rex.session.<method>(args)` returns a table, or nil and a message | same | works |
| an unknown `rex.session` name raises with a suggestion | same | works |
| `session_id` is filled in | same | works |
| `rex.call(method, args)` | rex names below, plus every dactyl-core method (`terminal.list`, `doc.get`, ...) | partial: rex methods outside this page (other `server.*` and `client.*` names) raise as unknown |
| `rex.call("session.list")` | every space with terminals | works |
| `rex.call("session.create", ...)` | a space with one tab for each of `initial_windows` | partial: one with no window is listed for 10 minutes, waiting for `new_window`, and the window does not show it before that. `focus` as in `new_window` |
| `rex.call("session.move", ...)` | the order of spaces in the window's document | works |
| `rex.call("client.list")` | the window, the connections attached to terminals, and the scripts that have a label or answer requests, by `kinds` and `session_id` | partial: `principal`, `connection_state` and `info` (`kind`, `label`, `version`, `platform`) follow the fields plugins read. the window counts as attached to the session it shows |
| `rex.call("client.action", ...)` | an action of the configuration file, or a block's method, as `{ result }` | works: a window action is refused there, as in rex |
| `rex.call("client.perform", ...)` | a window action, as `{ performed_by }`, or one of a script that answers requests, as `{ performed_by, result }` | partial: `client_id` may be left out. `timeout_ms` counts only for a script |
| `rex.call("client.inspect", ...)` | the client and the actions it offers, with the arguments of each | partial: the result was put together from the fields plugins read |
| `rex.call("client.keymap")` | the configuration file's bindings, actions, modes and diagnostics. `actions` declares what this script answers | partial: the window's own keys are not in it |
| `rex.call("server.version")` | `rex_version`, `api_revision`, `api_min_revision`, `platform`, `dirty` | works: the version and revision are the rex release whose calls are followed, 1.1.0-preview.4 and 69 |
| `rex.call("server.status")` | dactyl-core's status, with `instance_id`, `host_id`, `session_count`, `started_at`, `config`, `listeners` | works |
| `rex.call("server.config_reload")` | as `rex config reload`, returns `generation` and `diagnostics` | works |
| `rex.call("hosts.list")` | `machine.list`, as `{ hosts }` | partial: `id`, `label`, `endpoints`, and dactyl's `state` and `way`: `dactyl-core`, `rex` or `ssh`, how terminals there are had |
| `rex.call("hosts.put", { host })`, `rex.call("hosts.remove", { id })` | `machine.add` and `machine.rm` | partial: one `ssh://` endpoint. dactyl-core on that machine is used when it is there, else its rex server, else plain ssh; nothing is installed or started there. a socket path in the endpoint is used for a rex server when it is not the usual one. a host cannot be changed in place |
| `rex.call("server.whoami")` | the user of this process | partial: `principal` has `display`, `transport` and `uid`, `account` is that user's name |
| `rex.call("block.close", ...)` | `terminal.kill` then `terminal.rm` | works |
| `rex.call("block.event", ...)` | `paste` and `key` events. a key takes rex's names (`key_h`, `digit_1`, `arrow_up`) with `mods` and `text`. a paste is not submitted: with bracketed paste off its final line ends are dropped, and text with more lines or control keys gives `paste_refused` | partial: a `release` does nothing. no `mouse`, `wheel`, `focus` |
| `rex.call("block.method", ...)` | the terminal methods below | works |
| `rex.block.call(creator, method, args)` | same | works |
| `rex.block()` | the current block, raises when there is none | works |
| `rex.block(target)` | address, name or `rex.label`. nil and a message for none or several | works |
| `rex.block(target, creator)` | calls fail unless creator is `com.superlogical.terminal` | works |
| `b:method(args)`, `b:call(name, args)` | same | works |
| `b:close()` | `terminal.kill` then `terminal.rm` | works |
| `b:event(ev)` | as `block.event` | partial: same limits |
| `b.id`, `b.session_id` | same | works |
| calling a handle method with a dot raises | same | works |
| a handle in place of a block id | same | works |
| `rex.layout.block{ flavor, options }` | builds the table | works |
| `rex.layout.horizontal`, `rex.layout.vertical` | build the table | works |
| flavor `com.superlogical.terminal.shell` | a dactyl-core terminal | works |
| any other flavor | a block type the configuration file declares opens in a terminal running `dactyl-block`, others are refused with `not_found` | partial: see custom blocks. `initial_input` is not sent to one |
| option `command` | a list of strings, run through a login shell. a plain string is refused. the program gets `REX_BLOCK`, as does every terminal dactyl-core starts | works |
| option `shell` | `sh`, `bash`, `zsh`, `fish` or a path. `none` starts `command` itself | works |
| option `cwd` | same. default is where `dactyl-lua` runs | works |
| option `initial_input` | typed once the terminal starts; a line ending in return is pasted and submitted | works |
| option `exit = { on_completion = false }` | the pane stays with the program's last screen, marked `Finished` or `Exited 4`, until it is closed. `format` still reads it | partial: a program ended by a signal exits with 128 and the signal's number. on another host the pane goes, and only `format` still reads the terminal |
| `host` beside `flavor` | the terminal runs on that machine, by the host's id or label, and stays in this session. the block has `host` and `availability`, and keeps its place while the machine is out of reach | partial: terminals only. with dactyl-core there, a terminal of that core. with a rex server there, a terminal of that server, shown through `compat/rex-bridge`: `env`, `cwd`, `command`, `shell` and `initial_input` are passed on, `exit` is not. with neither, a plain ssh connection that says so, whose programs end with it |
| option `size = { columns, rows }` | the size it starts with | works |
| option `env` | passed to the terminal | works: a dactyl addition |

## session methods

| rex | dactyl | state |
| --- | --- | --- |
| `view` | session id, label, revision, `active_window_id`, windows with `focused_block_id`, `zoomed_block_id`, `block_ids`, `blocks`, a tiled layer that holds the layout tree and the floating layers over it | partial: the active window, focus and zoom are the window's, and without `--window` the first of each is given. a floating block is not given as the focused one. revision counts only what this run saw |
| `list_blocks` | every terminal, `placed` or `detached`. a plugin's block has its own `creator_name` and `flavor` | works |
| `list_clients` | as `client.list` | partial: same limits |
| `describe_block` | label, placement, window, and `block` with the same fields. `api.methods` is keyed by name. a lua block has `api.keys` and `api.events` too | partial: a terminal block has an `input_schema` for `format`, `blob_read`, `write` and `input` only |
| `new_window` | starts the layout's terminals and draws them as a new tab. in a session the window is not showing, only `focus = true` switches to it | works |
| `new_split` | starts terminals beside a block or a split and draws them | works |
| `new_block` | a terminal with no window label | works |
| `new_layer`, `close_layer`, `float_block`, `resize_layer`, `set_layer_state`, `raise_layer`, `lower_layer` | a floating pane over the tab, with a bar to minimize or close it | works, apart from: the last block of a window cannot be floated, dragging the pane does not change `bounds`, and a layer closes with its tab only while a window is open |
| `close_window` | ends and removes every terminal of the window | works |
| `move_block` | moves the block in the window's document | works |
| `swap_blocks` | swaps the two in the window's document | works |
| `detach_block` | removes the block from the layout and keeps it running | works |
| `zoom_block` | window `pane.zoom`, by block or window, with `zoom` | works |
| `resize_pane` | sets the two blocks' shares in the window's document | works |
| `move_window` | reorders the tab in the window's document | works |
| `focus_block` | window `pane.focus` | works |
| `focus_window` | window `tab.select` | works |
| `focus_direction` | window `pane.go`, or the neighbor in the layout with `wrap` | works |
| `focus_next_pane`, `focus_previous_pane` | window `pane.focus` in layout order, with `wrap` | works |
| `focus_next_window`, `focus_previous_window` | window `tab.select` in the session's order, with `wrap` | works |
| `set_label` | the label `rex.session` and the space's name | works |
| `set_window_label` | the label `rex.window.label` and the tab's name | works |
| `set_block_label` | the label `rex.label`, returns `revision` | works |
| `own_block` | checks the block and `mode` (`take` or `request`), and answers `block_id` with no owner | partial: a block's size follows the pane that shows it, so there are no owners to change |
| `transfer_window` | moves the tab with its floating layers to the other session, before `before_window_id` when given. returns `revision` | partial: with `focus` the window shows it there, which needs `--window` |
| `disown_block` | does nothing, as no block has an owner | works |
| `attach`, `detach` | the script hears that session's events, or stops hearing them. `attach` returns `client_id` and `view` | works |
| `attach_all`, `bootstrap` | the script hears every session, and lists them. `event_scope` is `all`, or `session` for events of no block | partial: the results were put together from the fields plugins read |
| `help` | the method names | partial: names only |

## terminal methods

| rex | dactyl | state |
| --- | --- | --- |
| `format` | `terminal.read`, as `{ content, format }`, with `format` (`text`, `html`, `vt`), `trim` and `unwrap`. `max_bytes` gives the first part with `id`, `total` and `eof`, and `blob_read` the rest | partial: `area` is not read as a range. with `area` the screen, without it the screen and 2000 lines of history |
| `process` | `{ child, foreground, ancestors }`, each with `pid`, `name`, `argv0`, `path`, `cwd`, `user`, `user_id` | partial: `argv` is dactyl's addition. on another machine only what dactyl-core knows, and no `ancestors` |
| `pwd` | the foreground program's folder | partial: a plain path |
| `title` | same | works |
| `size` | `columns` and `rows` | partial: no pixel sizes |
| `write` | `terminal.write`: the bytes as given. a line ending in return is pasted and submitted (`terminal.send`) | works |
| `input` | `terminal.write`: text, paste and key parts, keys with `action` | works |
| `program_status` | the reported status as `{ records }`, with `id`, `state`, `app`, `effective_app`, `progress`, `updated_at` and `owner.pid` | partial: `owner` is the foreground program when the report was seen |
| `program_resume_records` | `terminal.resume_records`, as `{ records }` | partial: field names are dactyl-core's (`command`, `cwd`, `withheld`). a command that looks like it holds a secret is withheld |
| `reset`, `clear`, `resize`, `set_theme` | `terminal.reset`, `terminal.clear`, `terminal.resize`, `terminal.set_theme` | partial: `resize` is refused while a viewer sets the size. `set_theme` sets foreground, background and cursor only |
| `modes` | `terminal.modes` | partial: returns `alt_screen` and the set DEC modes |
| `input_mode` | `canonical`, `echo` and `signals`, read from the terminal's device | works: refused with `not_supported` on another machine |
| `list_dir` | the folders under `path`, with `prefix`, `limit` and `files`. `~` and paths from the program's folder are read. returns `path`, `home`, `status` (`ok`, `missing`, `not_dir`, `denied`), `entries` and `truncated` | partial: refused with `not_supported` on another machine. at most 2000 entries |
| `ports` | the tcp ports that the terminal's programs listen on, from `ss` (`lsof` on a mac): `status`, `ports` (`port`, `address`, `protocol`, `first_seen_at`, `pid`) and `processes` | partial: `first_seen_at` is when this script first saw it. for a terminal of another machine `status` is `unsupported` |
| `blob_read` | the rest of a `format` or of a long selection, by `id`, `offset` and `max_bytes` | partial: kept in the script that asked, and lost when it ends |
| `clipboard_read` | the text of a `clipboard_written` event, by its `id`, `offset` and `max_bytes` | partial: only copies this script heard while it listened for that event. it never reads the system's clipboard |
| `upload_begin`, `download_begin` | none | not possible yet: dactyl-core has `terminal.put` and `file.read` with another shape. both are reachable through `rex.call` |

## client

| rex | dactyl | state |
| --- | --- | --- |
| `rex.client.queue(name, args)` | a window action. in an action it waits until `run` returns, and is dropped when `run` fails. in a script it runs at once | partial: needs `--window`, and raises without it. rex's docs do not say how it reports a queued action that fails: here the action fails. one the window does not have is skipped with a warning |
| `rex.client.perform{ action, args }` | same actions, at once. a name with no dot runs that action of `init.lua` and gives `{ result }` | partial: needs `--window` |
| `session.select` | `session_id`, with `window_id` for one of its windows. dactyl also takes `index` | works |
| `client.url.open` | an http address goes where a ctrl-clicked link goes, to a browser block or the system's browser. others go to `xdg-open` | works |
| `pane.resize` | moves the divider on that side by `amount` percent of the split, 5 when left out. a key bound without an `amount` moves it by the window's own step | partial: rex's docs do not name the unit |
| `pane.balance` | panes side by side in the tab get the same width, and panes on top of each other the same height | partial: rex's docs name the action and do not say how it counts nested splits. a stack next to a pane counts as one |
| `client.palette.toggle` | opens dactyl's command palette, and closes it when it is open | works |
| an argument an action does not take, or of another type | `bad_request`, and nothing happens | works |
| errors | `nil` and a message that starts with the code and ends in `(status=400 code=bad_request)` | partial: the ending was taken from what plugins look for. the texts are dactyl's |
| action names | `client.tab.*` (new, close, rename, next, previous, goto, move, move.backward, move.forward), `pane.split*`, `pane.focus*` (`focus_next` and `focus_previous` too), `pane.go_to_directory`, `pane.balance`, `pane.move*`, `pane.zoom`, `pane.close`, `pane.resize`, `pane.rename`, `pane.paste`, `pane.copy`, `pane.select_all`, `pane.send_key`, `client.scroll.*`, `client.find.open`, `client.font.*`, `client.palette.toggle`, `client.settings`, `client.theme.change`, `client.update.check`, `client.url.open`, `client.window.close`, `client.window.fullscreen.toggle`, `session.new`, `session.new.on_host`, `session.next`, `session.previous`, `session.select`, `session.rename`, `session.close` | partial: `session.*` actions act on the window's spaces |
| `client.close`, `client.navigate.back`, `client.navigate.forward`, `client.notice.dismiss`, `client.diagnostics`, `client.key_hints.show`, `client.host.switch`, `client.host.connect`, `client.host.disconnect`, `client.block.reveal`, `client.mode.enter`, `client.mode.exit`, `client.mode.exit_all`, `pane.float`, `pane.minimize_floating`, `pane.copy_mode.enter`, `session.undo_close`, `session.switch` | the matching dactyl command | partial: the mapping is tested, not every command from lua. `session.switch` opens the palette. the window shows every host's sessions, so `client.host.connect` only dials again (at once, for a host the bridge or plain ssh reaches) and `client.host.disconnect` does nothing |
| every other client action (`client.setting.*`, the other `pane.copy_mode.*`, ...) | none | not possible yet: the window has no matching command. of those plugins name: `client.prompt.*`, `client.find.next` and `previous`, the rest of `pane.copy_mode.*`, `client.window.new`, `pane.move_to_tab` |
| `rex.client.set_label`, `undo_close` and other client methods | other scripts see the label in `client.list`. at most 64 bytes, no control characters | works |
| `rex.client.reply{ call_id, result, error }` | answers a `client_perform_requested` event. `client.perform` with that script's `client_id` gets the result, or an error with the code `not_supported`, `refused` or `internal` | works: 10 seconds to answer unless `timeout_ms` says otherwise, 30 at most. one request at a time, 16 wait |
| `client.config.reload` | what `dactyl-lua config reload` does | works |
| `client.sidebar.toggle`, `client.tab.unread`, `pane.go_to`, `pane.insert_path`, `pane.minimize_all_floating` | the window's own commands of that kind. `pane.minimize_all_floating` shows them again when all are minimized | partial: `client.tab.unread` takes no arguments |
| `pane.move_to_new_tab` | the pane with focus, or the script's block, gets a tab after its own | works: `conflict` when it is alone in its tab |
| `pane.new_floating` | a floating shell in the folder of the pane with focus | works |
| `client.tab.move_to_next_session`, `client.tab.move_to_previous_session` | the shown tab goes to the session after or before, and the window with it | works: `refused` at the last and the first |
| `rex.client.undo_close` and other client methods | none. the action `session.undo_close` reopens the last closed one | not possible yet: the window has no such calls |

## actions and keys

| rex | dactyl | state |
| --- | --- | --- |
| `rex.action{ name, title, run, description, category, keywords, args, repeats }` | kept per load | works |
| argument types and the `?` suffix | checked before `run` | works |
| `args` as a json schema | checked before `run`: `type`, `enum`, `minimum`, `maximum`, `required`, `properties`, `additionalProperties` and `items` | partial: other keywords are not checked |
| `ctx.session_id`, `ctx.block_id`, `ctx.origin` | same | works |
| `ctx.client_id`, `ctx.server` | `client_id` is `client:dactyl-window` with `--window` | partial |
| an action's result is printed, nil and true print nothing | same | works |
| a duplicate name warns, the later one wins | same | works |
| `rex.invoke(name, args)` in the config | same, 16 deep at most | works |
| `rex.invoke` from a script reaches config actions | the config file is loaded on first need | works |
| the 30 second limit on an action, waits included | `do NAME`, and a key bound to an action. the run ends with `Error: timeout: action NAME ran longer than 30 s` and its commands get `SIGTERM`. `--action` on a file and scripts have no limit | works |
| actions in the command palette | the `dactyl-scripts` mod lists them and runs `dactyl-lua do` | partial: the mod passed `herdr-app check` and ran in a window with a test `init.lua`: listing, filtering, running and failing actions |
| `rex.bind(key, action, args)` | the window puts it in its `keys.json`, sequences included, and the palette shows the action with its key | works. a key the window already uses stays with the window until you choose otherwise in Settings > Keyboard, and a bare letter is not taken. `[KeyX]` follows the keyboard layout |
| `rex.bind(key, fn)` | runs with `ctx.origin = "key"`, `ev.keybinding` and `ev.prefix`. a function that does not return true passes the key to the older function on it, and then to the terminal | partial: a sequence is not sent on. stopped after 5 seconds, waits included |
| `rex.unbind(key, target)`, `rex.unbind{ mode }`, `rex.unbind(binding)` | change this load's list, and the default keys of [lua blocks](#custom-blocks) | partial: client defaults are not touched |
| `rex.mode(name, options)` | `client.mode.enter` shows a bar that reads the mode's keys, escape leaves | partial: `exclusive` and `once` work, each press goes through the bar |
| `rex.bindings(filter)`, `rex.modes()` | same | works |
| `repeats` | recorded. a held key runs its action again as soon as the last run has ended | partial: also for an action without `repeats` |
| binding to a client action | mapped as in the client table | partial: one argument is carried into the fragment |
| a key bound to `pane.close`, `client.tab.close`, `session.close` or `client.window.close` | asks first when dactyl's own shortcut would, by the settings under closing | works. `rex.client.perform` and `rex.client.queue` close without asking |
| a key bound to a `client.`, `pane.` or `session.` action dactyl does not have | does nothing. `config check`, `config reload` and `client.keymap` give a warning with the key, the action and the line, and the window shows one notice | works |
| `rex.time_left()` in an action | seconds left, `math.huge` where nothing limits the run | works |
| `rex.sleep` in an action | pauses the action, the wait counts toward its limit | works |

the limits are checked between calls to dactyl-core, so one call that blocks in the host (such as `rex.exec.session` with a longer `timeout`) ends late. `DACTYL_LUA_ACTION_LIMIT` and `DACTYL_LUA_KEY_LIMIT` change them, in seconds.

## custom ui

| rex | dactyl | state |
| --- | --- | --- |
| `rex.ui.input` in a script | nil and `unsupported` | works |
| `rex.ui.pick` in a script | nil and `unsupported` | works |
| `rex.ui.input`, `rex.ui.pick` in an action | a popup like the palette's, with rex's options, results and reasons | works. it asks in the window on this computer, `no_client` when there is none |

## custom blocks

rex calls this experimental and has not documented it. its changelog for server 1.1.0-preview.2 to preview.4 gives names and a few behaviours, and no signatures. the shapes marked "as preview.4" were seen on 2026-12-24 by loading block files of our own in rex 1.1.0-preview.4 on this laptop. `dactyl-block` runs a block as a program in a dactyl terminal.

blocks of public rex plugins were read to learn the shapes they use. the one of [rex-pack](https://github.com/boundsj/rex-pack) ran unchanged in a sandbox on 2026-12-28: it drew, answered a call and took a key. the others were not run. rows marked "from notes" follow what other people wrote down about preview.4 ([beads.rex](https://github.com/majorgreys/beads.rex), [clutch.rex](https://github.com/kevinswiber/clutch.rex), [joshblack/dotfiles](https://github.com/joshblack/dotfiles)), and were not compared with rex here. blocks of the same shapes, written for dactyl, run in [tests/rex_blocks.py](tests/rex_blocks.py).

states in this section:

- `supported`: what rex's changelog says, or what preview.4 did, is done here, and it ran
- `partial`: ran, with the difference named in the row
- `signature not confirmed`: the name is rex's, the arguments and results are dactyl's own. expect to change a block written for rex
- `a dactyl addition`: rex preview.4 does not have it
- `missing`: not there

[examples/reading.lua](examples/reading.lua) and [examples/notes.lua](examples/notes.lua) ran unchanged in dactyl and in preview.4.

| rex | dactyl | state |
| --- | --- | --- |
| `rex.block_type` | `name`, `title`, `description`, `draw`, `create`, `key`, `close`, `methods`, `keys`, `on`, `events`, `options`, as preview.4. a `-` in a name is accepted | partial: a name needs two labels, rex wants three. preview.4 loads one plugin per creator, dactyl has no such limit |
| the table `rex.block_type` returns | add to it: `function T:draw(frame)`, `function T.keys:down()`, `T.keys.j = T.keys.down`, `function T.on:mouse(ev)`, `T.methods.x = { ... }`. it is read once its file has run, and its methods are fixed then. a function of your own on it can be called on `self` | supported, from notes. the call on `self` is a guess |
| `repeats = { keys }` on a block type | accepted. a terminal repeats every held key | partial |
| `setup`, `start`, `open`, `load`, `restore`, `resume`, `drop`, `accepts_drops`, `icon` | ignored with a warning, as rex does | supported, from notes |
| `options` | the shorthand or a json schema. shown as `options_schema` in `block types --json` and `block_creator.list`, checked by `rex block new` | partial: dactyl also gives `default` values in `self.options`, preview.4 did not |
| `events = { name = fields }` | `self:emit` takes only a declared name and checks its fields. a block that declares none may emit any | partial: preview.4 refuses every name that is not declared |
| `init(self, options)`, `on_key(self, key)`, `events = { name = fn }` | dactyl's earlier names, still run. `on_key` sees a key first and returns true to keep it | a dactyl addition |
| `create(self)`, `close(self)` | when the block starts and ends | supported |
| `key(self, ev)` | keys no method or `keys` entry has. `ev.key`, and `ev.text` for a typed character | supported |
| `ev.key` is the typed character | `?` and `Y`. a key entry written `shift+/` is ignored with a warning | supported |
| `draw(self, frame)` | prints into the frame, as preview.4. what it returns is not used once it printed | supported |
| `frame.width`, `frame.height` | the block's size | supported |
| `frame:print(x, y, ...)` | from column `x` and row `y`, both from 1. strings, numbers, spans, or a style then the text it styles. returns the next column | supported |
| `rex.tui.style{ ... }`, `style(text)` | `bold`, `dim`, `italic`, `underline`, `reverse`, `strikethrough`, `fg`, `bg`, `underline = "curly"`, and `link`, an address written as OSC 8. `{ light, dark }` follows the terminal's background, dark until it answers | supported |
| `frame:row(i)` | one row as a frame of its own | supported |
| `frame:fill(style)` | fills the frame | supported |
| `frame:cut_top(n)`, `cut_bottom`, `cut_left`, `cut_right` | two frames, the upper or left one first. each draws inside its own edges | supported, from notes |
| `frame:print_right(y, ...)` | as `print`, ending at the right edge | supported, from notes |
| `frame:apply(style)` | adds a style to what is in the frame | supported, from notes |
| `frame:list{ items, row, columns, selected, selected_style, last }` | from the top of the frame, scrolled to the selected item. an item, or what `row(item, i)` gives, is a string, a number, a span, or a table of cells. a cell is one of those or a list of spans. the selected row keeps its cells' own styles, with the selected style on top | supported |
| `columns` | a width, `"auto"`, or `{ width, min_width, max_width, align }`, where `{}` is `"auto"`. one blank column stands between two, as in a screenshot of a rex plugin. with a column that has no width of its own, `row` is called for every item of a list of up to 500, to measure it. otherwise only for the rows in view | partial: how rex measures `"auto"`, and what it does with a row that is too wide, is not known. here the widest cell counts, and the widest column without a width of its own gives way first |
| what `frame:list` returns | `move(selected, n)`, `at(x, y)`, `scroll(n)`, `top`, `height`, `selected`. given back as `last` it keeps its place. after `scroll` the list stays there until another item is selected | supported, from notes. that `scroll` holds until then is a guess |
| `frame:hints{ { key, label }, ... }` | on the frame's first row, a dim dot between hints. returns an object whose `at(x, y)` gives the key of the hint at a cell of the block, or nil | supported, `at` from notes |
| `rex.tui.field{ text }`, `frame:field(field)` | `text`, `insert`, `key(ev)`. one line that scrolls sideways, with the cursor drawn as a reversed cell. the editing keys preview.4 took | supported |
| `rex.tui.text_view{ text, wrap, line_numbers }`, `frame:text_view(view)` | `text`, `wrap`, `line_numbers`, `line_count`, `scroll(n)`, `key(ev)`. wraps at spaces and scrolls with the keys preview.4 took. the numbers are dim, on the right of their column, once for a line that wraps | supported. how the numbers look in rex is not known |
| a block that returns widgets | `draw` returns `rex.tui.list`, `text`, `input`, `hints` | a dactyl addition |
| none | `rex.tui.list{ count, row, selected }`, a virtual list: `row(i)` returns item `i` and is called during `draw`, only for the rows in view | a dactyl addition |
| `rex.tui` images | none. notes say preview.4 has no `rex.tui.image` | missing |
| `self.state` | a table saved as json about two seconds after it changes, and on exit | supported |
| `self.cache`, `self.id`, `self.options` | a table that is not saved, the block's id and its options | supported |
| `self:close`, `self:every`, `self:after`, `self:set_title`, `self:redraw` | timer functions are given `self`, timers have `stop()`. every callback is followed by a draw of its block, and `self:redraw` draws one of the plugin's other blocks at once | supported |
| `self:emit(name, fields)` | heard by `rex.on`, `rex.wait`, `rex events -s` and `rex events --all` as a `block_event`, see [events](#events), and by `dactyl-block events`. nothing keeps an event that no one hears | supported |
| `self:copy(text)` | written to the terminal as OSC 52 | supported |
| block methods | a function `(self, args, caller)`, or `{ run, title, description, category, keywords, args, repeats, keys }`. returns a result, or nil and a message | partial: `caller` has only `client_id`, and that only when the call came with one. rex's has `principal` too |
| method `args` | the shorthand or a json schema, checked before the method runs. extra arguments pass. a key runs the method with its own `args` or none, unchecked | partial: the error text is dactyl's, and `enum`, `minimum`, `maximum`, `required`, `type` and `items` are the keywords checked |
| method `keys` | one key, or a list of keys and `{ key, args, title }`. needs a `title`. sequences are ignored with a warning. `shift+g` is `G`, `escape` is `esc`, `page_up` is `pageup` | supported |
| block `keys` | `{ ["ctrl+r"] = function }`. a method's key wins | supported |
| block `keys` naming a method | `{ x = "remove" }` | a dactyl addition |
| `self:input{ title, text }` | a prompt on the bottom row, with `text` already in it. returns the text, or nil on `esc` or `ctrl+c`. works from `create`, `key`, `keys`, methods and timers, not from `draw`. a paste loses its newlines and tabs | supported |
| `rex.exec`, `rex.sleep`, server calls and `self:input` pause inside `pcall` and metamethods | same | supported |
| while a callback waits | keys, calls and timers queue and run after it, so two questions are asked in order. the block is drawn and resized during `rex.sleep`, `rex.exec` and `self:input` | partial: outside a plugin it is drawn once, before the call, during a server call or `rex.exec.session` |
| `rex.bind`, `rex.unbind` on `flavor.method` | read from your `init.lua` when a block starts, and again when the file changes | partial: there are no clients with their own keys. see [window keys](#window-keys) |
| `rex keymap` BLOCK TYPE column | `rex keymap` adds your bindings on block methods under that column | supported |
| default keys in `rex block types --json` and `block_creator.list` | `keys` on each lua block type, and `api.keys` and `api.methods` on its creator. also in `rex block inspect` and `session.describe_block` | supported |
| `on.mouse`, `on.paste`, `on.focus`, `on.resize` | with the fields preview.4 sent. without `on.paste`, a block with `on_key` gets a paste as keys. one of more than 1 MiB is left out whole, and the block says so | partial: the direction of `dy` for the wheel was not compared |
| other `on = { name = fn }` | from `dactyl-block send` or the script events below (of those, only `block_created` was run in a block) | a dactyl addition |
| `rex block call -b BLOCK METHOD [ARGS]` | reaches the lua block in that terminal and prints the result as json. exit 1 for an unknown method, bad arguments, a raised error or `--timeout` (10s), 2 for arguments that are not an object, 3 for no such block. also `block.method` | partial: error messages are dactyl's. `--json` is accepted and changes nothing, preview.4 refuses it |
| `rex block types` | lists the types in the configuration file | supported |
| `rex block new FLAVOR` | dactyl's `rex` opens one of them, with `OPTIONS` as `self.options` | supported |
| `rex.after`, `rex.every` in a block | the plugin's own timers, against the block's `self:after` and `self:every`. they run one at a time: while one waits in `rex.sleep`, `rex.exec` or a process's `wait`, the others are held, and the block's keys, calls, timers, command output and drawing go on | supported, from notes |
| `rex.on(name, fn)` in a plugin's module or a block's own file | called with `(ctx, ev)`, in the same queue. once for each event, however many blocks the plugin has open | supported, only `block_created` was run |
| `rex.fs.list`, `stat`, `read`, `write` | the same names. `list` and `stat` give `kind` (`file`, `directory`, `link`, `other`) and dactyl's older `type`. `stat` follows a link unless `follow = false`. `read` stops at 1 MiB | signature not confirmed |
| `rex.fs.exists`, `realpath`, `home_dir` | the same names | signature not confirmed |
| `rex.fs.script_dir()` | the configuration file's folder, nil in a script given to `rex do` | signature not confirmed |
| `rex.fs` is not usable in `draw` | same, but for `home_dir`, which reads nothing | supported |
| the 250 ms limit on `rex.fs` | none | missing |
| `rex.fs.mkdir(path, { exclusive })` | creates parents. `exclusive` refuses an existing folder | signature not confirmed |
| `rex.fs.remove(path, { recursive })` | a link is removed, never followed. a folder with contents needs `recursive`. true when nothing was there | signature not confirmed |
| `rex.fs.symlink(target, path)` | the order `ln -s` takes. never replaces | signature not confirmed |
| `rex.plugin` | [block plugins](#block-plugins-experimental) | partial: the declaration follows rex. a `command` plugin speaks dactyl's contract or [rex's](#rex-plugins-experimental), and blocks with the ui `terminal` draw |
| `rex.plugin.restart(name)` | `server.plugin_restart`. takes a name or `{ name = ... }` | partial: the argument's shape is not confirmed |
| `rex.session.open_items{ items, index, direction }` | opens files in the block type `open.handlers` names, else one that claims them, see [files](STREAM.md#files) | partial: returns `block_ids` and `not_opened`, dactyl's own |
| `rex config reload` keeps a plugin's blocks | changed plugins and lua blocks restart in their panes | works |
| `rex.profile.start`, `rex.profile.stop` | samples the lua lines on cpu time, returns the documented table | works |
| `rex.json.array` | marks a table so that an empty one encodes as `[]` | works, [as observed](#rexjson) |
| `rex.json.null`, `rex.json.decode(text, { keep_null })` | as named in rex's changelog | works, [as observed](#rexjson) |
| `rex.text` | `width`, `pad(text, width)`, `truncate(text, width, ellipsis)`, `truncate_left`, `wrap(text, width)`. widths are in cells, and a joined emoji is two | supported, from notes |
| `rex.time` | `now()`, `monotonic()`, `format(seconds)` to RFC 3339 in UTC, `parse(text)`. the last two return nil and a message for a bad value | supported, from notes |
| `rex.lock(name)` | a handle with `release()`, or nil and `busy`. in a block it holds for all blocks of the plugin, in a script only for the script | supported, from notes |
| `rex.settings` in a plugin | the entry's `settings`, or an empty table | supported, from notes |
| pictures, drag and drop | none | missing |

### window keys

the dactyl window takes the keys it binds (`clients/linux/keys.json`) before the program in a pane sees them, and its bindings cannot be limited to panes that run a block. a block does not get:

- `ctrl+shift+` and `ctrl+alt+` combinations the window binds, and `ctrl+,`
- `shift+pageup`, `shift+pagedown`, `ctrl+shift+home` and `ctrl+shift+end`, which scroll the terminal
- `shift+f10` and the menu key

the example blocks bind none of these. this list is read from `keys.json` and was not pressed in the window.

## block plugins (experimental)

rex publishes no plugin protocol. "from" says where a behaviour comes from: rex's docs (read 2026-12-24), rex 1.1.0-preview.4 run as a throwaway on this laptop, or dactyl.

| what | in dactyl | from |
| --- | --- | --- |
| fields | `name`, `command` or `module`, `env`, `settings`, `enabled`. an entry with any other field or a mistake is left out with a warning | rex preview.4 |
| `name` | lowercase letters, digits, `.` `-` `_`, up to 64. the first use of a name wins | rex preview.4 |
| `command` | a list: the program's absolute path, then arguments. no `PATH` search, no `~` | rex preview.4 |
| `module` | a lua file beside the configuration file, or in a folder that was on `package.path` when `rex.plugin` was called. its `rex.block_type` calls are the plugin's blocks | beside the file: rex preview.4. `package.path`: plugin managers written for rex rely on it |
| `rex.settings` | a `module` plugin's `settings`, `{}` without any. there while the module loads and in its running blocks | plugins written for rex read it |
| `flavors` | for `command` only: names, or `{ flavor, title, description, options_schema }`. without it, `dactyl.plugin.<name>`. rex leaves out an entry that has it | dactyl |
| `probe` | for `command` only. `false`: the program is not started before one of its blocks opens, see [the probe](#the-probe). rex leaves out an entry that has it | dactyl |
| creators | a flavor is its creator's name plus one label (`example.demo.clock`) | rex preview.4 |
| listing | `rex block types`, `rex api call block_creator.list` with `plugin` and `availability` | docs, rex preview.4 |
| availability | `plugin_crashed`, `plugin_failed` (gave up), `plugin_disabled`. creating then fails with `block_unavailable` | docs, rex preview.4 |
| back-off | 1, 2, 4, 8 and 16 seconds, then it gives up | rex preview.4 |
| `server.status` | `plugins` with `name`, `availability`, `restarts`, `last_error`, `creators` | rex preview.4 |
| restart | `rex.plugin.restart("x")` or `rex api call server.plugin_restart '{"name":"x"}'`. errors `plugin_not_found`, `plugin_disabled` | docs, rex preview.4 |
| events | `plugins_changed`, `block_creators_changed`, with `generation`. scripts and `rex events` hear them | docs. the `plugins_changed` payload is dactyl's |

dactyl's own contract for a `command` program:

- each block is one run of the program in the block's terminal. it draws with terminal output and reads keys from its terminal
- environment, besides `env` from the entry:

  | variable | value |
  | --- | --- |
  | `DACTYL_PLUGIN` | the entry's name |
  | `DACTYL_BLOCK_FLAVOR` | the flavor asked for |
  | `DACTYL_BLOCK_ID` | `block:<address>` |
  | `DACTYL_SESSION_ID` | `session:<space id>` |
  | `DACTYL_BLOCK_OPTIONS` | the block's options, as json |
  | `DACTYL_PLUGIN_SETTINGS` | the entry's `settings`, as json |
  | `DACTYL_BLOCK_STATE` | a file path the block may save to. it stays the same when the program is restarted |

- an argument that is exactly `{flavor}`, `{id}`, `{session}` or `{options}` is replaced by that value
- the window names the block's pane and tab by the flavor's title, with the block icon, as soon as the pane shows. a name you give the pane wins
- the window reads the block list again within a few seconds of a plugin changing state. if a plugin stopped before that, the `did not open` toast restarts it and opens the block when clicked
- exit status 0, `ctrl+c` and closing the pane end the block. any other exit is a crash
- a restart sends `SIGTERM` to the program's process group, then `SIGKILL` 2 seconds later
- the crash count is shared by the plugin's blocks, and cleared after a run of 60 seconds or a restart
- a plugin program is not sandboxed: it has your full permissions

where it differs from rex:

- a `command` program written for dactyl's contract does not run on rex: rex starts it once for the server, with no terminal, and expects [its protocol](#rex-plugins-experimental)
- a `module` file is the form both read, as far as its `rex.block_type` code runs on both (see [custom blocks](#custom-blocks))
- a `command` program for dactyl's contract is started once for each block. rex starts one per plugin, and dactyl does so for a program that speaks [rex's protocol](#rex-plugins-experimental). a `module` plugin has [one lua state](#one-lua-state-for-each-plugin), as in rex
- a `module` file that `init.lua` also loads with `require`, and that tells the two apart with `if not rex.block_type`, takes the plugin's branch both times: `rex.block_type` is in the configuration file here too. declare it with `rex.plugin{ module = ... }` yourself
- there is no server process here: each block, or a rex plugin's process, watches the files itself. a plugin with no open block restarts nothing
- a removed or disabled plugin's blocks keep their panes and say so. dactyl has no `plugin_removed` state
- a disabled `module` plugin's flavors are not listed
- a `module` plugin gets `settings` as `rex.settings`, and `env` through `os.getenv` and in the commands it runs
- a mistake in one `module` plugin stops only that plugin's blocks

### rex plugins (experimental)

a `command` program that speaks rex's own protocol runs unchanged: its blocks draw, take keys and the mouse, resize, answer calls and come back after a restart.

- [STREAM.md](STREAM.md) has the protocol as dactyl speaks it, and what is missing
- only blocks with the ui `terminal` can be shown. any other kind is refused with its name
- it is tested with our own stand-ins. no public plugin was run

#### the probe

how dactyl finds out which contract a program speaks:

- an enabled `command` entry without `flavors` is started once without a terminal and sent `hello`. if it answers `welcome` within 5 s it is a rex plugin, else it keeps `dactyl.plugin.<name>`. it is then stopped
- this happens the first time dactyl needs the plugins: listing block types, `rex server status`, `rex config reload`, or opening or reloading a plugin or lua block. so the program runs before you open its block, and that command can take up to 5 s longer per plugin, plus up to 1 s to stop it
- the answer is kept until the entry or program changes, the plugin is restarted, or you log out

to turn it off:

| in `init.lua` | effect |
| --- | --- |
| `probe = false` in a `rex.plugin` entry | that program is not probed |
| `rex.set("dactyl.plugin_probe", false)` | no program is probed, unless its entry has `probe = true` |
| `flavors` in an entry | that program is not probed, whatever `probe` says. rex has no `flavors` |

- a program that is not probed is taken for dactyl's contract: it is listed under its `flavors`, or as `dactyl.plugin.<name>`, and first runs when a block opens
- a rex plugin needs the probe, because only its `welcome` names its blocks. without it the program is run in a terminal and gets no `hello`
- rex leaves out an entry with `probe` or `flavors`. for a file rex reads too, use `rex.set`. what rex says to a setting of this name was not checked

## one lua state for each plugin

the open blocks of a `module` plugin run in one lua process, with the module's variables, timers and `rex.on` functions. that rex does the same is read from public plugins that depend on it ([rex-top](https://github.com/anubop/rex-top) and [rexamp](https://github.com/DEADBA5E/rexamp) keep a table of their blocks, and run one worker for all of them), not from its docs. tested in [tests/plugin_state.py](tests/plugin_state.py).

- it starts with the plugin's first block and ends with the last one. variables are gone then, `self.state` is saved
- only `init.lua` and the plugin's own module are loaded in it, so another plugin's module cannot stop it
- waiting
  - callbacks of one block run one at a time, and so do the plugin's own (`rex.after`, `rex.every`, `rex.on`). a callback that waits (`rex.sleep`, `rex.exec`, a server call, `self:input`) holds only its own queue
  - lua that computes without waiting holds all blocks of the plugin, a slow `draw` included. after 3 seconds the others show `NAME is not answering`, and `ctrl+c` closes the block it is pressed in
- drawing: a block is drawn after its own callbacks. the plugin's other blocks are drawn again at most ten times a second, or at once with `self:redraw()`. a drawing that is the same is not sent
- mistakes: one in a block's callback is shown in that block, one in the plugin's own callback in all its blocks
- a process that dies, is ended by a [limit](README.md#safety), or hangs in a block you close with `ctrl+c` while others are open counts as a crash. the blocks keep their last drawing, say why, and start again after the back-off with their `self.state`. after the last try, `r` tries again and `q` closes
- a block's `self:every` and `self:after` timers, the commands its callbacks started and the locks they took end with the block. those of the plugin's own callbacks stay until the last block closes
- `self.id` is the block's id (`block:t7`) in a dactyl-core terminal, and what `--id` says elsewhere
- `rex.exec` runs with the environment and folder of the block that called it. `os.getenv` and `io.open` see those of the first block, apart from `PWD`, `DC_TERMINAL_ID`, `DC_TERMINAL_SOCKET`, `REX_BLOCK` and `REX_SESSION`
- the [limits](README.md#safety), and the 1024 timers, are for the plugin and not for each block
- block types in `init.lua` or a file of their own, outside `rex.plugin`, have a process for each block and share nothing. rex has no plugin name for these, and here they work as before

## reload

- `rex config reload` (or `dactyl config reload`): a plugin block restarts when its entry, program or a file named in `command` changed. a lua block restarts when a file it was loaded from changed. others keep running
  - rex's docs say a new version of a program waits for a restart. dactyl restarts it on reload
- files are also watched: saving `init.lua`, or a `.lua` file a lua block was loaded with (`dofile`, `require`, the block's own file), does the same without a command. program files are not watched
  - `rex.set("dactyl.watch", false)` turns watching off
  - rex's docs describe no file watching
- a lua block keeps its id, options and `self.state`, and `init` runs again. all blocks of a plugin start again together. connections to `dactyl-block events` end
- a file with an error keeps the old version running, and the block shows the error

## lua additions

what rex's lua has on top of 5.1. `ext.lua` adds what `luajit` and `lua5.1` lack and leaves native functions alone.

| rex | dactyl | state |
| --- | --- | --- |
| `bit` | luajit's own, `ext.lua`'s under 5.1 | works |
| `utf8` | `char`, `charpattern`, `codes`, `codepoint`, `len`, `offset`. surrogates pass, nothing above U+10FFFF does, no `lax` | works |
| `string.pack`, `string.unpack`, `string.packsize` | the 5.3 formats. integers past 2^53 raise on unpack | works |
| `table.move`, `table.pack`, `table.unpack` | as 5.3. `table.move` calls metamethods, luajit's own does not | works |
| `buffer`, with `buffer.pack` and `buffer.unpack` | a userdata, offsets from 0, at most 1 GiB | works |
| `__mode` weak tables | the interpreter's own | works |

- `tests/ext/` checks these under `luajit` and `lua5.1`, and compares `string.pack`, `utf8` and `table.move` with `lua5.4` when it is installed
- the same inputs gave the same values in Rex 1.1.0-preview.4's `rex do`. error messages differ in wording
- under the `lua` 5.4 fallback `buffer` is a table, and `utf8` and `string.pack` are 5.4's

## events

`rex.on` and `rex.wait` hear dactyl-core's `events.subscribe` stream, translated.

- bell, notification, progress, clipboard, resume, client and OSC 7 events are asked for only once a `rex.on` or `rex.wait` names them, and are heard from then on

| rex | dactyl | state |
| --- | --- | --- |
| `rex.on(event, fn)` with `ctx` and `ev` | same | works |
| `rex.on` after load raises | same | works |
| `rex.on` in the config warns | same | works |
| api calls in a handler default to the event's session | same | works |
| a handler error is printed and the script goes on | same | works |
| `rex.wait(event, filter, timeout)` | same. table and function filters, handles in tables | works |
| `rex.wait` and events that came before the call | an unhandled event stays queued, so a wait also sees one that arrived just before it | partial: rex's docs do not say which it does |
| `rex.sleep`, `rex.stop` | same | works |
| `ev.type`, `ev.session_id`, `ev.payload`, `ev.block_id`, `ev.creator_name`, `ev.name` | same | works |
| long and short names (`terminal.x`, `com.superlogical.terminal.x`), `block_event` | same | works |
| `CREATOR.EVENT`, what a plugin's block emits, as `com.example.todo.changed` | the same fields, also at the top of `ev` as for a terminal's events. `creator_name` is the block type's name without its last part. for blocks of `rex.block_type` and of a `command` plugin | partial: a name without its creator is not taken. a block is heard from up to 0.25 s after it opens, so what it emits while it opens can be missed. blocks on another machine are heard only by scripts there |
| which blocks a script hears | those of its own session, or of the one `-s` names. with `--all`, every session's. a plugin's module hears the sessions its blocks are open in, and a block type's `on` its own | works |
| `window_created`, `window_closed` | the first and last terminal of a tab | works |
| `window_label_changed` | a change of the window's label | works |
| `active_window_changed` | the tab the window shows in a session, read from its saved state | partial: needs `--window` |
| `block_created` | core `created` | works |
| `block_availability_changed` | `machine.list`, read every 2 s, and what the bridge or plain ssh reports, for each block of a host that was lost or came back | partial: `availability` has `state` only |
| `block_closed` | core `removed`. reason `exit`, `request`, or `session` when its session was destroyed from here | partial: a finished terminal kept with `on_completion = false` closes only when removed |
| `block_owner_changed` | none | not possible yet: no block owners |
| `session_label_changed` | a change of `rex.session` | works |
| `session_view_changed` | after created, removed and label changes | partial: `revision` counts from the script's start |
| `client_connected`, `client_disconnected`, `client_connection_changed` | a viewer attaching to or detaching from a terminal | partial: `client_id` only, no principal. no `client_connection_changed` |
| `creator_changed` | none, see `block_creators_changed` under [block plugins](#block-plugins-experimental) | not possible yet |
| `terminal.child_exited` | core `finished`, or the `rex.ended` label of a terminal kept with `on_completion = false`, with `exit_code` and `error` | works |
| `terminal.pwd_changed` | the foreground program's folder, and core `pwd` (OSC 7) | partial: fires on a program change, and on each OSC 7 report a shell sends. `pwd` is a `file://` url |
| `terminal.title_changed` | core `title`, with `owner` | works |
| `terminal.process_changed` | core `foreground`, with the fields of `process` and a `generation` | partial: `generation` counts from the script's start |
| `terminal.size_changed` | core `size`, as `columns` and `rows` | partial: translated, never seen in a test. no pixel sizes or `owner` |
| `terminal.program_status_changed` | core `status`: `id`, `record` and `reason` for each record that changed | partial: `reason` is always `report` |
| `terminal.bell` | core `bell` | works |
| `terminal.ports_changed` | the result of `ports` when it changed, looked at every 2 seconds | works: only while a handler names it, and for terminals of this machine |
| `terminal.selection_copied` | text selected in the window, once the selection has rested for about 0.4 s. more than 256 KiB comes as an `id` for `blob_read` | partial: needs `--window` and a handler that names it. a selection made with the keyboard counts too. the text is in a file of the window's folder for about 2 s |
| `terminal.url_clicked` | none | not possible yet: links are opened in the window, which sends no events |
| `terminal.clipboard_written` | the program's OSC 52 write, as `text`, with an `id` for `clipboard_read` | partial: reported only to a script whose `rex.on` or `rex.wait` names this event; `block_event` alone does not get it |
| `terminal.desktop_notification`, `terminal.progress_report` | core `notification` and `progress` | works |
| `terminal.program_status_removed`, `terminal.program_resume_changed` | core `status_removed` and `resume` | partial: translated, never seen in a lua test |
| `session_created`, `session_destroyed` | the first and last terminal of a space | works |
| `client_joined`, `client_left`, `client_changed` | a connection's first attach and last detach. a script that has a label or answers requests, when it starts, changes its label and ends | partial: `info` has no program name for a connection, and `client_changed` comes only for scripts |
| `keymap_changed`, `hosts_changed`, `tailscale_status_changed` | looked at every 0.5 and 2 seconds, while a handler names it | works: `hash`, and `generation` for the keymap |
| `client_perform_requested`, `client_performed` | another script asked this one with `client.perform`, and how it ended | works: `call_id`, `action`, `args`, `origin`, `requester` |
| `tailscale_status_changed` | none | not possible yet: dactyl has no tailscale status |
| stop when the session is destroyed | stops with status 1 when dactyl-core goes away | partial: prints an error and exits 1. the pages read do not give rex's exit status for this case |
| any core event by its own name | `dactyl.created`, `dactyl.finished`, `dactyl.lost`, ... with the core's fields | works: a dactyl addition, `dactyl.finished` ran |

## timers, commands, json, log

| rex | dactyl | state |
| --- | --- | --- |
| `rex.after(seconds, fn)`, `rex.every(seconds, fn)` | same, `ctx.origin = "timer"` | works |
| `t:cancel()`, `t:active()` | same | works |
| missed ticks are dropped | same. a waiting event goes before the next timer, so a timer that is always due does not keep handlers from running | works |
| 1,024 timers at most, then status 1 | same | works |
| `rex.exec(argv, opts)` | a local process | works |
| `rex.exec.login_path()` | `PATH` as `$SHELL -l` gives it, nil and a message after 5 seconds | works |
| `cwd`, `env` with `false`, `clear_env`, `stdin`, `timeout`, `stdout = false` | same | works |
| `text = false` | ignored | not possible yet: linux only, nothing to convert |
| result `code`, `signal`, `stdout`, `stderr`, `timed_out`, `ok` | same. a command that exits in time but leaves a process holding its output also times out | works |
| `rex.exec.start(argv, opts)` | same | works |
| `stdout`, `stderr` as functions | called while the script waits or sleeps | works |
| `h:wait(seconds)`, `h:write`, `h:close_stdin`, `h:kill(signal)`, `h:running()`, `h.pid` | same | works |
| commands end with the work that started them | `SIGTERM` at the end of the top level, a handler or a timer | works |
| `detach = true` | left running after the script ends, also when it still prints | works |
| `rex.exec.session(argv, opts)` | dactyl-core `machine.exec` on the core's machine | partial: no terminal, so the program sees a pipe. `output` is stdout then stderr |
| `cwd`, `block`, `timeout` (default 10) | same | works |
| `env`, `max_bytes`, `interactive` | `env` and `max_bytes` applied | partial: `interactive` is ignored, and `env` cannot remove a variable |
| `PAGER` and `GIT_PAGER` set to `cat` | same | works |
| `rex.json.encode(value, opts)`, `rex.json.decode(text)` | same | works, [as observed](#rexjson) |
| `rex.log(level, message)` | a line on stderr. nothing while the configuration file loads | works |

## rex.json

compared with rex 1.1.0-preview.4, run as a throwaway on this laptop: `tests/json.lua` printed the same lines in both, apart from the wording of errors. 300,000 made up numbers and 150,000 made up texts gave the same result in both too (a one off run, not in the tests).

- failures
  - `encode` and `decode` return nil and a message. `json.array` raises
  - rex's `decode` message is the same for every bad text. dactyl's says what is wrong, and often where
- numbers
  - written with the fewest digits that read back as the same number. `1e-7` and `1e+21` are where exponents start, and `-0` keeps its sign
  - nan and infinity are not encoded. `1e400` reads as infinity
  - on the lua 5.4 and 5.5 fallback, a whole number outside 2^53 that fits 64 bits reads as an integer and is written back digit for digit (dactyl only, rex has no integer type)
- strings
  - bytes that are not utf-8 become U+FFFD, one a byte, both ways. a binary string does not survive `encode` then `decode` (the host already replaced such bytes before this)
  - `<`, `>`, `&`, U+2028 and U+2029 are written as `\u` escapes
- tables
  - keys are sorted. number keys are written as text, and a string key of the same text wins
  - `indent` is two spaces for any true value
- `decode` accepts RFC 8259 and nothing more: no byte order mark, no comments, no trailing text
- both stop at 10,000 nested tables
- speed, on one laptop under luajit
  - `bench/lua/programs/json.lua` (whole numbers and short ascii strings) was no slower
  - in a one off run, encoding fractions that need 16 or 17 digits took about 5 times as long as before, and strings outside ascii about twice as long

## hosts, servers, settings

| rex | dactyl | state |
| --- | --- | --- |
| `rex.host{ ... }` | recorded and counted by `config check` | not possible yet: machines are added with `dcore machine add`, and this runner never changes them |
| `rex.servers()` | names from `machine.list` | works |
| `rex.server(label)` | `call`, `session` and `block` on a machine dactyl-core knows, over its connection. raises for an unknown label. no session or block id is filled in | partial: `client.*`, `hosts.*` and `server.config_reload` answer `not_supported`. `rex.session.list` of this server lists the spaces on other machines too |
| `rex.set(key, value)` | checked, recorded, counted. `open.handlers.*` picks the block for [a file type](STREAM.md#files). `resume.trust.*` is printed by `dactyl-lua resume-rules` as rules for dactyl-core's `config.toml` | partial: dactyl-core reads resume rules from that file only, so they apply once you have added them. `config check` says how many. a rule with `run`, `dir` or `except`, or with `rex.match.under`, is printed as a comment |
| `rex.match.uuid`, `id`, `name`, `any`, `under(dir)` | build matcher tables | partial: all but `under` become `*` in a printed rule, which allows any word |
