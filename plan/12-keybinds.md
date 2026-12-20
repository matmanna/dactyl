# keybinds

_rex's default shortcuts, and the dactyl linux binding for each one that herdr-app can run_

written 2026-12-18. 34 of rex's 80 default shortcuts are bound in `clients/linux/keys.json` plus herdr-app's own defaults: 22 do the same thing, 12 do something close. 2 more have a command and are left unbound on purpose, 24 need a dactyl mod, 20 have no command in herdr-app today.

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
  - no key was pressed in the demo window. every bound command was checked with `herdr-app commands`; the mod-backed ones were run with `herdr-app do`
  - nothing in the fetched pages or the repository addressed instructions to an agent

## translation rules

- a linux binding that rex-rune documents wins, unless it is a plain `ctrl+letter` (see conflicts)
- a rex shortcut with no `cmd` in it is used as written (`ctrl+tab`, `ctrl+shift+up`)
- otherwise
  - `cmd+x` -> `ctrl-shift-x`
  - `alt+cmd+x` -> `ctrl-alt-x` (rex-rune does this for pane focus)
  - `alt+shift+cmd+x` -> `ctrl-alt-shift-x`
  - `shift+cmd+x` has no fixed rule, because `ctrl-shift-x` is usually taken by `cmd+x`. each case is decided in the table
- plain `ctrl+letter`, `alt+letter` and function keys are never taken from the terminal by a dactyl binding
- no `super` or `cmd` bindings: niri owns them
- `ctrl-shift-c` and `ctrl-shift-v` stay copy and paste
- a rex action with two shortcuts gets one binding. the second mac shortcut is dropped unless herdr-app already had a key for it
- `ctrl-alt` chords are used for 10 bindings. emacs users lose `C-M-d`, `C-M-w` and `C-M-arrows` in terminals inside dactyl

## status words

- same: bound, and the command does what rex's action does
- close: bound, with the difference stated
- unbound: a command exists, and the key was left out on purpose
- mod: needs a command in a dactyl mod
- none: herdr-app has no command for it

"default" in the binding column means herdr-app already shipped that key. everything else is added by `clients/linux/keys.json`.

## the table

### window and app

| action | rex (mac) | rex-rune (linux) | dactyl (linux) | herdr-app command | status |
|---|---|---|---|---|---|
| new window | `shift+cmd+n` | not found | - | - | none. one window per app home |
| close window | `shift+cmd+w` | not found | - | `window.close` | unbound. on linux it quits, and niri has its own close key |
| toggle full screen | `ctrl+cmd+f` | none on linux | - | - | none. `window.maximize` is not full screen |
| close (pane, else tab, else window) | `cmd+w` | `ctrl+shift+w` | `ctrl-shift-w` (default) | `tab.close` | close. closes the whole tab; `ctrl-shift-x` closes one pane |
| command palette | `shift+cmd+p` | `ctrl+shift+p` | `ctrl-shift-p` | `mod.open dactyl-palette` | same |
| settings | `cmd+,` | `ctrl+,` | `ctrl-,` (default) | `app.settings` | same |
| rex diagnostics | `shift+cmd+,` | not found | - | - | none |
| install update | `shift+cmd+u` | not found | - | `app.update` | unbound. one keypress would restart the window |
| relaunch when idle | `alt+shift+cmd+u` | not found | - | - | none |
| dismiss notice | `shift+cmd+.` | not found | - | - | none |

### session (herdr: space)

| action | rex (mac) | rex-rune (linux) | dactyl (linux) | herdr-app command | status |
|---|---|---|---|---|---|
| new session | `cmd+n` | `ctrl+shift+n` | `ctrl-shift-n` (default) | `space.new` | same |
| new session on host | `alt+cmd+n` | not found | - | `space.new {machine}` | mod. needs a host picker; the device switcher has the rows |
| change session | `cmd+k` | `ctrl+k` | `ctrl-shift-k` | `mod.open dactyl-device-switcher` | same |
| undo close | `shift+cmd+t` | not found | - | - | none (see 07) |
| refresh sessions | `cmd+r` | no default key | - | - | none. herdr-app has no refresh command |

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
| mark as unread | `alt+cmd+u` | not found | - | - | none |

### pane

