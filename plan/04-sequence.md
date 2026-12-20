# sequence

_order of work, the checks that gate it, and how to work with upstream_

## approach

- dactyl starts as a distribution of herdr: a layout, a theme, mods and default settings on top of unmodified herdr-app and herdr-core
- changes to core go upstream first; fork only what upstream declines
- a fork is allowed by the licence (apache 2.0) and costs ongoing merges

why this order: the design work needs no fork, so it can ship while the core changes are discussed.

## phase 0: checks (about three days)

no feature work until these are answered.

- install herdr-app and herdr-core on linux; confirm reopen is fast (the slow reopen seen before was the tui)
- build a throwaway mod that draws a sidebar with grouped rows and status
- confirm a layout can swap the sidebar for a mod
- run a program that reports `OSC 7577`, kill core, check it comes back
- set `restore_screen = true` with 20 terminals and look at state size
- read `foreground.rs`, `capability.rs`, `policy.rs` and the `network/` module
- open an upstream discussion on resume rules before writing them

exit: a written yes or no on "the dactyl window can be built as mods".

## phase 1: the dactyl window (no fork)

- dactyl layout and theme
- studio sidebar mod
- activity sidebar mod
- status indicators
- device switcher mod
- first-run defaults as a setup script: layout, theme, `restore_screen`, telemetry off
- result: herdr with the dactyl look on linux

## phase 2: resume parity (core)

- resume rules for programs that do not report
- trust rules and "ask on remote machines"
- agent wrappers or hooks that report `OSC 7577` (claude code first)
- resume settings page in the app
- result: `npm run dev` and agents come back after a restart, which is rex's main lead

## phase 2b: convenience features

see [07-convenience-features.md](07-convenience-features.md). all are in scope.

- starts with an audit of herdr-app's commands to mark each feature have or missing
- then in the order given in 07: ports and forwarding, file transfer and path picker, undo close, notifications, navigation, links, icons and pane commands, the rest
- app-only items can run alongside phase 2; items that need core wait for upstream discussion

## phase 3: permissions

- scoped tokens in core
- declared permissions for mods in the app
- signed update manifests if dactyl ships its own builds

## phase 4: glass

see [05-glass.md](05-glass.md). needs a herdr-app fork or an upstream glass option.

- shared glass shader, shown first on the command palette
- transparent sidebar and top bar in the dactyl layout
- macos: blurred background, then the native glass view
- linux: compositor blur for the owner's compositor first, then the others
- settings and automatic fallbacks

can start any time after phase 1; it does not depend on phases 2 or 3.

## phase 5: phone

- swiftui ios client over core's encrypted transport
- pairing flow
- macos stays on herdr-app with glass; no separate swiftui mac client

## phase 6: sharing, web, history

from [06-vision-alignment.md](06-vision-alignment.md). depends on phase 3.

- session history in core and a history view in the window
- share one session with another person through a scoped token
- a web client, if the owner wants one

## priority note

phase 3 (permissions) underlies phone, sharing and web. when it competes with phase 4 (glass) for time, phase 3 goes first.

## what would change the plan

- phase 0 shows mods cannot draw the sidebar: move the window work into a herdr-app fork, or go to native shells sooner
- upstream declines resume rules: carry them in a core fork, kept small and rebased often
- upstream ships its own versions of these: drop ours and adopt theirs
- gpui's look on linux is not good enough for the owner: move to a gtk shell on core, at the cost of rebuilding what herdr-app gives for free

## open decisions for the owner

- accept herdr-app (gpui) as the client on linux and macos, with glass added, and swiftui only for ios
- which linux compositor to support first for glass
- distribution name and whether dactyl is presented as "built on herdr"
- whether to keep herdr's telemetry off by default in a dactyl build

## upstream etiquette

- read `CONTRIBUTING.md` in both repositories before the first issue
- one proposal per issue, with the problem first and a small design
- offer the resume rules change as a pull request with tests beside the existing resume tests
- keep dactyl's mods in dactyl's own repository; they need no upstream review
