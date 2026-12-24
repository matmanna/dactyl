# bench

_the same workload against three terminal-multiplexer servers for coding agents_

a python 3 stdlib script that starts a throwaway server per run for dactyl-core, herdr-core and rex (superlogical's multiplexer), drives each through its own cli, and prints medians with min and max. written to compare dactyl-core with its upstream and with rex.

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
- `--only dactyl|herdr|rex`: one tool, repeat for more
- `--main-dcore PATH`: a second dcore, measured as `dactyl-main`
- `--rex-bin PATH`: rex binary. otherwise `$REX_BIN`, then `~/.local/opt/rex/1.0.1/rex` if it exists, then `rex` on `PATH`
- `--out FILE`: json path (default `bench/results/<time>.json`, git-ignored)
- `--runs N`: override the run count
- needs `dcore` and `hc` on `PATH`. rex does not have to be on `PATH`: `REX_BIN=/path/to/rex bench/run.sh --quick`
- temp dirs live under `/tmp/dbench-<uid>/` and are removed at the end

## windows

- `bench/windows.py --out FILE` starts each desktop window on a virtual display (Xvfb) and measures it
  - time from start until 10% of the display shows the color its terminal prints, checked about every 20 ms
  - memory: proportional set size of the window's processes, without its server, 3 s later
  - cpu of the same processes over 3 s with one idle terminal
- each window is opened once untimed, then once per round with the others
- dactyl and herdr run the same herdr-app; dactyl adds this repo's layout, theme and mods
- rexia and [rex-rune](https://github.com/shuv1337/rex-rune) are unofficial linux windows for the rex server, each by its own developer. both use the same rex server, so they appear here and not in the server table
- dactyl's telemetry is off, and herdr-app's telemetry and updates are off
- needs `Xvfb`, `xwd` and a vulkan driver that draws to a plain X server; `VK_DRIVER_FILES` picks one. `--shots DIR` saves a screenshot of each window and needs `import`

## blocks

- `bench/blocks.py` times one lua block, `compat/rex-lua/examples/tasks.lua`, with 4,000 made-up tasks in a 120x40 pseudo-terminal
  - each sample runs from the key being written to the terminal until the whole redraw has been read back
  - a redraw ends at the end of its synchronized output, or, on a runtime without it, once every row of a full repaint is in. nothing waits on a timer
  - 3 runs of 300 samples per action after 30 thrown away. the table holds the median of each run's median and p95
  - "background update" is a method call over the block's socket, standing in for the timer, which is off
  - first draw is from start until the first whole redraw, over 10 starts. memory is the proportional set size of the block's processes
- needs `luajit` or lua 5.1. no dactyl-core is started: a stand-in answers the one question the block host asks it
- `python3 bench/blocks.py`: about a minute
- `--frame`: the same board drawn with `frame:print` and `frame:list` (`bench/tasks_frame.lua`)
- `--all-rows`: the block hands over all 4,000 rows on each draw, as a block without the virtual list does
- `--runtime DIR`: measure another copy of `compat/rex-lua`, such as an older checkout
- `DACTYL_LUA_BIN=lua5.1`: another interpreter
- not measured: the time the terminal takes to put the bytes on the screen

## pull requests

- a pull request that changes the server, the linux client, `compat/`, `app.lock` or the suite gets one comment, updated on every push
- it shows this change against main, both measured on the same runner in the same job
- herdr, rex, rexia and rex-rune are not measured on pull requests. their columns come from the last successful weekly or manual run on main, with its date
  - run the workflow by hand after changing one of their pinned versions
  - that run is on another runner and is full by default, so read those columns as context
- a change is marked better or worse when the median moved over 20% and the runs do not overlap. nothing blocks a merge
- `bench.yml` runs the pull request's code with a read-only token. `bench-comment.yml` runs main's `bench/compare.py` on the resulting numbers and posts the comment
- `python3 bench/test_compare.py` tests the comparison

## ci

- `.github/workflows/bench.yml` runs the suite on a github-hosted `ubuntu-latest` runner
- triggers: manual (`mode` input, quick or full, default full), weekly on monday 05:17 utc (full), a push to main that changes `bench/**`, `core/**` or the workflow (quick, dactyl only), and pull requests into `main` or with the `bench` label (quick, dactyl only, 5 runs when the server changed)
- binaries
  - dcore: built from `core/` with `cargo build --locked --release -p dactyl-core` (rust 1.95.0, zig 0.16.0), cached by the git tree of `core/`
  - herdr-app: the version in `services/install/app.lock`; rexia 0.12.0 and rex-rune 0.23.1 from their github releases, sha256 checked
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

## lua scripts

`lua/` measures how fast lua runs: 19 programs of our own, written for lua 5.1, under luajit, lua 5.1, `dactyl-lua`, rex 1.0.1 and rex 1.1.0-preview.4 (`rex do`).

- `bench/lua/run.sh`: 5 runs of each program under every runtime found, turns taken. a few minutes, most of it rex
- `bench/lua/run.sh --quick`: one round of each, checks the answers only, no timing. rex is left out unless named. `tools/check.sh` runs this
- `--only luajit|lua5.1|dactyl|rex|rex-preview` (repeat for more), `--runs N`, `--out FILE` (json), `--no-calls`
- `--rex-bin PATH` and `--rex-preview-bin PATH`, else `~/.local/opt/rex/<version>/rex`. a missing one is skipped
- `--before PATH`: an older `dactyl-lua`, measured beside this one. get one with `git archive <commit> compat/rex-lua | tar -x -C <folder>`
- each program in `lua/programs/` times a fixed number of rounds and prints the seconds and a checksum. a wrong checksum stops the run
- times in the table are wall clock of the whole command, so they include starting the runtime. the json also has the time each program measured inside itself
- `lua/calls.lua`: the cost of calls from a script to the host and to dactyl-core, and events handled per second. dactyl only
- memory is the peak resident size of the processes one script run adds, summed. the rex server itself is not counted
- every core and server is started in a temp folder and stopped at the end. set `TMPDIR` to a short path if the socket path gets too long
