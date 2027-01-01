---
name: Dactyl
description: An open source terminal that keeps your agents and programs running, on every machine you own.
colors:
  window: "#1E1F23"
  well: "#17181B"
  menu: "#2A2C31"
  hairline: "#34363C"
  ink: "#ECEDEF"
  ink-2: "#A4A7AE"
  ink-3: "#8A8E96"
  select: "#2F6FD6"
  needs: "#FF7A59"
  done: "#6FCF97"
  failed: "#F2615A"
typography:
  title:
    fontFamily: "Inter, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 600
  lead:
    fontFamily: "Inter, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 500
  body:
    fontFamily: "Inter, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 500
  small:
    fontFamily: "Inter, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 400
  terminal:
    fontFamily: "'JetBrains Mono', monospace"
    fontSize: "13px"
    lineHeight: "21px"
    fontWeight: 400
rounded:
  control: "8px"
  menu: "12px"
  pill: "9999px"
spacing:
  "1": "4px"
  "2": "8px"
  "3": "12px"
  "4": "16px"
  "6": "24px"
components:
  window:
    backgroundColor: "{colors.window}"
    textColor: "{colors.ink}"
    rounded: "{rounded.menu}"
  sidebar:
    backgroundColor: "{colors.well}"
    width: "272px"
    padding: "14px 10px 12px"
  nav-bar:
    height: "52px"
    padding: "0 12px"
  selected-row:
    backgroundColor: "{colors.menu}"
    rounded: "{rounded.control}"
  pane:
    backgroundColor: "{colors.well}"
    rounded: "{rounded.menu}"
  permission-card:
    backgroundColor: "{colors.window}"
    textColor: "{colors.ink}"
    rounded: "{rounded.menu}"
    padding: "14px"
  button-yes:
    backgroundColor: "{colors.needs}"
    textColor: "{colors.window}"
    rounded: "{rounded.control}"
    height: "44px"
  button-no:
    backgroundColor: "{colors.menu}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    height: "44px"
  phone-key:
    backgroundColor: "{colors.menu}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    height: "44px"
    size: "44px"
  phone-input:
    backgroundColor: "{colors.menu}"
    textColor: "{colors.ink-3}"
    typography: "{typography.body}"
    rounded: "{rounded.pill}"
    height: "44px"
---

# Design System: Dactyl

## Overview

**Creative North Star: "The Quiet Terminal"**
Dactyl is an operate-mode product: the person opens the window to continue work, not to admire a dashboard. The terminals are the screen. Everything else is a standard native control that stays out of the way until asked. Craft reference is Rex, Ghostty and Things 3 for structure and restraint, never for copying a look.

The world is a neutral dark window with one accent for selection and status color only on the thing that needs a person. Chrome is small: a 272px Studio sidebar, a 52px top bar, tabs, and near-opaque dark panes. Ambient motion means work is in flight; other motion only answers something the person did, or announces once that something needs them: tabs and rows take 160ms ease out, an icon hops three times and rests, and the Reduce motion setting removes all of it. Popups and dialogs fade in while rising a few px (150ms, menus 120ms) and close at once; the sidebar slides into its column and out of it. There are no decorative badges, glows, gradients in the UI, or nested cards. The logo's gradient lives in the app icon only.

**Sources of truth (owner decision, 2026-12-18):** the **Paper live tokens** are canonical: `window #1E1F23`, `well #17181B`, `menu #2A2C31`, `hairline #34363C`, `ink #ECEDEF`, `ink-2 #A4A7AE`, `ink-3 #8A8E96`, `select #2F6FD6`, `needs #FF7A59`, `done #6FCF97`; Inter + JetBrains Mono; text 12/13/15/17; spacing 4/8/12/16/24; radii control 8 / menu 12. The Style guide artboard's older values (`#17181C` window, `#1B1C21` sidebar, `#0F1013` terminal, `#2B2D33` selected, `#26282D` hairline, 28/20px type) are visual reference only and should not be used as tokens. `failed #F2615A` is pending its own Paper live token.

