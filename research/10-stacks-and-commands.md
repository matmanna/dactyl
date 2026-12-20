# stacks and commands

_how herdr-app's stack layout node works, and the full list of its 81 app commands_

written 2026-12-19. all local sources, no web.

## sources

- `~/.config/herdr-app/AGENTS.md` — the shipped app manual (rewritten by the app on every start)
- `herdr-app commands` — the full command list as json, run 2026-12-19 (saved to /tmp/herdr-commands.json during research; 81 entries)
- `~/.config/herdr-app/herdr.d.ts` — the mod api type file
- `~/.config/herdr-app/layouts/*.json` — the shipped layouts: main, agent-usage, claude-usage, catppuccin, flockbook, terminals, win98
- `~/.config/herdr-app/mods/*/main.js` — the shipped mods that drive stacks: tabs, sheet-tabs, agent-usage-tabs, catppuccin-tabs, back-and-forward, project-search

## the stack node

A layout file is a tree of nodes and there are four types: `block`, `row`, `column` and `stack` (`~/.config/herdr-app/AGENTS.md:260-271`). A block shows content (a mod, a terminal, the active tab, or the focused agent), rows and columns lay children out side by side or above each other, and a stack "shows one child (`"active": "<child id>"`), with an optional `"header"` (a mod that draws tabs, or `"tabs"` for a plain built-in strip)" (`AGENTS.md:270-271`). So a stack is the tabbed-container primitive: exactly one child is visible at a time and the stack owns which.

### json shape

```json
{ "id": "panel-body",
  "type": "stack",
  "active": "files",
  "header": { "content": { "mod": "my-tabs" } },
  "children": [ ] }
```

