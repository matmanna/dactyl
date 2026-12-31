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
- prints a markdown table and writes a json file with the date, the machine, the settings, the suite's commit, and each tool's version, size and sha256

## run it

- `bench/run.sh --quick`: 3 runs per tool, 20 mb output test, 3 s cpu window. about 55 s per tool
- `bench/run.sh`: 5 runs per tool, 100 mb output test, 8 s cpu window
- `--only dactyl|herdr|rex`: one tool, repeat for more
- `--main-dcore PATH`: a second dcore, measured as `dactyl-main`
- `--rex-bin PATH`: rex binary. otherwise `$REX_BIN`, then `~/.local/opt/rex/1.0.1/rex` if it exists, then `rex` on `PATH`
- `--out FILE`: json path (default `bench/results/<time>-server-full.json`, or `-quick.json`)
- `--runs N`: override the run count. under 5 the file is named quick

## result files

- `windows.py`, `blocks.py`, `browser.py` and `lua/` write the same kind of file: `<time>-windows-full.json`, `-blocks-full.json`, `-browser-full.json`, `-lua-full.json`
- git tracks `bench/results/*-full.json` and ignores the rest, so a quick check does not end up in a commit
- commit the file of a full run on a quiet machine beside any number it is quoted for. `load_before` and `load_after` in it are the machine's load averages
- it holds no host name, user name or paths, except what a tool prints in an error
- needs `dcore` and `hc` on `PATH`. rex does not have to be on `PATH`: `REX_BIN=/path/to/rex bench/run.sh --quick`
- temp dirs live under `/tmp/dbench-<uid>/` and are removed at the end

## windows

- `bench/windows.py` starts each desktop window on a virtual display (Xvfb) and measures it
  - time from start until 10% of the display shows the color its terminal prints, checked about every 20 ms
  - for dactyl, the same again from the start of `run-dactyl.sh`, which is what the app menu entry runs
  - memory: proportional set size of the window's processes, without its server, 3 s later
  - cpu of the same processes over 3 s with one idle terminal
