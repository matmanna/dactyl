# Security and trust

Core runs commands with your account's access. It is not a sandbox or a permission broker for agents.
Anyone who can connect to its API can run commands, read and change files, and control its terminals with that access.

[Back to the README](../README.md) · [API](../schema/README.md) · [Report a vulnerability](../SECURITY.md)

## What runs

The CLI starts a background core when it needs one.
Holder processes own the terminals so a core restart or update can leave programs running.
Programs run as the account that runs core, with its filesystem and network access.
Templates are shell commands and opening instructions, not isolation rules.

Do not run core as root or as an administrator unless you intend to give its clients that access.
A status of blocked can prevent a normal send, but it is not an access boundary against another client.

## Who can connect

On Unix, core listens on a local Unix socket, not a public TCP port.
It creates its state and socket directories with mode 0700.
It does not repair permissions on directories that already exist.
Keep custom socket paths in directories only your account can enter.
There is no separate API password or per-client permission check.
Other programs running as your account are part of the trust boundary.

On Windows, core uses named pipes. Their access rules allow the current account and SYSTEM.
The integrity label prevents a lower-integrity process from controlling an elevated core.
State files use the filesystem's directory permissions; core does not install a separate Windows state-directory ACL.

Do not expose the socket or forward the raw API to people you would not trust with a shell on that machine.

## What programs print

A subscriber can ask to hear a terminal's bells, notifications, progress and
clipboard writes. Clipboard text goes only to subscribers connected at that
moment and is never stored or written to disk. Attached viewers already see the
same bytes. Peer cores and network clients get none of these, and cannot list
viewers or read resume commands.

## Sessions

The default session is named default.
Setting `DC_SESSION` selects a separate core, terminals, and state directory:

```sh
DC_SESSION=scratch dcore ls
```

Sessions are useful for tests and separate sets of work.
They are not security boundaries: another process under the same account can select the same session.
Config and templates are shared across sessions in the same config home.
Tests should also use scratch XDG directories so they do not touch your real state or config.

## Remote trust

SSH handles login, host keys, and encryption. Core carries its protocol through that connection.
A custom connection command must provide its own trust and transport guarantees.
Core does not add another encryption layer or authenticate a remote user itself.

Adding a machine gives local clients access to its dcore account's commands, files, and terminals.
Trust the destination, the SSH target, and any custom connection command.
Machine installation or update copies executable code there and restarts that session's core.
Forgetting a machine removes the connection here and its access to terminals here, not its remote programs or state.
See [machines](machines.md).

A program started on a machine from inside a local terminal (`dcore run --on <machine> ...`) has that terminal as its parent by default, and core records the machine on that terminal.
While the record stands, programs on that machine may do this with that terminal:

- read its screen, history and details, and wait on it
- send it text while it runs an agent that reports a status. A terminal without one refuses, and so does a blocked agent. `--force` is refused
- have their exit and trouble notes typed into it, under the same condition

A network member that is not allowed to reach this machine may only send text and notes.
Over the same connection a machine cannot reach local terminals without the record.

The record ends when the terminal finishes, or a few seconds after everything started there from it has ended.
It stays while core cannot tell that: the machine is offline, a start got no answer, or the machine has more terminals than core mirrors.
It is kept across core restarts.

```sh
dcore machine callbacks                              # which machines may reach which terminals
dcore machine callbacks box --revoke                 # take it all away from box
dcore machine callbacks box --terminal t3 --revoke   # only for t3
```

Revoking also ends calls under way and drops notes not yet typed. Programs on the machine keep running, and a later `dcore run --on` from the terminal makes a new record.
`--no-parent` starts a program without making one; it does not remove an earlier one.
Add only machines you trust with your local terminals.

Core limits what a machine may have here: mirrored terminals, their size, calls at once, waiting notes and the size of a note. Network members get lower limits than machines over SSH.
What is over a limit is dropped or refused, and `core.log` names the machine and the limit at most once a minute.

## Networks

A core joins a network with `dcore login`, `dcore join` or `dcore network new`. Until then it opens no network port.

A joined core:

