# results: parts of dactyl-core in blood

_three hot pieces of `core/crates/dactyl-core` (rust), and a small server made from them, 2026-12-25_

same laptop as [the first round](../RESULTS.md): AMD Ryzen 7 7840HS, linux 7.2.9. blood 0.0.22, rustc 1.99.0, dactyl-core 0.1.23. the numbers are also in [results.json](results.json).

nothing under `core/` was changed or removed.

short version:

- piece by piece, rust and blood are close. each side wins some, and two of the gaps come from a line or two of code that rust can change too
- the small server answers faster and uses less processor time than the real one, but it does much less and has one process where the real one has two. that is a comparison of designs
- every comparison came out the same on both sides. what was not compared is listed under checks

## the pieces

| piece | rust it stands in for | lines of rust | lines of blood |
| --- | --- | --- | --- |
| framing and the per-connection output queue | `wire.rs`: headers, streams, credit, pausing, repaint limits | 191 | 234 |
| what a viewer may see and answer | `relay.rs`, `relay/graphics.rs`: finds queries in the output, decides who answers, holds image queries | 459 | 457 |
| when typed messages may go in | `input.rs`: the gate that tracks drafts, pastes and quiet time | 245 | 244 |

- lines are counted without blanks and comments. 895 of the 58,184 lines under `core/`, 1.5%. the first round covered 169 other lines
- the rust side is the original functions, copied unchanged out of `core/` by `build.sh` and compiled with the release profile's settings (`opt-level=3`, one codegen unit, fat lto, stripped). two functions that save a gate to disk are left out on both sides
- the relay asks the terminal emulator two questions. in this test both sides get the same small stand-in for it (`rust/ghostty_stub.rs`, `src/screen_stub.blood`)
- blood is built with `--opt 3 --lto full`

### times

ms for the whole program, median, then lowest and highest of 9 rounds:

| | rust | rust, changed | blood, no hint | blood |
| --- | --- | --- | --- | --- |
| framing, bulk output | 809 (795 to 850) | 86 (82 to 97) |  | 85 (74 to 91) |
| framing, tiny frames | 93 (90 to 100) | 87 (81 to 95) |  | 58 (55 to 72) |
| relay, build log | 403 (399 to 410) | 218 (215 to 223) | 958 (950 to 964) | 355 (340 to 366) |
| relay, full-screen repaint | 1003 (988 to 1041) | 888 (873 to 913) | 1171 (1156 to 1196) | 714 (693 to 717) |
| relay, images | 353 (338 to 363) | 229 (226 to 240) | 957 (928 to 1022) | 374 (364 to 380) |
| gate, typing | 476 (460 to 502) |  |  | 507 (490 to 535) |

- `rust`: the code as it is in `core/`
- `rust, changed`: one small edit, see below. not in dactyl-core
- `blood, no hint`: the blood code without its one `@inline(always)`
- 1-minute load average: 3.91 before, 2.96 after. other work was running on the machine

reading it:

- framing, bulk: `next_frame` in `wire.rs` takes bytes out of its queue with `drain(..n).collect()`, which copies one byte at a time. copying the queue's two slices makes the rust 9 times faster (`rust/slices.py` is the edit). after that, rust and blood are a tie
- framing, tiny frames: blood is ahead, 59 ms to 87 for the changed rust. i did not look into why
- relay: one hint decides it. `push` in `relay/graphics.rs` runs once per byte. with `#[inline(always)]` there, rust wins the build log and the images; blood wins the full-screen repaint. without the hint, blood is slower than the unchanged rust on all of them
- gate: rust is a little faster
- the two rust edits look worth trying in `core/`. they were measured only in these small programs, not in dactyl-core

## the server

`bin/dcb-core SOCKET` is one blood process that speaks part of the dactyl-core protocol on a unix socket: json lines, or frames after `hello`. it uses the three pieces above and the same ghostty library as dactyl-core, linked through 268 lines of c (`server/src/ghostty.c`). the rest is 1,624 lines of blood.

methods: `hello`, `server.status`, `server.stop`, `terminal.run`, `list`, `get`, `read`, `attach`, `send`, `keys`, `wait`, `kill`, `rm`. on an attached channel: typing, automatic answers, credit, resize, focus, colors, close.

left out:

