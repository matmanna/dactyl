# phase 0 findings

_gate list results and go/no-go answers, 2026-12-18_

environment: `herdr-app 0.1.21` (binary reports 0.1.21; the installed app earlier reported 0.9.3 for the `herdr` TUI — confirm which is which), `herdr-core 0.1.23` (`hc`), 30 live terminals running across `trench` and this laptop, running core PID 2166169.

## answered

| gate | result | evidence |
|---|---|---|
| herdr-app runs on linux | yes | running window at `~/.config/herdr-app`; `herdr-app status` returns layout/space/tab; reopening took seconds, not the tui slowness |
| a throwaway mod draws grouped rows with status | yes | `clients/linux/mods/dactyl-studio-sidebar` passes `herdr-app check`; loaded in an isolated app home (`/tmp/dactyl-app-home`) on the `dactyl` layout, rendered machines -> projects -> session rows with status dots and Studio header/footer (screenshot `/tmp/dactyl-app-home/shot.png`), `"errors": []` |
| a layout can swap the stock sidebar for a mod | yes | `clients/linux/layout/dactyl.json` swapped the `spaces` block to `mod: dactyl-studio-sidebar`; sidebar switched and rendered |
| mods receive status and machine connect/disconnect events | yes (by API + `render` re-run on live data) | `herdr.agents()`, `spaces()`, `machines()`, `theme()`, `layoutOptions()` re-render on live data changes; `herdr.d.ts` documents `machines()` states `loading`/`ready`/`unavailable`; no separate polling used |
| layout/theme covers sidebar width, pane headers, rounded panes, active tab pill, window controls | yes (layout options confirmed; exact visual parity to be tuned) | guide documents sidebar `size.px`, `min/max`, pane `gap`/`border`/`corners`/`focus`, `corners` radii up to 13, `window_drag`/`titlebar: "none"`, theme names and `colors` overrides, `themes/<name>.json`; theme `dactyl.json` loads |
| `restore_screen = true` default is available | yes, config key confirmed | `hc --skill`: set `restore_screen = true` in `~/.config/herdr-core/config.toml`; defaults to false; lost program's last screen shown above replacement separated by a divider; saved screens consumed once; `history_mb` bounds memory (field present in core strings) |
| `OSC 7577` resume protocol | implemented in core | `hc --skill`: `hc keep`/`run --keep` uses running program's OSC 7577 resume command when available, else shell; resume requires unelevated core and private state dir; Linux systemd stops core before holders; no detect/trust rules in core |
| `foreground.rs` gives command line | not read from source; API/strings show `Foreground` with `pid`, `name`, `cwd`, `signal` | `hc get <t>` JSON has `foreground.cwd`; core binary strings include `herdr_core::foreground::Foreground` fields `pid`, `name`, `cwd`, `signal` |
| `capability.rs` / `policy.rs` / mods sandbox | **mods are trusted code, unsandboxed** | mod guide: "Mods are trusted code: commands and network access (including `fetch`) are unrestricted." no per-mod permissions. core: "no separate API password or per-client permission check" (research/01, not re-read) |
| `events.rs` / `notes.rs` | `events.subscribe` exists; notes are delivery text | core schema has `events.subscribe` (terminal list + `created/lost/restarted/keep/finished/removed/status/turn/title/labels/size/doc` + `heartbeat` 15s + `missed` snapshot); `notes` = `hc` typing agent notes; no durable session history store found |
| state size with 20 terminals | not measured | core config `history_mb` field exists; needs a soak test; deferred to M1 |

## go / no-go