**Key Characteristics:**
- Dark neutral ground (`window #1E1F23`), recessed `well #17181B` for terminal panes/sidebar, raised `menu #2A2C31` for menus and selected rows, `hairline #34363C` for 1px separators.
- One accent per look, used for selection and the welcome page's button only: blue in Dark and Light (`select #2F6FD6`), cyan in Night (`#58BBD8`), lavender in Mocha (`#B4BEFE`), none in Charcoal (near-white `#EDEDED`, near-black `#1F1F1F` in its light half); status color reserved for meaning (`needs`, `done`, and pending `failed`).
- Inter for UI text, JetBrains Mono for terminal text only.
- Flat tonal layering, 1px hairlines, rounded native controls and pills; no shadows in the v1 dark UI.
- One vocabulary across desktop and phone: Studio, Activity, Machines, Blocked, Working, Done, Failed, Resuming, Offline.

## Colors

**Palette character:** mineral-dark neutrals from a late-night desk, one selection blue, warm orange for the one thing that needs a person, soft green for done.

### Live tokens
- **Window** (`--color-window`, `#1E1F23`): app window ground and settings window.
- **Well** (`--color-well`, `#17181B`): recessed surfaces (terminal panes and sidebar/settings rail).
- **Menu** (`--color-menu`, `#2A2C31`): popovers, menus, raised surfaces and selected rows.
- **Hairline** (`--color-hairline`, `#34363C`): 1px pane borders, dividers and separators.
- **Ink** (`--color-ink`, `#ECEDEF`): primary text.
- **Ink 2** (`--color-ink-2`, `#A4A7AE`): paths, secondary metadata, row subtitles.
- **Ink 3** (`--color-ink-3`, `#8A8E96`): tertiary detail, status detail, muted placeholders.

### Primary
- **Select** (`--color-select`, `#2F6FD6`): selected rows, active tab pills, focus accents, switches, and the one button of a welcome page. Never decorative; selection is the only place the accent appears on chrome.

### Tertiary / Status
- **Needs** (`--color-needs`, `#FF7A59`): blocked agent, permission prompts, orange outline on the permission card and "Blocked" labels.
- **Done** (`--color-done`, `#6FCF97`): finished, not yet seen; success states.
- **Failed** (`#F2615A`, not yet a Paper live token): exited with an error; error labels. Pending addition to the live token list.
- Status colors are fixed across platforms and themes; they carry meaning and are never remapped to a system accent.
- Working is three neutral/ink dots with brightness steps; Resuming is a teal spinner/ring; Offline is a gray dot.

### Named Rules
**The One Accent Rule.** Each look has one accent, for selection and the welcome page's button only. Blue is Dactyl's own; a named palette brings its own. If it is not clickable or selected, it is neutral.

**The Status Earns Its Color Rule.** Orange, green and red appear only on the specific agent, row or label that carries that state. No colored dots on rows that are fine.

## Typography

**UI / Terminal Fonts:** Inter (`--font-ui`) for all interface text; JetBrains Mono (`--font-term`) for terminal text only.

### Hierarchy
- **Title** (Inter, 600, 17px, `--text-title`): screen and panel titles.
- **Lead** (Inter, 500, 15px, `--text-lead`): emphasized rows and secondary headings.
- **Body** (Inter, 500, 13px, `--text-body`): sidebar, tabs, buttons, form labels, phone input.
- **Small** (Inter, 400, 12px, `--text-small`): paths and status detail, row subtitles, timestamps, phone nav labels.
- **Terminal** (JetBrains Mono, 400, 13px / 21px line height): terminal output; pane headers may use mono for program names and paths.
- Weights are not tokenized; keep heavy/semibold display against medium/regular labels for hierarchy. Never ship UI text below 12px except phone bottom-nav labels at 11 to 12px.

## Layout

