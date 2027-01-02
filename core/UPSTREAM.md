# upstream

_dactyl-core is a fork of herdr-core, renamed so both run on one machine_

- upstream: https://github.com/herdrdev/herdr-core (Apache-2.0)
- forked at: commit `87897769d249586853732804463d7932d8b5fcde` (`v0.1.23-43-g8789776`), committed 2026-12-18
- ghostty: upstream pins commit `1e5cdb865807abc990181efb8ebfa9122955cce2` of https://github.com/ghostty-org/ghostty as a submodule. this tree fetches the same commit as a tarball with `scripts/fetch-ghostty.sh` into `vendor/ghostty` (not kept in the tree)
- license: `LICENSE` is upstream's Apache-2.0 text, unchanged. `crates/dactyl-core/THIRD-PARTY-NOTICES` and `distribution/notices/` are unchanged. upstream ships no `NOTICE` file
- apache-2.0 section 4(b): the files dactyl changed are every file touched by `scripts/dactyl-rename.sh` (the rename, listed under "renamed") plus the files under "changed by hand". this file is the notice of those changes
- `CHANGELOG.md` is upstream's history up to the fork and is not edited

## how the fork is built from upstream

1. take a herdr-core checkout at the commit above
2. `sh scripts/dactyl-rename.sh <checkout>` (the mechanical rename)
3. `cargo fmt --all` (longer names move line breaks)
4. apply the hand changes listed below
5. run one cargo command without `--locked` (for example `cargo metadata`), so `Cargo.lock` re-sorts the renamed package

checked on 2026-12-18: steps 1 to 3 on a fresh copy give this tree except for the files under "changed by hand" and "added".

## how to diff against upstream later

```sh
git clone https://github.com/herdrdev/herdr-core /tmp/hc-new
cp -a /tmp/hc-new /tmp/hc-renamed && rm -rf /tmp/hc-renamed/.git
sh scripts/dactyl-rename.sh /tmp/hc-renamed
(cd /tmp/hc-renamed && cargo fmt --all)
diff -ru /tmp/hc-renamed . -x target -x vendor -x Cargo.lock -x .git
```

- the output is dactyl's hand changes plus whatever upstream changed since the fork
- to offer a hand change upstream, reverse the rename in the patch: `dactyl-core` -> `herdr-core`, `dactyl_core` -> `herdr_core`, `dcore` -> `hc`, `DC_` -> `HC_`

## renamed (mechanical, by `scripts/dactyl-rename.sh`)

| what | herdr-core | dactyl-core |
| --- | --- | --- |
| binary, package, crate folder | `herdr-core`, `crates/herdr-core` | `dactyl-core`, `crates/dactyl-core` |
| library crate | `herdr_core` | `dactyl_core` |
| short command | `hc` | `dcore` (`dc` is the unix calculator). `--version` prints `dcore <version>` |
| config folder | `~/.config/herdr-core/` | `~/.config/dactyl-core/` |
| state folder (lock files, logs, `terminals.json`, launch files) | `~/.local/state/herdr-core/<session>/` | `~/.local/state/dactyl-core/<session>/` |
| socket folder | `$XDG_RUNTIME_DIR/herdr-core/` | `$XDG_RUNTIME_DIR/dactyl-core/` |
| socket file names | `<session>.sock`, `<session>.holder.<id>.sock` | unchanged: the folder separates them |
| windows named pipe | `herdr-core-<user>-<session>` | `dactyl-core-<user>-<session>` |
| windows install folder | `%LOCALAPPDATA%\Programs\herdr-core` | `...\Programs\dactyl-core` |
| systemd user units | `hc-serve-*`, `hc-hold-*`, `hc-shutdown-*.service` | `dcore-serve-*`, `dcore-hold-*`, `dcore-shutdown-*.service` |
| launchd labels, bundle id | `dev.herdr.core.*`, `dev.herdr.core` | `dev.dactyl.core.*`, `dev.dactyl.core` |
| macos bundle | `Herdr Core.app` | `Dactyl Core.app` |
| install paths, also on machines added over ssh | `~/.local/bin/herdr-core`, `hc` | `~/.local/bin/dactyl-core`, `dcore` |
| settings read from the environment | `HC_SESSION`, `HC_SOCKET`, `HC_INSTALL_DIR`, every other `HC_*` | `DC_SESSION`, `DC_SOCKET`, `DC_INSTALL_DIR`, `DC_*` |
| marks set for programs in a terminal | `HC_TERMINAL_ID`, `HC_TERMINAL_SOCKET`, `HC_SCOPE`, `HC_RUNTIME` | `DC_TERMINAL_ID`, `DC_TERMINAL_SOCKET`, `DC_SCOPE`, `DC_RUNTIME` (plus two `HC_` copies, see below) |
| release service variable | `HERDR_RELEASES_URL` | `DACTYL_RELEASES_URL` |
| http user agent | `herdr-core/<version>` | `dactyl-core/<version>` |
| scratch names in `/tmp` and tests | `hc-*` | `dcore-*` |
| skill folder | `skills/herdr-core` | `skills/dactyl-core` |

