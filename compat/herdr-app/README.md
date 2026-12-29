# herdr-app on dactyl-core

_a shim named `hc` that lets an unmodified herdr-app use dactyl-core_

herdr-app does not open a socket. it finds a core binary, checks `--version`, and talks to `<binary> connect` over stdin and stdout. so pointing it at dactyl-core means giving it a binary it accepts.

## why a shim is needed

read in herdr-app source at commit `11ca88ff` (2026-12-16):

- `src/core_bin.rs`: a candidate counts only if `--version` exits 0 and prints text starting with `hc `. dactyl-core prints `dcore <version>`, on purpose, so herdr-core's updater and installer never take it for herdr-core
- `src/core_bin.rs`: when `HERDR_CORE_DIRS` is set it replaces every other search place. in each folder the app tries `herdr-core`, then `hc`
- the app passes its environment to the core unchanged. it does not read `HC_SOCKET` or compute a socket path. `HC_SESSION` only reaches the core through that environment
- `src/hc.rs`: the handshake needs protocol generation 1, version 0.1.11 or newer and nine methods. dactyl-core reports generation 1 and its own version, 0.1.24 (its upstream base is 0.1.23). there is no name check

## what the shim does

- `hc --version` prints `hc <dactyl-core's version>`
- `HC_SESSION` is copied to `DC_SESSION` when `DC_SESSION` is not set
- everything else runs `dactyl-core` with the same arguments
- `HC_SOCKET` is not mapped: it could name herdr-core's socket

## what else is here

- `rex-open`: `dactyl open` by one name, for `BROWSER`. it is on the `PATH` of a terminal when the window started dactyl-core

## use it

1. build dactyl-core and put it on `PATH` as `dactyl-core` or at `~/.local/bin/dactyl-core`, or export `DACTYL_CORE=/path/to/dactyl-core`
2. start herdr-app with this folder as the only place it looks:

```sh
HERDR_CORE_DIRS=/path/to/dactyl/compat/herdr-app HERDR_APP_NO_UPDATE=1 herdr-app
```

- `HERDR_APP_NO_UPDATE=1` stops the app from running `hc update` after an app update. without it the call reaches dactyl-core, which looks for a dactyl-core release with herdr-app's version number
- do not use the `core` key in the app's `settings.json` alone: if that binary fails the version check the app falls back to its normal search and finds the real `hc`
  - the core switch mod (`clients/linux/mods/dactyl-core-switch`) does set `core`, and only after this shim answered `--version`
- the app's agent guide tells agents to run `hc` with `$HC_TERMINAL_ID`. inside a dactyl-core terminal that variable is set to the dactyl terminal's address, and the app puts this folder on its `PATH`, so `hc` there is the shim
  - terminals get the `PATH` dactyl-core was started with. when the window started it, `hc` and `rex-open` are found there. when it was already running, they are not

## what was checked

- 2026-12-18, against an isolated dactyl-core: `hc --version` prints `hc 0.1.23`; `HC_SESSION=e2e hc ls` and `hc server status` reach the `e2e` session; `hc update --json --version 0.1.24` is refused with exit 1 (a build from before dactyl-core had a release host)
- 2026-12-18, herdr-app 0.1.21 started by `clients/linux/setup/run-dactyl.sh` with this folder in `HERDR_CORE_DIRS`: its core child was `dactyl-core connect`, `herdr-app status` had no errors, and spaces, tabs and splits could be made
- not checked: `hc` run inside a dactyl-core terminal, and an app update with the shim in place

## the smallest change in herdr-app instead

accept `dcore ` as well as `hc ` in the version check in `src/core_bin.rs`, and look for `dactyl-core` and `dcore` in `names()`. a dactyl client fork would then need no shim.
