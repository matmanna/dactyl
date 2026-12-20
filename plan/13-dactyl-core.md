# dactyl-core

_a fork of herdr-core that runs beside it, with resume rules added_

written 2026-12-18. the code is in [../core/](../core/). the record of what came from upstream and what changed is [../core/UPSTREAM.md](../core/UPSTREAM.md).

## what it is and why

- herdr-core at commit `8789776` (`v0.1.23-43-g8789776`, apache-2.0), renamed so nothing is shared with an installed herdr-core
- core changes for dactyl go here, so herdr keeps working on the same machine
- the wire protocol, `OSC 7501` and `OSC 7577` are unchanged, so clients and agent integrations written for herdr-core still work
- the plan is still to offer changes upstream. the rename is one script (`core/scripts/dactyl-rename.sh`) and the hand changes are 21 files plus 4 new ones, so a patch can be turned back into herdr-core names

## what was renamed

| what | herdr-core | dactyl-core |
| --- | --- | --- |
| binary | `herdr-core` | `dactyl-core` |
| short command | `hc` | `dcore` |
| config | `~/.config/herdr-core/` | `~/.config/dactyl-core/` |
| state | `~/.local/state/herdr-core/<session>/` | `~/.local/state/dactyl-core/<session>/` |
| sockets | `$XDG_RUNTIME_DIR/herdr-core/` | `$XDG_RUNTIME_DIR/dactyl-core/` |
| settings in the environment | `HC_*` | `DC_*` |
| systemd units | `hc-serve-*`, `hc-hold-*` | `dcore-serve-*`, `dcore-hold-*` |
| release variable | `HERDR_RELEASES_URL` | `DACTYL_RELEASES_URL`, no default |

the full table, with windows and macos names and what was left alone, is in `core/UPSTREAM.md`.

## environment variables

- dactyl-core reads only `DC_*` for its own settings. `HC_SESSION` and `HC_SOCKET` are ignored, so a shell set up for herdr-core cannot point `dcore` at herdr's socket
- a program in a dactyl-core terminal gets `DC_TERMINAL_ID`, `DC_TERMINAL_SOCKET`, `DC_SCOPE`, and `DC_SESSION` when one is set
- it also gets `HC_TERMINAL_ID` and `HC_TERMINAL_SOCKET`, set to the dactyl terminal and the dactyl socket, for tools that look for them
  - herdr's own `hc` ignores `HC_TERMINAL_ID` when `HC_TERMINAL_SOCKET` is not its core's socket (upstream `client.rs`), so `hc` run there acts as an outside caller of herdr-core and never as that terminal
- a dactyl-core started from inside a herdr-core terminal drops herdr's `HC_SCOPE`, `HC_RUNTIME`, `HC_TERMINAL_ID` and `HC_TERMINAL_SOCKET` from itself and its programs. without that, herdr-core's cleanup could count them as part of its terminal

## updates

- `dcore update` is refused: "dactyl-core has no releases to download yet". same for `distribution/install.sh` and `install.ps1`
- nothing in the fork downloads from `releases.herdr.dev`
- `dcore update --from <binary>` swaps in a local build and only accepts a binary whose `--version` starts with `dcore `
- herdr-core's `hc update --from` only accepts one starting with `hc `, so neither installs over the other

## build and run

```sh
cd core
sh scripts/fetch-ghostty.sh          # ghostty source at the commit upstream pins, about 110 MB
cargo build --locked --release -p dactyl-core
```

- needs rust, zig 0.16 and curl
- install is the owner's step and was not done: `sh scripts/install-local.sh` copies the build to `~/.local/bin/dactyl-core`, links `dcore` beside it and restarts a running dactyl-core. it does not touch `herdr-core` or `hc`
- to try it without installing, give it its own folders:

