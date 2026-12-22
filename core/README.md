# dactyl-core (`dcore`)

dactyl-core is a fork of [herdr-core](https://github.com/herdrdev/herdr-core), renamed so both can run on one machine without sharing a socket, a state folder or a config file.
[UPSTREAM.md](UPSTREAM.md) records the upstream commit, what was renamed and what was changed.

`dcore` runs programs and coding agents in terminals that stay alive after you leave.
Agents can start other agents, send them work, and hear back; you can attach to any terminal and take over.

Core draws nothing. Use it from your shell, an agent, or your own app.

## Install

Releases come from `https://get.dactyl.fly/releases` (`DACTYL_RELEASES_URL` picks another host), and `dcore` never downloads herdr-core. To build it from source instead (Rust, Zig 0.16 and curl):

```sh
sh scripts/fetch-ghostty.sh
cargo build --locked --release -p dactyl-core
```

The binary is `target/release/dactyl-core`. `scripts/install-local.sh` builds it, copies it to `~/.local/bin/dactyl-core`, adds a `dcore` link beside it and restarts a running dactyl-core.

`dcore update --from <binary>` swaps in a build you made; running terminals keep running. Plain `dcore update` installs the latest release from the release host.
When a command or app starts a stopped core, Linux and macOS load exports from
your non-interactive login shell, including macOS `.zprofile` settings. Login
PATH takes precedence. Directories available only in the calling shell are
appended. Starts through systemd or launchd also keep settings from the user
service manager, with login exports taking precedence. On Windows, programs
use the user and system environment, including PATH.

Updates and `dcore server restart` keep the running core's environment.
Use `dcore server start` for a stopped core or `dcore server restart --fresh` to
adopt the environment of a shell outside Herdr.
An update that starts the replacement implicitly without a saved environment
uses the platform defaults.

If saving fails, the restart still goes ahead using the start rules above.
Saved settings expire after three minutes and cannot carry over to another boot
on Linux or macOS. On Windows, a restart cut short by a fast reboot can reuse them
once. A plain SIGTERM keeps terminals and screens, but does not save settings.
The new launcher still chooses the session's location and, on macOS, whether it
starts from SSH or launchd.

See [security](docs/security.md) for the trust and signing details.

## Run it and come back

```sh
dcore run cargo test                  # stream output and wait for it
dcore run --bg --name web bun dev     # start it and return
dcore ls                             # see live terminals
dcore attach web                     # take over; Ctrl+\ detaches
dcore read web --lines 100            # read without attaching
```

Closing your viewer does not end the program.
A waiting run checks in after 180 seconds by default, leaving the program running.
It prints the terminal's address so you can read it or wait again.

For a terminal you want to keep even if its program is lost, use `dcore run --keep`.
Recovery starts a fresh shell. It reruns the program only if the program reported
its own resume command (OSC 7577), or a resume rule names it (below).
A normal exit or an explicit kill still ends it.

## Resume rules

A program that reports with OSC 7577 comes back after a loss without any setting.
For programs that do not report, name them in config.toml. Nothing is named by default.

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

- `match` is the command line, word by word. `*` is any one word; as the last word it is any words or none.
  The first word also fits a path ending in it (`/usr/bin/npm`), and a script run through its
  interpreter fits the rule for the script (`node /usr/bin/npm run dev` fits the first rule).
- A program that replaced its own command line with one string (node tools set a title, so `npm run dev` shows as the single word "npm run dev") is matched and started again from that string split at spaces. Arguments that held spaces are not recoverable for such a program.
- Rules are checked in order and the first that fits decides.
- `relaunch`: after a loss, start the same command line again in the folder it ran in, even though it never reported.
- `allow`: a reported resume of this command may start. This is what happens when no rule fits.
- `never` (or `deny`): this command is not started again, reported or not. `match = ["*"]` with `never` as the last rule turns off every resume no rule above it allows.
- Only kept terminals are followed, about twice a second, and only the foreground command. A command that ran for less than that may be missed.
- A command line that looks like it carries a secret is not kept, and its terminal gets a shell with the reason in `core.log`. The test: an option or variable whose name contains
  `token`, `secret`, `passw`, `passphrase`, `credential`, `apikey`, `api-key`, `api_key`, `auth`, `bearer`, `private`, `access-key` or `access_key` and has a value;
  a URL with `user:password@`; a word starting like a known key (`sk-`, `ghp_`, `github_pat_`, `glpat-`, `xoxb-`, `eyJ`, `AKIA`, or a PEM header);
  or a word of 32 or more letters, digits and `_ + = -` holding both letters and digits (a UUID is exempt). It errs toward yes.
- The existing guards apply: a relaunched program lost again within 10 seconds gets a shell, and a program gone for 2 seconds while the core was healthy is forgotten.
- Rule changes need no restart. A `relaunch` rule applies to programs seen running after it was added.

To show a lost kept program's last saved screen above the new shell, set
`restore_screen = true` in the same config.toml described below. It defaults
to false. Changes apply at the next recovery. A divider marks where the old
program ended; on Windows its screen is in history. `dcore read` includes that
old output, so scripts reading it can match text from the lost program. Each saved screen
is consumed or discarded once, even with the setting off. A power cut that
saves nothing starts blank.

## Default shell

With no program, `dcore run --bg` starts the machine's shell: `$SHELL` (or
`/bin/sh`) on Unix, PowerShell 7 on Windows if available, else Windows PowerShell.
Override it in `~/.config/dactyl-core/config.toml` (Windows:
`%APPDATA%\dactyl-core\config.toml`, or `$XDG_CONFIG_HOME/dactyl-core/config.toml`
when set):

