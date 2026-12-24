# phone-test

_a throwaway dactyl-core with made-up agents, for trying a phone app over ssh_

whoever pairs a phone gets a shell, so the shell is inside a sandbox built from copies of a few local files.

## use it

1. ask the tester for the public key their app made (see [TESTER.md](TESTER.md))
2. start it, on this computer only by default:
   - `tools/phone-test/phone-test up 'ssh-ed25519 AAAA...'`
   - or give a path to a `.pub` file
3. to let a phone reach it, name one address of this computer:
   - `tools/phone-test/phone-test up <key> --listen <lan or tailnet address>`
   - the kit does not change a firewall, router or vpn
4. send the tester the host, port, user and host key that are printed
5. `tools/phone-test/phone-test status`
6. `tools/phone-test/phone-test down`: cuts open connections and deletes the sandbox and its keys

- options for `up`: `--port` (22870), `--minutes` (120, then it stops by itself), `--core`, `--bridge`, `--rex`, `--heeler`
- one tester key at a time: `down`, then `up` with the next one
- logs: `~/.cache/phone-test/run/sandbox.log` while up, `~/.cache/phone-test/last.log` after

## a rex client

- the tester follows [TESTER-REX.md](TESTER-REX.md)
- official rex app: `tools/phone-test/phone-test up <key> --rex --listen <address>`
- heeler: `tools/phone-test/phone-test up <key> --rex --heeler --listen <address>`
- `--rex` starts [the bridge](../../compat/rex-serve/README.md) over the same made-up agents, with terminals 60 columns by 36 rows
- no rex app has been seen connecting. which of the two options the official app needs is unknown: try `--rex` first

### when a try fails

`~/.cache/phone-test/last.log` after `down` (or `run/sandbox.log` while up) has:

- `client ran: ...`: each command asked for over ssh. only known words are kept, the rest become `?`
- `c1 connected: ...`: the client's name, version and api revisions
- `c1 session.list ok`, `c1 session.destroy refused refused (...)`: each method once, and a count when the connection closes
- no keystrokes and no screen contents
- `but the request was denied`: the client wanted forwarding. run again with `--heeler`

### forwarding

- off unless `--heeler` is given; plain `up` and `--rex` are unchanged
- `--heeler` turns on forwarding towards the sandbox only, for unix sockets and tcp. sshd refuses unix sockets while tcp is off
- checked by `check-rex.py`:
  - the sandbox has a loopback interface that is down, and no routes
  - tcp fails to loopback, this computer, its router, lan and internet addresses (`Network is unreachable` or `Cannot assign requested address`)
  - remote forwarding is refused
  - sockets of this computer do not exist inside, and a socket the guest may not open stays shut

## check it without a phone

- make a key: `ssh-keygen -t ed25519 -N '' -f ~/.cache/phone-test/scratch/phone`
- `tools/phone-test/phone-test up ~/.cache/phone-test/scratch/phone.pub`
- `tools/phone-test/check.py ~/.cache/phone-test/scratch/phone`
- `tools/phone-test/check-rex.py`: brings the kit up and down itself, on 127.0.0.1 port 22873

## what you need

- linux on x86_64 with unprivileged user namespaces
- `newuidmap`, `newgidmap` and a range for your user in `/etc/subuid` and `/etc/subgid`
- a systemd user session
- `python3`, `gcc`, `unshare`, `sshd`, `ssh-keygen`, `dactyl-core`
- no root, container runtime or download

## what the sandbox is

- new user, mount, process, network, ipc, host name and cgroup namespaces
- the guest user maps to one of your subordinate ids, not to your user
- root folder: a tmpfs copy of the listed programs, read-only; no folder of this computer is mounted
- network: none. ssh bytes are passed in over a unix socket pair by a small relay outside
- no capabilities, `no_new_privs`, a seccomp deny list, no new user namespaces
- limits: 1 GB memory, no swap, 300 tasks, 1.5 cpus
- ssh: the one key, user `guest`, no passwords, root or sftp; no forwarding without `--heeler`
- the copies have your user name and host name overwritten

## what is inside

| space | terminal | what it does |
| --- | --- | --- |
| lantern-api | builder | works, asks permission (y/n), runs again |
| teapot-web | planner | works, asks a question with choices |
| paperkite-app | runner | alternates working and done |
| moss-garden | reporter | prints 300 lines, done |
| orbit-docs | helper | repeats what you type, prints its size, reports attached files |

## the app

- the phone app talks to core with one command over ssh, `herdr-core connect`
- `herdr-core` and `hc` inside are [the hc shim](../../compat/herdr-app/hc)
- a slot for a second client is described in [bridge/README.md](bridge/README.md)