## kept as upstream has it, on purpose

- the wire protocol: json-rpc methods, framing, `schema/hc.openrpc.json` (file name, and every upstream method as upstream has it), protocol generation 1
- `OSC 7501` and `OSC 7577` formats, and the `OSC7577_TOKEN` variable
- `<hc>` and `[hc]` tags in text typed to agents, and the `hc-tcp1` endpoint line: clients and agents may read them
- the peer protocol name `herdr-core/1` (ALPN) in `network/net.rs`
- hidden flags `--hc-install-bundle` and `--hc-dump-login-env`: only the binary calls them on itself
- links to `github.com/herdrdev/herdr-core`
- temp file prefixes `.hc-put-`, `.hc-link-`, `.hc-backup-` and `.hc-ep.`: they live inside the state folder, the socket folder or beside the install target, which are already separate, and carry a random or pid suffix
- network defaults `cloud.herdr.dev` and `relay-*.herdr.dev`: unchanged and untested here. `dcore network` would use herdr's hosted service. this needs an owner decision before anyone uses it
- macos release verification still expects herdr's developer id. ad hoc signed bundles with the right identifier pass too, which is how Dactyl signs its own. macos and windows builds of the fork were not built or tested
- `.github/workflows/release.yml`: renamed only and not run (github reads workflows from the repo root, where Dactyl's own `.github/workflows/release.yml` builds and publishes). a macos test reads this copy, so it was not deleted

## changed by hand

independence from herdr-core:

- `crates/dactyl-core/src/releases.rs`: the default release host is `https://get.dactyl.fly/releases`, never herdr's. `DACTYL_RELEASES_URL` overrides it. `dcore update --from <binary>` still works and only accepts a binary whose `--version` starts with `dcore `
- `distribution/install.sh`, `distribution/install.ps1`: same default host. `scripts/manifest` still needs `RELEASES_URL`. `DC_MANIFEST` names a release list already checked by Dactyl's installer
- `crates/dactyl-core/src/releases.rs`: a release list is used only when it matches `SHA256SUMS` and Dactyl's release key signed that file (`ssh-keygen -Y verify`). `DACTYL_UNSIGNED=1` skips it
- `crates/dactyl-core/Cargo.toml`, `Cargo.lock`: the fork has its own version since `0.1.24` (forked at `0.1.23`), raised when core changes, so `dcore update` can tell releases apart. it is not upstream's `0.1.24`
- `crates/dactyl-core/tests/distribution.rs`, `tests/update.rs`, `tests/machines.rs`: the fake release hosts set `DACTYL_UNSIGNED=1`
- `crates/dactyl-core/src/sweep.rs`, `client.rs`, `api/run.rs`, `exec.rs`: a core started inside a herdr-core terminal drops herdr's `HC_SCOPE`, `HC_RUNTIME`, `HC_TERMINAL_ID` and `HC_TERMINAL_SOCKET` from itself and from programs it starts
- `crates/dactyl-core/src/api/run.rs`: programs in a terminal also get `HC_TERMINAL_ID` and `HC_TERMINAL_SOCKET` (this core's socket), for tools written for herdr-core. herdr's own `hc` ignores the id because the socket is not its core's (upstream `client.rs`, `terminal_id`)
- `crates/dactyl-core/src/api/run.rs`: programs in a terminal also get `REX_BLOCK` (`block:` and the terminal's address), for tools written for rex, whose terminals carry it
- `crates/dactyl-core/src/sweep.rs`: `REX_BLOCK`, `REX_SESSION`, `REX_CLIENT` and `REX_SERVER` inherited from where the core was started are dropped with herdr's marks. a client may still pass the last three for one terminal

resume rules:

- `crates/dactyl-core/src/resume/rules.rs` (new): `[[resume.rule]]` settings, the matcher, the secret test, the kept foreground command
- `crates/dactyl-core/src/resume.rs`: the kept command in the private resume state, exit grace and rapid-loss guard shared with reports, rules checked in `prepare`
- `crates/dactyl-core/src/foreground.rs`: the watcher hands each kept terminal's foreground command to the rules
- `crates/dactyl-core/src/kept.rs`, `config.rs`: rules loaded at recovery, `resume` config section
- `crates/dactyl-core/tests/resume.rs`: two end-to-end tests
- docs: `README.md` (fork note, install, "Resume rules"), `schema/README.md`, `docs/security.md`, `crates/dactyl-core/src/SKILL.md`, `crates/dactyl-core/src/help.txt`, `docs/commands.md` (generated from the help), `AGENTS.md`

secrets kept out of saved state:

- `crates/dactyl-core/src/secrets.rs` (new): the guess at which command lines and variables hold a secret (moved from `resume/rules.rs`)
- `crates/dactyl-core/src/runtime.rs`: the copy of the registry that goes to disk loses them; an older file is rewritten at start
- `crates/dactyl-core/src/terminals.rs` (`withheld_env`), `resume.rs`, `resume/rules.rs`, `kept.rs`, `input.rs`: nothing withheld is started again, and the new shell says so
- `crates/dactyl-core/tests/persistence.rs`, `tests/resume.rs`: end-to-end tests
- docs: `README.md`, `docs/security.md`

additions for rex compatibility (additive only; herdr clients see no change unless they ask):

- new files: `crates/dactyl-core/src/extras.rs`, `src/api/extras.rs`, `crates/ghostty-vt/src/extra.rs`, `crates/dactyl-core/tests/extras.rs`
- moved: the `network.*` handlers from `api.rs` to the new `src/api/network.rs`, unchanged but for `pub(super)`, to keep `api.rs` under the file cap
- small edits: `api.rs` and `api/types.rs` (nine methods, optional `terminal.read` and `events.subscribe` params, `hello.features`), `api/run.rs`, `events.rs`, `viewers.rs`, `input.rs`, `keys.rs`, `resume.rs`, `runtime.rs`, `remote/route.rs`, `cli.rs` (methods with no command), `lib.rs`, `ghostty-vt/src/lib.rs`
- `viewer.hold_size` (`dcore hold-size`, hidden) in `viewers.rs`, `runtime.rs`, `cli.rs`: a window that is about to move its panes asks for one resize at the end, not one for each step. test in `tests/extras.rs`
- `schema/hc.openrpc.json` is regenerated, so it now differs from upstream's beyond the rename
- `tests/data/herdr-core-0.1.23.openrpc.json` is the output of `herdr-core schema` from the 0.1.23 release (Apache-2.0). `tests/compat.rs` fails if a herdr-core method, param or result field stops being served as that snapshot says
- docs: `schema/README.md`, `docs/security.md`

dactyl's command line:

- `crates/dactyl-core/src/dactyl_cli.rs` (new, unix only): `ls`, `send`, `wait` and `capture` of `compat/rex-cli` without starting python. unusual input goes to the python. `wait` reads the `rex.ended` label too
- small edits: `lib.rs` (the module) and `cli.rs` (one arm in `main`, before clap: `dcore dactyl-cli`, hidden, only for dactyl's launcher)

fixes:

- `crates/dactyl-core/src/machines.rs`: scp gets `scp://host:port/` for a windows machine with a port, and a refused release list is shown as it is. `tests/machines.rs` checks the address
- `scripts/upgrade-test.sh`: works in `core/`, fetches ghostty with `fetch-ghostty.sh`, removes its worktree, and keeps the old build in the user's cache folder
- `crates/dactyl-core/tests/compat.rs`, `schema/released.openrpc.json`, `schema/README.md`: the released api is v0.1.0-beta.16's, and the last tag's schema and version are checked when the checkout has tags
- `distribution/macos-signing.md`, `docs/security.md`: say what Dactyl's releases do

- `crates/dactyl-core/src/platform/mod.rs`: a holder resets an ignored `SIGCHLD`, which left ended terminals open. test in `tests/ghosts.rs`
- `crates/dactyl-core/src/holder.rs`, `holder_proto.rs`, `api/run.rs`, `runtime.rs`, `platform/`: a start that fails because the computer has no free terminal says so and what to do. test in `tests/no_terminal.rs`
- `crates/dactyl-core/src/holder.rs`, `client.rs`: a new holder waits for its first core as long as that core tries (15 s), where it left after `DC_HOLDER_GRACE_MS`. test in `tests/holder_output.rs`
- `crates/dactyl-core/src/resume/rules.rs`: a kept program whose command line is already gone, because it is being ended, stays kept
- `crates/dactyl-core/src/terminals.rs`, `kept.rs`, `dactyl_cli.rs`: a kept terminal whose program was lost and replaced by a shell says how that program ended (`ended`), and `rex wait` returns for it. test in `tests/keep.rs`
- `crates/dactyl-core/src/viewers.rs`, `runtime.rs`, `foreground.rs`: a terminal nobody sizes any more goes to another view of the client that sized it, to the viewer that sized it before, or to the only viewer there is. at once within one client, half a second after it closed its view for another client, as it may draw the view again, and 3 s after its connection was lost. a view of the same client takes over from one that was only given the size, because herdr-app never detaches a view it closed while attaching it. a client that draws its view again within half a second takes over from another client that was only given the size, too. upstream leaves such a viewer passive until it is typed in or focused. test in `src/viewers/tests.rs`
- `crates/dactyl-core/src/input.rs`: pasted text never carries the end-of-paste marker (7-bit or 8-bit), also when taking one out would join the text around it into another
- `crates/dactyl-core/src/remote.rs`, `machines.rs`: the limits on what a machine has mirrored here apply to machines over ssh too, with higher values, and a line before the hello is at most 64 KiB. test in `tests/machines.rs`. calls at once, waiting notes and note size are limited for them too, and going over a limit is logged at most once a minute per machine and limit
- `crates/dactyl-core/src/api/callbacks.rs` (new), `cli/machine.rs`: `machine.callbacks` lists and revokes which machines may reach which terminals here
- `crates/dactyl-core/src/remote.rs`, `remote/run.rs`, `input.rs`: a machine sends only to a parent that runs an agent, never with `force`, and its access ends with the terminal or once all it started there has ended
- `docs/security.md`, `docs/machines.md`: say what a machine may do with the local terminal a program there was started from, and how to end it
- `crates/dactyl-core/src/server.rs`: a network line gets `server.status` and no other `server.*` method
- `crates/dactyl-core/src/foreground.rs`, `viewers.rs`, `runtime.rs`, `runtime/holders.rs`, `platform/unix_resume.rs`, `platform/windows_resume.rs`: a terminal that reports `blocked` loses that status once every process group it may have come from is empty, also when another program is in front. not saved, not taken from a replayed report, nothing on windows. tests in `tests/foreground.rs`
- `crates/dactyl-core/src/network/sync.rs`, `network.rs`: at most 16 connections at once from devices that are joining
- `crates/dactyl-core/src/network/rpc.rs`, `cli/machine.rs`: `machine.block` returns a `note` for an admin, which a block does not stop
- `crates/dactyl-core/src/cli/network.rs`: `--claim` without a value reads the token like `dcore join` reads its code
- `crates/dactyl-core/src/cli/clean.rs` (new), `cli.rs`: control characters in names, folders and errors are replaced on a terminal. json is unchanged
- `crates/dactyl-core/src/input.rs`, `remote/run.rs`: `terminal.interrupt` takes `unless_blocked` (`--unless-blocked`)
- `crates/dactyl-core/src/api/callbacks.rs`: `machine.rm` moved here from `api.rs`. it also ends the machine's access to terminals here
- `crates/dactyl-core/src/remote/route.rs`: a machine's reply with the address of a terminal on this machine is an error
- `docs/security.md`: a section on networks

speed (what clients and programs get is unchanged):

- `crates/dactyl-core/src/relay.rs`, `relay/graphics.rs`, `resume/protocol.rs`: text, plain sequences and image data are passed over in runs, not looked at one byte at a time
- `crates/dactyl-core/src/wire.rs`, `viewers.rs`: queued output is copied in slices, newlines are counted in blocks
- `crates/dactyl-core/src/holder/output.rs`, `holder_proto.rs`, `relay.rs`, `runtime.rs`, `runtime/holders.rs`, `viewers.rs`: terminal output goes through buffers that are used again, not new ones for each read. musl's malloc maps and unmaps memory for each new one
- `crates/dactyl-core/src/foreground.rs`, `input.rs`, `holder.rs`: fewer wakeups while idle

reporting:

- `SECURITY.md`: vulnerability reports go to dactyl's repository, not herdr's

## added

- `UPSTREAM.md`, `scripts/dactyl-rename.sh`, `scripts/fetch-ghostty.sh`
- `/vendor/ghostty` in `.gitignore`

## checks, 2026-12-18, linux x86_64, rust 1.99.0, zig 0.16.0

- `cargo build --locked -p dactyl-core` and `cargo build --locked --release -p dactyl-core`: ok
- `cargo test --locked --no-fail-fast`: 746 passed, 1 failed, 5 ignored
  - the failure is `the_install_script_installs_when_the_temp_dir_cannot_execute`: the test mounts a 256 MB tmpfs and this toolchain's debug binary is 370 MB (`tar: Wrote only 6656 of 10240 bytes`). i'm guessing it fails the same way on unrenamed upstream with this toolchain; that was not run
- `cargo fmt --all -- --check`: ok
- `cargo clippy --locked --all-targets -- -D warnings`: 3 errors, all in upstream code this fork did not touch (`network/chain.rs:852`, `network/proxy.rs:109`, `platform/unix_tcp.rs:85`). upstream's ci pins rust 1.95.0; these lints are newer
- not run: `cargo deny check` (not installed), clippy for the windows target (target not installed), `just` (not installed; the commands above are what its recipes run)

## checks of the rex additions, 2026-12-23, linux x86_64

- `cargo test -p dactyl-core -p ghostty-vt`: 758 passed, 2 failed, 5 ignored. one failure was a missing command list entry, fixed and rerun (306 passed). the other is the tmpfs install test above
- `cargo fmt --all -- --check`: ok
- `cargo clippy --all-targets`: only the 3 upstream lints above
- herdr-app 0.1.21 on a hidden display ran against this build: typing, split, clear and theme, with no errors in the window