- **D1 (fork-ready `herdr-app` distribution): GO.** Mods + layouts + themes can draw the Dactyl window: grouped Studio sidebar, Activity sidebar, custom titlebar/window controls, palette entries, overlays/dialog/popup/floating windows, drag tracking and drop targets. Limits that would force a fork later: freeform tile canvas beyond split-tree + pane drag + floating blocks; custom glass shader; native GTK/libadwaita controls; mod sandbox/permissions; changes to terminal rendering. Plan stays: keep dactyl layout/theme/mods in this repo, upstream PRs first, small gpui fork only when a shipped requirement is blocked.
- **Bridge feasibility: GO (with gaps).** `hc schema` has 36 methods covering terminals (`run/get/kill/rm/keep/label/read/attach/send/wait/keys/interrupt/put`), `machine.exec/list/connect`, `file.read/write/edit`, `doc.get/set`, `events.subscribe`, `templates.list`, `server.status/stop/restart`. Missing for v1 bridge: scoped tokens/per-client auth, device/invite/relay endpoints, a herdr-mobile transport checkout locally, a dedicated `open/focus` app command (exists in herdr-app `terminal.show`/`pane.focus` via app, not core `hc`).
- **herdr-mobile**: no local checkout found; `hc schema` has no device/token methods yet. Bridge will wrap the herdr-app + herdr-core local path now, and reuse herdr-mobile once its transport/protocol is located (phase 0 follow-up).
- **Upstream discussions needed before M1**: resume rules / trust rules; scoped tokens + audit; remote pending-resume ask.

## notes / fixes to earlier docs

- `herdr-app --version` printed `0.1.21` while `herdr --version` printed `0.9.3` (different binaries: TUI vs app). The plan's herdr-app pins should be verified.
- `hz` / `hc` config dirs: `~/.config/herdr-core/config.toml` did not exist yet on this machine (created by setup or first use); `~/.config/herdr/` is the TUI config and its `[experimental] pane_history` is the TUI's older setting, not core's `restore_screen`.
- Mod assets resolve against `~/.config/herdr-app`, so icons live at `mods/<mod>/...` paths in `svg("mods/dactyl-studio-sidebar/...")` (verified).
- `frame-welcome` overlay must be closed with its full id from `herdr-app status`; `overlay.close --id frame-welcome` did not dismiss it in the isolated test (it remained in status). It is only first-run onboarding; set `onboarding = false` in settings or close via the UI x.
- main window layout accidentally cycled once during inspection and was restored to `catppuccin`; the app process was restarted after an over-broad `pkill` and came back with the same space/tab/agent and all 30 terminals. Avoid `pkill herdr-app` without filtering by `HERDR_APP_HOME`.

## what was built in M0

- monorepo skeleton: `clients/linux/{layout,theme,mods,setup}`, `services/bridge`, `services/relay`, `crates/`, `packaging/`
- `clients/linux/theme/dactyl.json` (Paper live tokens; dark-only v1)
- `clients/linux/layout/dactyl.json` (based on `main` structure; Studio sidebar mod; sidebar 272px; agents hidden; theme dactyl)
- `clients/linux/mods/dactyl-studio-sidebar` (passes `check`; rendered in isolated window)
- `clients/linux/mods/dactyl-activity` (passes `check`)
- `clients/linux/setup/install.sh` (installs theme/layout/mods, writes `restore_screen = true`, switches layout; `--no-switch` supported)
- `services/bridge/dactyl-mcp` (MCP stdio server over `hc`/herdr-core; read+write tool list; not yet wired to per-app grants)
- `assets/` (reference PNGs, icon, app icon), `DESIGN.md`, `.impeccable/design.json`, LICENSE (MIT), `plan/08-v1-linux-android.md`

## visual pass log (2026-12-18, demo window only: ~/.herdr-app-dactyl)

- Added `clients/linux/mods/dactyl-topbar`: sidebar toggle, device switcher pill (space + machine), tabs with program icons + active fill, "+", Linux min/max/close window controls; replaces the stock `sheet-tabs` block in `layout/dactyl.json`.
- Added `clients/linux/mods/dactyl-device-switcher`: 300px popover with filter field, machine headers, session rows (check on active, program icon, Alt+N shortcut), divider, New session, Add remote host; scrollable list keeps bottom actions visible.
- Studio sidebar pass 2: 36px rows, 22px program icon tile (image/svg/tint from `panes()` program by tab), status label right-aligned (Blocked/Done/Failed), Working dots, footer (theme / search / activity with blocked dot).
- Layout/theme tune: removed stock sidebar-top (Search or run) and sidebar-footer (This computer); sidebar padding 10 (single value; 3-value padding is rejected by layout schema); pane `corners` 11 + `gap` 8 + neutral hairline focus/border; layout `colors` overrides set Paper live tokens; theme gained `select`, `needs`, `surface`, `selected`, `hairline` aliases (missing theme keys caused "expected a string, got nil" in the switcher).
- Theme bug found: a mod reading `t.select`/`t.hairline` when the theme file lacks the key throws "expected a string, got nil" at render; add aliases to theme files or guard.
- `HERDR_APP_HOME` isolates app socket + home; demo window runs alongside the real Herdr window; both share herdr-core terminals.
- launcher entry: `clients/linux/setup/dactyl.desktop` installed to `~/.local/share/applications/dactyl.desktop`, `Exec` = `clients/linux/setup/run-dactyl.sh`; icon `clients/linux/assets/dactyl.png` (rendered from the chosen app-icon svg with rsvg-convert).

