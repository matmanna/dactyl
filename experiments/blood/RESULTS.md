# results

_what the blood rewrite measured, 2026-12-24_

everything below was measured on one laptop in one sitting: AMD Ryzen 7 7840HS (16 threads), linux 7.2.9, performance governor. blood 0.0.22, rustc 1.99.0, python 3.14.7, luajit 2.1, dactyl-core 0.1.23. the same numbers are in [results.json](results.json).

no rust was removed from dactyl. the blood code here stands in for 169 of the 58,184 lines of rust under `core/` (0.3%), as standalone programs. the lua host port replaces a python file, and covers part of it.

## how it was measured

- whole-command wall clock, tools taking turns, median of the rounds (5 for the lua table, 7 for the rust pieces)
- 1-minute load average: 0.68 before and 2.09 after the lua run, 1.05 before and 1.53 after the pieces run
- every dactyl host talked to a throwaway dactyl-core 0.1.23 (the installed release build) in a scratch home
- lua table: `python3 experiments/blood/bench/bench.py --runs 5 --out out.json`
- rust pieces: `python3 experiments/blood/pieces/bench.py --rounds 7 --out out.json`, with the environment pointed at a throwaway dactyl-core

what each column includes:

- `luajit`, `lua5.1`: the bare interpreter, no host
- `dactyl-python`: `python3 compat/rex-lua/dactyl-lua do`. two processes (python, luajit). sets limits on the lua child (rlimits, no-new-privs, call counters)
- `dactyl-blood`: `bin/dactyl-lua-blood do`. two processes (blood host, luajit), same pipe protocol, same `rex.lua`. sets none of those limits
- `dactyl-blood-embed`: `bin/dactyl-lua-blood-embed do`. one process, luajit loaded through ffi. sets none of those limits and has no process boundary between the script and the host
- `rex-1.0.1`, `rex-1.1.0-preview.4`: `rex do` against its own already-running server, as `bench/lua/bench.py` runs it

## lua host: whole command

| ms, whole command | luajit | lua5.1 | dactyl-python | dactyl-blood | dactyl-blood-embed | rex-1.0.1 | rex-1.1.0-preview.4 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| empty script | 1.0 | 1.0 | 25.8 | 3.9 | 3.2 | 17.1 | 12.5 |
| arithmetic | 28 | 209 | 55 | 31 | 30 | 1368 | 262 |
| block logic | 88 | 183 | 114 | 92 | 92 | 492 | 195 |
| closures | 80 | 188 | 105 | 86 | 84 | 401 | 187 |
| config load | 46 | 180 | 65 | 44 | 42 | 479 | 168 |
| coroutines | 101 | 205 | 131 | 109 | 150 | 1332 | 463 |
| errors | 348 | 196 | 389 | 356 | 354 | 3687 | 266 |
| function calls | 14 | 187 | 39 | 17 | 16 | 970 | 282 |
| json | 80 | 205 | 89 | 69 | 70 | 110 | 52 |
| metamethods | 25 | 174 | 50 | 28 | 27 | 913 | 256 |
| method calls | 7 | 194 | 32 | 11 | 10 | 924 | 260 |
| number lists | 211 | 189 | 236 | 213 | 218 | 373 | 151 |
| small tables | 25 | 198 | 48 | 28 | 26 | 636 | 169 |
| sorting | 112 | 192 | 137 | 116 | 115 | 524 | 239 |
| string building | 55 | 194 | 60 | 39 | 37 | 391 | 128 |
| string patterns | 113 | 178 | 140 | 114 | 113 | 1148 | 115 |
| table fields | 11 | 185 | 36 | 14 | 13 | 741 | 176 |
| table loops | 17 | 170 | 41 | 20 | 19 | 929 | 118 |
| varargs | 68 | 190 | 92 | 72 | 47 | 798 | 299 |
| word count | 95 | 198 | 118 | 99 | 98 | 732 | 333 |
| all 19 | 1527 | 3615 | 1977 | 1556 | 1561 | 16948 | 4118 |
| peak memory, mb | 2.9 | 2.9 | 17.6 | 8.2 | 4.4 | 47.9 | 37.3 |

reading it:

- the host only matters at start and at each call. the programs themselves run in the same luajit under all three dactyl hosts, so the 421 ms that `dactyl-blood` saves over `dactyl-python` across the 19 programs is about 22 ms of start-up saved 19 times
- empty script: 25.8 ms (python) -> 3.9 ms (blood, luajit child) -> 3.2 ms (blood, luajit inside). luajit alone is 1.0 ms
- the two blood designs tie on the 19 programs (1556 and 1561 ms). the embedded one is faster to start and uses less memory
- the embedded host is slower than both other hosts on `coroutines` (150 ms against 109 and 131). it wraps `coroutine.resume` and `coroutine.wrap` so that a rex call made inside a script's coroutine can reach the host
- `varargs` is faster embedded (47 ms against 72). i did not find out why
- `json` and `string building` take less time under all three dactyl hosts than under bare luajit once start-up is subtracted (python: 89 - 26 = 63 ms against 80). i did not look into why, and it is not something blood did
- peak memory is the resident memory of the processes one run adds while the script sleeps, as `bench.py` measures it

