# keybinds

_rex's default shortcuts, and the dactyl linux binding for each one that herdr-app can run_

written 2026-12-18, updated 2026-12-20. 71 of rex's 80 default shortcuts are bound in `clients/linux/keys.json` plus herdr-app's own defaults: 47 do the same thing, 24 do something close. the other 9 need something herdr-app does not have.

- before 2026-12-20: 35 bound (22 same, 13 close). the earlier text said 34 because "toggle toolbar layout" had a second row marked none
- 2026-12-20 added 25: the 24 that needed a dactyl mod command, and dismiss notice
- 2026-12-20 added 11, built as dactyl mods and app home files: full screen, diagnostics, close window, install update, relaunch when idle, undo close, mark as unread, float pane, minimize floating, minimize all floating, quick look. close window, install update and relaunch when idle open a confirm dialog first
- key sequences and key modes: `dactyl-leader` reads `dactyl/sequences.json` from the app home with rex's `ctrl+b>c` notation. no sequence is bound by default

## sources and limits

- rex docs, read 2026-12-18
  - `reference/mac-actions.md` under https://www.superlogical.com/rex/docs/ : every action in rex for mac with its default shortcut. 238 actions, 80 with a default shortcut. this is the source for the "rex (mac)" column
  - `customize/keyboard-shortcuts.md`: key syntax, `rex.bind`, how bindings are resolved
  - `customize/key-sequences.md` and `customize/key-modes.md` were downloaded and not used here
  - the docs index is https://www.superlogical.com/rex/docs/llms.txt