**Desktop reference: 1440×900 artboard, 1400×860 window inset in mockups.**
- Sidebar: 272px wide, padding 14px top / 10px inline / 12px bottom; groups 252px wide; rows 32px tall.
- Top bar: 52px tall, 12px inline padding, 8px gap; sidebar toggle, device switcher pill ("api / This computer"), tabs, activity control, "+" button; window controls at the right on Linux.
- Pane area fills the rest; panes are rounded dark cards divided by a hairline; pane headers show program icon, name, path and a "..." menu.
- Settings window: 920×640 in mockups; navigation rail 208px with 14px/10px padding and 2px gap; content area 28px vertical / 36px horizontal padding.
- Activity sidebar: same 272px width, grouped Blocked / Working / Done; rows about 90 to 134px tall with a detail line; ages at the right edge.

**Phone reference: 390×844 artboard (deferred until the Android phase).**
- Status bar area 62px (use Android edge-to-edge insets instead of drawing a fake status bar).
- Nav 54px; bottom tab bar 83px with 8px top padding, 24px inline padding, 3px gap between icon and label; each tab 114px flexible with a 26px icon.
- Terminal screen fills the middle; key row 60px tall with 8px vertical / 16px inline padding and 8px gap; keys 44px minimum, radius control 8px (mockup measures 10px), background `menu`.
- Input bar: 16px inline padding, 4px top / 34px bottom, 10px gap; 44px pill with 13px body placeholder; 44px round send button in `select`.
- Permission card inside the terminal: 14px padding, menu radius 12px, 12px gap, 1px `needs` border; Yes button fills `needs` with `window` text, No button fills `menu` with `ink` text; both 44px tall.
- Phone lists: group headers ("Blocked", "Working", "Done") at 12px `ink-3`; rows in one rounded container with hairline separators; each row has a 44px icon tile, title, 12px status/detail line and chevron.

**Spacing rhythm:** 4 / 8 / 12 / 16 / 24 (`--spacing-1..6`). Tighter inside rows, generous around titles and terminal content.

**Density:** desktop dense but calm; mobile touch-first with 44px minimum targets and a key row for terminal modifiers.

## Elevation & Depth

Flat, tonal layering. Depth comes from ground (`window` / `well` / `menu`), 1px `hairline` borders and rounded containers, not shadows. Popovers, menus (device switcher, command palette, settings) use `menu` with a 1px `hairline` border and `radius-menu` 12px; the command palette is centered over the terminals.

Glass ships as two optional layouts, glass and frost. The window uses the compositor's behind-window blur, chrome and terminals are translucent, and text on glass must keep 4.5:1 contrast. Both layouts and their themes are generated from the plain ones by `clients/linux/setup/build-glass.py`: change the plain files or that script, never the generated files. The plain layout stays opaque.

**Shadow Vocabulary:** none in product chrome, glass and frost included.

## Shapes

- **Controls**: 8px radius (`--radius-control`); phone keys measure 10px in the mockup; use the 8px token unless a touch-specific rule is confirmed.
- **Menus / popovers / permission cards / windows / panes**: 12px radius (`--radius-menu`); the mockups show larger radii (14px window, 18px glass panes) but these are not live tokens.
- **Pills**: fully rounded (9999px) for the device switcher pill, active tab pill, selected sidebar rows and input fields.
- **Borders**: 1px `hairline` only; never double borders or nested cards.
- **Selection**: a soft filled pill (`menu` fill), not a bordered box.

## Components

**Window**: `window` ground, 1px `hairline` edge, `radius-menu` corners; window controls are plain small glyph buttons at the top right on Linux (min/max/close). The left sidebar and top bar are the only permanent chrome.

**Studio sidebar**: `well` ground, machines as bold headers, lowercase project groups under them, session rows with a 24 to 28px rounded app icon tile, name, dim `ink-2` path, and a right-aligned status label (Blocked `needs`, Done `done`, Working dots, Failed `failed`). Deploys is an ordinary project group. Footer holds small icon buttons (theme, search, activity/eye).

**Activity sidebar**: same width and styling, grouped Blocked / Working / Done. Rows show app icon tile, title (`lead` 15px), status/detail line (`small` `ink-3`), age at right, and small status pills ("Waiting for permission", "Editing Pricing.svelte", "Running 14 tests", "Generating routes"). Collapsing headers and a quiet empty state.

