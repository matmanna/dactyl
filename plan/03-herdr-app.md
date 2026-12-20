# changes to herdr-app

_the desktop work: mostly a layout, a theme and mods, plus a few changes in the app itself_

facts are from herdr-app's readme, `docs/security.md`, `docs/mods.md`, `Cargo.toml` and the outline of its mod guide, read 2026-12-17. the body of the mod guide was not read, so anything about what a mod can draw is not verified.

## how the app is built

- a rust app drawing with gpui, with ghostty for terminals and quickjs for mods
- the window is defined by data and scripts the user can replace
  - layouts (`layouts/<name>.json`) arrange the window
  - mods (`mods/<name>/`) are javascript programs that draw panels, menus and dialogs
  - themes, `keys.json`, `settings.json`
- ships three layouts: herdr, terminals, herdr 98
- model: spaces (one machine, usually one repo), tabs, panes
- an agents sidebar lists agents as working, blocked, done or idle
- a command palette, settings pages, ssh machines from settings
- mods can add palette entries

## 1. the dactyl layout and theme

most of the paper design maps to a layout plus a theme.

- a `dactyl` layout
  - left sidebar, tabs along the top, rounded panes with small headers
  - pane frames and floating blocks are layout features (per the guide's outline)
- a `dactyl` theme from the paper tokens
  - window `#17181C`, sidebar `#1B1C21`, terminal `#0F1013`, selected row `#2B2D33`
  - status colors: needs you `#FF7A59`, done `#6FCF97`, failed `#F2615A`
  - inter for ui, jetbrains mono for terminals
- ship as files the user installs, or as shipped defaults in a dactyl build
- size: small to medium, no fork

## 2. mods for the rex-like parts

each is one mod, drawn from the paper mockups.

- studio sidebar
  - machines as headers, projects under them, sessions as rows with icon, name, path and status
  - "deploys" as an ordinary project group
  - herdr's spaces are per machine and usually per repo, so a space maps to a project group
- activity sidebar
  - same data, grouped blocked, working, done
  - "idle" from herdr maps to hidden or a fourth group; decide when building
- device switcher
  - a menu from the top bar: filter field, machines, sessions with shortcuts
- status indicators
  - three dots for working, labels for blocked, done and failed
  - "resuming" and "offline" need events from core; check that they exist
- command palette entries for resume and machine actions
- risk: whether the mod api can draw custom rows, grouping and a menu anchored to the top bar. read the "UI" and "The `herdr` module" sections of the mod guide before committing.

## 3. resume settings

- a settings page (as a mod, or added to the app's settings) matching the mockup
  - restore sessions after a restart
  - relaunch programs
  - ask before relaunching on a remote machine
  - saved screen and history size
  - the rule list, with add, edit and remove
- it edits herdr-core's `config.toml`, so it depends on [02-herdr-core.md](02-herdr-core.md) items 1 and 2
- until those land, the page can only toggle `restore_screen`

## 4. mod permissions

- today: "Mods are trusted code, not sandboxed extensions." a mod can run programs, read files and fetch urls with no prompt
- the crate has `capability.rs`, `policy.rs` and a quickjs `sandbox.rs`; what they enforce was not read
- proposal
  - a mod declares what it needs in `mod.json`: run programs, read files, network, remote machines
  - the app shows the list on install and blocks anything undeclared
  - shipped mods are exempt
- this is the biggest app change and the one most likely to need upstream agreement
- size: large

## 5. defaults for a dactyl build

- telemetry off by default (herdr releases have it on)
- `restore_screen = true` written at first run
- the dactyl layout and theme selected at first run
- these need either a fork build or an upstream option for distributors

## 6. native look and glass

- herdr-app draws everything with gpui, so it does not get macos liquid glass or libadwaita styling automatically
- glass is still possible with extra work, on macos and on linux: see [05-glass.md](05-glass.md)
- this replaces an earlier note here that said the app "cannot" do glass
- revised recommendation
  - herdr-app (gpui) on linux and macos, with the glass work from 05
  - swiftui only for ios, since gpui has no ios backend that we know of
  - this drops the separate swiftui mac client and the gtk shell from `research/05-platforms.md`
- still not native after this: standard controls (menus, sheets) are gpui's own on both platforms
- on linux, a mod or theme can still read the desktop's dark or light setting and accent color if the app exposes them; not verified

## 7. phone

- nothing was read about a herdr phone client
- core's `network/` module describes device membership, invites and an end-to-end encrypted transport with hosted or self-hosted relay, which is the hard part of a phone connection
- plan: a swiftui ios app over that transport, after reading `network/` and after core has scoped tokens (02, item 5)

## checks before starting

- read the mod guide's ui and `herdr` module sections; build a throwaway sidebar mod with grouped rows
- confirm a layout can place a custom mod as the sidebar and hide the stock one
- confirm mods receive status changes and machine connect or disconnect events
- read `capability.rs` and `policy.rs`
- check whether a theme can follow the system's dark or light setting