- rex docs have no linux or windows shortcut list. rex for windows is in alpha (docs index) and has no actions page
- rex-rune `docs/shortcuts.md` (https://github.com/shuv1337/rex-rune), read 2026-12-18: the defaults of that unofficial linux client and how it moved rex's mac shortcuts to linux. this is the source for the "rex-rune (linux)" column. it is one project's choice, not rex's
- herdr-app: the keys section of the mod guide (`AGENTS.md` in the app home), `herdr-app commands` (81 commands), and the `keys.json` in the demo home, which held herdr-app's defaults plus the palette binding
- limits
  - no rex client was run. the mac column is what the docs say
  - rex's "send key" row lists five keys (`cmd+backspace`, `cmd+left`, `cmd+right`, `alt+left`, `alt+right`) and not what each one sends, so it is not mapped
  - no key was pressed in the demo window. every bound command was checked with `herdr-app commands`; the mod-backed ones from 2026-12-18 were run with `herdr-app do`
  - the 2026-12-20 commands were not run in a window at all. their logic runs in node against stubs (`node clients/linux/tools/test-keys.mjs`), and every changed mod passes `herdr-app check`
  - nothing in the fetched pages or the repository addressed instructions to an agent

## translation rules

- a linux binding that rex-rune documents wins, unless it is a plain `ctrl+letter` (see conflicts)
- a rex shortcut with no `cmd` in it is used as written (`ctrl+tab`, `ctrl+shift+up`)
- otherwise
  - `cmd+x` -> `ctrl-shift-x`
  - `alt+cmd+x` -> `ctrl-alt-x` (rex-rune does this for pane focus)
  - `alt+shift+cmd+x` -> `ctrl-alt-shift-x`
  - `shift+cmd+x` has no fixed rule, because `ctrl-shift-x` is usually taken by `cmd+x`. each case is decided in the table
  - `ctrl+cmd+x` -> `ctrl-shift-x` (insert path)
  - when `cmd+x` and `shift+cmd+x` both exist and rex-rune gave `ctrl-shift-x` to the shifted one, the plain one moves to `ctrl-alt-x` (go to anything, best fit)
- plain `ctrl+letter`, `alt+letter` and function keys are never taken from the terminal by a dactyl binding
- no `super` or `cmd` bindings: niri owns them
- `ctrl-shift-c` and `ctrl-shift-v` stay copy and paste
- a rex action with two shortcuts gets one binding. the second mac shortcut is dropped unless herdr-app already had a key for it
- `ctrl-alt` chords are used for 29 bindings. emacs users lose `C-M-d`, `C-M-w`, `C-M-n`, `C-M-p`, `C-M-f`, `C-M-c` and `C-M-arrows` in terminals inside dactyl
- `ctrl-shift-left` and `ctrl-shift-right` are taken from terminal programs for split left and right. programs that select by word with those keys lose them inside dactyl

## status words

- same: bound, and the command does what rex's action does
- close: bound, with the difference stated
- unbound: a command exists, and the key was left out on purpose
- none: herdr-app has no command for it, and the row names what is missing

"default" in the binding column means herdr-app already shipped that key. everything else is added by `clients/linux/keys.json`.

## the table

### window and app

| action | rex (mac) | rex-rune (linux) | dactyl (linux) | herdr-app command | status |
|---|---|---|---|---|---|
| new window | `shift+cmd+n` | not found | - | - | none. herdr-app refuses a second window on the same app home ("another Herdr is serving"), so a mod cannot start one. needs a `window.new` command |
| close window | `shift+cmd+w` | not found | `ctrl-alt-shift-w` | `dactyl-topbar.close_window` | same. opens a confirm dialog (`dactyl-confirm`), then runs `window.close`, which quits on linux. terminals keep running |
| toggle full screen | `ctrl+cmd+f` | none on linux | `ctrl-alt-shift-f` | `dactyl-topbar.fullscreen` | close. herdr-app has no command, so the mod asks the window manager: `niri msg action fullscreen-window` with niri, `hyprctl dispatch fullscreen` with Hyprland, `swaymsg fullscreen toggle` with sway, else `wmctrl -r :ACTIVE: -b toggle,fullscreen` |
| close (pane, else tab, else window) | `cmd+w` | `ctrl+shift+w` | `ctrl-shift-w` (default) | `tab.close` | close. closes the whole tab; `ctrl-shift-x` closes one pane |
| command palette | `shift+cmd+p` | `ctrl+shift+p` | `ctrl-shift-p` | `mod.open dactyl-palette` | same |
| settings | `cmd+,` | `ctrl+,` | `ctrl-,` (default) | `app.settings` | same |
| rex diagnostics | `shift+cmd+,` | not found | `ctrl-shift-,` | `dactyl-topbar.diagnostics` | close. a dialog (`dactyl-diagnostics`) with errors, `herdr-app status`, versions, dactyl-core machines and the last 30 log lines. rex's page does not say what its view holds |
| install update | `shift+cmd+u` | not found | `ctrl-alt-shift-u` | `dactyl-topbar.install_update` | same. confirm dialog, then `app.update`. with an update available but not downloaded it runs `app.download_update` instead |
| relaunch when idle | `alt+shift+cmd+u` | not found | `ctrl-alt-shift-r` | `dactyl-topbar.relaunch_idle` | close. confirm dialog, then the top bar waits until no agent has been working for two checks 2 seconds apart and runs `app.update`. rex waits until its windows are out of sight. a second press cancels |
| dismiss notice | `shift+cmd+.` | not found | `ctrl-alt-.` | `dactyl-toast.dismiss` | same. closes the notifications on screen. `ctrl-shift-.` is toggle activity |

### session (herdr: space)

| action | rex (mac) | rex-rune (linux) | dactyl (linux) | herdr-app command | status |
|---|---|---|---|---|---|
| new session | `cmd+n` | `ctrl+shift+n` | `ctrl-shift-n` (default) | `space.new` | same |
| new session on host | `alt+cmd+n` | not found | `ctrl-alt-n` | `dactyl-topbar.host` | same. opens a host list (`dactyl-go`), enter runs `space.new {machine}` |
| change session | `cmd+k` | `ctrl+k` | `ctrl-shift-k` | `mod.open dactyl-device-switcher` | same |
| undo close | `shift+cmd+t` | not found | `ctrl-alt-shift-t` | `dactyl-topbar.undo_close` | close. the top bar compares each render with the one before and records tabs, panes and sessions that vanished (folder, command, name, up to 20) in shared state. this catches every way of closing and also panes whose program exited. reopening starts a new terminal in the folder, or attaches the old terminal when the core still has it. pane layout inside a reopened tab is not restored |
| refresh sessions | `cmd+r` | no default key | - | - | none. herdr-app reads its cores live and has no command that re-reads one or reconnects a machine |

### tab

| action | rex (mac) | rex-rune (linux) | dactyl (linux) | herdr-app command | status |
|---|---|---|---|---|---|
| new tab | `cmd+t` | `ctrl+shift+t` | `ctrl-shift-t` (default) | `tab.new` | same |
| close tab | `alt+cmd+w` | no default key | `ctrl-alt-w` | `tab.close` | same |
| next tab | `ctrl+tab`, `shift+cmd+]` | `ctrl+tab`, `ctrl+pagedown` | `ctrl-tab`, `ctrl-pagedown` (default) | `tab.next` | same |
| previous tab | `ctrl+shift+tab`, `shift+cmd+[` | `ctrl+shift+tab`, `ctrl+pageup` | `ctrl-shift-tab`, `ctrl-pageup` (default) | `tab.prev` | same |
| go to tab 1 to 9 | `cmd+1` to `cmd+9` | no default key | `ctrl-1` to `ctrl-9` (default) | `tab.select` | same |
| move tab backward | `ctrl+shift+up` | `ctrl+shift+pageup` | `ctrl-shift-up` | `tab.move {by: -1}` | close. wraps at the ends |
| move tab forward | `ctrl+shift+down` | `ctrl+shift+pagedown` | `ctrl-shift-down` | `tab.move {by: 1}` | close. wraps at the ends |
| mark as unread | `alt+cmd+u` | not found | `ctrl-alt-u` | `dactyl-topbar.unread` | close. a per-tab flag in shared state that toggles, drawn as the finished dot by the top bar tabs and the session list's tab rows, and cleared when the tab is shown again after being left. tabs only, not panes |

### pane

| action | rex (mac) | rex-rune (linux) | dactyl (linux) | herdr-app command | status |
|---|---|---|---|---|---|
| split right | `cmd+d`, `shift+cmd+right` | `ctrl+shift+d` | `ctrl-shift-d`, `ctrl-shift-right` | `pane.split:right` | same |
| split down | `shift+cmd+d`, `shift+cmd+down` | `ctrl+alt+d` | `ctrl-alt-d` | `pane.split:down` | same |
| split left | `shift+cmd+left` | no default key | `ctrl-shift-left` | `dactyl-topbar.split_left` | same. `pane.split` right, then `pane.swap` with the pane it came from |
| split up | `shift+cmd+up` | no default key | `ctrl-alt-shift-d` | `dactyl-topbar.split_up` | same. `pane.split` down, then `pane.swap`. `ctrl-shift-up` is move tab, so the key is split down with shift |
| split best fit | `cmd+enter` | no default key | `ctrl-alt-enter` | `dactyl-topbar.split_auto` | close. right when the pane's columns are at least 2.1 times its rows (scaled by the line height and cell width settings), else down. the size is the terminal's grid; a mod pane splits right. `ctrl-shift-enter` is zoom |
| focus pane left, right, up, down | `alt+cmd+arrows` | `ctrl+alt+arrows` | `ctrl-alt-arrows` | `pane.go` | same |
| focus next, previous pane | `cmd+]`, `cmd+[` | no default key | `ctrl-shift-]`, `ctrl-shift-[` (also spelled `ctrl-}`, `ctrl-{`) | `dactyl-topbar.pane_next`, `dactyl-topbar.pane_prev` | same. walks the tab's panes in `panes()` order and wraps |
| navigate back, forward | `alt+cmd+[`, `alt+cmd+]` | mouse back, forward | `ctrl-alt-[`, `ctrl-alt-]` | `dactyl-topbar.back`, `dactyl-topbar.forward` | close. the top bar records each pane that gets focus, up to 50, in any tab or session. the list starts empty when the window opens or the top bar reloads, and closed panes are skipped |
| move pane left, right, up, down | `alt+shift+cmd+arrows` | not found | `ctrl-alt-shift-arrows` | `pane.swap` | close. swaps with the neighbour |
| float pane | `alt+cmd+enter` | not found | `ctrl-alt-shift-enter` | `dactyl-topbar.float` | close. `terminal.park` takes the pane away, then `openOverlay {kind: window, layout}` shows the terminal under a title bar mod (`dactyl-float`) with minimize and dock buttons. docking runs `terminal.keep` to the right of the focused pane. the window is kept across restarts |
| minimize floating window | `alt+cmd+m` | not found | `ctrl-alt-m` | `dactyl-topbar.float_min` | close. closes the focused floating window and keeps its terminal parked; with none focused it reopens the last hidden one |
| minimize all floating windows | `alt+shift+cmd+enter` | not found | `ctrl-alt-shift-m` | `dactyl-topbar.float_min_all` | close. hides every floating window, or reopens all when all are hidden |
| zoom pane | `shift+cmd+enter` | `ctrl+shift+enter` | `ctrl-shift-enter` | `pane.zoom` | same |
| close pane | `cmd+w` | no default key | `ctrl-shift-x` (default) | `pane.close` | close. rex has it on the same key as close |
| go to directory | `shift+cmd+g` | not found | `ctrl-shift-g` | `dactyl-topbar.go_dir` | close. lists the folders of open panes and sessions, the folders under the pane's folder and `zoxide query -l` when zoxide is installed; a query starting with `/`, `~`, `./` or `../` lists that folder. enter types `cd` into a pane that runs a shell (`hc send`), and opens a new tab in the folder otherwise. what rex does on enter is not in its docs |
| go to anything | `cmd+p` | not found | `ctrl-alt-p` | `dactyl-topbar.go` | same. opens the dactyl palette with `@` typed: sessions, tabs, panes and machines. `ctrl-shift-p` is the palette |
| insert path | `ctrl+cmd+i` | not found | `ctrl-shift-i` | `dactyl-topbar.insert_path` | close. lists `git ls-files` of the pane's folder (tracked and untracked, ignores applied), or `find` to depth 4 outside a repo, up to 5000. enter puts the shell-quoted path on the clipboard (`wl-copy`, `xclip` or `xsel`) and runs `terminal.paste`, so the clipboard is replaced. herdr-app has no command that types text without enter |
| enter copy mode | `shift+cmd+c` | `ctrl+shift+x` | `ctrl-alt-c` | `mod.open dactyl-copy-mode` | same. `ctrl-shift-x` is herdr-app's close pane and `ctrl-shift-c` is copy |
| copy mode keys (10 of 11 actions: exit, move, swap ends, yank, yank to line end, search, repeat search, find character, repeat find, count) | vim-style single keys | vim-style | rex's keys, handled by `dactyl-copy-mode` while it is open | `terminal.select`, `terminal.copy`, `terminal.scroll` | same. the `cmd` arrow motions are left out |
| copy mode select | `v`, `shift+v`, `ctrl+v` | vim-style | `v`, `shift-v` | `terminal.select {mode}` | close. no block selection: `terminal.select` has cell, word and line modes only |
| send key | `cmd+backspace`, `cmd+left`, `cmd+right`, `alt+left`, `alt+right` | not found | - | `terminal.send_key` | none. the command exists; rex's docs do not say which key each shortcut sends. herdr-app's own `ctrl-left`, `ctrl-right` and `ctrl-backspace` already send word motions |
| jump to previous, next prompt | `cmd+up`, `cmd+down` | `ctrl+shift+up`, `ctrl+shift+down` | - | - | none. needs `terminal.scroll {to: prompt}` or prompt marks in `terminalRows`; `terminal.scroll` takes lines, pages, top and bottom only, and guessing prompts from screen text fails with custom prompts |
| scroll page up | `cmd+pageup` | `shift+pageup` | `shift-pageup` (terminal) | `terminal.scroll {pages: -1}` | same |
| scroll page down | `cmd+pagedown` | `shift+pagedown` | `shift-pagedown` (terminal) | `terminal.scroll {pages: 1}` | same |
| scroll to top | `cmd+home` | not found | `ctrl-shift-home` (terminal) | `terminal.scroll {to: top}` | same |
| scroll to bottom | `cmd+end` | not found | `ctrl-shift-end` (terminal) | `terminal.scroll {to: bottom}` | same |
| quick look | `cmd+y` | not found | `ctrl-shift-y` | `dactyl-topbar.quick_look` | close. a dialog (`dactyl-quicklook`) lists the existing files, folders and links in the selection and on screen, previews the first 40 lines of a file or a folder's entries, and `enter` runs `xdg-open`. rex previews through macOS Quick Look |

### find and view

| action | rex (mac) | rex-rune (linux) | dactyl (linux) | herdr-app command | status |
|---|---|---|---|---|---|
| find | `cmd+f` | `ctrl+shift+f` | `ctrl-shift-f` (default, terminal) | `terminal.search` | same |
| find next, find previous | `cmd+g`, `shift+cmd+g` | no default key | - | - | none. needs `terminal.search_next` and `terminal.search_prev`. the query lives in the find bar and no mod can read it. enter and shift-enter inside the find bar do it (mod guide) |
| increase, decrease, reset font size | `cmd+=`, `cmd+-`, `cmd+0` | `ctrl +`, `ctrl -`, `ctrl 0` as interface zoom | `ctrl-=`, `ctrl--`, `ctrl-0` (default) | `app.zoom_in`, `app.zoom_out`, `app.zoom_reset` | close. zooms the whole interface, as rex-rune does |
| toggle sidebar | `cmd+/` | `ctrl+shift+b` | `ctrl-shift-b` (default) | `layout.toggle:sidebar` | same. hiding the sidebar moves the tabs into the top bar |
| toggle toolbar layout | `shift+cmd+s` | not found | `ctrl-shift-s` | `layout.toggle:sidebar` | close. rex has above, left and right; dactyl has above and left |
| toggle activity | `cmd+.` | not found | `ctrl-shift-.` and `ctrl->` | `dactyl-topbar.activity` | close. sidebar shown: the sidebar switches to activity. sidebar hidden: activity opens as a popup |
| focus tab filter | `alt+cmd+f` | not found | `ctrl-alt-f` | `dactyl-topbar.filter` | same. shows the sidebar if it is hidden and puts the keyboard in a filter field above the session list. it matches session names, folders and tab names; enter shows the first match, esc clears it. the field is only drawn while filtering |
| reveal toolbar | `alt+cmd+t` | `ctrl+alt+shift+t` | - | - | none. needs a hidden toolbar mode; the dactyl top bar is always shown |
| reveal pane header | `alt+shift+cmd+t` | not found | - | - | none. needs hidden pane headers; they are always shown |

### from rex-rune only

- `ctrl-shift-space` opens the pane menu (`mod.open dactyl-pane-menu`). rex-rune calls this `pane.actions`. rex's mac actions page has no such action
- `ctrl-shift-c`, `ctrl-shift-v` copy and paste are herdr-app defaults and match rex-rune. rex's mac page lists `pane.copy` and `pane.paste` with no default shortcut

## conflicts

- `ctrl-shift-k`: herdr-app's default is `mod.open:picker`. dactyl rebinds it to the device switcher. the picker has no key now
- `ctrl+k` for change session (rex-rune): not used. shells use `ctrl+k` to kill to end of line, so the binding is `ctrl-shift-k`
- `ctrl-shift-w`: herdr-app closes the tab, rex closes the focused pane first. left as herdr-app's default. what `pane.close` does on a tab's last pane is not documented, and testing it would end a terminal
- `ctrl-shift-up`, `ctrl-shift-down`: rex's mac binding moves the tab, rex-rune uses the same keys for prompt jumps and moves tabs with `ctrl+shift+pageup/pagedown`. dactyl follows rex here, because herdr-app has no prompt jump and its default for `ctrl-shift-pageup/pagedown` is previous and next space
- split keys: herdr-app's `ctrl-shift-o` and `ctrl-shift-e` stay bound next to the new `ctrl-shift-d` and `ctrl-alt-d`
- zoom: herdr-app's `ctrl-shift-z` stays bound next to `ctrl-shift-enter`
- pane focus and swap: herdr-app's `alt-h/j/k/l`, `alt-left`, `alt-right` and `alt-shift-h/j/k/l` stay bound next to the new `ctrl-alt` chords
- `ctrl-shift-.`: bound under two spellings (`ctrl-shift-.` and `ctrl->`), copying how herdr-app's defaults spell help (`ctrl-shift-/`, `ctrl-?`). which spelling linux delivers was not tested
- `install.sh` merges keys and never removes one, so a key dropped from `clients/linux/keys.json` stays in an existing app home

## what is not possible today, and what it needs

- 9 rex shortcuts still need herdr-app itself. checked 2026-12-20 against `herdr-app commands` (81 commands) and `herdr.d.ts`
  - new window: `window.new`. the app binary refuses a second instance on one app home ("another Herdr is serving"), so launching `herdr-app` again cannot work. a second window would need its own app home and its own state
  - refresh sessions: `space.refresh`. nothing in the api re-reads a core or reconnects a machine
  - prompt jumps (2): `terminal.scroll {to: prompt}`, or prompt marks in `terminalRows`
  - find next, find previous (2): `terminal.search_next`, `terminal.search_prev`, or the find bar's query readable by mods
  - send key: the command exists, rex's key list is not documented
  - reveal toolbar, reveal pane header (2): no meaning in the dactyl layout as drawn
- the other 11 are built as dactyl mods (see "where the new commands live"). a mod cannot bind a key by itself, so each one needs its key in `keys.json`
- copy mode block selection: `terminal.select` has no block mode

## key sequences and key modes

- rex: a binding can be a sequence (`ctrl+b>c`) or live in a mode (`resize/left`, entered with `client.mode.enter`). its docs list no default sequence and no default mode, so the 80 defaults need neither
- herdr-app: the keys section of the mod guide documents single chords in `global`, `layout:<name>`, `terminal` and `mod:<name>` sections. it documents no sequence syntax and no mode, so none is bound
- `gpui-kit.d.ts` has `cx.bind_keys` with sequences (`"ctrl-k ctrl-s"`) for a focused mod. it does not reach keys pressed in a terminal
- a mode can be a mod: an overlay that holds the keyboard and maps single keys to commands. `dactyl-copy-mode` works this way
- built 2026-12-20: `dactyl-leader`. a key bound to `dactyl-topbar.leader` (`ctrl-alt-space`) or `dactyl-topbar.leader_<chord>` opens a small bar that captures the next keys. `dactyl/sequences.json` in the app home maps sequences (`ctrl+b>c`) and modes to keys.json actions. the shipped file binds nothing. `mod.open` takes no props, so the top bar writes the start chord to `shared("dactyl.leader.start")` first
- limit: a sequence's first chord must reach the app as a `keys.json` binding, so the user binds it to `dactyl-topbar.leader_<chord>`; that takes the chord from terminal programs

## where the new commands live

- 2026-12-20 additions: `shared/dactyl-extra.js` holds the top bar commands for undo close, unread, full screen, close window, install update, relaunch when idle, floating panes, diagnostics, quick look and the leader. the pure parts are `dactyl-undo.js`, `dactyl-unread.js`, `dactyl-system.js` and `dactyl-float.js`, tested by `tools/test-extras.mjs`. new mods: `dactyl-confirm`, `dactyl-diagnostics`, `dactyl-quicklook`, `dactyl-leader`, `dactyl-float`

- `clients/linux/shared/dactyl-keys.js` and `dactyl-nav.js`: split left, up and best fit, focus next and previous, back and forward. `dactyl-topbar` runs them from `nextCommand()` because it is the one mod every layout always shows, and its `render` records focus for back and forward
- `clients/linux/mods/dactyl-go`: one overlay with three lists (hosts, directories, paths). `mod.open` takes no props, so the top bar writes the wanted list to `shared("dactyl.go.mode")` and then opens it
- go to anything: the top bar writes `shared("dactyl.palette.start")` and opens `dactyl-palette`, which starts with that query
- `clients/linux/mods/dactyl-copy-mode`: `motions.js` holds the motions and the key table; `main.js` is the overlay
- focus tab filter: the top bar sets `shared("dactyl.sidebar.filter")`; `dactyl-studio-sidebar` sees the change and focuses its field
- dismiss notice: `dactyl-toast` listens for `dismiss` while a toast is shown. whether a key pressed with no toast shown does nothing or shows an error was not tested
- `clients/linux/shared/dactyl-match.js` is a copy of `mods/dactyl-palette/match.js`; `tools/test-keys.mjs` fails when they differ
- each top bar command has an entry in `dactyl-topbar/mod.json`'s `palette` list, so both palettes list it

## added mod command

- `dactyl-studio-sidebar.activity`: flips the sidebar between studio and activity, the same shared value the eye button sets
- it is delivered through `nextCommand()`, so it only works while the sidebar is shown

## open questions

- settled 2026-12-18: the rail is gone. `ctrl-shift-b`, `ctrl-shift-s` and the top bar button all hide or show the sidebar
- should `ctrl-shift-w` become pane-first like rex? first find out what `pane.close` does on the last pane of a tab
- herdr-app's own defaults take `alt-h/j/k/l`, `alt-1` to `alt-9`, `alt-[`, `alt-]`, `alt-up` and `alt-down` from terminal programs. rex takes none of these. remove them in dactyl, or keep them?
- settled 2026-12-20: `app.update` and `window.close` are bound behind a confirm dialog
- settled 2026-12-20: key sequences and key modes are not in herdr-app's `keys.json` (see above)
- settled 2026-12-20: the palette reads `keys()` (`boundKeys` in `dactyl-palette/main.js`), so a binding in `keys.json` shows as the hint of the entry with the same command
- float pane is `ctrl-alt-shift-enter`, next to best fit on `ctrl-alt-enter`
- `ctrl-shift-left` and `ctrl-shift-right` for splits: keep, or give them back to terminal programs?
- insert path replaces the clipboard. a herdr-app command that pastes given text would remove that
- the 2026-12-20 shortcuts have not been pressed in a window. floating panes in particular rely on `terminal.park` working for a plain shell and on a terminal showing in a window while parked

## toolbar layout, added 2026-12-18

rex has one toolbar with one placement setting. its settings page says "Place the toolbar and its tabs Above or Below the panes, or on the Left or Right of the window". dactyl follows the same rule with two placements.

- sidebar shown (rex: left, "vertical tabs")
  - each session row lists its tabs under it when it has two or more
  - a chevron on the session row folds them. the shown session starts open, the others folded
  - the top bar keeps the sidebar button, the session pill, new tab and the window buttons. it shows no tabs
  - with tabs listed, the shown tab carries the selected fill and its session row does not
- sidebar hidden (rex: above)
  - tabs sit in the top bar with their decks
- activity
  - rex's action is "Toggle Activity" (`cmd+.`). its settings speak of "the Activity filter and popup", so it is a filter of the sidebar's tab list plus a popup, with no pane of its own
  - dactyl: a sidebar mode when the sidebar is shown, a popup under the top bar when it is hidden
  - the popup when hidden is my reading; rex's docs do not say whether activity exists with the toolbar above
- not built: toolbar on the right, show on hover, hidden until revealed
- not checked against rex: whether a session with one tab shows a nested row. dactyl shows none
- commands live in `dactyl-topbar` (`activity`, `layout`) because the sidebar mod does not run while hidden. that the sidebar mod stops when hidden is my guess; the top bar is always shown either way