```sh
D=/tmp/dcore-try; mkdir -p $D/config $D/state $D/run; chmod 700 $D/run $D/state
export XDG_CONFIG_HOME=$D/config XDG_STATE_HOME=$D/state XDG_RUNTIME_DIR=$D/run DC_SESSION=try
core/target/release/dactyl-core server start
core/target/release/dactyl-core run --keep --bg -- sleep 600
core/target/release/dactyl-core ls --table
```

## pointing a client at it

- any client that speaks the protocol: run `dactyl-core connect` (stdin and stdout) or open `$XDG_RUNTIME_DIR/dactyl-core/<session>.sock`
- unmodified herdr-app: it only accepts a core whose `--version` starts with `hc `, so it needs the shim in [../integrations/herdr-app/](../integrations/herdr-app/README.md)

  ```sh
  HERDR_CORE_DIRS=/path/to/dactyl/integrations/herdr-app HERDR_APP_NO_UPDATE=1 herdr-app
  ```

  - read from herdr-app's source, then seen working: the demo window runs this way since 2026-12-18 (last section)
- a dactyl client fork: accept `dcore ` in the version check and look for `dactyl-core`, then no shim

## choosing the core in the app

a mod, [../clients/linux/mods/dactyl-core-switch/](../clients/linux/mods/dactyl-core-switch/), written 2026-12-18.

- opens as a dialog: "Switch core" in the dactyl palette and in the app's own palette (a `palette` entry in its `mod.json`)
- lists herdr-core and dactyl-core, marks the one chosen in `settings.json` and the one running
- choosing writes the `core` key of the app's `settings.json` and keeps every other key. it then shows a Restart button (`app.restart`). it never restarts by itself
- how the choice is stored
  - dactyl-core: `core` is the shim's path, `<app home>/mods/dactyl-core-switch/hc`
  - herdr-core: `core` is removed, so the app searches as it does without the mod
  - when the window was started with `HERDR_CORE_DIRS` (as `run-dactyl.sh` does), the app's search only finds what is in that folder. the mod then removes `core` for the core found there and writes a path for the other one
- the shim comes from `integrations/herdr-app/hc`. `install.sh` and `run-dactyl.sh` copy it into the mod's folder in the app home
- what `core` accepts, read in herdr-app `src/core_bin.rs`: a path to a file, with a leading `~/` expanded. the file must answer `--version` with text starting `hc `. if it does not, the app says nothing and searches as if `core` were unset
  - so the mod runs the shim's `--version` first and does not offer dactyl-core when that fails. it shows the path it looked at