- `id` is required for anything a command touches; `layout.select` targets the stack by it.
- `children` is a list of nodes of any type, each with its own `id`. Children are full nodes: in flockbook one stack child is a whole `column` containing a tab block (`layouts/flockbook.json:92-127`), so stacks compose with blocks, rows and columns without restriction (no rule forbidding any child type was found in the manual).
- `active` names the shown child's id. Both agent-usage.json and main.json set `"active": "files"` next to the stack's children (`layouts/agent-usage.json:150-152`, `layouts/main.json:382-385`). Catppuccin puts `active` after `children` (`layouts/catppuccin.json:291`) — key order does not matter. What happens when `active` is missing entirely is not stated (not verified; catppuccin's nested `.state` copy keeps an `active`, so the app most likely falls back to the first child).
- `header` is optional and does not appear on any stack in the shipped layouts. The manual gives two forms: a mod that draws tabs (the same mod spec shape as block content, i.e. `{ "content": { "mod": ..., "props": ... } }` is the documented header shape for pane frames at `AGENTS.md`:
  "header": a mod drawn on each pane ... — for stacks the manual only says "a mod that draws tabs"), or the literal string `"tabs"` for a plain built-in strip (`AGENTS.md:270-271`). A grep for `"header": "tabs"` across every shipped layout and mod finds zero hits, so the built-in strip is documented but unused by anything shipped. (The `"header"` keys that do appear in the layouts, e.g. `layouts/main.json:361`, are pane-frame headers inside a tab block's `content.pane`, a different feature.)

The generic node properties apply to stacks too: `size` (`{px}` or `{weight}`), `min`/`max`, `hidden`, paint properties (background, border, radius, shadow, focus), `padding`, `window_drag`, `floating` (`AGENTS.md:273-342`). Rows, columns *and stacks* can take `"corners": { "radii": [...], "outside": ... }` for the rounded-cutout look (`AGENTS.md:281`), but `gap`, `divider` and `resizable` are row/column-only (`AGENTS.md:314-317`), which makes sense since a stack never shows siblings together.

### how `active` is switched

The stack's shown child is persistent user state, not just file state: the chosen "stack child" is one of the "clicks" the app saves under `layouts/.state/` per layout, surviving restarts, and a deliberate edit to the layout file beats the saved click (`AGENTS.md:254-258`). Compare `layouts/catppuccin.json` with `layouts/.state/catppuccin.json` — the state copy carries the same stacks with whatever child the person last picked.

Commands switch it:

- `layout.select {stack, child}` — "Show one child of a stack." Both args required (`herdr-app commands` output; also `herdr.d.ts:90-91` and the manual's command list at `AGENTS.md:886`).
- It changes nothing about visibility: the standard shipped pattern is a stack inside a `hidden: true` column (main.json's `panel` at lines 372-380), and mods pair the select with `layout.show`/`layout.hide` on that column. Every shipped mod uses the trio `layout.select {stack:"panel-body", child}` + `layout.show {id:"panel"}` to open, and `layout.hide {id:"panel"}` to close (e.g. `mods/tabs/main.js:140-141`, `mods/agent-usage-tabs/main.js:20`, `mods/catppuccin-tabs/main.js:126`, `mods/sheet-tabs/main.js:111-114`, `mods/back-and-forward/main.js:73-75`).
- Layout options can pin fields: while an option's `set` patch sets a field, Show/hide/toggle/resize commands that would change it are rejected (`AGENTS.md:438-440`).

### what shipped layouts do with stacks

Five of the seven shipped layouts use stacks; `terminals.json` and `win98.json` contain none (grep count: 0).

- **main.json** (`layouts/main.json:381-407`): a `panel` column, hidden by default, 368 px wide (min 280, max 900), whose only child is the stack `panel-body` with `active: "files"` and two block children, `files` and `changes` (mods shipped with `bare: true` props). The header role is played by a separate block: the `tabs` block above it runs the `sheet-tabs` mod (`layouts/main.json:303-311`), which the manual says "opens the new-tab menu and remembers the Files or Changes panel per space" (`AGENTS.md:188-190`).
- **agent-usage.json** (`:149-176`): the same panel/panel-body pattern with three children — `files`, `changes`, plus `usage` (the `agent-usage` mod) — and the separate `agent-usage-tabs` mod as the driver (`:100-102`).
- **claude-usage.json** (`:156-173`): panel-body with just `files` and `changes`.
- **catppuccin.json** has two stacks. `chat-view` (`:185-228`) fills the main area with `chat-panel` (the `agent-chat` mod) or `terminal-panel` (the active tab's terminals), `active: "chat-panel"`. Its `panel-body` (`:235-291`) has six children — files, changes, search, pull-requests, issues, usage — where the `project-search` child gets `props: { back: { stack: "panel-body", child: "files" } }` (`:256-261`), i.e. stack coordinates passed as mod props so a back button can run select.
- **flockbook.json** (`:58-91`): a `screen` stack, `active: "chat"`, with children chat, needs, overview and `tab` — the last being a column wrapping the active tab block, showing that stack children are not limited to mod blocks.
- **catppuccin / main state copies** under `layouts/.state/` keep the same stacks with the clicked `active` (e.g. `layouts/.state/main.json:366-370`).

### stack-related mod apis

- `layout()` — "The layout as written with saved clicks... Its name is shared("layout")" (`herdr.d.ts:304-313`, typed `unknown`, so mods walk it by hand). The shipped mods define a tiny `find(node, id)` tree-walk (`mods/tabs/main.js:5-12`) and then read the stack's live shown child off the returned node: `const panel = find(root, "panel"), body = find(root, "panel-body")` then `body?.active === id` to decide whether a panel button is on (`mods/tabs/main.js:131-135`, same in `agent-usage-tabs/main.js:127-132` and `sheet-tabs/main.js:41,336-337`). Mods re-render when the layout changes, so `body.active` is the live source of truth for "which stack child is shown" (the "clicks ... stack child" state is in the returned tree, per `AGENTS.md:442-446` — "layout() shows the layout as written with your clicks").
- Children of a stack stay alive while not shown: "a copy starts the first time it shows, then stays alive while its block is in the layout, shown or not (a hidden column, the other child of a stack, a pane in another tab or behind a zoom)... Its timers keep running while hidden, so poll gently" (`AGENTS.md:1151-1156`). Switching stack children is therefore cheap and state-preserving — the hidden chat/files/changes mods don't lose their scroll or drafts. This matches dactyl's own 'the other child of a stack' concern: background children do keep running js.
- `run("layout.select", { stack, child })` is how a mod issues the switch (`herdr.d.ts:90-91` lists it under the layout commands; usages above).
- There is no dedicated `stack()` api and `layoutOptions()` (`herdr.d.ts:315-318`) is about layout settings, not stacks. Sheet-tabs-style per-space memory is done by the mod itself: `tabs/main.js:62-88` keeps a `{space id: child}` map in localStorage and re-issues `layout.select` on space switches — the app only guarantees the click persists per layout, not per space.
- `props()` carries no stack information; stacks are passed to mods explicitly as props when needed (catppuccin's project-search `back` prop, above; `project-search/main.js:192,208,926` runs selects from those props).
- For overlays: a mod opened as an overlay can bring its own `layout` tree ("blocks as in layouts/*.json, instead of `mod`", `herdr.d.ts:446-452`), so a stack can exist inside a floating window too; the commands still address nodes by id.

### open/unknown

- header mod props: what `props()` a stack's header mod receives (analogous to the pane header's `props().pane`/`props().terminal`, `AGENTS.md`'s pane-frames section) is not documented anywhere read; only that it "draws tabs" (`AGENTS.md:271`). Not verified.
- Behavior of `layout.select` with an unknown child id is not documented. Not verified.
- Whether `"header": "tabs"` accepts no options (height, position): no mention anywhere. Not verified.

## commands

`herdr-app commands` prints every command the app runs with its arguments (which are required) and what it does (`AGENTS.md:767-769`); mods get the same list from `commands()` (`herdr.d.ts:323-325`). Below is the full map: 81 commands, grouped by name prefix. `?` marks optional args, req means required. One-line what-it-does, condensed from the printed `about` text. There is no `machine.*` domain — machines are managed through Settings and `hc machine ...`, not through app commands (`AGENTS.md`'s settings/machines sections); the misc/macOS commands live under `app`.

### space (7)

- `space.new {name?, folder?, tab?, argv?, task?, machine?, focus?}` — make a space: name, starting folder, first tab's name, optional agent argv and first message, and the machine to live on; shown at once unless `focus` is false.
- `space.close {id?, confirmed?}` — close a space and end its terminals; asks first unless confirmed.
- `space.rename {id?, name?}` — rename a space; asks the person when no name, empty name goes back to the automatic name.
- `space.move {id req, index req}` — move a space to a position (1 = first).
- `space.select {index?, id?}` — show a space by position or id.
- `space.next {}` — show the next space.
- `space.prev {}` — show the previous space.

### tab (9)

- `tab.new {name?, space?, folder?, argv?, task?, mod?, props?, focus?}` — make a tab in a space with a terminal (optionally an agent + first message), or with a mod as its only pane; `focus` false adds it last without switching.
- `tab.close {id?, confirmed?}` — close a tab and end its terminals.
- `tab.rename {id?, name?}` — rename a tab; asks when no name; empty name goes back to its number.
- `tab.move {id?, index?, by?}` — move a tab to a position (1 = first) or by places left/right, wrapping.
- `tab.select {index?, id?}` — show a tab by position in its space or by id.
- `tab.settle {id?}` — put a tab away on this screen: out of the lists, still running; returns when shown or when an agent in it needs you.
- `tab.unsettle {id?}` — bring a settled tab back to the lists.
- `tab.next {}` — show the next tab (skips settled).
- `tab.prev {}` — show the previous tab.

### pane (8)

- `pane.split {direction req, pane?, argv?, mod?, props?}` — split a pane "right" or "down" with a new terminal (argv) or a mod with props.
- `pane.close {pane?}` — close a pane (default: focused) and end its terminal.
- `pane.zoom {pane?}` — show only this pane of its tab, or all again.
- `pane.rename {pane?, name?}` — name a pane; empty name makes it unnamed again.
- `pane.focus {pane?, terminal?}` — focus a pane, or the pane/block showing a terminal.
- `pane.go {direction req}` — focus the pane or focusable mod to the left/right/up/down.
- `pane.resize {direction req, pane?, px?}` — move a pane's border along a direction by px (default 40), like dragging the divider.
- `pane.swap {direction?, pane?, target?}` — swap a pane with its neighbor in a direction, or with another pane of its tab by target; give exactly one of direction/target.

### terminal (18)

- `terminal.open {argv?, folder?, place?, name?}` — start a terminal as a new tab (default) or split right/down of the focused pane.
- `terminal.keep {terminal req, place?}` — give a pane to a running paneless terminal (a sub-agent): new tab, right or down.
- `terminal.park {terminal req}` — remove a terminal's pane and disable core keep; it keeps running.
- `terminal.kill {terminal req}` — end a terminal and its sub-agents, sparing branches whose first sub-agent has a pane or herdr.space label.
- `terminal.peek {terminal req}` — peek at a running terminal over the tab, with keep-as-tab and close controls.
- `terminal.show {terminal?, pane?}` — show a terminal in a pane for now in place of its own; no terminal: back.
- `terminal.search {}` — open the focused terminal's find bar (screen + scrollback); query stays with the terminal.
- `terminal.select_all {terminal?}` — select the terminal's whole screen and scrollback for copying.
- `terminal.select {terminal?, at?, to?, mode?}` — replace the selection; at defaults to the cursor or takes {row, col}; mode cell/word/line; optional to {row, col} with the view following.
- `terminal.adjust_selection {terminal?, direction req}` — move the selection's moving end (left/right/up/down/page/home/end/line_start/line_end) and follow it.
- `terminal.clear_selection {terminal?}` — clear a terminal's selection.
- `terminal.copy {}` — copy the focused terminal's selection; with no selection the key goes to the program.
- `terminal.paste {}` — paste into the focused terminal; copied files paste as if dropped.
- `terminal.paste_image {}` — paste the clipboard image (as a file on another machine; text on Windows).
- `terminal.scroll {lines?, pages?, to?, terminal?}` — scroll Herdr's view of the history by lines (negative = up), fractional pages, or to top/bottom; not the program's.
- `terminal.send_key {keys req, terminal?}` — send one key in keys.json syntax to a terminal, in its current keyboard mode.
- `terminal.right_click {to req, terminal?}` — choose where right-clicks go when the program takes the mouse: "program" or "menu".
- `terminal.pin {terminal req, pinned req}` — pin/unpin an agent at the top of the agent lists; kept on the terminal itself.

### agent (4)

- `agent.focus {terminal req}` — show an agent (sub-agents too).
- `agent.next {}` — show the next agent in the order the agents list shows them.
- `agent.prev {}` — show the previous agent.
- `agent.select {index req}` — show an agent by position (1 = first) in navigation order.

### layout (9)

- `layout.switch {name?}` — show a layout (layouts/<name>.json), or the next one without a name.
- `layout.clone {name req, as?}` — duplicate and switch to a layout, default name <name>-copy.
- `layout.set {layout req}` — replace a personal layout tree; shipped layouts accept only click/look fields, not structure.
- `layout.toggle {id req}` — hide or show a layout node.
- `layout.show {id req}` — show a layout node.
- `layout.hide {id req}` — hide a layout node.
- `layout.resize {id req, px?, weight?}` — size a layout node.
- `layout.select {stack req, child req}` — show one child of a stack (the stack command, see above).
- `layout.reset {name?}` — reset a shipped layout and its clicks; the old file is kept aside.

### mod / overlay (3)

- `mod.clone {name req, as?}` — duplicate a mod as <name>-copy (or as).
- `mod.open {name req}` — toggle a mod as the overlay its mod.json describes; calling again closes it.
- `overlay.close {id?}` — close an overlay (default: the top dialog or popup).

### window (3)

- `window.minimize {}` — minimize the window.
- `window.maximize {}` — maximize the window, or restore.
- `window.close {}` — close the window (on linux, quits).

### app (20, incl. macOS window-management)

- `app.help {}` — toggle the keys dialog.
- `app.palette {}` — toggle the command palette: every command by name, with its key.
- `app.settings {section?}` — open Settings; sections look, machines, alerts, updates, privacy, keyboard (macOS only).
- `app.welcome {}` — show the welcome again.
- `app.whats_new {}` — show what this release brought.
- `app.feedback {message?, from?}` — draft feedback for the person to review and send; from person or agent.
- `app.check_updates {}` — look for a newer Herdr and herdr-core now, even when automatic checks are off.
- `app.download_update {}` — download an available update and stage it for restart.
- `app.update_core {}` — update herdr-core to its latest release of this generation; terminals keep running.
- `app.update {}` — restart into the downloaded update; terminals keep running.
- `app.restart {}` — restart without requiring an update; terminals keep running.
- `app.reset {}` — the escape hatch: set the shown layout and keys aside, back to the default screen.
- `app.theme {name req}` — use a theme (a preset or themes/<name>.json).
- `app.zoom_in {}` / `app.zoom_out {}` / `app.zoom_reset {}` — make everything bigger, smaller, or back to normal size.
- `app.quit {}`, `app.hide {}`, `app.hide_others {}`, `app.show_all {}` — macOS only: quit, hide the app, hide other apps, show all.

### totals

81 commands: space 7, tab 9, pane 8, terminal 18, agent 4, layout 9, mod/overlay 3, window 3, app 20. No machine or misc domain; the closest are the machine-related paragraphs under `app.settings`/`space.new {machine}`.