- each window is opened once untimed, then once per round with the others
- dactyl and herdr run the same herdr-app; dactyl adds this repo's layout, theme and mods
- rexia and [rex-rune](https://github.com/shuv1337/rex-rune) are unofficial linux windows for the rex server, each by its own developer. both use the same rex server, so they appear here and not in the server table
- dactyl's telemetry is off, and herdr-app's telemetry and updates are off
- needs `Xvfb`, `xwd` and a vulkan driver that draws to a plain X server; `VK_DRIVER_FILES` picks one. `--shots DIR` saves a screenshot of each window and needs `import`

## launcher

- `bench/launch.py` times `clients/linux/setup/run-dactyl.sh` with a stand-in for the window app, so it needs no display and starts no dactyl-core
  - until the window process starts: on a new home, and with nothing changed since the last launch
  - until the launcher returns. the stand-in answers at once, so this is the launcher's own waiting
- 10 runs of each in a scratch home. `--runs N`, `--base DIR` for the scratch folder
- `--source DIR` measures another checkout; repeat it to compare two, which then take turns

## blocks

- `bench/blocks.py` times one lua block, `compat/rex-lua/examples/tasks.lua`, with 4,000 made-up tasks in a 120x40 pseudo-terminal
  - each sample runs from the key being written to the terminal until the whole redraw has been read back
  - a redraw ends at the end of its synchronized output, or, on a runtime without it, once every row of a full repaint is in. nothing waits on a timer
  - 3 runs of 300 samples per action after 30 thrown away. the table holds the median of each run's median and p95
  - "background update" is a method call over the block's socket, standing in for the timer, which is off
  - first draw is from start until the first whole redraw, over 10 starts. memory is the proportional set size of the block's processes, without the stand-in below
- needs `luajit` or lua 5.1. no dactyl-core is started: a socket held by the script answers the one question the block host asks it. a runtime from before the host used the socket starts a stand-in for `dcore connect`, and that process is left out of its memory
- `python3 bench/blocks.py`: about a minute
- `--frame`: the same board drawn with `frame:print` and `frame:list` (`bench/tasks_frame.lua`)
- `--all-rows`: the block hands over all 4,000 rows on each draw, as a block without the virtual list does
- `--runtime DIR`: measure another copy of `compat/rex-lua`, such as an older checkout
- `DACTYL_LUA_BIN=lua5.1`: another interpreter
- not measured: the time the terminal takes to put the bytes on the screen

### results

ms from a key to the redrawn block, median with p95 in brackets, lower is better. on one computer with luajit 2.1.

| | every row handed over | with the virtual list |
| --- | --- | --- |
| move the selection | 0.9 (2.3) | 0.3 (0.6) |
| mark a task done | 1.1 (2.9) | 0.2 (0.5) |
| type in the filter | 0.8 (2.2) | 0.6 (1.0) |
| clear the filter | 1.1 (2.6) | 0.4 (0.7) |
| group by project | 1.9 (4.0) | 0.5 (1.0) |
| change the sort order | 1.3 (3.2) | 0.4 (0.8) |
| background update | 1.5 (4.3) | 0.3 (0.6) |
| background update, sorted by progress | 3.6 (6.3) | 2.4 (3.0) |
| first draw | 79 | 73 |
| memory | 35 MB | 31 MB |

- one frame at 120 Hz is 8.3 ms
- the first column is `--all-rows`: the block hands every row to the runtime on each draw. of a list over 100 rows only the rows in view are sent on
- the second is `python3 bench/blocks.py`. it builds only the rows in view: `rex.tui.list{ count, row, selected }`, dactyl's own
- a redraw writes only the rows that changed: moving the selection writes about 0.2 KB
- the block keeps its sorted order until a task it sorts by changes, so changing the order does not sort again. the last action sorts all 4,000 tasks on every update
- on lua 5.1 without a jit, the virtual list column is 0.3 to 4.0 ms
- memory includes a small python program that stood in for dactyl-core. a block does not start one now, so its own memory is lower than the table says. the suite has since left it out
- no rex column: rex 1.1.0-preview.4 on the same computer has no `rex.block_type`, and the public docs index listed no page on writing its blocks (read 2026-12-24), so there is no same block to run

## browser

- `bench/browser.py` runs `clients/linux/browser/dactyl-browser` in a pseudo-terminal against the chromium on this computer and pages the script serves
  - first picture: from the start of the program until its first whole picture has been read, with a new profile and again with that profile
  - key and press to picture: a page changes its background on a key or a press. each sample runs from the input being written until the picture it caused has been read. 100 samples after 10 thrown away
  - moving page: a box that moves every frame over three columns of text, watched for 8 s at a time: pictures and bytes per second, and processor time of the browser and its chromium
    - under the pointer: the pointer moves once a second, so every picture is drawn. result files from before 29 december 2026 have only this one, with no pointer
    - nobody touches it: 12 s after the pointer's last move
    - person in another pane: 2 s after the script says that the focus is elsewhere
    - no window: 30 s after the script stops answering, which is also past the work chromium does for itself about a minute after it starts
  - still page: processor time over 8 s, and the proportional set size of `dactyl-browser` and of chromium's processes
- two pane sizes with a cell of 8x18 pixels: 100x30 (an 800x522 page) and 200x60 (a 1600x1062 page)
- the script stands in for the window: it answers what the browser asks and reads every picture, and does not decode or draw one. the window's own cost is not in these numbers
- every start gets its own home, state and runtime folders under `~/.cache`, removed at the end
- needs chrome or chromium (`DACTYL_BROWSER_CHROME=/path` picks one). `python3 bench/browser.py`: about four minutes

## pull requests

- a pull request that changes the server, the linux client, `compat/`, `app.lock` or the suite gets one comment, updated on every push
- it shows this change against main, both measured on the same runner in the same job
- herdr, rex, rexia and rex-rune are not measured on pull requests. their columns come from the last successful weekly or manual run on main, with its date
  - run the workflow by hand after changing one of their pinned versions, or what a row measures
  - that run is on another runner and is full by default, so read those columns as context
- a change is marked better or worse when the median moved over 20% and the runs do not overlap. a row main has and the change does not is listed first. nothing blocks a merge
- `bench.yml` runs the pull request's code with a read-only token. `bench-comment.yml` runs main's `bench/compare.py` on the resulting numbers and posts the comment
- `python3 bench/test_compare.py` tests the comparison, `python3 bench/test_bench.py` the suite

## ci

- `.github/workflows/bench.yml` runs the suite on a github-hosted `ubuntu-latest` runner
- triggers: manual (`mode` input, quick or full, default full), weekly on monday 05:17 utc (full), and adding the `bench` label to a pull request (quick, dactyl only, 5 runs when the server changed)
- binaries
  - dcore: built from `core/` with `cargo build --locked --release -p dactyl-core` (rust 1.95.0, zig 0.16.0), cached by the git tree of `core/`
  - herdr-app: the version in `services/install/app.lock`; rexia 0.12.0 and rex-rune 0.23.1 from their github releases, sha256 checked
  - hc: herdr-core 0.1.23 from `releases.herdr.dev`, sha256 checked
  - rex: 1.0.1 from `blob.superlogical.com`, sha256 checked, passed with `--rex-bin`
- the run summary lists the runner image, cpu, kernel and each binary's version above the table
- the artifact `bench-results` holds `latest.json` and `latest.md`; nothing is committed
- the ci dcore is a gnu release build like `scripts/install-local.sh` makes; the hc download is a static musl build

## what is measured

each run is one fresh server, in this order. times are wall clock from the script and every step goes through the tool's cli, so each includes at least one cli process start. a second table lists how many starts are inside each row.

- server cold start: `server start` until the first successful `ls`
- cli call floor: median of 15 `ls` calls on the idle server. multiply it by the starts in the second table for a rough idea of what is not the server
- create 1, 10, 50 terminals: sequential `run --bg` calls until the last one shows any screen text. one cli start per terminal, plus the calls that look for the text. cumulative, so the 50 figure includes the first 10. when a batch fails, the later ones are not measured
- memory holding history: one more terminal prints `seq 1 20000` and stays open; read 1 s after it is done, before anything captures it
- output: a terminal runs `yes 0123456789abcdef | head -c N` and the clock runs from the create call until `wait` reports it ended. the table header gives the native pipe time for the same command as a floor
- input round trip: `send <t> 'echo RT$((n+1))'` until a `read` shows the result. `send` is the agent-facing call and waits a short quiet period by design, so most of the figure is that delay
- capture: a terminal holding 20 lines and no history, then the one holding 20,000 lines. a row fails unless every line comes back, so each tool returns the same text. the bytes are reported to show it
- attach: `attach` on a pty, answering the terminal queries it sends, until the last printed line is on screen
- memory: `VmRSS` from `/proc/<pid>/status`, summed over the core and its holder process (the holder owns the terminals). shells and their children are not counted. taken idle, at 10 terminals, at 50 and with the history terminal
- cpu: utime plus stime of the same pids from `/proc/<pid>/stat` over a fixed window at 50 idle terminals, as percent of one core
- restart: with 50 terminals, `server restart`, then time until `ls` answers. survived is 1 when the live count is unchanged and a shell variable set before the restart is still set in the same shell pid

## adapters

same interface for each: start, stop, server pids, list, create, send, capture, wait until finished, restart, attach.

- dactyl: `dcore`, session `bench`. ran all of the above
- herdr: `hc`, session `bench`. ran all of the above
- rex: rex 1.0.1 for linux (one binary is server and cli), `--rex-bin` or `REX_BIN`
  - commands used: `server start`, `server status --json` (pid), `server stop`, `new --json --shell=none -- /bin/bash` (first terminal, creates the session), `run --json -s SESSION --shell=none -- COMMAND` (later terminals, one window each), `block ls -s SESSION --json` (list), `send -b BLOCK 'TEXT\r'`, `capture -b BLOCK --trim`, `wait BLOCK --json --for 60s`
  - terminals that run a command are started with `--keep-open` so `wait` can still report their exit
  - the rex server caps one server at 64 windows by default (`--max-windows`); the suite stays under it (about 53)
  - no attach: `rex --help` lists no attach command and a bare `rex` prints help, so the attach row stays empty
  - no line limit on capture: `capture` always returns screen plus scrollback, so there is no screen-only row. the small terminal has nothing but its 20 lines, and both rows ask every tool for all of it
  - restart: rex has no `server restart`. the adapter runs `server stop` then `server start`. the new server restores the session and its terminals from disk (the terminal count is the same afterwards) but starts each program again. the shell variable and shell pid set before are gone, so `survived` is 0 by this suite's definition. dactyl and herdr keep the terminals alive in a holder process, so their restart keeps the programs
  - `send` is one call here (text plus `\r`) and returns without waiting, so the input round trip is mostly polling `capture`

## what skews the comparison

- binaries: dcore is 24.5 MB dynamically linked, hc is 8.6 MB static-pie, rex is 52.6 MB (a Go binary with Tailscale built in, dynamically linked). the build flags of any of them are not known to the script
- cli start cost differs: dcore and hc are small rust binaries (about 1.3 to 1.8 ms per `ls`), rex is a Go binary that opens a websocket to its server per call (about 20 ms per `ls`). every cli-driven rex row carries that floor, so create, capture and round trip rows mostly measure it
- rex holds terminal children inside its single server process, with no separate holder, so its rss is one process. dcore and hc rss is core plus holder. shells and their children are not counted for any of them
- the tools keep different amounts of history: rex about 64 MiB per terminal by its own help, dcore and hc `history_mb`. the history terminal prints 20,000 lines because all three keep that many here
- rex `send` does not add a quiet-period wait; dcore and hc `send` waits by design, which is most of their 460 ms round trip
- dcore and hc run with `history_mb = 50`, ten times their default of 5, which would not hold 20,000 lines. rex runs at its default
- dactyl-core is a fork of herdr-core 0.1.23 at the same protocol version, so most rows measure the same code. differences come from build, link type and the fork's changes
- the machine is a normal desktop with other work running, so treat differences under about 20 percent as noise
- numbers come from the cli, not from the socket api. a client that holds a connection open would see lower latencies

## lua scripts

`lua/` measures how fast lua runs: 19 programs of our own, written for lua 5.1, under luajit, lua 5.1, `dactyl-lua`, rex 1.0.1 and rex 1.1.0-preview.4 (`rex do`).

- `bench/lua/run.sh`: 5 runs of each program under every runtime found, turns taken. a few minutes, most of it rex
- `bench/lua/run.sh --quick`: one round of each, checks the answers only, no timing. rex is left out unless named. `tools/check.sh` runs this
- `--only luajit|lua5.1|dactyl|rex|rex-preview` (repeat for more), `--runs N`, `--out FILE` (json, default in `bench/results/`), `--no-calls`
- `--rex-bin PATH` and `--rex-preview-bin PATH`, else `~/.local/opt/rex/<version>/rex`. a missing one is skipped
- `--before PATH`: an older `dactyl-lua`, measured beside this one. get one with `git archive <commit> compat/rex-lua | tar -x -C <folder>`
- each program in `lua/programs/` times a fixed number of rounds and prints the seconds and a checksum. a wrong checksum stops the run
- times in the table are wall clock of the whole command, so they include starting the runtime. the json also has the time each program measured inside itself
- `lua/calls.lua`: the cost of calls from a script to the host and to dactyl-core, and events handled per second. dactyl only
- memory is the peak resident size of the processes one script run adds, summed. the rex server itself is not counted
  - one row is a script that only sleeps, which is the cost of being started
  - the other is the highest of the 19 programs, read every 2 ms while each runs, in runs of its own. a peak in a program's last 2 ms can be missed. the json has every program
- dactyl runs with an empty runtime folder, so `dactyl-lua` finds no systemd user manager and skips the scope it puts around lua in a login session. its times leave that out, and the json says `login_scope: false`
- every core and server is started in a temp folder and stopped at the end. set `TMPDIR` to a short path if the socket path gets too long

### results

medians of 5 runs on one computer, the runtimes taking turns. ms of wall clock for the whole command, so starting the runtime is counted. lower is better.

| ms, whole command | luajit | lua5.1 | dactyl | rex 1.0.1 | rex 1.1.0-preview.4 |
| --- | --- | --- | --- | --- | --- |
| arithmetic | 28 | 212 | 52 | 1373 | 270 |
| block logic | 90 | 178 | 116 | 507 | 195 |
| closures | 80 | 189 | 107 | 411 | 191 |
| config load | 45 | 177 | 64 | 487 | 167 |
| coroutines | 102 | 200 | 133 | 1347 | 456 |
| errors | 356 | 194 | 394 | 3633 | 274 |
| function calls | 14 | 186 | 38 | 966 | 282 |
| json | 73 | 211 | 91 | 109 | 54 |
| metamethods | 25 | 173 | 50 | 921 | 261 |
| method calls | 8 | 194 | 32 | 956 | 256 |
| number lists | 212 | 191 | 237 | 372 | 154 |
| small tables | 25 | 199 | 49 | 640 | 167 |
| sorting | 112 | 194 | 138 | 534 | 233 |
| string building | 57 | 190 | 64 | 393 | 131 |
| string patterns | 112 | 178 | 140 | 1147 | 117 |
| table fields | 11 | 184 | 37 | 748 | 178 |
| table loops | 17 | 166 | 42 | 933 | 119 |
| varargs | 71 | 191 | 93 | 807 | 302 |
| word count | 96 | 197 | 124 | 723 | 335 |
| all 19, the medians added up | 1533 | 3604 | 2001 | 17007 | 4141 |
| empty script | 1.0 | 1.0 | 25.9 | 17.8 | 12.3 |
| memory of a script that only sleeps, MB | 3 | 3 | 18 | 51 | 38 |

- dactyl is `dactyl-lua do FILE`, which runs the script on luajit. rex is `rex do FILE` against a server that is already running. the luajit and lua5.1 columns are the interpreters alone
- the columns were measured together, in one start of `bench.py`. the last row is a single reading, not a median
- rex 1.1.0-preview.4 is ahead on catching errors, json, lists of numbers, string patterns and an empty script
- the `json` program calls `rex.json` under dactyl and rex, and a small encoder of its own under the plain interpreters
- memory in the last row leaves out the dactyl-core or rex server. the script only sleeps, so the row says nothing about what the 19 programs use
- not measured: scripts in a window

calls from a script, on dactyl only, microseconds per call except the last row:

| one after another | dactyl |
| --- | --- |
| call answered by the host, us | 116 |
| one request to dactyl-core, us | 156 |
| terminal.list, us | 335 |
| rex.session.view, us | 866 |
| a block's title, us | 338 |
| events handled per second | 8095 |
