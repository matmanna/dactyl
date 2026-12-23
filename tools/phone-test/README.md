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

- options for `up`: `--port` (22870), `--minutes` (120, then it stops by itself), `--core`, `--bridge`
- one tester key at a time: `down`, then `up` with the next one
- logs: `~/.cache/phone-test/run/sandbox.log` while up, `~/.cache/phone-test/last.log` after

## check it without a phone

- make a key: `ssh-keygen -t ed25519 -N '' -f ~/.cache/phone-test/scratch/phone`
- `tools/phone-test/phone-test up ~/.cache/phone-test/scratch/phone.pub`
- `tools/phone-test/check.py ~/.cache/phone-test/scratch/phone`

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
- ssh: the one key, user `guest`, no passwords, root, forwarding or sftp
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