| action | rex (mac) | rex-rune (linux) | dactyl (linux) | herdr-app command | status |
|---|---|---|---|---|---|
| split right | `cmd+d`, `shift+cmd+right` | `ctrl+shift+d` | `ctrl-shift-d` | `pane.split:right` | same |
| split down | `shift+cmd+d`, `shift+cmd+down` | `ctrl+alt+d` | `ctrl-alt-d` | `pane.split:down` | same |
| split left, split up | `shift+cmd+left`, `shift+cmd+up` | no default key | - | - | mod. `pane.split` only goes right or down |
| split best fit | `cmd+enter` | no default key | - | - | mod |
| focus pane left, right, up, down | `alt+cmd+arrows` | `ctrl+alt+arrows` | `ctrl-alt-arrows` | `pane.go` | same |
| focus next, previous pane | `cmd+]`, `cmd+[` | no default key | - | - | mod. `pane.go` is by direction only |
| navigate back, forward | `alt+cmd+[`, `alt+cmd+]` | mouse back, forward | - | - | mod |
| move pane left, right, up, down | `alt+shift+cmd+arrows` | not found | `ctrl-alt-shift-arrows` | `pane.swap` | close. swaps with the neighbour |
| float pane | `alt+cmd+enter` | not found | - | - | none |
| minimize floating window | `alt+cmd+m` | not found | - | - | none |
| minimize all floating windows | `alt+shift+cmd+enter` | not found | - | - | none |
| zoom pane | `shift+cmd+enter` | `ctrl+shift+enter` | `ctrl-shift-enter` | `pane.zoom` | same |
| close pane | `cmd+w` | no default key | `ctrl-shift-x` (default) | `pane.close` | close. rex has it on the same key as close |
| go to directory | `shift+cmd+g` | not found | - | - | mod |
| go to anything | `cmd+p` | not found | - | - | mod. the dactyl palette lists up to 4 tabs, not every pane |
| insert path | `ctrl+cmd+i` | not found | - | - | mod |
| enter copy mode | `shift+cmd+c` | `ctrl+shift+x` | - | - | mod |
| copy mode keys (11 actions: exit, move, select, swap ends, yank, yank to line end, search, repeat search, find character, repeat find, count) | vim-style single keys | vim-style | - | - | mod, same one as above |
| send key | `cmd+backspace`, `cmd+left`, `cmd+right`, `alt+left`, `alt+right` | not found | - | `terminal.send_key` | none. the docs do not say which key each sends |
| jump to previous, next prompt | `cmd+up`, `cmd+down` | `ctrl+shift+up`, `ctrl+shift+down` | - | - | none. `terminal.scroll` has no prompt target |
| scroll page up | `cmd+pageup` | `shift+pageup` | `shift-pageup` (terminal) | `terminal.scroll {pages: -1}` | same |
| scroll page down | `cmd+pagedown` | `shift+pagedown` | `shift-pagedown` (terminal) | `terminal.scroll {pages: 1}` | same |
| scroll to top | `cmd+home` | not found | `ctrl-shift-home` (terminal) | `terminal.scroll {to: top}` | same |
| scroll to bottom | `cmd+end` | not found | `ctrl-shift-end` (terminal) | `terminal.scroll {to: bottom}` | same |
| quick look | `cmd+y` | not found | - | - | none |

### find and view

| action | rex (mac) | rex-rune (linux) | dactyl (linux) | herdr-app command | status |
|---|---|---|---|---|---|
| find | `cmd+f` | `ctrl+shift+f` | `ctrl-shift-f` (default, terminal) | `terminal.search` | same |
| find next, find previous | `cmd+g`, `shift+cmd+g` | no default key | - | - | none. enter and shift-enter inside the find bar do it (mod guide) |
| increase, decrease, reset font size | `cmd+=`, `cmd+-`, `cmd+0` | `ctrl +`, `ctrl -`, `ctrl 0` as interface zoom | `ctrl-=`, `ctrl--`, `ctrl-0` (default) | `app.zoom_in`, `app.zoom_out`, `app.zoom_reset` | close. zooms the whole interface, as rex-rune does |
| toggle sidebar | `cmd+/` | `ctrl+shift+b` | `ctrl-shift-b` (default) | `layout.toggle:sidebar` | same. hiding the sidebar moves the tabs into the top bar |
| toggle toolbar layout | `shift+cmd+s` | not found | `ctrl-shift-s` | `layout.toggle:sidebar` | close. rex has above, left and right; dactyl has above and left |
| toggle activity | `cmd+.` | not found | `ctrl-shift-.` and `ctrl->` | `dactyl-topbar.activity` | close. sidebar shown: the sidebar switches to activity. sidebar hidden: activity opens as a popup |
| focus tab filter | `alt+cmd+f` | not found | - | - | mod. the sidebar has no filter field |
| toggle toolbar layout | `shift+cmd+s` | not found | - | - | none |
| reveal toolbar | `alt+cmd+t` | `ctrl+alt+shift+t` | - | - | none. the dactyl top bar is always shown |
| reveal pane header | `alt+shift+cmd+t` | not found | - | - | none. pane headers are always shown |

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

- needs a dactyl mod command (24 rex shortcuts)
  - copy mode: a mod over `terminal.select`, `terminal.adjust_selection` and `terminal.copy`. the mod guide says herdr-app ships no copy mode
  - split left, up and best fit: split, then `pane.swap`; best fit needs the pane's size
  - focus next and previous pane: walk `panes()` of the tab and call `pane.focus`
  - navigate back and forward: a mod that records focus changes
  - go to anything, go to directory, insert path: palette-style overlays
  - new session on host: `space.new` with `machine`, behind a host picker
  - focus tab filter: the sidebar needs a filter field first
- needs herdr-app itself (20 rex shortcuts)
  - new window, full screen, floating panes, undo close, mark as unread, prompt jumps, quick look, diagnostics, relaunch when idle, dismiss notice, refresh sessions
  - find next and previous as commands outside the find bar
  - toolbar and pane header reveal have no meaning in the dactyl layout as drawn

## added mod command

- `dactyl-studio-sidebar.activity`: flips the sidebar between studio and activity, the same shared value the eye button sets
- it is delivered through `nextCommand()`, so it only works while the sidebar is shown

## open questions

- settled 2026-12-18: the rail is gone. `ctrl-shift-b`, `ctrl-shift-s` and the top bar button all hide or show the sidebar
- should `ctrl-shift-w` become pane-first like rex? first find out what `pane.close` does on the last pane of a tab
- herdr-app's own defaults take `alt-h/j/k/l`, `alt-1` to `alt-9`, `alt-[`, `alt-]`, `alt-up` and `alt-down` from terminal programs. rex takes none of these. remove them in dactyl, or keep them?
- bind `app.update` and `window.close`, or leave them to the palette?
- rex has key sequences (`ctrl+b>c`) and key modes. neither was mapped
- the palette's key hints are written by hand in `dactyl-palette/main.js` and can drift from `keys.json`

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