headline design: `dactyl-blood-embed` for start-up, memory and calls; it loses on coroutine-heavy scripts and has no limits or isolation. `dactyl-blood` is the like-for-like comparison with the python host (same process layout and protocol).

## lua host: calls from a script

one run of `bench/calls.lua` per host per round, 5 rounds, median.

|  | dactyl-python | dactyl-blood | dactyl-blood-embed |
| --- | --- | --- | --- |
| call answered by the host (rex.fs.stat), us | 15.4 | 15.2 | 9.0 |
| one request to dactyl-core (server.status), us | 53.8 | 30.5 | 25.5 |
| terminal.list, us | 53.7 | 35.8 | 31.5 |
| a block's title, us | 75.7 | 53.6 | 45.5 |
| events handled per second | 51413 | 68466 | 115797 |

- a call the host answers itself costs the same in python and blood when lua is a child process (15.4 and 15.2 us): the pipe round trip is the cost, not the host
- calls that go on to dactyl-core are 29% to 43% faster from the blood host with a luajit child
- this is not `bench/lua/calls.lua` unchanged. two differences:
  - `rex.session.new_window` and `rex.session.view` are left out, because the blood host has neither. the terminal is made with `terminal.run`
  - the script reads the clock with `clock_gettime` through luajit's ffi (`DACTYL_LUA_NATIVE=1`) where the original runs `date` through `rex.exec`. on these hosts `rex.exec` can take 0.2 s for a command that finishes at once (see "what went wrong"), and that wait lands inside the original's timings
- rex has no column here, as in `bench/lua`: the script calls dactyl-core methods

## rust pieces