- listens on UDP on all interfaces, IPv4 and IPv6. When every relay of the network is a loopback address it listens on loopback only
- accepts members of the network. While an invite is pending it also holds up to 16 connections at once from devices that want to join, and refuses more
- gives a new member access to every device and every device access to it, unless the invite or `dcore machine access` says otherwise (`--inbound`, `--outbound`, `--ttl`)

A member with inbound access to this machine can, as the account that runs core:

- run programs
- read and write files
- list, read, type into, start and end terminals
- connect to TCP ports on 127.0.0.1 and ::1

Over its network line core refuses:

- `server.stop` and `server.restart`
- adding, removing, blocking or listing machines, and changing the network. An admin may create, list and cancel its own invites
- going on from here to another machine

These refusals are not a sandbox. A program the member runs here can use the local socket like any other program of the account.

Admins:

- a plain `dcore invite` makes the new device an admin. `--no-admin`, `--ttl` or a restricted `--outbound` makes a member
- an admin can add and remove devices and change what each may reach
- an invite works once, for up to 10 minutes. Run `dcore join` and paste the code: an argument can be seen by other programs and stays in the shell history. `--claim` without a value asks for the claim token the same way

Taking access away:

- `dcore machine rm <device>` on an admin device removes it from the network. Its connections end on each device once that device hears of it. Terminals it started keep running
- `dcore machine block <device>` refuses that device's key on this machine only. It does not stop an admin, which can add another device: remove it, and any device it added
- `dcore network leave` is local: it deletes this device's credentials and ends its connections. The device stays a member until an admin removes it

Services, from what the client code sends:

- `dcore login` uses `https://cloud.herdr.dev`, and the relays `https://relay-eu1.herdr.dev` and `https://relay-us1.herdr.dev`. The names are Herdr's, not Dactyl's. `cloud_url` in the config or `--cloud` names another cloud
- the cloud gets the device's key, host name, session name and device name, and the signed membership log: every device's key, role, access and expiry. For an invite it gets a hash of one secret, later that secret and the new device's key, and never the token that admits the device
- a relay sees the addresses and keys of the devices that connect to it, and carries traffic when there is no direct path
- terminals, files and calls travel between two devices in a QUIC connection encrypted to their keys. The code sends none of it to the cloud, and gives a relay no key to read it
- each change to the membership is signed by an admin device and checked on each device, so a service cannot add a member. It can withhold changes or refuse a device
- `dcore network new --relay <url>` uses your own relay instead. It holds the membership log, and nothing goes to the hosted services

## Saved command lines

`terminals.json` holds each terminal's command line, its current foreground command line, the environment variables a caller added to it, its title and status text, and the commands kept for a relaunch.
Before any of these is written, core looks for secrets:

- a command line that looks like it holds one is saved empty, and so are a title or status text that do
- a variable that looks like one is left out
- a resume command that looks like it holds one, or a terminal that lost a variable this way, is not started again: the terminal gets a shell that says so, and `core.log` gives the reason without the command
- a running core keeps the real values in memory, so clients still see them until it restarts
- a `terminals.json` written by an older core is rewritten without them when core starts

This is a guess from the text. It does not find every secret.

It catches:

- an option or variable with a value, whose name contains `token`, `secret`, `passw`, `passphrase`, `credential`, `apikey`, `api-key`, `api_key`, `auth`, `bearer`, `private`, `access-key`, `access_key`, `sshpass` or `_pwd`, and the options named exactly pass or pwd
- the headers `Authorization`, `Proxy-Authorization`, `X-Api-Key`, `X-Auth-Token`, `Api-Key` and `Cookie`
- the same headers in one argument with their option: wget's and curl's header options with an `=`, or `-HCookie: ...`
- `-p` for the mysql and mariadb tools, `sshpass` and `login` (docker, podman), `redis-cli -a`, and curl's `-u` and `-U` with `user:password`, also joined to other one-letter options (`-su`). A program name may end in `.exe`
- URLs with `user:password@`, a known key as the user, or a secret in the query
- words starting like a known key (`sk-`, `sk_live_`, `rk_live_`, `ghp_`, `gho_`, `ghu_`, `ghs_`, `ghr_`, `github_pat_`, `glpat-`, `xoxb-`, `xoxp-`, `xoxa-`, `xoxs-`, `eyJ`, `AKIA`, a PEM header)
- words of 32 or more letters, digits and `_ + = -` with both letters and digits (a UUID, alone or with a word in front, is exempt)