- the running core is read from `hc server status --json` (the server's pid) and `ps -o comm=` on that pid
- in plain herdr: copy the mod folder into `~/.config/herdr-app/mods/`, copy the shim into it as `hc` and make it executable. it imports no dactyl shared file
  - `install -m 755 integrations/herdr-app/hc ~/.config/herdr-app/mods/dactyl-core-switch/hc`

limits

- each core has its own sessions. nothing moves: programs running in one core stay there and are not shown after the switch
- sidebar groups (`dactyl/groups.json`) are kept per core only by `run-dactyl.sh`. a switch made in the mod does not swap them
- after an app update the app runs `hc update`, which reaches dactyl-core through the shim and is refused. `HERDR_APP_NO_UPDATE=1` or `"updates": "off"` avoids that
- linux only. the lookup uses `sh` and `ps`
- checked: `herdr-app check` passes, the settings change was run in node against a copy of a settings file, and the shim was run with a stand-in dactyl-core
- not checked: the dialog was never opened in a window, no `core` value was written to a real settings file, and the restart and the switch itself were not run

## resume rules

what rex calls detect and trust rules. set in `~/.config/dactyl-core/config.toml`. no rule exists by default, so behavior without a config is upstream's.

```toml
[[resume.rule]]
match = ["npm", "run", "dev"]
action = "relaunch"

[[resume.rule]]
match = ["ssh", "*"]
action = "relaunch"

[[resume.rule]]
match = ["psql", "*"]
action = "never"
```

- `match`: the command line word by word. `*` is one word; as the last word it is any words or none
  - the first word also fits a path ending in it, and a script run through an interpreter fits the script's rule (`node /usr/bin/npm run dev` fits `["npm", "run", "dev"]`)
  - a program that replaced its command line with one string is matched and relaunched from that string split at spaces. npm does this: core sees the single word `npm run dev`. an argument that held a space cannot be recovered for such a program
- rules are checked in order; the first that fits decides
- actions
  - `relaunch`: after a loss, start the same command line again in the same folder, though it never reported
  - `allow`: a reported (`OSC 7577`) resume may start. this is also what happens when no rule fits
  - `never`, or `deny`: do not start it again, reported or not
- turn every unlisted resume off with a last rule `match = ["*"]`, `action = "never"`
- how it works
  - core already reads each terminal's foreground command about twice a second. for kept terminals (`dcore run --keep`), a command that fits a `relaunch` rule is stored in the terminal's private resume state
  - at recovery the rules are read again. a fitting command becomes the same record a report makes and goes through the same launch file, shell and guards
  - a report wins over a kept command
  - a command started from a shell comes back under a shell; a command that was the terminal's own program comes back as the program
- guards, shared with reported resumes
  - a relaunched program lost again within 10 seconds gets a shell
  - a program gone for 2 seconds while core was healthy is forgotten, so a command that finished is not started again
  - resume is off when the state folder is not private or core runs elevated
- secrets
  - a command line that looks like it carries a secret is not stored. the terminal gets a shell and `core.log` says why, without the command
  - the test: an option or variable whose name contains `token`, `secret`, `passw`, `passphrase`, `credential`, `apikey`, `api-key`, `api_key`, `auth`, `bearer`, `private`, `access-key` or `access_key` and has a value; a url with `user:password@`; a word starting like a known key (`sk-`, `ghp_`, `github_pat_`, `glpat-`, `xoxb-`, `eyJ`, `AKIA`, a pem header); a word of 32 or more letters, digits and `_ + = -` with both letters and digits. a uuid is exempt
  - it errs toward yes: `--author x` counts because of `auth`
  - it does not see `mysql -phunter2` or a secret in a short positional word

## agent reporting

- [../integrations/claude-code/](../integrations/claude-code/README.md): a claude code hook that reports `claude --resume <session id>` with `OSC 7577`, and clears it at session end
- not installed anywhere. tried with a stand-in for claude, not with a real session

## what was checked, 2026-12-18

- `cargo test --locked --no-fail-fast` in `core/`: 746 passed, 1 failed, 5 ignored. the failure is an installer test that needs a 256 MB tmpfs and gets a 370 MB debug binary
- an isolated server with its own config, state and socket folders
  - one slip: a later check was started from zsh with the folders in an unsplit variable, so that server came up as dactyl-core's default session under the real `~/.local/state/dactyl-core` and `/run/user/1000/dactyl-core`, as systemd user units. it was stopped by pid within about two minutes and both folders were removed. no herdr-core path was involved
  - six kept terminals, server stop, server start
  - `sleep 600` (rule `["sleep", "*"]`) and a script with two arguments came back with the same arguments in the same folder
  - `sleep 601` typed into a kept shell came back under a shell
  - `sleep 999` (a `never` rule placed first) and `tail -f /dev/null` (no rule) got shells
  - a script run with `--token=hunter2` got a shell, the value was not in its resume state, and `core.log` had one line saying why
  - a real `npm run dev` (script `sleep 600`, rule `["npm", "run", "dev"]`) came back after a stop and start
  - started with fake `HC_SCOPE`, `HC_TERMINAL_ID` and `HC_TERMINAL_SOCKET` in its environment, the server passed none of them on: programs saw only the dactyl values
- with that server running, herdr-core's `hc ls` listed the same 31 terminals with the same pids as before, and `dcore ls` listed only its own

## unfinished

- ask on remote machines (plan/02 section 2, second half) is not built. what is missing
  - core has no state for "waiting for the user": a lost kept terminal is either pending recovery or recovered
  - no api method to confirm or refuse, and no public field a client could show
  - confirming means showing the command, and [11-program-icons.md](11-program-icons.md) says command lines do not go to a phone or a shared session. that needs a decision first
  - the switch itself is easy: every machine runs its own core with its own config, so a `[resume]` key there is already per machine
- the terminal record still holds command lines outside the resume state. upstream writes each live terminal's start command and current foreground command line to `terminals.json` and serves them over the api, secrets included. the secret test above does not cover that. it conflicts with the privacy rule in plan/11
- a command that ran for under half a second may not be seen, and one that ended in the half second before a loss may be started once more
- built-in agent rules (plan/02 section 3, option 2) are not shipped. only the claude code hook exists
- macos and windows: renamed, never built or tested. macos signing checks still expect herdr's developer id
- `dcore network` still defaults to herdr's hosted service (`cloud.herdr.dev`, `relay-*.herdr.dev`). untested, and whether dactyl should use it is undecided
- no resume settings page in the app (plan/04 phase 2, fourth item)
- `cargo deny` and the windows clippy pass were not run (tools not installed). clippy on rust 1.99 reports 3 errors in upstream code; upstream pins 1.95

## the demo window on dactyl-core, 2026-12-18

how it launches

- `clients/linux/setup/run-dactyl.sh` starts the dactyl window on dactyl-core by default, through the shim: it sets `HERDR_CORE_DIRS` to `integrations/herdr-app`, `HERDR_APP_NO_UPDATE=1` and `DACTYL_CORE` to the `dactyl-core` found on `PATH`
- it drops `HC_SCOPE`, `HC_RUNTIME`, `HC_TERMINAL_ID`, `HC_TERMINAL_SOCKET`, `HC_SOCKET` and the `DC_` terminal marks from the window's environment, so starting it from a herdr-core terminal passes none of them on
- `dactyl-core` was copied to `~/.local/bin/dactyl-core`, with `dcore` linked beside it. `core/scripts/install-local.sh` was not run
- seen on this laptop: herdr-app 0.1.21 accepted the shim, its core child is `dactyl-core connect`, a `dactyl-core serve` runs with state in `~/.local/state/dactyl-core/default` and sockets in `/run/user/1000/dactyl-core`, and `herdr-app status` reports no errors
- on its first start against the empty core the app made two `~` spaces; both were gone, their terminals marked killed, within about a minute. i did not close them and do not know what did
- the real herdr window and herdr-core were left alone: `hc ls` listed the same 31 terminals before and after

what the migration does

- `clients/linux/setup/migrate-to-dactyl-core.py` reads herdr-core's saved layout (`~/.local/state/herdr-core/default/docs.json`) and `hc get`, then makes each local space again through the window with `space.new`, `tab.new`, `pane.split` and `space.move`
- carried: space name, folder and order; tab count, names and order; the shape of splits; each pane's folder; sidebar group membership (`dactyl/groups.json`, `of` rewritten to the new space ids)
- run on 2026-12-18: 9 spaces, 26 tabs, 30 panes. names, folders, tab names, pane counts and groups matched the record taken before the switch
- running it again skips spaces it already made. the old to new ids are in `<app home>/dactyl/migrated-from-herdr-core.json`
- `--notes <file>` writes what was running in each original pane, with command lines that look like they carry a secret left out

what it does not carry

- live programs and agents. every new pane is a shell. the originals keep running in herdr-core and show in the herdr window
- scrollback and screen contents (see the 2026-12-18 section on carrying them, below)
- split sizes: new splits are even (set by hand afterwards, see below)
- a split pane's own folder when it differs from its tab's first pane (`pane.split` takes no folder). none differed in this run
- spaces on other machines. `trench / ~` (one tab) was not migrated: dactyl-core has no machine entries and is not installed on trench. it would need `dcore machine add` for trench, which installs dactyl-core there, and `DACTYL_RELEASES_URL` or a local build since there are no releases
- space colors (shared `space.colors` is keyed by space id; the mods gave the new spaces colors of their own), the shown space and tab, and settled or seen state in `view.json`

switching back

- `DACTYL_CORE_KIND=herdr clients/linux/setup/run-dactyl.sh`, after closing the dactyl window. the window then shows herdr-core's spaces again
- the script keeps one groups file per core (`dactyl/groups.herdr-core.json`, `dactyl/groups.dactyl-core.json`) and copies the right one to `groups.json` when the core changes. `dactyl/core` records the last core used
- dactyl-core and its terminals keep running after the switch. `dcore server stop` parks them

## carrying split sizes, scrollback and programs, 2026-12-18

done by hand after the migration above, for the same 9 spaces and 30 panes

split sizes

- the saved layout holds a `size.weight` per split child. only one tab differed from even: `matmanna.dev` tab 1 at 0.585 / 0.415
- `pane.resize {direction, pane, px}` is the only way to set one. it takes pixels and fails with "that pane isn't on screen" unless the tab is shown
- so: show the space, move the border 40 px, read the new weight from dactyl-core's `docs.json` to learn the pixels per weight, move the rest, show the old space again
- result: 0.5845 / 0.4155 against 0.5851 / 0.4149 in the original
- the script does not do this

scrollback

- `migrate-to-dactyl-core.py --scrollback` does it. it saves one file per original terminal in `<app home>/dactyl/scrollback/` and sends ` cat <file>` to the new pane's shell
- colours come from `hc attach <t> --observe --history N` with its input closed. that prints the history and screen as the core would paint them and never types or resizes. it does not end by itself, so the script stops it once it is quiet for 2 seconds
- only colour sequences are kept. cursor moves, mode changes, titles and links are dropped, so the file can be printed into any shell
- the paint has one line per screen row, so a long line arrives cut at the old width. `hc read <t> --lines N` gives whole lines without colour, and the script uses it to join the rows again
- each file ends with a dim line naming the original terminal. the script skips a pane that already has that line, and any pane that is not an idle shell
- limits
  - a full-screen program (claude code, nvim, opencode) has no history in the core. the file holds what was printed before it started and one screen of it
  - `hc read --lines N` on a full-screen program scrolls it with wheel input to read more, then scrolls back. the script never passes `--lines` for those
  - `hc attach --observe` refuses the terminal it is called from. that one gets plain text from `hc read`
  - lines keep the old pane's width. a narrower new pane wraps them
  - dactyl-core kept less than it was given for the one long history: 6852 lines printed, 3073 read back
  - the `cat` line itself shows in the pane, and lands in shell history unless the shell ignores lines that start with a space
  - herdr-core answered `incomplete: older output may be missing` for every read, so some originals may have had more than was captured

programs

- not in the script. done one at a time: read the original's foreground again with `hc get`, check it is a child of its terminal's shell, send it `TERM`, wait for the pid to go, check the port is free for servers, send the command line to the new pane with `dcore send`, read `dcore get` twice to see it still runs
- run on 2026-12-18: 7 claude code conversations (`claude --resume <id>`), `bun dev`, `bundle exec jekyll serve --port 4001`, `fx`, `opencode`, `nvim`. all 12 exited on `TERM` within a second and all 12 were running in their new panes afterwards
- the original terminals stay in herdr-core as shells
- limits
  - a program is started again, not moved. only what it can restore itself comes back: claude code reloads its conversation, the dev servers rebuild, `nvim` loses unsaved buffers and opened on its start screen, `opencode` opened on its start screen. whether `fx` brought its session back was not checked
  - a turn that was running when the agent was stopped is cut off. one conversation was mid-turn
  - the command line comes from what the core saw, which can differ from what was typed. `jekyll` showed as `/usr/sbin/jekyll serve --port 4001` and had been typed as `bundle exec jekyll serve --port 4001`. the typed line was taken from the captured screen
  - a conversation must be stopped in the old core before it is resumed in the new one
  - the conversation that ran this work stayed in herdr-core, so its pane in the dactyl window is a shell with a copy of its screen