rust built with `rustc --edition 2024 -C opt-level=3 -C lto=fat -C codegen-units=1 -C strip=symbols` (the settings of `core/Cargo.toml`'s release profile). blood built with `blood build --opt 3 --lto full`.

| | rust | blood |
| --- | --- | --- |
| stitch: 4,920 pages of 50 rows, merged once, ms | 190.2 | 155.5 |
| stitch: the same, merged 10 times in one run, ms | 1505.3 | 1048.9 |
| stitch: peak memory, mb | 72.4 | 84.0 |
| stitch: one page, nothing to merge, ms | 0.58 | 0.47 |
| get one terminal as json (`dcore get T --json` against `dcget get T`), ms | 1.32 | 0.50 |
| for scale: `/usr/bin/true`, ms | 0.35 | |

- stitch is the row-matching code of `core/crates/dactyl-core/src/stitch.rs` (`identities`, `similar`, `alignment`, `merge_up`, `bridge`, `text`): 145 lines of rust, 198 of blood. the rust side is those lines copied unchanged by `pieces/build.sh` into a file with a small driver; it is not the dactyl-core binary
- both programs print the same bytes for the same pages (`pieces/check.sh`, three sizes, up to 14,015 output lines). the pages cover plain scrolling, a scrollbar, a pinned header with a changing status row, blank stretches taller than the screen, and many repeated rows
- blood is 1.4x faster on the merge-10-times row and uses 16% more memory
- two things help blood here that are not about the language core: rust's `HashMap` uses a keyed hash by default and blood's `Map` does not; and the rust side was not tuned at all
- blood built with default flags (`blood build`) ran the merge-10-times row in 1208.3 ms against rust's 1530.4 ms in a separate 7-round run
- my first blood port (default flags) was 2.2x slower than rust (3382.0 ms against 1510.2 ms): it cloned every history row for each page where rust's `splice` moves them. moving the rows fixed it. the language made the slow version the easy one to write
- blood release builds keep integer overflow checks; this rust build does not
- get: `dcget` does one thing. `dcore` is a 25 MB binary that parses its arguments with clap, resolves paths and can start the core if it is not running. the 0.8 ms gap is mostly that start-up work, which the blood program does not do. the two print the same json for the same terminal apart from fields that change between calls (`idle_ms`, `foreground`)
- rust lines with a blood equivalent: 145 (stitch) + 24 (`client::call`, the `get` command, `caller`) = 169 of 58,184 non-blank, non-comment lines under `core/`

## size, build time, lines

| binary | bytes |
| --- | --- |
| `dactyl-lua-blood` | 675,736 |
| `dactyl-lua-blood-embed` (links libluajit) | 678,360 |
| `stitch-blood` | 174,504 |
| `stitch-rust` | 341,232 |
| `dcget` (blood) | 167,256 |
| blood hello world | 101,528 |
| `dactyl-core` 0.1.23 (rust, all of it) | 25,308,792 |

| build | seconds |
| --- | --- |
| blood, lua host, from nothing (store and cache removed), median of 3 | 2.64 |
| blood, lua host, one function changed | 0.62 |
| blood, lua host, nothing changed | 0.01 |
| blood, stitch, `--opt 3 --lto full`, store removed | 1.84 |
| rustc, stitch (one file, no dependencies) | 4.45 |

- blood builds used all 16 threads. `blood build` with no flags is its release mode
- i did not build dactyl-core, so there is no build time for the 58,184 lines of rust
- blood keeps a store in `.blood/` beside the package: 115 MB for the lua host

| lines, non-blank and non-comment | |
| --- | --- |
| `compat/rex-lua/luahost.py` | 2,149 |
| blood host, luajit child (9 files) | 2,150 |
| blood host, luajit inside (same files, other `lua.blood`) | 2,197 |
| stitch functions, rust | 145 |
| stitch functions, blood | 198 |

the blood host is as long as the python file and does less: see the next two sections.

## correctness

- `bench.py --quick`: all 19 benchmark programs print the expected answer under both blood hosts
- `tests/parity.sh`: 3 scripts, 33 printed lines, identical output from the python host and both blood hosts (6 of 6 comparisons). they cover `rex.fs.*`, `rex.exec` and `rex.exec.start` (stdin, timeouts, signals, env, cwd, stream callbacks), timers, block lookup by address and label, 14 block methods, `rex.wait`, `rex.on` with rex-style and raw events
- `compat/rex-lua/tests/api.lua` (109 checks) does not complete on the blood host. it stops at line 19, after `rex.session.new_window` answers "not ported"
- `compat/rex-lua/tests/smoke.sh` was not run: it is written for `dactyl-lua` and its python tests
- stitch and get: see above

## what was not ported

lua host, against `luahost.py`:

- ported: 31 of 33 request kinds (`exec_session` and `report` are missing), every option of `do`, 14 block methods, 2 of 43 `session.*` methods (`list`, `help`)
- not ported: the other 41 `session.*` methods (windows, splits, layers, focus, labels), which is most of what `tests/api.lua` checks, and the layout code behind them (`rexlayout.py`)
- not ported: the limits and settings of `sandbox.py`, plugins and custom block flavors (`plugins.py`), `client.*`, `block.event`, `terminal.ports`, calls to other machines through `dcore connect`
- not ported: the fallbacks for an older dactyl-core. the blood host needs the `terminal_write`, `read_formats` and `screen_control` features
- the embedded host has no cpu watchdog and cannot stop a script that never calls the host

rust:

- nothing of dactyl-core's server, terminals, network or holder. one `dcore` command is ported (`get`, json output only)
- i did not try `pkg/lua`, blood's own lua interpreter: its readme lists no coroutines, `io`, `os` or `loadstring`. `rex.lua` uses `io`, `os` and `loadstring`, and the `coroutines` benchmark needs the first

## what went wrong

compiler and tooling (blood 0.0.22). none of these was a crash or wrong code; each cost time:

- a package cannot load a symlinked source file, so `host-embed/` gets copies made by `build.sh`
- a wrong ffi declaration is not caught: declaring `memcpy`'s destination as a plain `mut [u8]` passes a pointer and a length, shifts the other arguments and segfaults at run time. `@ptr` fixes it
- an entry function cannot list an `extern service` in `needs`, and a non-entry function cannot `provide` a std layer. reading a folder through `std.sys.Fs` would have meant threading `needs` through every caller, so the host calls `getdents64` itself
- passing a slice of a string to a function whose result is stored fails with `view_escapes`; the slice has to be cloned into a typed local first
- `for x in move h.field` is refused on a `mut` parameter; it needs `std.mem.take`
- `test` is a keyword, an unconstrained float literal needs a type, and `Vec.remove` can fail, so it needs a `catch`
- `blood profile` needs `perf`, which this machine does not have, so the slow first stitch port was found by reading the code
- std sources ship compressed; `blood map --sig` and `blood show` are the way to read them

my own mistakes, found by running real scripts:

- the embedded host first lost events: it only read the events socket while waiting for lua, and embedded lua never waits. it now drains the socket before each resume
- relative script paths were resolved from `$PWD`, which is unset under `env -i`. it now reads `/proc/self/cwd`
- the first coroutine relay dropped values passed to `coroutine.resume`

found in the python host while porting (not changed here):

- `rex.exec` of a command that exits at once can take 0.2 s. `wait_proc` polls with a 0.2 s timeout once the pipes have closed and the child has not yet been reaped. the blood host copies that loop and has the same wait
- `bench/lua/calls.lua` reads the clock through `rex.exec`, so its per-call numbers include a share of that wait

## commands

- build: `BLOOD=/path/to/blood ./build.sh` and `BLOOD=/path/to/blood ./pieces/build.sh` in `experiments/blood/`
- answers: `python3 experiments/blood/bench/bench.py --quick`
- lua table: `python3 experiments/blood/bench/bench.py --runs 5 --out out.json`
- parity: `experiments/blood/tests/parity.sh`
- pieces: `experiments/blood/pieces/check.sh`, then `python3 experiments/blood/pieces/bench.py --rounds 7 --out out.json`
- build times: `blood build` in `host/` after removing `host/.blood` and `~/.cache/blood`; again after editing one string; again with no change
