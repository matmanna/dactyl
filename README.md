<p align="center">
  <img src="brand/app-icon.svg" width="128" alt="dactyl mascot: a small white pterodactyl on a blue to peach gradient tile">
</p>

<h1 align="center">dactyl</h1>

<p align="center"><em>open source terminal multiplexer for coding agents following herdr's base, rex's standards, and your flow in mind</em></p>

<p align="center">
  <a href="https://dactyl.fly">docs</a> |
  <a href="DESIGN.md">design</a>
</p>

a desktop terminal for people who run several coding agents across a laptop and remote machines. it builds on herdr's server and aims for rex's simplicity and polish, as open source. it is a beta: [what works and is missing](https://dactyl.fly/feel).

<p align="center">
  <a href="https://youtu.be/oC3T5oFub-k"><img src="brand/film-thumbnail.webp" width="100%" alt="the dactyl mascot asleep, drawn in glowing pixels, with a youtube play button"></a>
</p>

<p align="center"><a href="https://youtu.be/oC3T5oFub-k">watch the 60 second film</a></p>

## install

any linux, for one user, updated with `dactyl update`:

```sh
curl -fsSL https://get.dactyl.fly | sh
```

<details>
<summary>debian, ubuntu</summary>

```sh
sudo curl -fsSLo /etc/apt/sources.list.d/dactyl.sources https://get.dactyl.fly/dactyl.sources
sudo apt update && sudo apt install dactyl
```

</details>

<details>
<summary>fedora</summary>

```sh
sudo curl -fsSLo /etc/yum.repos.d/dactyl.repo https://get.dactyl.fly/dactyl.repo
sudo dnf install dactyl
```

</details>

<details>
<summary>nix</summary>

```sh
nix profile install https://get.dactyl.fly/nix.tar.gz
```

- needs flakes turned on
- meant for nixos. elsewhere the window does not find your graphics driver, so use one of the others

</details>

## what it does

<table width="100%">
<colgroup><col width="50%"><col width="50%"></colgroup>
<tr><td valign="top"><img src="site/img/09-notification.gif" width="100%" alt="a notification says an agent needs permission; a click opens its pane"></td><td valign="top"><img src="site/img/03-activity.gif" width="100%" alt="the activity view lists agents; clicks move between two sessions"></td></tr>
<tr><td valign="top"><b>needs you.</b> every pane, tab and session shows if its agent is working, blocked, failed or done. a click on the notification opens its pane.</td><td valign="top"><b>activity.</b> only the agents that need you, are working or just finished.</td></tr>
<tr><td valign="top"><img src="site/img/07-sidebar.gif" width="100%" alt="the view moves in on a session in the sidebar as its agent asks for permission and its icons bounce, then the sidebar closes and the tabs move to the bar"></td><td valign="top"><img src="site/img/02-command-palette.gif" width="100%" alt="typing in the command palette narrows the list to zoom pane, which fills the window with one pane"></td></tr>
<tr><td valign="top"><b>sidebar.</b> sessions from every machine, with their tabs. close it and the tabs move to the bar.</td><td valign="top"><b>command palette.</b> every command, session and setting from one field.</td></tr>
<tr><td valign="top"><img src="site/img/01-panes.gif" width="100%" alt="a pane divider is dragged, then two panes swap places and swap back"></td><td valign="top"><img src="site/img/10-appearance.gif" width="100%" alt="the window changes from dark to light and back from the command palette"></td></tr>
<tr><td valign="top"><b>panes.</b> drag a divider to resize, or a pane by its handle to swap.</td><td valign="top"><b>looks.</b> dark, charcoal, night, mocha and light. herdr's layouts, themes and mods work too.</td></tr>
<tr><td valign="top"><img src="site/img/05-ports.webp" width="100%" alt="a list of the ports a session listens on"></td><td valign="top"><img src="site/img/04-glass.webp" width="100%" alt="a translucent window with the desktop showing through"></td></tr>
<tr><td valign="top"><b>ports.</b> what a session listens on, to open, copy or forward.</td><td valign="top"><b>glass.</b> the desktop shows through.</td></tr>
</table>

- terminals keep running when the window closes. after a server restart, agents resume and other programs relaunch, by rule
- rex's habits carry over ([full list](https://dactyl.fly/compare)): 71 of its 80 shortcuts, 136 of 206 commands and 121 of 215 lua entries work fully. the window can connect to a rex server over ssh
- git worktrees: a session per branch, made and removed from one list
- runs beside herdr and leaves your herdr install alone
- telemetry is off unless you turn it on
- 50 terminals are ready in 0.33 s (rex 2.3 s) and use 34 MB (rex 78, herdr 18). rex is faster at raw output and at typing from its command line ([method](bench/README.md))

## how it is put together

| part | what it is | where |
| --- | --- | --- |
| dactyl-core | fork of herdr-core: the server that owns terminals | `core/` |
| layout, themes, mods | the dactyl look and behaviour, loaded by herdr-app | `clients/linux/` |
| core shim | lets herdr-app accept dactyl-core as its server | `compat/herdr-app/` |
| agent hooks | resume and status reports from coding agents | `agents/` |
| bridge | mcp access for outside tools; early, talks to dactyl-core | `services/bridge/` |
| relay | not implemented | `services/relay/` |
| rex cli and lua | Rex's command line and scripts, carried out on dactyl-core. custom blocks in lua are experimental | `compat/rex-cli/`, `compat/rex-lua/` |
| rex bridge | shows a Rex server's sessions in the Dactyl window | `compat/rex-bridge/` |
| installer | the one-line install and its release files | `services/install/` |
| docs site | waku and fumadocs | `site/` |
| benchmarks | dactyl-core against herdr-core and Rex | `bench/` |
| brand | app icon, program icon sources, wallpapers | `brand/` |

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