It misses, among others:

- a password as a plain argument, or after an option whose name says nothing (`-p`, `-k`, `-P`, or one named just key) in a program not listed above
- short keys with no known prefix, keys holding other characters such as `/` or `.`, and long keys made only of letters or only of digits
- a secret split by spaces or hidden by quoting or encoding
- a value under a name ending in `sock`, `file`, `path` or `dir`, which is taken to be a location
- secrets in folder names, terminal names and labels

It also flags some harmless text, such as an author option with a value (because of `auth`) or a git commit hash. The cost is one relaunch.

Other files are not covered:

- saved screens and history hold what programs printed, including echoed command lines
- `restart-env.json` holds core's whole environment while a restart hands over to the new core
- client documents and viewer drafts are saved as clients and people wrote them

## State and endpoints

| Item | Default |
| --- | --- |
| Unix state | `~/.local/state/dactyl-core/<session>/` |
| Unix config | `~/.config/dactyl-core/config.toml` |
| Windows state | `%LOCALAPPDATA%\dactyl-core\<session>\` |
| Windows config | `%APPDATA%\dactyl-core\config.toml` |
| Templates | A templates directory beside the config file |

`XDG_STATE_HOME` and `XDG_CONFIG_HOME` override the state and config homes on both platforms.
On Unix, sockets live under `$XDG_RUNTIME_DIR/dactyl-core/` when set.
Otherwise core uses `/run/user/<uid>/dactyl-core/` if that runtime directory exists, then falls back to the session's state directory.
The client socket is named `<session>.sock`; holder sockets sit beside it.
On Windows, pipe names include the account name and session.

`DC_SOCKET` overrides the client endpoint. Otherwise the socket setting in config can override it.
A custom endpoint does not move the state directory.
Keep Unix socket paths short; the OS limits their length.

State includes terminal records, saved screens and history, machine connections, peer records, and API documents.
Core and holder logs also live there. Treat the whole directory as private: terminal output and saved screens may contain secrets.
State is not encrypted by core. Removing state is destructive, not a way to stop running programs safely.

## Updates and signing

```sh
dcore update
dcore update --version 0.1.5
```

The version form means at least that version, not an exact downgrade.
Updates restart the core while holders keep the terminals running.
An update may also restart an older running core when the installed binary is already current.

Releases come from `https://get.dactyl.fly/releases`, or from `DACTYL_RELEASES_URL` when it is set. Nothing ever downloads herdr-core.
`dcore update`, and `dcore machine add --install` or `dcore machine update` for another OS or CPU, download a manifest, the release's `SHA256SUMS` and its signature.
They refuse the release unless `ssh-keygen` verifies the signature against Dactyl's release key, which is built into dcore, and the manifest matches the signed list. The archive's SHA-256 is then checked against the manifest.
Without `ssh-keygen` (OpenSSH) they refuse. `DACTYL_UNSIGNED=1` skips the signature check, for a release host of your own.
Dactyl's own installer checks the same signature. `distribution/install.sh` and `install.ps1` run on their own do not: they trust the release host and HTTPS.
A signature does not show that a release is the newest one.

Windows builds are not code signed, and Windows may block them. macOS builds are ad hoc signed and not notarized.

`dcore update --from /path/to/dactyl-core` installs a local build instead of downloading one.
Only use a build you trust. The updater's compatibility checks are not a review of its code.

On macOS, a release that ships `Dactyl Core.app` installs as that bundle when dcore is installed under your home folder and not as root.
The installer and `dcore update` refuse the bundle unless `codesign` finds the identifier `dev.dactyl.core` and either an ad hoc signature or one by Herdr's Apple team (`2W9652Q7QR`).
Dactyl's own builds are ad hoc signed, and anyone can make such a signature: it does not show who made the bundle. The release signature above does.
Once dcore runs from the bundle, an update will not replace it with a bare executable.
As root or outside your home folder, they install the plain `dactyl-core` executable, with no `codesign` check.
`dcore update --from` a bundle checks only `codesign`, so that file is trusted as it is.
