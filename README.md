<p align="center">
  <img src="assets/app-icon.svg" width="128" alt="dactyl mascot: a small white pterodactyl on a blue to peach gradient tile">
</p>

<h1 align="center">dactyl</h1>

<p align="center"><em>open source terminal multiplexer for coding agents following herdr's base, rex's standards, and your flow</em></p>

<p align="center">
  <a href="https://dactyl.fly">docs</a> |
  <a href="plan/README.md">plan</a> |
  <a href="research/README.md">research</a> |
  <a href="DESIGN.md">design</a>
</p>

a desktop terminal for people who run several coding agents across a laptop and remote machines. it builds on herdr's server and aims for rex's simplicity and polish, as open source.

## what it does

- terminals keep running when the window closes
  - programs live in the server, not the window
  - `dactyl-core` relaunches programs after a restart, by rule
- shows what each agent is doing
  - working, blocked, failed or done on every pane, tab and session
  - blocked rows say why: permission, question or sign-in
  - activity view lists only the agents that need you
- one sidebar for every machine
  - sessions grouped by machine and by folder group
  - program icons per tab, stacked when a tab has several panes
- runs beside herdr
  - separate app home and separate server, so a herdr install is left alone
- not built yet
  - phone client
  - the window app on macos and windows (dactyl-core builds for both)

## screens

| <img src="docs/img/01-workspace.webp" width="400"> | <img src="docs/img/02-command-palette.webp" width="400"> |
| --- | --- |
| **workspace.** tabs with a deck of their running programs, over split panes. | **command palette.** every command and its shortcut from one field. |
| <img src="docs/img/03-activity.webp" width="400"> | <img src="docs/img/04-glass.webp" width="400"> |
| **activity.** the sidebar lists agents that need you, are working or just finished. | **glass.** translucent layout; the desktop shows through. |
| <img src="docs/img/05-ports.webp" width="400"> | <img src="docs/img/06-session-switcher.webp" width="400"> |
| **ports.** the ports a session listens on, each forwarded to this machine with a switch. | **session switcher.** every session by machine, with its state and shortcut. |
| <img src="docs/img/07-notification.webp" width="400"> | <img src="docs/img/08-settings.webp" width="400"> |
| **notification and pane menu.** a blocked agent asks from the corner; panes split, zoom and rename from their menu. | **settings.** layout, theme, colors, pane gaps and zoom. |

## how it is put together

| part | what it is | where |
| --- | --- | --- |
| dactyl-core | fork of herdr-core: the server that owns terminals | `core/` |
| layout, themes, mods | the dactyl look and behaviour, loaded by herdr-app | `clients/linux/` |
| core shim | lets herdr-app accept dactyl-core as its server | `integrations/herdr-app/` |
| claude code integration | status reports from claude code | `integrations/claude-code/` |
| bridge, relay | control from outside tools; early | `services/` |
| rex bridge | shows terminals from a Rex server in Dactyl panes | `integrations/rex-bridge/` |
| installer | the one-line install and its release files | `services/install/` |
| docs site | waku and fumadocs | `site/` |

- the window is the stock `herdr-app` binary with its own app home; there is no app fork yet
- why it is built this way: [decisions](https://dactyl.fly/decisions)

## setup

- needs
  - `herdr-app` on `PATH` (tried with 0.1.21)
  - `python3`
  - rust, zig 0.16 and curl to build the server
- build the server: see `plan/13-dactyl-core.md`
- install files into a separate app home without starting anything
  - `clients/linux/setup/install.sh --no-switch`
  - default home is `~/.herdr-app-dactyl`; `--home PATH` picks another
  - it does not write to `~/.config/herdr-app` unless `--apply` is passed
- start the window
  - `clients/linux/setup/run-dactyl.sh`
  - `DACTYL_CORE_KIND=herdr` starts it on herdr-core instead
- check a mod after editing: `herdr-app check <installed mod dir>`

## docs site

- `cd site && pnpm install`
- `pnpm dev --port 4173`
- `pnpm build` writes static files to `site/dist/public`

## code map

- `core/`: dactyl-core, the server fork. upstream notes in `core/UPSTREAM.md`
- `clients/linux/`: layout, themes, mods, icons, setup scripts
- `integrations/`: herdr-app shim, claude code hooks
- `services/`: bridge and relay
- `design/`: icon sources and wallpapers
- `assets/`: logo and reference exports
- `plan/`, `research/`: what was decided and what it was based on
- `site/`: docs site

## license

- MIT, see `LICENSE`
- `core/` keeps upstream's license and notices, see `core/LICENSE`