**Device switcher**: a 300px `menu` popover from the top-bar pill: filter/create field at top, machine headers ("This computer", "Build box", "Cloud VM"), session rows with checkmark for current and shortcuts (Alt+1..6) right-aligned, divider, then "New session" (Ctrl+Shift+N) and "Add remote host".

**Command palette**: 620px `menu` floating panel centered near the top: search field with magnifier, grouped results (Sessions, Resume, Machines, Extensions), selected row filled `select` with white text, shortcut hints right-aligned. Power features live here, not on the main screen.

**Settings window**: 920×640 in mockups with a 208px `well` navigation rail (General, Appearance, Resume, Agents, Machines, Phone, Extensions, Keyboard) and `window` content column. Toggles use `select`; rows have a title, `small` `ink-3` description and a control on the right (toggle, value field, chevron). Resume page groups: Restore sessions after a restart, Relaunch programs, Ask before relaunching on a remote machine, Scrollback kept per pane (10,000 lines), Rules list with Add rule and per-row action menu.

**Dialogs** (`dactyl-confirm`, the telemetry question, block options, the core picker, a menu's own rename and delete): `menu` ground, 1px `hairline`, `radius-menu`. A question that needs one answer is 320px wide with 12px padding, a 13px medium title and a 12px `ink-2` line under it; a dialog with content of its own uses the 15px lead for its title and 16px padding. Cancel comes first and the button that does it is last, also inside Settings. The card is `popupCard` in `clients/linux/shared/dactyl-look.js`.

**Buttons**: all from `clients/linux/shared/dactyl-button.js`; `clients/linux/tools/test-buttons.mjs` is a reminder: it catches the usual copies, and a button written another way gets past it.
- `dialogButton`, 28px: the one Enter takes is a wash of `ink` (16%, 22% under the pointer) with an edge of `ink` and its key beside the label, so that it leads over the "on" choice of a set; the other is plain `ink-2` text with `Esc`. This wash is the primary button everywhere but on the welcome page. No accent fill: the same popups mark the selected row with the accent, and some themes have a red one.
- `outlineButton`, 28px: does one thing at the end of a Settings row or beside a field. Beside a field whose Enter does the same it is the wash, without the key.
- `rowButton`, 24px: one of several in a list's row, plain `ink-2` text.
- `segment`, 28px: one of a set where one is on.
- `escButton`: closes a popup, top right.
- A button that deletes looks like any other. Once it asks, it is the wash, and a second press right after the first does nothing. The question above it says what goes, and red stays with what failed.
- The main button fades only while its work runs. In a form that is not ready it goes to the field that needs a value.
- Esc in the corner does what the Esc key does at that moment, such as clearing a search first.
- A field in a popup is `fieldBox` in `clients/linux/shared/dactyl-field.js`: 30px, the theme's `background`, hairline edge, accent edge while it has the keyboard, `failed` edge and text when it is wrong. That ground is darker than the popup in the dark themes, the same white or cream in most light ones and clear in glass and frost, so the edge has to show the field.
- The selected row of a list has the accent, in quick look too. In the core picker the accent is the dot of the chosen core, so the row the keyboard is on is `selected` grey.

**Pane header**: small icon + program name + dim `ink-2` path, overflow "..." button; active/inactive states quiet; a divider line marks "Resumed after restart, 9:12 AM".

**Permission prompt (terminal)**: terminal-inline card with `needs` border, exact command in mono, numbered "1. Yes" / "2. No" affordances; on phone the same card becomes two large buttons. Yes fills `needs`, No fills `menu`. Never auto-approve.

**Phone bottom navigation**: three tabs (Studio, Activity, Machines); 26px icons with 11 to 12px labels; active tab uses `select`, inactive `ink-3`.

**Phone terminal**: nav with back button, title and machine/session subtitle, overflow menu; JetBrains Mono terminal content; permission card; key row (esc, tab, ctrl, spacer, up, down); input bar with "Message or command" and round `select` send button.

**Welcome** (`dactyl-welcome`, `dactyl-opening`): the first start of a new install, once. It is a page in a tab of its own, so the tab bar, the sidebar and every choice on it are the real window. An opening leads to it: the app icon's sky fills the window, the mascot rises and opens its eye, and the whole picture shrinks into the icon on the page. It waits until its pictures are loaded, takes under two seconds, and any key or click ends it. With reduced motion it is a fade. "Bring your setup" comes first when Rex, Herdr or Ghostty is found: one row for each with a tick, a plain summary and Choose, which lists its items. A row shows its own progress, or why it failed. Plugins and machines start without a tick. "Make it yours" has theme cards, the last place on the row for adding one, then the sidebar, the tab bar and the window, each a label with a segmented control. The same choices are in Settings. A page is a title, rows with dividers and one accent button, 716px wide at most, and scrolls in a small window. Text of two pages is never on screen together: one leaves in 50 ms, the next comes in over 100 ms. Done closes the tab and shows the first session that came over, or a new terminal. Nothing else asks for attention during that start: the telemetry question waits for the second one. The opening, this page and the empty sidebar are the only places the mascot appears in the window.

**Copied** (`dactyl-copied`): a 132 by 30 card on the header of the pane that was copied from, in its middle and left of its buttons, for 1.2 seconds. A header too narrow for that has it underneath. It says `Copied`, and the number of lines when there are several, never the text itself. A new one replaces it, it leaves when the pointer reaches it, and it has no icon, sound or motion. A button that copies says `Copied` itself and shows no card.

**What's new** (`dactyl-whats-new`): an offer, not an interruption, because whoever opens the window after an update came to work. A 300px card sits under the pane header at the right, away from prompts at the bottom and toasts in the corner below. It has a still picture, one sentence and two buttons, never takes the keyboard, and stays until it is answered. Each version offers itself once. The larger view is a dialog, 880 by 540: titles on the left, a 16:9 clip with a title and one or two sentences on the right. A clip plays twice, then rests on its last picture with a play button, because the window redraws for as long as it moves. With reduced motion only the still shows. A change that can be turned off or set up has a link under its text that names the setting: 12px `ink-2`, underlined, `ink` under the pointer. `S` opens it when it is the only one on the page. Earlier versions are text.

**Status indicators**: six fixed forms: Working (three dots with brightness steps), Blocked (`needs` dot), Done (`done` check), Failed (`failed` x), Resuming (teal spinner/ring), Offline (gray dot). Each has a short muted description in the style guide.

## Do's and Don'ts

### Do:
- **Do** use the Paper live tokens: `window #1E1F23`, `well #17181B`, `menu #2A2C31`, `hairline #34363C`, `ink #ECEDEF`, `ink-2 #A4A7AE`, `ink-3 #8A8E96`, `select #2F6FD6`, `needs #FF7A59`, `done #6FCF97`. These are the dark theme. Light and the other themes live in `clients/linux/theme/` (added 2026-12-18 at the owner's request; not yet drawn in Paper).
- **Do** keep status colors fixed across desktop and phone and use them only on the element in that state.
- **Do** use Inter for UI and JetBrains Mono for terminal text only; sizes 12/13/15/17.
- **Do** use 1px `hairline` borders, `radius-control` 8px / `radius-menu` 12px, rounded pills and flat tonal layering.
- **Do** keep the terminal surface opaque and the primary action typing.
- **Do** use 44px minimum touch targets on Android and the same vocabulary as desktop.

### Don't:
- **Don't** add eyebrows, decorative badges, glows, gradient blobs or nested cards to UI chrome.
- **Don't** use the selection blue as decoration or re-theme status colors to a system accent.
- **Don't** put brand rows or logos inside the working window. The welcome and the empty sidebar are the two exceptions.
- **Don't** add a persistent second sidebar or move power features (extensions, resume rules) onto the main screen.
- **Don't** use shadows in chrome, or add translucency to the plain layout. Glass belongs to the glass and frost layouts.
- **Don't** ship placeholder service icons as official logos; swap them for licensed assets before release.