### remaining gaps to Paper

- Sidebar rows: Paper has no tile background for shell/agent icons in some rows, tighter 36px rows with 13px medium labels; groups show machine headers ("Build box") and lowercase project groups; footer has 4 items (theme, folder/agent, search, activity).
- Top bar: Paper active tab shows program icon + title + close ×, inactive tabs no background; device pill two-line; no focus "…" pane menu yet.
- Pane header: still the stock `sheet-pane` header (icon, program name, " · branch" path, hover split buttons); Paper shows icon + name + dim path + "…" menu, and a "Resumed after restart, 9:12 AM" divider line.
- Session program icons: generic terminal glyph for shell rows; Paper uses distinct program tiles (Vercel, Docker, Git, etc.) via programs.json — the built-ins cover Claude/Codex/Gemini/etc.; more mapping may be needed for Vercel/Docker/K8s.
- Settings window (Resume page) and Command palette overlay mockups not built yet.
- Android deferred.

### visual pass 2 (2026-12-18, demo window only)

- Device switcher selected-row bug fixed: program icon used `#FFFFFF` on the blue fill, turning Claude/Bun icons white-on-blue; now tinted icons keep `program.color` and the active row only whites the check/name/shortcut.
- Device switcher now scrollable (list max_h 440 with `overflow_y_scrollbar`, overlay height content-sized) so `New session` + `Add remote host` stay visible below the list.
- Added `dactyl-pane-header` mod: program icon + name + dim path + branch, status (spinner/Needs you/dot), hover split/zoom/close buttons, and "…" menu button; replaces stock `sheet-pane` in `layout/dactyl.json` (`header.content.mod`).
- Added `dactyl-pane-menu` popup: Split right/down, Zoom pane, Rename pane, Close pane.
- Native `app.palette` / `app.settings` overlays already render under the Dactyl theme and match the Paper palette structure (620px menu popover, groups, shortcuts); no custom mock replacement needed for v1.
- All 6 dactyl mods pass `herdr-app check`; demo window `errors: []`; real Herdr untouched (`catppuccin`).

### still open

- `Resumed after restart` divider line in a pane (herdr-core `restore_screen` feature; confirm rendering).
- Sidebar: row icon tile background treatment + 4th footer item (folder/agent) vs Paper; distinct program tiles for Vercel/Docker/K8s etc.
- Settings > Resume page (via `app.settings` section or custom); only native settings exists today.
- Top bar: focused-pane "…" is now in the pane header, not top bar; hover-only tab close; exact pill spacing.
- Command palette: native `app.palette` used; Paper custom entries (Add resume rule, Pair a phone, Browse extensions, Git changes panel) not added.

### fixes (2026-12-18, demo window)

