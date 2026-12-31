<p align="center">
  <img src="brand/app-icon-wave.svg" width="128" alt="dactyl mascot: a small white pterodactyl on a blue to peach gradient tile">
</p>

<h1 align="center">dactyl</h1>

<p align="center"><em>open source terminal multiplexer for coding agents following herdr's base, rex's standards, and your flow in mind</em></p>

<p align="center">
  <a href="https://dactyl.fly">docs</a> |
  <a href="DESIGN.md">design</a>
</p>

a desktop terminal for people who run several coding agents across a client and remote machines. it builds on herdr's server and aims for rex's simplicity and polish, as open source. it is a beta: [what works and is missing](https://dactyl.fly/feel).

<p align="center">
  <a href="https://youtu.be/oC3T5oFub-k"><img src="brand/film-thumbnail.webp" width="100%" alt="the dactyl mascot asleep, drawn in glowing pixels, with a youtube play button"></a>
</p>

<p align="center"><a href="https://youtu.be/oC3T5oFub-k">watch the 60 second film</a></p>

## install

linux, or a mac with apple silicon and macos 12 or newer. for one user, updated with `dactyl update`:

```sh
curl -fsSL https://get.dactyl.fly | sh
```

<details>
<summary>macos <i>[experimental]</i></summary>

for apple silicon and macos 12 or newer. it needs apple's command line tools (`xcode-select --install`), which bring python 3:

```sh
curl -fsSL https://get.dactyl.fly | sh
~/.local/bin/dactyl-app
```

- [what it installs and what is missing there](services/install/README.md#macos-apple-silicon)

</details>

<details>
<summary>windows <i>[experimental]</i></summary>

for x86_64. then open Dactyl from the Start menu:

```sh
powershell -c "irm https://get.dactyl.fly/install.ps1 | iex"
```

- it brings the window and dactyl-core. `dactyl` there has only `update`: no agent hooks, `rex` command, lua, plugins or browser pane

</details>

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
nix profile install github:matmanna/dactyl
```

on nixos or with home-manager, add `github:matmanna/dactyl` as the flake input `dactyl`, then:

```nix
imports = [ inputs.dactyl.nixosModules.default ]; # homeModules.default for home-manager
programs.dactyl.enable = true;
```

- needs flakes turned on
- the module only installs the package (and on nixos turns on `hardware.graphics`). it writes none of your settings
- `programs.dactyl.package` picks another build: `dactyl-source-core` in the flake's packages has dactyl-core built from source. the window app is always its publisher's binary. the text strings and pictures in it that `clients/linux/setup/names.json` lists are replaced
- meant for nixos. elsewhere the window does not find your graphics driver, so use one of the others

</details>

## what it does

<table width="100%">
<tr><td width="50%" valign="top"><img src="site/img/09-notification.gif" width="100%" alt="a notification says an agent needs permission; a click opens its pane"></td><td width="50%" valign="top"><img src="site/img/03-activity.gif" width="100%" alt="the activity view lists agents; clicks move between two sessions"></td></tr>
<tr><td width="50%" valign="top"><b>needs you.</b> every pane, tab and session shows if its agent is working, blocked, failed or done. a click on the notification opens its pane.</td><td width="50%" valign="top"><b>activity.</b> only the agents that need you, are working or just finished.</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/07-sidebar.gif" width="100%" alt="the view moves in on a session in the sidebar as its agent asks for permission and its icons bounce, then the sidebar closes and the tabs move to the bar"></td><td width="50%" valign="top"><img src="site/img/11-restart.gif" width="100%" alt="closing the dactyl window leaves terminals running; after the server stops, the agent resumes and a listed program starts again"></td></tr>
<tr><td width="50%" valign="top"><b>sidebar.</b> sessions from every machine, with their tabs. close it and the tabs move to the bar.</td><td width="50%" valign="top"><b>restarts.</b> terminals keep running when the window closes. after a server restart, agents resume and other programs relaunch, by rule.</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/02-command-palette.gif" width="100%" alt="typing in the command palette narrows the list to zoom pane, which fills the window with one pane"></td><td width="50%" valign="top"><img src="site/img/01-panes.gif" width="100%" alt="a pane divider is dragged, then two panes swap places and swap back"></td></tr>
<tr><td width="50%" valign="top"><b>command palette.</b> every command, session and setting from one field.</td><td width="50%" valign="top"><b>panes.</b> drag a divider to resize, or a pane by its handle to swap.</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/10-appearance.gif" width="100%" alt="the window changes from dark to light and back from the command palette"></td><td width="50%" valign="top"><img src="site/img/05-ports.webp" width="100%" alt="a list of the ports a session listens on"></td></tr>
<tr><td width="50%" valign="top"><b>looks.</b> dark, charcoal, night, mocha and light. herdr's layouts, themes and mods work too.</td><td width="50%" valign="top"><b>ports.</b> what a session listens on, to open, copy or forward.</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/04-glass.webp" width="100%" alt="a translucent window with the desktop showing through"></td><td width="50%" valign="top"><img src="site/img/12-worktrees.gif" width="100%" alt="making a session for a new git branch from the worktree list, then removing it"></td></tr>
<tr><td width="50%" valign="top"><b>glass.</b> the desktop shows through.</td><td width="50%" valign="top"><b>git worktrees.</b> a session per branch, made and removed from one list.</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/14-shortcuts.gif" width="100%" alt="opening the list of shortcuts from settings and filtering it for pane splits"></td><td width="50%" valign="top"><img src="site/img/16-compat.webp" width="100%" alt="phones and windows slide in and out: the dactyl window with herdr mobile, then rex mobile, the herdr app, a rex server beside dactyl-core, then all at once"></td></tr>
<tr><td width="50%" valign="top"><b>keyboard shortcuts.</b> 71 of rex's 80 work from the start. settings lists them all and opens the file to change them.</td><td width="50%" valign="top"><b>works with herdr and rex.</b> mix the dactyl window, the herdr app, herdr mobile, dactyl-core and rex servers. rex mobile connects through a bridge.</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/13-custom-blocks.webp" width="100%" alt="a deploy board drawn by a lua script in a pane beside a terminal"></td><td width="50%" valign="top"><img src="site/img/15-rex-cli.webp" width="100%" alt="the dactyl command making a session, typing into it and reading its screen, beside a lua script that runs two checks in their own tabs"></td></tr>
<tr><td width="50%" valign="top"><b>custom rex blocks</b> <i>[experimental]</i><b>.</b> panes drawn by your own lua scripts, defined with rex's <code>rex.block_type</code>.</td><td width="50%" valign="top"><b>rex-compatible cli and scripting</b> <i>[experimental]</i><b>.</b> <code>dactyl</code> takes rex's commands and runs its lua scripts.</td></tr>
<tr><td width="50%" valign="top"><img src="site/public/img/browser-split.webp" width="100%" alt="a terminal on the left and a web page in the pane on the right"></td><td width="50%" valign="top"><img src="site/img/17-plugins.webp" width="100%" alt="a terminal where dactyl plugin add installed a plugin, a coding agent at work below it, and the plugin's list of pull requests in the pane on the right"></td></tr>
<tr><td width="50%" valign="top"><b>browser pane.</b> <code>dactyl browser localhost:3000</code>, or ctrl-click on a link, opens the page beside the terminal. it has tabs, and settings picks the browser and its own logins or your browser's.</td><td width="50%" valign="top"><b>plugins</b> <i>[experimental]</i><b>.</b> <code>dactyl plugin add owner/repo</code>, or <code>Add plugin</code> in the command palette, adds blocks and commands from a git repository. works with plugins written for rex.</td></tr>
</table>

## benchmarks

the servers on one computer, same workload. lower is better, except output rate.

| | dactyl | herdr | rex |
| --- | --- | --- | --- |
| open 50 terminals | 0.22 s | 0.21 s | 1.34 s |
| memory with 50 terminals | 23 MB | 16 MB | 83 MB |
| output rate | 51 MB/s | 44 MB/s | 51 MB/s |
| server restart | 56 ms | 70 ms | 237 ms |
| programs keep running through it | yes | yes | no |

## how it is put together

```text
dactyl/
|-- core/               dactyl-core, the server that owns terminals. a fork of herdr-core
|-- clients/linux/      the window's layout, themes and mods, loaded by herdr-app, and the browser pane
|-- agents/             how coding agents report their status and get reopened
|-- compat/
|   |-- herdr-app/      lets herdr-app accept dactyl-core as its server
|   |-- rex-cli/        rex's command line, carried out on dactyl-core
|   |-- rex-lua/        rex's lua scripts. custom blocks are experimental
|   |-- rex-bridge/     shows a rex server's sessions in the dactyl window
|   `-- rex-serve/      lets rex's own clients connect to dactyl-core
|-- services/
|   |-- install/        the one-line install and get.dactyl.fly
|   |-- bridge/         mcp access for outside tools. early
|   |-- telemetry/      receives anonymous telemetry, when someone turns it on
|   `-- relay/          not built yet
|-- packaging/          deb, rpm, nix and aur
|-- site/               the docs at dactyl.fly
|-- bench/              dactyl-core against herdr-core and rex
|-- brand/              app icon, program icons, wallpapers
`-- tools/              the check script and the phone test setup
```

## build from source

- needs
  - `herdr-app` on `PATH`. releases ship 0.1.21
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
- the program logos in `brand/icons/` and `clients/linux/icons/` belong to their owners and are not covered by the MIT license
- dactyl is not affiliated with herdr, Superlogical (Rex) or the makers of the programs it shows
