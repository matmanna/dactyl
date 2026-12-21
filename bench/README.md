# bench

_the same workload against three terminal-multiplexer servers for coding agents_

a python 3 stdlib script that starts a throwaway server per run for dactyl-core, herdr-core and rex (superlogical's multiplexer, the server rex-rune attaches to), drives each through its own cli, and prints medians with min and max. written to compare dactyl-core with its upstream and with rex.

## what it does

- starts a fresh server per run in a temp dir, with its own config, state, data and runtime folders
  - environment is rebuilt from scratch, so `DC_*` and `HC_*` marks from a surrounding terminal never leak in
  - a custom `XDG_RUNTIME_DIR` keeps dcore and hc off systemd user units
  - rex gets `REX_RUNTIME_DIR` set to the same temp dir and `REX_AUTOSTART=0`, so a stray rex call never starts a server
  - checks the server pid carries the temp runtime dir and that the server starts empty before any terminal is created
- stops only what it started: `server stop`, then a sweep of pids whose environment carries that run's runtime dir
  - the sweep also runs on exit and on ctrl-c
- writes json plus a markdown table

## run it

- `bench/run.sh --quick`: 3 runs per tool, 20 mb output test, 3 s cpu window. about 55 s per tool
- `bench/run.sh`: 5 runs per tool, 100 mb output test, 8 s cpu window
- `--only dactyl|herdr|rex`: one tool (`rex-rune` is accepted as an alias for `rex`)
- `--rex-bin PATH`: rex binary. otherwise `$REX_BIN`, then `~/.local/opt/rex/1.0.1/rex` if it exists, then `rex` on `PATH`
- `--out FILE`: json path (default `bench/results/<time>.json`, git-ignored)
- `--runs N`: override the run count
- needs `dcore` and `hc` on `PATH`. rex does not have to be on `PATH`: `REX_BIN=/path/to/rex bench/run.sh --quick`
- temp dirs live under `/tmp/dbench-<uid>/` and are removed at the end

## ci

- `.github/workflows/bench.yml` runs the suite on a github-hosted `ubuntu-latest` runner
- triggers: manual (`mode` input, quick or full, default full), weekly on monday 05:17 utc (full), and a push to main that changes `bench/**`, `core/**` or the workflow (quick)
- binaries
  - dcore: built from `core/` with `cargo build --locked --release -p dactyl-core` (rust 1.95.0, zig 0.16.0), cached by the content of `core/`
  - hc: herdr-core 0.1.23 from `releases.herdr.dev`, sha256 checked
  - rex: 1.0.1 from `blob.superlogical.com`, sha256 checked, passed with `--rex-bin`
- the run summary lists the runner image, cpu, kernel and each binary's version above the table
- the artifact `bench-results` holds `latest.json` and `latest.md`; nothing is committed
- the ci dcore is a gnu release build like `scripts/install-local.sh` makes; the hc download is a static musl build

## what is measured

each run is one fresh server, in this order. times are wall clock from the script, so every number from dactyl and herdr includes one cli process start.

- server cold start: `server start` until the first successful `ls`
- cli call floor: median of 15 `ls` calls on the idle server. subtract it from the cli-driven numbers to see server time
- create 1, 10, 50 terminals: sequential `run --bg` calls until the last one shows any screen text. cumulative, so the 50 figure includes the first 10
- output: a terminal runs `yes 0123456789abcdef | head -c N` and the clock stops when `wait` reports it ended. the table header gives the native pipe time for the same command as a floor
- input round trip: `send <t> 'echo RT$((n+1))'` until a `read` shows the result. `send` is the agent-facing call and waits a short quiet period by design, so most of the figure is that delay
- capture: `read` of the screen, then `read --lines 100000`, on a terminal that printed `seq 1 500000`. the bytes returned are reported because the server caps what it returns
- attach: `attach` on a pty, answering the terminal queries it sends, until the last printed line is on screen
- memory: `VmRSS` from `/proc/<pid>/status`, summed over the core and its holder process (the holder owns the terminals). shells and their children are not counted. taken idle, at 10 terminals, at 50 and after the output test
- cpu: utime plus stime of the same pids from `/proc/<pid>/stat` over a fixed window at 50 idle terminals, as percent of one core
- restart: with 50 terminals, `server restart`, then time until `ls` answers. survived is 1 when the live count is unchanged and a shell variable set before the restart is still set in the same shell pid

## adapters

same interface for each: start, stop, server pids, list, create, send, capture, wait until finished, restart, attach.

- dactyl: `dcore`, session `bench`. ran all of the above
- herdr: `hc`, session `bench`. ran all of the above
- rex: rex 1.0.1 for linux (one binary is server and cli), `--rex-bin` or `REX_BIN`
  - commands used: `server start`, `server status --json` (pid), `server stop`, `new --json --shell=none -- /bin/bash` (first terminal, creates the session), `run --json -s SESSION --shell=none -- COMMAND` (later terminals, one window each), `block ls -s SESSION --json` (list), `send -b BLOCK 'TEXT\r'`, `capture -b BLOCK`, `wait BLOCK --json --for 60s`
  - terminals that run a command are started with `--keep-open` so `wait` can still report their exit
  - the rex server caps one server at 64 windows by default (`--max-windows`); the suite stays under it (about 53)
  - no attach: `rex --help` lists no attach command and a bare `rex` prints help, so the attach row stays empty
  - no line limit on capture: `capture` always returns screen plus scrollback, so the screen-only and history rows run the same command
  - restart: rex has no `server restart`. the adapter runs `server stop` then `server start`. the new server restores the session and its terminals from disk (the terminal count is the same afterwards) but starts each program again. the shell variable and shell pid set before are gone, so `survived` is 0 by this suite's definition. dactyl and herdr keep the terminals alive in a holder process, so their restart keeps the programs
  - `send` is one call here (text plus `\r`) and returns without waiting, so the input round trip is mostly polling `capture`

## notes on each tool

- dactyl and herdr: adapters ran every row
- rex: every row except attach

## what skews the comparison

- binaries: dcore is 24.5 MB dynamically linked, hc is 8.6 MB static-pie, rex is 52.6 MB (a Go binary with Tailscale built in, dynamically linked). the build flags of any of them are not known to the script
- cli start cost differs: dcore and hc are small rust binaries (about 1.3 to 1.8 ms per `ls`), rex is a Go binary that opens a websocket to its server per call (about 20 ms per `ls`). every cli-driven rex row carries that floor, so create, capture and round trip rows mostly measure it
- rex holds terminal children inside its single server process, with no separate holder, so its rss is one process. dcore and hc rss is core plus holder. shells and their children are not counted for any of them
- rex capture returned about 656 KB for `seq 1 500000` (about 100000 lines); dcore and hc return 207 KB. the three caps differ, so the capture byte counts are not the same amount of history
- rex `send` does not add a quiet-period wait; dcore and hc `send` waits by design, which is most of their 460 ms round trip
- both throwaway configs set `history_mb = 50` so the scrollback tests have something to read. the default is 5
- dactyl-core is a fork of herdr-core 0.1.23 at the same protocol version, so most rows measure the same code. differences come from build, link type and the fork's changes
- the machine is a normal desktop with other work running, so treat differences under about 20 percent as noise
- numbers come from the cli, not from the socket api. a client that holds a connection open would see lower latencies