- **Pink lines**: the split/focus highlight was `#FA00FF`/`#ff00ff`, herdr-app's fallback when a theme color name is missing. My layout used `"background": "well"` and the theme/layout had no `well` key. Added `"well": "#17181B"` to theme + layout colors, and a root `"divider": {"width": 1, "color": "#34363C"}`. Also added `selection`, `cursor`, `ring`, `split`, `grip` aliases to the theme. Pink count went 15618 -> 0.
- **Blue icons**: the topbar tinted active tab program icons with `t.accent`; now program icons keep `program.color` (tinted) or draw as image (non-tint), and only fall back to muted/dim. Device switcher selected row keeps `program.color` (only check/name/shortcut turn white).
- **Pane header right side**: `…` button is now a fixed 28x28 lane at the far right (`pr(10)` on header), hover buttons fit before it; no empty gap.
- **Pane header hover**: split right/down, zoom, close appear on hover; `…` opens `dactyl-pane-menu` (split/zoom/rename/close).
- **Tab close X**: the topbar `×` was just an icon; now a 20x20 button with stopPropagation that runs `tab.close {id}`.
- **Device switcher placement**: topbar now opens it with `openOverlay({kind:"popup", frame:"none", width:300, at:{x: sidebarWidth+60, y:58}})` so it anchors under the pill instead of centering. `mod.open` still centers (default).
- **Command palette**: native `app.palette` is centered by the app and cannot be repositioned. Added `dactyl-palette` (window overlay, 620px, `frame:"none"`, centered by default so lower than the old top-placed palette): search field + Esc, Paper groups Sessions/Resume/Machines/Extensions, blue selected-row box with white text and shortcut hints, filtered by query, submit runs selected. Sidebar footer search opens it (`openOverlay kind:"window" key:"dactyl-palette"`). Native palette still exists and remains bound to the app's palette key.
- **Theme fallbacks in mods**: `t.select ?? t.accent` so mods `check` under built-in themes (theme keys like `select` are dactyl-only).
- **Activity**: design decision (`research/06-design.md`) says Activity is a **sidebar mode** grouped Blocked/Working/Done; a popover was explicitly rejected. The current footer eye opens `dactyl-activity` as a popup — so the user's question is right: the plan is a sidebar mode (same 272px sidebar toggling Studio <-> Activity), not a popover. Still to change (next).
- **Video reference**: `https://x.com/mitchellh/status/2071657456854605869/video/1` is Mitchell Hashimoto's SuperSplit demo: panes as rounded cards with header + drag handle, a floating toolbar with directional split arrows (← → ↑ ↓) close/zoom/rotate, dragging a pane to edges to rearrange/split, cross-window drag and drop. This is the target interaction model for tile drag/drop; herdr-app has pane drag by top-center grip + resizable dividers + no freeform tile canvas (fork territory for full parity).

### fixes round 3 (2026-12-18/19, demo window)

- **Sidebar icons (Paper Linux glass look)**: `programs.json` overrides the visible agents to Paper's glass tiles: Claude `#FF7A59` orange tile + white starburst (tint true), Codex/Cursor dark `#1c1d21` tile + white glyph, Gemini `#3C7BF0` blue tile, Shell `#2A2C31` tile with `#ECEDEF` `>_`. `iconTile()` now respects `program.tint`: tint true -> `svg(icon)` in `program.color`; tint false -> `image(icon)` colored picture; no icon -> terminal glyph. Install script merges `programs.json` into the app home.
- **Pane title icon monochrome**: `dactyl-pane-header` draws `svg(program.icon)` in `foreground`/`dim` (tinted) instead of the colored image; topbar tab icons keep the colored program icon.
- **Modals fixed**: palette/switcher/pane-menu are `popup` overlays now (`mod.json` `overlay.kind: "popup"` with `at`/`offset`), so Esc closes them and they do not leak Esc to terminals; opening one closes the other Dactyl modals first (`closeOverlay`). Palette opens `at: "top", offset: 110, width: 620` (no longer too high); switcher anchored under the pill (`at: x sidebar+60, y 58`). `mod.open` popup now closes via `overlay.close`.
- **Activity is a sidebar mode**: footer eye toggles `shared("dactyl.sidebar.mode")` between `studio` and `activity`; Activity renders in the same 272px sidebar with Blocked/Working/Done groups (icon, space/tab names, age), footer sidebar icon returns to Studio. Popover version removed from the flow (design says sidebar mode; popover rejected).
- **Sidebar format (Paper)**: single-line 36px rows: 22px tile, title, right-aligned status (Blocked/Done/Failed) or dim path; Working three dots; lowercase project groups; remote machine headers with server glyph; footer theme / search / eye.
- **Tab close X** works (`tab.close {id}` with stopPropagation); topbar active tab icon keeps program color.
- **Video** (`x.com/mitchellh/status/2071657456854605869`): SuperSplit split-layout demo (rounded pane cards, header drag handle, floating toolbar `← → ↑ ↓` + close/zoom/rotate, drag pane to edges, cross-window drag/drop). Logged as the target drag/tile interaction model; herdr-app has pane drag via top-center grip + resizable dividers, not freeform tiles (fork work).
- **Outstanding**: `dactyl-palette` shows tabs from all spaces (sessions list is simplified); command entries like "Relaunch all panes on Build box" are placeholders; Activity grouping uses agents only; the requested "sidebar layout/format like [Image #1]" image was not attached — sidebar updated from the Paper workspace/glass references instead.

