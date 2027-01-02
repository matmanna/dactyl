# install

_the one-line installer, its release files, and a count of how often it is fetched_

a cloudflare worker at `get.dactyl.fly`. it serves `install.sh`, serves the release files beside it, and adds one to a counter each time `curl` or `wget` fetches the script.

```sh
curl -fsSL https://get.dactyl.fly | sh
```

## what it does

- `GET /` (also `/install.sh` and `/install`): the script
  - counted only when the user agent starts with `curl/` or `wget/`
  - two numbers are kept in workers kv: `total` and `day:<yyyy-mm-dd>`
  - at most 10 a minute are counted for one address, which is only the key of that limit. the script is served either way
  - nothing about the caller is stored: no address, no user agent
- `GET /install.ps1`: the windows installer (dactyl-core, window app, Dactyl's files), counted when the user agent says powershell
- `GET /uninstall.ps1`: the windows uninstaller
- `/releases/update.ps1`: the windows updater, which the installer puts beside the uninstaller
- `GET /uninstall`: the uninstall script
- `GET /count`: `{"total": n, "today": n}`
- `GET /releases/...`: the files in `dist/releases/`, served as static assets

## what install.sh does

- the script does its work in a function called on its last line, so a download that was cut off changes nothing. `uninstall.sh` too

1. downloads `/releases/SHA256SUMS` and `SHA256SUMS.sig` and checks the signature against the key written into the script (`release-key.pub`, checked with `ssh-keygen -Y verify`)
   - `DACTYL_UNSIGNED=1` skips this, for a release host of your own
   - without `ssh-keygen` it stops
   - dactyl-core's own installer is given the checked `core/latest.json`, so it installs the build that list names
2. runs `/releases/core/install.sh`, the dactyl-core installer from `core/distribution/`, for this machine
3. reads `/releases/client/beta.json`, downloads Dactyl's files, checks the sha256, unpacks them to `~/.local/share/dactyl/client`
4. does the same for the window app of this machine, `/releases/app/beta.json`, into `~/.local/share/dactyl/app`
   - the window app is herdr-app (Apache-2.0), shipped with its `LICENSE` and `THIRD-PARTY-NOTICES`
   - it is used from that folder only: a herdr-app already on the machine is not replaced
   - after the checksum, `clients/linux/setup/names.py` swaps the texts in it that name herdr and the pictures of its logo, by the table in `names.json`. each new one takes the same number of bytes, and `CHANGED` beside the program says so
   - when one is not where the table expects it, the program is used as it came and the installer says so
   - when the change fails for another reason, the program is used as it came too, and the next install or update takes it again
   - on macos `Dactyl.app` is made in both cases, with its own name and icon around that program. when the app itself cannot be written or signed the installer stops, and the installed one stays
5. runs `clients/linux/setup/install.sh --no-switch` from there, which fills `~/.herdr-app-dactyl`
6. writes `~/.local/bin/dactyl-app`, `~/.local/share/dactyl/uninstall.sh`, and `dactyl.desktop` when there is none or it is unchanged from an earlier version
7. warns when no vulkan driver is installed

- all downloads are checked before anything installed is replaced
- a window app or dactyl-core that did not change is left alone, so an unchanged dactyl-core is not restarted
- the installed version is written to `~/.local/share/dactyl/release.json`, last
- `DACTYL_RELEASES_URL` picks another release host
- `DACTYL_CHANNEL=stable` reads `client/stable.json`
- a release older than the version in `release.json` is refused before anything is replaced
  - `curl -fsSL https://get.dactyl.fly | DACTYL_ALLOW_OLDER=1 sh` installs it anyway
  - a dactyl-core newer than the release's is kept, as its own updater refuses an older one
  - the same version installs again, and a missing or unreadable `release.json` counts as nothing installed
- `uninstall.sh` removes the window app, Dactyl's files, the launcher and its links, the resume service and the hooks the install added to claude code's and bob's settings
  - a settings file that is not valid json is not touched
  - a copy of the settings from before the install (`settings.json.bak-dactyl`) is removed when the result matches it, and kept when it does not
  - a hook or service file you changed is left, and it says so
- `--all` also removes dactyl-core and `~/.herdr-app-dactyl`, and stops the server first; it asks before doing that, and `--yes` answers for you
- on windows `install.ps1` has the same rule for older releases. to install one anyway: `$env:DACTYL_ALLOW_OLDER = "1"; irm https://get.dactyl.fly/install.ps1 | iex`
- the window's log is `app.log` in its home (`~/.herdr-app-dactyl`), started again each time it opens. on windows it is `%USERPROFILE%\.herdr-app-dactyl\app.log`
- on windows `uninstall.ps1 -All` removes only the files the installer and dactyl-core's updater wrote in dactyl-core's folder
  - the folder and its `PATH` entry go when nothing else is in it
  - without `-All`, a dactyl-core folder picked with `DC_INSTALL_DIR` stays recorded in `release.json`, so a later `-All` finds it. an install after that counts as a first one

## update

- `dactyl update` updates dactyl-core, the window app and Dactyl's files together; `dactyl update --check` only looks
- it compares `release.json` with `/releases/client/<channel>.json`, checks the signature, then runs the new release's `install.sh`
- it never moves to an older version: the version in the signed `client/<channel>.json` has to be newer than the installed one
- the window looks once a day and shows a notice; a click asks, then updates. `"updates": "off"` in the window's settings stops the daily look
- a source checkout, a nix store copy or a pacman, apt or dnf package is refused, with what to do instead
- `uninstall.sh` refuses when only a pacman, apt or dnf package is installed
- on windows `dactyl update` runs `update.ps1`, with the same options and rules
  - it needs one more run of the install command first, on an install from 0.1.0-beta.8 or before
  - the window has to be closed when the window app or the hc shim changed: it stops before changing anything and says so
  - the window does not look for updates by itself there
- an update keeps what you changed: shortcuts, programs, settings, the theme picked in a layout, and layouts, mods and themes of your own. Dactyl's own mods, themes and the rest of its layouts are replaced. `setup/merge.py` does this on linux and `setup/merge.ps1` on windows

## publish a release

- `VERSION` at the repo root holds the dactyl version; `core/crates/dactyl-core/Cargo.toml` holds dactyl-core's
- when `core/` changed since the last tag, raise dactyl-core's version (and `core/Cargo.lock`), or `dcore update` says it is up to date. `tools/check.sh core` fails until then
- move `clients/linux/mods/dactyl-whats-new/releases/next` to `releases/<version>`, then write its `summary` and pick its highlights: [how](../../clients/linux/mods/dactyl-whats-new/README.md). `tools/check.sh mods` and the release workflow fail without that folder
- then `node site/tools/whats-new.mjs`, and commit what it changes: the version joins [the docs site's what's new](../../site/README.md#whats-new). `tools/check.sh site` fails until then. deploy the site once the release is out
- copy `core/schema/hc.openrpc.json` over `core/schema/released.openrpc.json`
- `app.lock` pins the window app: version and one sha256 per platform. `build-dist.sh` downloads it from herdr's release host and checks it
  - it stops when a text or picture of `clients/linux/setup/names.json` is not in a program it changes (`targets`) as often as the table says
  - after raising the version, look at the setup screen and for new texts and pictures with the name or the logo: the check only finds those that moved, and not a text whose last bytes the compiler now keeps elsewhere
- run every suite on the commit you will tag, and wait for its `full` job: `gh workflow run full.yml --ref <branch>`
- by tag: `git tag v$(cat VERSION) && git push origin v$(cat VERSION)`
  - `.github/workflows/release.yml` builds dactyl-core (linux x86_64 and aarch64 static musl, macos aarch64, windows x86_64), assembles, signs, deploys this worker and creates a GitHub release
    - `dist` runs `build-dist.sh` and holds no secret. it makes the hc shim, the packages and the apt and dnf repositories, unsigned
    - `notifier` builds the app that shows notifications on macos, on a mac. it is built for every release, also when dactyl-core is used again
    - without the `notifier` build there is no release; another platform than linux x86_64 that failed is left out
    - `sign` is the only job with the two signing keys. it runs `sign-dist.sh`, which checks the files against `SHA256SUMS`, the dactyl-core builds, the notifier and the checkout, then signs
    - `deploy` holds the Cloudflare token and nothing else, and `publish` creates the GitHub release after it
    - `sign` and `deploy` use the github environment `release`
    - zig is downloaded and checked against the sha256 in the workflow: a new `ZIG_VERSION` needs new ones
  - when `core/` and `release.yml` are the same as in the release before it, that release's dactyl-core builds are checked against its signature and used again instead of built
  - every release becomes the latest one on GitHub, betas too
  - it needs the `RELEASE_SIGNING_KEY` secret (the private half of `release-key.pub`, an ssh ed25519 key), the `RELEASE_GPG_KEY` secret (see [packaging](../../packaging/README.md)), the `CLOUDFLARE_API_TOKEN` secret and the `CLOUDFLARE_ACCOUNT_ID` variable
  - without the Cloudflare pair it warns and skips the deploy; the files stay in the run's `releases` artifact
  - a manual run of the workflow on a branch builds the files, signs nothing and publishes nothing
- by hand
  - `sh core/scripts/package <dactyl-core binary> built/dactyl-core-linux-x86_64.tar.gz`
  - `sh services/install/build-dist.sh built` fills `dist/releases/` (`dist/` is not in git); with `RELEASE_SIGNING_KEY_FILE=<private key>` it also signs `SHA256SUMS`, through `sign-dist.sh`
  - for notifications as Dactyl on macos, run `sh services/install/macos/build-notifier.sh built` on a mac first. without it `build-dist.sh` says so, and macos shows them with `osascript`
  - `wrangler deploy` from this folder
- a deploy replaces every file under `/releases/`: versions that are not rebuilt are gone

## limits

- on windows the `dactyl` command has only `update`. the command line in `compat/rex-cli` needs unix sockets, `pwd` and `os.getuid`, which python on windows does not have
- on windows the claude code and bob hooks and the `rex` command are not set up; the hc shim (`compat/herdr-app/hc.c`) is built with zig by `build-dist.sh`
- the windows dactyl-core build is not signed, and windows may show smartscreen. the macos one is ad hoc signed: see [macos](#macos-apple-silicon)
- the windows installer needs ssh-keygen.exe (Windows OpenSSH client) to check the signature
- the signature key sits in the script, which comes from the same host: it protects the files and the checksum list from a swapped download, not from a host takeover
- the linux binary is static musl
- the counter can miss a fetch when two arrive in the same instant (kv has no atomic add)
- worker assets cap a file at 25 MiB; `build-dist.sh` fails above that (the window app is 22.5 to 24.3 MiB)
- on windows the window app's own texts still name herdr: the setup screen when dactyl-core is missing, a few error notices, and the file's description. the file is signed by its maker, and a changed one would not match its signature
- so does the window app in the deb and rpm packages, which is as its maker built it
- the window's setup screen, shown when dactyl-core is missing or does not start, has a button that installs herdr-core from its maker's host and runs this window on it. it says so, and that installing Dactyl again is the repair

## tests

- `test-update.sh`: install, check, update, tampered files and refusals against a local server, with stand-ins for dactyl-core and the window app. also: a part of `install.sh` or `uninstall.sh`, cut at many lengths, runs nothing
- `test-uninstall.sh`: adds the hooks and the service in a scratch `HOME`, uninstalls and compares the settings files
- `test-worker.mjs`: what is counted, and that the script is served when the limit is reached or fails
- `test-windows.py`, on windows only (`.github/workflows/windows-install.yml`): install, update, older releases, kept edits, refused files, and uninstall from its own, a shared and a chosen folder, with stand-ins for dactyl-core and the window app
- `test-windows-real.py`, on windows only (`.github/workflows/windows.yml`): the real programs, when a pull request gets the `windows` label, and by hand. pictures and logs are in the run's files
  - `published`: this checkout's `install.ps1` against get.dactyl.fly with the release key, `dactyl update`, uninstall in two steps
  - `core`: start, run a command, a client that is killed, attach again, restart, stop, uninstall with a terminal running
  - `window`: open from the Start menu, Dactyl's layout, a drawn terminal, every mod's check, `app.log` and its lines in the diagnostics view, no console left open, the worktree list, go to directory, insert path, programs in a listed folder that must not run, files shown in explorer, the text for a bug report, close and open again, uninstall
  - `setup`: the window without dactyl-core, and the install that repairs it
  - `update`: `dactyl update` from the release before with a terminal running, and the window after it
  - `resume`: dactyl-core ended hard: a program that reported how to resume comes back, one that reported nothing is a shell again. dactyl-core does this only for a user without administrator rights, so `windows_user.py` makes one for the part and removes it. it refuses anywhere but on GitHub's own machines
  - all but `published` install from a local server: dactyl-core and the window app of the releases, checked against their signatures and checksums, with this checkout's files, signed again with a key made for the run
- to run `uninstall.sh` by hand in a scratch `HOME`, set a scratch `DC_SESSION` and `XDG_RUNTIME_DIR` too, or it stops your own dactyl-core

## linux arm (aarch64)

- needs
  - a 64-bit system: the installer refuses 32-bit arm, and a 32-bit system on a 64-bit kernel
  - for the window app: glibc 2.35 or newer, `libxcb`, `libxkbcommon` and a vulkan driver
  - for dactyl-core: no glibc (static musl)
- `.github/workflows/arm.yml` checks it when a pull request gets the `arm` label, and by hand
  - `test-machine.sh`: install into a scratch `HOME`, start, run, attach, restart, stop, draw a terminal on Xvfb with mesa's software vulkan, uninstall
  - `test-pages.sh`: ubuntu's 64K page kernel on an emulated cortex-a72 in qemu; runs the server, and only `--version` of the window app

## macos (apple silicon)

- the same command installs it. the same rules apply as on linux: the signature first, then every checksum, never an older version, and what you changed is kept
- needs
  - an apple silicon mac, and a terminal that does not run under rosetta
  - macos 12 or newer. `mac_least` in `install.sh` says so, and `build-dist.sh` stops when a program of the release needs a newer one (`macos/needs.py`)
  - on an intel mac or an older macos the installer stops before it downloads anything
  - apple's command line tools (`xcode-select --install`), to sign `Dactyl.app` on your mac
  - python3, from those tools or another place. the 3.9 that apple gives is enough, except for copying files from a machine with `dactyl cp`, which needs 3.12 or a patched older one
  - `luajit` or `lua5.1` for lua scripts, blocks and plugins, for example from `brew install luajit`
- what it installs
  - dactyl-core as an app bundle in `~/.local/share/dactyl-core`, with `dactyl-core` and `dcore` in `~/.local/bin` as links into it
  - `Dactyl.app` in `~/Applications`, for finder, spotlight, launchpad and the dock
    - it is a changed copy of herdr's `Herdr.app`, made on your mac from the download after its checksum is checked
    - changed: the name, identifier, icon, start environment and permission texts, the name of the program file, the texts and pictures of `names.json` in it, and the signature, which is made on your mac in place of the maker's
    - herdr's apache 2.0 license and its third party notices stay in `Contents/Resources`, with a file `CHANGED` that says the same
    - `dactyl update` makes it again when the window app, the icon or the way it is made changed. macos may then ask again for permissions you gave it, such as the microphone
    - another app called `Dactyl.app` there stops the installer before it changes anything
  - a second, small `Dactyl.app` in `~/.local/share/dactyl/notifier`, which shows notifications
  - the `dactyl` and `rex` commands and `dactyl-app`, which opens the window
  - the resume service, as the launchd agent `dev.dactyl.agent-resume` in `~/Library/LaunchAgents`. `uninstall.sh` stops and removes it
- what stands in for the linux parts
  - ports: `lsof` and `netstat`
  - desktop notifications: the notifier. a click brings the window forward and goes to the terminal that sent it
    - a notice about a question is taken back once the question is over
    - macos asks whether Dactyl may notify. after "don't allow" nothing is shown
    - it may ask again after an update that changes the notifier, because its signature changes with it
    - `osascript` shows them when the notifier is missing or fails, and until that question is answered. the first one waits 30 seconds for the answer. macos files those under script editor, and a click on one does not go to the terminal
  - links and files: `open`. an app, a script or another program is shown in finder and not started
  - sockets when `XDG_RUNTIME_DIR` is not set: `~/.local/state/dactyl/run` (under `XDG_STATE_HOME` when that is set), for you only. the browser pane keeps its own in `~/.local/state/dactyl/browser/dactyl-browser` (also under `XDG_STATE_HOME` when that is set) and `pane-api` in `~/.local/state/dactyl/pane-api`, as on linux
  - screenshots of the browser pane: `~/Pictures/Dactyl`
- what is missing there
  - ports of a program that left its terminal's process tree, when macos hides the environment of that program
  - for lua scripts and plugins, some of what linux adds: the memory limit, no new privileges, and an end with their host when that is killed
  - knowing that another app is full screen, and the system's reduce motion setting
- `test-macos.sh` also runs on linux, with stand-ins for macos, dactyl-core and the window app
- `.github/workflows/macos.yml` runs on a github mac when a pull request gets the `macos` label, and by hand
  - `test-macos.sh` with real files: install, update, the window with a screenshot, `Dactyl.app` opened as macos opens an app (its name, menus and dock item), what a click on a notification runs, the resume service, uninstall
  - `test-macos-parts.py`: the notifier, processes, launchd, `osascript`, `open`, the ports list, lua blocks and plugins without `XDG_RUNTIME_DIR`, the browser pane with chrome, `dactyl page` (address, pick, screenshot) on such a pane, `pane-api`, and the suites of the command line, lua and rex's server. each part has a limit in seconds, and one that runs into it fails with the place it was at
- dactyl-core is ad hoc signed and not notarized. the installer removes no quarantine mark: files that curl downloads do not get one, so macos does not check them the way it checks a browser's downloads