```toml
shell = ["nu"]
# Windows Git Bash (literal strings keep backslashes):
# shell = ['C:\Program Files\Git\bin\bash.exe', '--login', '-i']
```

The list is an executable followed by separate arguments, without extra path
quoting. It must contain a nonempty executable. Changes apply to the next new
shell or `keep` recovery, including recovery after a restart; no restart is
needed. Running terminals, explicit programs, and quoted command lines keep
their behavior. A bad setting reports a config error; a shell that cannot start
reports `spawn_failed`. Recovery stays pending and retries, with errors in
`core.log` (config) or `holder.log` (spawn); it never silently falls back to another shell.

## Draft wait

Sends and parent notes wait for you to send or clear an unfinished draft,
up to 60 seconds after your last key. In the same config.toml:

```toml
notes_quiet = 3 # seconds of quiet before a parent note
draft_wait = 60 # seconds a draft holds sends and notes; 0 keeps only the quiet pause
```

Both settings apply to the next delivery without restarting the core. Values must
be finite seconds that fit in a duration (a negative value means 0). If the config is invalid,
delivery uses defaults and logs the config error once in `core.log`.
Reverse sends allow at least the default 60-second draft hold.
A parent configured above 60 seconds can still outwait a child configured below
that parent's limit and cause its reverse send to time out.

## Agents run agents

Give an agent `dcore --skill`. It prints the agent docs in one read, including how to delegate, wait, report back, and clean up.

[Templates](docs/templates.md) give an agent a command and a role.
After saving the reviewer example from that page:

```sh
dcore templates
dcore run --bg --name review reviewer "Review src/x.rs. Read-only."
dcore send review "Focus on the error path."
dcore read review --lines 100
```

Agents started inside a dcore terminal become its children.
They can report back with `dcore send` and wait for their children with `dcore wait --children all`.
The parent gets notes when a child needs attention or ends.
Children end with their parent unless started with `--outlive-parent`.
On Unix, ending a terminal hangs up its program and foreground job, rather than
hunting down detached programs. Programs deliberately detached with `nohup` or
`setsid` can keep running, including background servers (their ports stay busy).
An unexpected holder loss still uses inherited cleanup tokens to end abandoned
programs, including detached ones. Windows keeps its job-object cleanup.
Terminals kept alive through an update retain their old holder's behavior until
recreated.

## Every machine

```sh
dcore machine add my-ssh-host --name box
dcore run --on box --cwd /srv/app cargo test
dcore attach box/t3
```

Use the address returned by your run, not the example's `box/t3`.
Programs and files stay on that machine. Your local core brings its terminals into the same list.
[Machines](docs/machines.md) covers SSH, custom connections, remote files, and reconnecting.

## Status comes from the program

An agent can say it is working, done, blocked, or in error through OSC 7501, the Program Status Protocol.
Core stores what it reports. It does not guess from screen text or recognize agent brands.
A program that does not report status has none.

Use `dcore get review` for a snapshot or `dcore events` to follow changes.

## Build your own client

`dcore schema` prints the request/response API as OpenRPC with JSON Schema.
[The API docs](schema/README.md) cover connecting, terminal streams, events, and status.
Use `dcore connect` to carry the protocol over stdin and stdout, including through SSH.

## Docs

- [Commands](docs/commands.md): generated from the binary's help.
- [Machines](docs/machines.md): work across machines.
- [Templates](docs/templates.md): reusable agent roles.
- [Security](docs/security.md): access, state, and updates.
- [API](schema/README.md): build a client.

For a quick lookup, run `dcore --help` or a command's help, such as `dcore run --help`.
For agents, use `dcore --skill`.

## Build from source

You need Rust, Zig 0.16, and just. CI pins the Rust version in [.github/workflows/ci.yml](.github/workflows/ci.yml).

```sh
git submodule update --init --depth 1
cargo build --locked -p dactyl-core
just check
```

`just install` installs this checkout and restarts your core. Running terminals keep running. A running core keeps its environment; if none is running, the one it starts gets only the login's own variables (PATH, HOME, USER, SHELL, locale, SSH agent and markers, display, session paths; see `scripts/restart-core.sh`), never the rest of the build shell's.

`just docs` refreshes the command reference. `just docs-check` checks it and the examples; CI runs the same tests.

See [CONTRIBUTING.md](CONTRIBUTING.md) for contributor setup and checks.

License: [Apache-2.0](LICENSE). `dcore --licenses` prints the included third-party licenses.
After a dependency change, regenerate them with `just notices`.