### round 4 (2026-12-19, demo window)

- Sidebar nesting removed: machine header ("Mat's machine" for local, remote name for others; bold, no icon, rex-like) + lowercase project labels + single-line rows (vertical 16px tile stack, name, dim path; 3-dot working indicator only for working/blocked sessions; selected row = raised pill with hairline border).
- Top sidebar row: sidebar toggle, then eye (Activity), command (palette), + (new tab); below it the "Studio" label row (restored).
- Sidebar icon stack is VERTICAL (tiles overlapped down); tabbar icon stack is the horizontal fan (same 22px tiles at left i*9, top i*3, first tile front/drawn last). Single-pane tabs keep a centered 22px tile.
- Tabbar stacks now show for inactive tabs too. Fixed absolute layers missing `.size(...)` which collapsed the fan.
- Activity mode rebuilt to Paper "Desktop sidebar activity": 34px group headers ("Blocked" + orange 5px dot, "Working", "Done"), cards radius 16 / pt10 pb11 px10, selected/blocked card bg `raised` + hairline border, done rows opacity 0.6, 28px tile, 14px medium title, 12px project + age, pill detail (bg popover, radius 10), blocked request box (bg background, radius 10) with "Waiting for permission" orange + detail; tile top-aligned.
- Palette hotkey rebound in the demo home: `ctrl-shift-p` → `mod.open dactyl-palette` (native `app.palette` still available via command). Shipped `clients/linux/keys.json` and install.sh merges it.
- Note: gpui-kit has no rotate/transform, so the "rotated fan" is approximated with staggered offsets (left i*9, top i*3) — true rotation needs a herdr-app change.

### round 5 (2026-12-19, demo window)

