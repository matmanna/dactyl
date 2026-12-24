<p align="center">
  <img src="brand/app-icon.svg" width="128" alt="dactyl mascot: a small white pterodactyl on a blue to peach gradient tile">
</p>

<h1 align="center">dactyl</h1>

<p align="center"><em>open source terminal multiplexer for coding agents following herdr's base, rex's standards, and your flow in mind</em></p>

<p align="center">
  <a href="https://dactyl.fly">docs</a> |
  <a href="DESIGN.md">design</a>
</p>

a desktop terminal for people who run several coding agents across a laptop and remote machines. it builds on herdr's server and aims for rex's simplicity and polish, as open source.

<p align="center">
  <a href="site/img/film/dactyl-film.mp4"><img src="site/img/film/dactyl-film-poster.webp" width="100%" alt="the dactyl window: a sidebar of agents that need you, beside a coding agent asking permission to run a migration"></a>
</p>

<p align="center"><a href="site/img/film/dactyl-film.mp4">watch the 60 second film</a>. the phone app in it is planned, not out yet.</p>

## what we're after

- a terminal you can leave open all day: quiet while agents work, clear when one needs you, and easy to change
- it is a beta. what works that way and what is missing: [design goals](https://dactyl.fly/feel)

## key features

- keeps terminals running
  - close the window and every program carries on; open it again and it is where you left it
  - after a server restart, coding agents resume and other programs relaunch, by rule
- shows what each agent is doing
  - working, blocked, failed or done on every pane, tab and session
  - blocked rows say why: permission, question or sign-in
  - notifications for an agent that needs you, and an activity view of only those agents
- one sidebar for every machine
  - sessions grouped by machine and by folder group
  - program icons per tab, stacked when a tab has several panes
  - forwarded ports for a session, each with a switch
  - git worktrees: a session per branch, made and removed from one list
- works with what you use in rex ([full list](https://dactyl.fly/compare))
  - keyboard shortcuts: 71 of rex's 80 defaults
  - command line: `dactyl` takes rex's commands; 91 of 200 work fully, 82 partly
  - lua scripts: 95 of 187 api entries work fully, 56 partly
  - terminals from a rex server open in dactyl panes
- mod the window ui
  - herdr's layouts, themes and mods work here too
  - dark, charcoal, night, mocha, light and glass looks
  - sidebar hidden, on the left or on the right, tab bar at the top or bottom
  - short tab and row motion, with a reduce motion setting that can follow your desktop
- runs beside herdr, with its own app home and server, so a herdr install is left alone
- open source, with telemetry off unless you turn it on
- measured against the others in ci ([method](bench/README.md))
  - against the rex 1.0.1 server, which rex-rune attaches to: starts in 20 ms (rex 147), has 50 terminals ready in 0.33 s (rex 2.3 s) and uses 34 MB with them open (rex 78 MB)
  - programs keep running through a server restart; rex starts them again
  - against herdr-core 0.1.23: attaches in 2 ms (herdr 31), otherwise about the same speed, with more memory (34 MB, herdr 18 MB)
  - rex is faster at raw output (22 MB/s, dactyl 19) and at typing from its command line (92 ms, dactyl 386)
  - medians of 3 runs on a github runner, 2026-12-23, driven through each command line

## install

```sh
curl -fsSL https://get.dactyl.fly | sh
```

- linux x86_64 with a vulkan driver; needs `curl`, `tar`, `xz`, `python3`, `bash` and `ssh-keygen`
- installs dactyl-core, a copy of herdr-app and dactyl's files, beside any herdr you already have
- no build yet for linux arm (aarch64), windows or macos
- remove it: `sh ~/.local/share/dactyl/uninstall.sh`
- the installer also adds resume hooks to claude code's and bob's settings (when those exist) and starts a user service
- docs: [dactyl.fly](https://dactyl.fly)

## screens

<table width="100%">
<colgroup><col width="50%"><col width="50%"></colgroup>
<tr><td valign="top"><img src="site/img/07-sidebar.gif" width="100%" alt="the sidebar opens, a session folds and unfolds, and the sidebar closes"></td><td valign="top"><img src="site/img/02-command-palette.gif" width="100%" alt="typing in the command palette narrows the list to zoom pane, which fills the window with one pane"></td></tr>
<tr><td valign="top"><b>sidebar.</b> tabs move from the bar into the sidebar. fold a session and its tabs go back to the bar.</td><td valign="top"><b>command palette.</b> type to narrow the list, then run it. here one pane zooms and back.</td></tr>
<tr><td valign="top"><img src="site/img/09-notification.gif" width="100%" alt="a notification says an agent needs permission; a click opens its pane"></td><td valign="top"><img src="site/img/03-activity.gif" width="100%" alt="the activity view lists agents; clicks move between two sessions"></td></tr>
<tr><td valign="top"><b>needs you.</b> an agent in another session asks for permission. a click on the notification opens its pane.</td><td valign="top"><b>activity.</b> agents that need you or are working. a click goes to the pane.</td></tr>
<tr><td valign="top"><img src="site/img/01-panes.gif" width="100%" alt="a pane divider is dragged, then two panes swap places and swap back"></td><td valign="top"><img src="site/img/10-appearance.gif" width="100%" alt="the window changes from dark to light and back from the command palette"></td></tr>
<tr><td valign="top"><b>panes.</b> drag a divider to resize. drag a pane by its handle to swap it with another.</td><td valign="top"><b>dark and light.</b> switch from the command palette.</td></tr>
<tr><td valign="top"><img src="site/img/04-glass.webp" width="100%" alt="a translucent window with the desktop showing through"></td><td valign="top"><img src="site/img/06-session-switcher.webp" width="100%" alt="a list of sessions with their states and shortcuts"></td></tr>
<tr><td valign="top"><b>glass.</b> translucent layout; the desktop shows through.</td><td valign="top"><b>session switcher.</b> every session by machine, with its state and shortcut.</td></tr>
<tr><td valign="top"><img src="site/img/05-ports.webp" width="100%" alt="a list of the ports a session listens on"></td><td valign="top"><img src="site/img/08-settings.webp" width="100%" alt="the settings window"></td></tr>
<tr><td valign="top"><b>ports.</b> the ports a session listens on, to open or copy.</td><td valign="top"><b>settings.</b> layout, sidebar, tab bar and pane gaps.</td></tr>
</table>

## how it is put together

| part | what it is | where |
| --- | --- | --- |
| dactyl-core | fork of herdr-core: the server that owns terminals | `core/` |
| layout, themes, mods | the dactyl look and behaviour, loaded by herdr-app | `clients/linux/` |
| core shim | lets herdr-app accept dactyl-core as its server | `compat/herdr-app/` |
| agent hooks | resume and status reports from coding agents | `agents/` |
| bridge | mcp access for outside tools; early, talks to herdr-core | `services/bridge/` |
| relay | not implemented | `services/relay/` |
| rex cli and lua | Rex's command line and scripts, carried out on dactyl-core. custom blocks in lua are experimental | `compat/rex-cli/`, `compat/rex-lua/` |
| rex bridge | shows terminals from a Rex server in Dactyl panes | `compat/rex-bridge/` |
| installer | the one-line install and its release files | `services/install/` |
| docs site | waku and fumadocs | `site/` |

- the window is the stock `herdr-app` binary with its own app home; there is no app fork yet
- why it is built this way: [decisions](https://dactyl.fly/decisions)

## build from source

- needs
  - `herdr-app` on `PATH` (tried with 0.1.21)
  - `python3`
  - rust, zig 0.16 and curl to build the server
- build the server
  - `cd core && sh scripts/fetch-ghostty.sh && cargo build --locked --release -p dactyl-core`
  - `sh scripts/install-local.sh` in `core/` puts it in `~/.local/bin` and restarts a running dactyl-core
- install files into a separate app home without switching the window's layout
  - `clients/linux/setup/install.sh --no-switch`
  - default home is `~/.herdr-app-dactyl`; `--home PATH` picks another
  - it does not write to `~/.config/herdr-app` unless `--apply` is passed
  - it also adds agent hooks, a resume service and the `dactyl` command in your home folder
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
- `agents/`: claude code and bob hooks, the resume reporter
- `compat/`: rex cli, rex lua and rex bridge, the herdr-app shim
- `services/`: installer, bridge, relay placeholder
- `bench/`: benchmarks against herdr-core and Rex
- `brand/`: app icon, program icon sources and their build script, wallpapers
- `site/`: docs site and the readme screenshots in `site/img/`

## contribute

- see [CONTRIBUTING.md](CONTRIBUTING.md)
- security reports: [SECURITY.md](SECURITY.md)

## license

- MIT, see `LICENSE`
- `core/` is a fork of herdr-core under Apache-2.0, see `core/LICENSE` and `core/UPSTREAM.md`
- the installer ships herdr-app, Apache-2.0, with its license and third-party notices
- program logos in `brand/icons/` and `clients/linux/icons/` are third-party marks, not covered by the MIT license
- some terminal palettes in `clients/linux/theme/` come from iTerm2-Color-Schemes, see `clients/linux/theme/THIRD-PARTY-NOTICES`
- dactyl is not affiliated with herdr, Superlogical (Rex) or the makers of the programs it shows