- the separate holder process. in dactyl-core it owns the terminals, so they survive a restart or a crash of the core. here they end with the server
- saving anything to disk, finished terminals included, and pruning old ones
- `events.subscribe`, agent status (OSC 7501), notes to parent agents, templates, `keep` and resume
- the `foreground` field: dactyl-core looks up what runs in front in each terminal twice a second
- machines, network, files, exec, put, docs
- `wait` for output or children, `read` with a format, and the scrolling read of full-screen programs (`stitch.rs`)
- `label`, `interrupt`, `terminal.write`, `terminal.resize`, theme calls, size control and resize notices
- windows and macos

unsupported methods answer `unknown_method`. the list of `features` in `hello` is shorter too, so clients can tell.

### times

a new pair of servers each round, taking turns, scratch homes. 9 rounds, median, then lowest and highest. 1-minute load average: 1.35 before, 1.68 after

| | dactyl-core (rust) | dcb-core (blood) |
| --- | --- | --- |
| start to first answer, ms | 3.4 (2.6 to 5.0) | 1.3 (1.2 to 1.9) |
| `terminal.get`, us | 17.5 (16.5 to 19.3) | 10.4 (10.2 to 12.1) |
| `terminal.run` of `true`, waited for, ms | 2.87 (2.65 to 3.15) | 0.66 (0.62 to 0.74) |
| attach to first screen, ms | 0.15 (0.12 to 0.20) | 0.06 (0.06 to 0.10) |
| key press to echo, us | 46 (44 to 49) | 23 (22 to 24) |
| watched output, mb/s | 81.1 (76.1 to 84.7) | 96.0 (90.6 to 98.4) |
| watched output, cpu ms per mb | 20.4 (19.1 to 21.8) | 9.5 (9.1 to 10.4) |
| unwatched output, mb/s | 89.5 (69.4 to 96.1) | 101.0 (93.9 to 104.1) |
| unwatched output, cpu ms per mb | 15.0 (14.5 to 18.2) | 9.5 (9.1 to 10.0) |
| memory with 20 terminals, mb | 9.4 (9.4 to 9.4) | 5.1 (5.0 to 5.2) |
| idle cpu with 20 terminals, ms per minute | 153 (144 to 190) | 0 (0 to 0) |
| processes | 2 | 1 |

- output is 22.0 mb of short coloured lines at 100x30. "watched" has one attached client, which checks that every byte arrived
- processor time is the server's, plus the holder's for the real one
- memory is pss. libraries are the same, the binaries are not: 25.3 mb and 2.6 mb, for very different amounts of program

reading it:

- this is not rust against blood. the real core passes every byte through a second process, keeps records on disk and tells subscribers about changes. i did not measure how much each of those costs; my guess is that the second process is most of the difference in key press, output and `run`
- the pieces above show what the language alone changes: little
- the idle row is mostly the foreground lookup, which the blood server does not do. with `DC_FOREGROUND_MS=600000` the real core falls from 150 to 9 ms per minute (one run each)
- a person would not notice the 0.02 ms on a key press

## checks

all of these passed with the binaries that were timed.

- `./check.sh`: generated input, damaged input included, 40 seeds a piece. rust and blood printed the same bytes for framing (673 mb compared), relay (19 mb) and gate (18 mb)
- `python3 server/check.py 40`: the same requests to dactyl-core 0.1.23 and to the blood server, 61 scenarios, 61 the same
  - replies compared as text, key order included. pids, times and `foreground` are taken out first
  - attached streams compared byte for byte from the first paint to the close: history, resize, focus, color and image queries, half-finished sequences, two viewers, 40 files of generated terminal output (half of them damaged)
  - 900 damaged requests: same ids and error codes. the wording for broken json is shorter in blood and was not compared
- `python3 server/clients.py`: unmodified clients on both servers, same output. 18 `dcore` commands, `dcore attach` in a pty with typing and detach, and the python client from `compat/rex-lua`
- `python3 server/fuzz.py 4000`: 4,000 connections of damaged frames to each server. both kept answering

differences found on the way and fixed in blood: echoing an id with escapes in it, a key that ends the program, and lines that are not utf-8.

one place where blood is stricter: subtracting past zero stops a blood program, and wraps in a rust release build. the framing code does that on some damaged input, so the port says `wrapping_sub` there.

## run it

- `BLOOD=/path/to/blood GHOSTTY_LIB=/folder/with/libghostty-vt.a ./build.sh`, or `./build.sh relay` for one piece. needs clang and rustc
- `./check.sh`, `python3 server/check.py 40`, `python3 server/clients.py`, `python3 server/fuzz.py 4000`
- `python3 bench.py 9`, `python3 server/bench.py 9`
- the server scripts start `~/.local/bin/dactyl-core` (or `$DACTYL_CORE_BIN`) in a scratch home under `$TMPDIR`, which has to be a short path