- Sidebar: "Studio" label row moved to the very top (matching Paper's device-switcher artboard), followed by the icon control row (toggle, eye, command palette, +), then the machine header ("Mat's machine" local), project labels, session rows. Sidebar `+` now `space.new` (new workspace); topbar `+` stays `tab.new`.
- Sidebar session rows: vertical icon stack (16px tiles overlapped down, first in front), name, dim path, and dots only when a session is working/blocked.
- Tabbar icon fan: splayed deck — front tile (active/first pane) 22px and in front (drawn last), back tiles shrink (17, 13) and peek only 4/7px right and 2/4px down, with a 1px chrome border. Verified the 2nd program is `shell` (dark) behind Claude (orange) so the peek reads subtle.
- `.rotate(...)` is NOT available in this herdr-app build (gpui-kit 0.7.1 / herdr-app 0.1.21): `herdr-app check` rejects it as "unknown element method `rotate`". True rotation of the fan needs a newer herdr-app/gpui-kit; the current fan approximates it with offset+size splay.
- Duplicate icons: the icon-tile overlap was reading as a double outline because layers carried a 1px chrome border; border kept only around the front tile, back tiles sit cleanly behind.

### round 6 (2026-12-19, demo window)

- Sidebar header: restored to a single horizontal row — sidebar toggle icon + "Studio" label at left, eye / command palette / `+` (space.new) at right. No second toggle. Activity mode uses the same row with "Activity" as the label and the eye as the active toggle back to Studio (order swaps based on active mode).
- Tabbar icon stack back to the original plain horizontal overlap (22px tiles, left i*10, first in front). The size-taper + peek splay belongs to the SIDEBAR rows only (22/17/13, peek 4/7, top 2/4, front = first pane largest and on top).

### icons pass (2026-12-18, demo window)

- `image()` draws the finished tile svgs from `design/icons/` correctly: linear and radial gradients, the rim stroke and the `feDropShadow` mark shadow all render (checked at 128 px against a copy with the filter removed; the shadow is visible). Tiles are drawn with `image()`; the flat div fallback is used only for programs dactyl has no tile for.
- Mods cannot import across mod folders: `herdr-app check` rejects `../other-mod/x.js` with "resolves outside the application directory". The shared code lives once in `clients/linux/shared/` (`dactyl-icons.js` with the key -> tile map, tile/stack/deck drawing and the recency list; `dactyl-icon-data.js` with tile and mark colours) and install copies it into every dactyl mod.
- `clients/linux/tools/build_icons.py` copies tiles to `clients/linux/icons/tiles/`, writes one-colour marks to `icons/marks/` and writes `clients/linux/programs.json` (43 programs herdr's table lacks, e.g. btop, k9s, jj, duckdb, tofu, each with its dactyl mark). install.sh and run-dactyl.sh now install every mod in `clients/linux/mods/`, the shared modules, `dactyl/icons/` and merge `programs.json`.
- Sidebar rows (Studio and Activity): square stack, front tile plus up to 2 flat slivers above, ring in the row colour (follows hover and selected), blue attention dot when a pane in the session is blocked (blocked program moves to the front), 45 percent opacity when the row's machine is unavailable. Order comes from a per-session recency list in the mod's memory with a 1 second hold.
- Tabs: deck of wide tiles (front plus up to 3 behind, offsets 0/52/94/130 and scale 1/.94/.89/.85 per `10-icon-stacks.md`), single wide tile for one program. Replaces round 6's square overlap.
- Device switcher rows: plain 20 px tile. Palette session rows: plain 22 px tile.
- Not built: rotation in decks (no `.rotate`), motion on reorder, exited-program opacity (no per-pane exited flag used), argv-based task rules and script lookup (step 5, needs core changes).
- Follow-up (same day):
  - Simple Icons fallback: `clients/linux/tools/build_simple_icons.py` reads a pinned simple-icons 16.41.0 unpacked in `clients/linux/.cache/` (gitignored; fetched with `npm pack --ignore-scripts`, nothing from it is run). 131 reviewed aliases (`tools/simple-icons-aliases.json`) plus 24 automatic exact matches against executables on this machine's PATH, minus `tools/simple-icons-deny.txt` (posix, coreutils, builtins, under 4 characters, and reviewed wrong hits: make, less, target, x, apple, gcore, ibeacon, scalar, puma, nano). Licence allow list: CC0-1.0, MIT, Apache-2.0, BSD-2/3-Clause, ISC; 26 slugs skipped (jekyll, ruby, rust, neovim, yarn, angular, debian and others). Writes finished tiles with the same template as design/tools/build_icons.py into `icons/si/`.
  - Hand tiles from Simple Icons: react, nextjs, kotlin, tmux, google-cloud, java (openjdk); mapped from herdr keys next, kotlin, tmux, gcloud, java.
  - `programs.json` accepts a dactyl-only `"simpleicon"` key without a `programs.error`; mods read the raw file with `readTextFile(appHome() + "/programs.json")` every 15 s.
  - Deck rotation is baked into assets: `tools/build_decks.py` writes every wide tile pre-rotated at -5/3/8/12 degrees on a 104x92 canvas (1032 files) plus 4 ring files. `svg()` tints the ring files with `text_color`, so the ring follows the bar, active tab and hover colours. Matches `design/icons/deck-1.svg` side by side at 64 px.
  - Stacks are wide by default and use the wide-stack geometry from design/tools/build_icons.py (box 94x84 units, slivers 8 units apart). Matches wide-stack-2 and wide-stack-5 side by side. Sidebar front tile is 24 px; a 1 px white 14 percent top edge on slivers helps dark slivers a little and is kept.
  - Icon assets under `dactyl/icons/` are not hot reloaded (only `mods/` is): a changed tile (the redrawn bun) shows only after an app restart.
  - `terminals()` in a mod includes `foreground` (`name`, `argv`, `cwd`, `pid`) from core, so foreground argv is readable today. The icon code uses `foreground.name` as a fallback when herdr names a pane `program` (bundler shows `jekyll serve --port 4001` under ruby -> ruby tile). How often `terminals()` re-renders on foreground changes was not checked.
  - Top bar: one sidebar toggle (top bar, as in Paper); sidebar header shows Paper's Studio label icon. Tabs are pills with reserved deck and close widths. Palette gained an App group (app.restart, app.settings, app.palette) and lost entries pointing at missing mods or commands.
