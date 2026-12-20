# dactyl plan

_what to change in herdr-core and herdr-app so dactyl matches rex where rex is ahead_

written 2026-12-17, from a read of the herdr-core and herdr-app repositories on that day. the research notes are in [../research/](../research/README.md).

## files

- [01-gap-analysis.md](01-gap-analysis.md): each rex advantage, what herdr has today, what is left
- [02-herdr-core.md](02-herdr-core.md): changes to the server
- [03-herdr-app.md](03-herdr-app.md): changes to the desktop app
- [04-sequence.md](04-sequence.md): order of work, checks to run first, how to work with upstream
- [05-glass.md](05-glass.md): a liquid glass look on macos and linux in a gpui app
- [06-vision-alignment.md](06-vision-alignment.md): superlogical's stated direction and what dactyl does about each part
- [07-convenience-features.md](07-convenience-features.md): port forwarding, file transfer, undo close, notifications and the rest of rex's everyday features
- [08-v1-linux-android.md](08-v1-linux-android.md): first shippable release: linux desktop client + MCP control bridge for external bots (android deferred), with design system notes, gates, milestones and decisions
- [10-icon-stacks.md](10-icon-stacks.md): how program icons, stacks and decks behave in the sidebar, tabs and phone
- [11-program-icons.md](11-program-icons.md): how icons are drawn, which icon each command gets, and how the running command is detected
- [12-keybinds.md](12-keybinds.md): rex's default shortcuts, the dactyl linux binding for each, and what has no command yet
- [13-dactyl-core.md](13-dactyl-core.md): the herdr-core fork that runs beside herdr-core, what was renamed, how to build and run it, resume rules, and what is unfinished
- [14-docs-site.md](14-docs-site.md): brief for a subagent to build the docs site with waku and fumadocs: pages, comparison tables, writing and design rules, mascot, checks

## the short version

- herdr-core already has most of what makes rex's server good
  - programs live in holder processes and survive a core restart or update
  - `OSC 7577` program resume is implemented
  - `OSC 7501` program status is implemented
  - screen state uses ghostty's vt library
  - remote machines work over ssh
- the server gaps are narrow
  - no resume for programs that do not report (rex covers these with detect and trust rules)
  - saved screens after a restart are off by default
  - no per-client permissions
- herdr-app's whole window is built from layouts and javascript mods
  - most of the dactyl design can ship as a layout, a theme and a set of mods, with no fork
- the app gaps are design, a resume settings page, a permission model for mods, and telemetry defaults
- herdr-app draws with gpui, so glass and native theming are not automatic. glass is planned on both macos and linux through extra work (05). this replaces the swiftui and gtk shells in `research/05-platforms.md`, except on ios.

## what was read

- herdr-core: `README.md`, `docs/security.md`, `resume.rs`, `resume/launch.rs`, `resume/protocol.rs` (tests), `status.rs`, `kept.rs`, `restart.rs`, `runtime/persistence.rs`, `attach.rs` (top), `config.rs` (field names), module headers under `network/` and `relay.rs`
- herdr-app: `README.md`, `docs/security.md`, `docs/mods.md`, `Cargo.toml`, the outline of `defaults/AGENTS.md`

## what was not read

- the body of herdr-app's mod guide (`defaults/AGENTS.md`, 1539 lines), so what mods can draw is taken from its outline and the readme
- herdr-core's `network/` code (membership, relay, login)
- herdr-app's `capability.rs`, `policy.rs` and `engine/quickjs/sandbox.rs`
- anything about a herdr phone client
- no code was run; nothing here is measured

- [09-phase-0-findings.md](09-phase-0-findings.md): phase 0 gate results, go/no-go, and what M0 built
