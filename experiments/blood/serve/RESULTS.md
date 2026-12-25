# results: the rex server bridge in blood

_part of `compat/rex-serve/dactyl-rexd` (python) in blood, 2026-12-24_

same laptop as [the first round](../RESULTS.md): AMD Ryzen 7 7840HS, linux 7.2.9. blood 0.0.22 (default release build), python 3.14.7, dactyl-core 0.1.23. the numbers are also in [results.json](results.json).

## how it was measured

- python side: a copy of the `beta8-fixes` checkout, the fastest python there is so far
- one client program (`rig.py`, `bench.py`) for every server. it does not ask for compression, so all of them send plain messages
- one throwaway dactyl-core in a scratch home. servers take turns, 7 rounds, a new server process each round
- each cell is the median, then the lowest and highest round
- 1-minute load average: 2.02 before, 2.12 between the two tables, 2.63 after. other work was running on the machine

columns:

- `python`: `dactyl-rexd`
- `blood`: `bin/dactyl-rexd-blood`. same layout as python: every line to dactyl-core is its own `dcore connect` process. this is the like-for-like column
- `blood, direct`: the same program with `--direct SOCKET`. it opens dactyl-core's socket itself and skips `dcore connect`, and with it the access rules that `dcore connect` applies. the python server has no such option, so this is a different design and not a language comparison
- `no bridge`: the python client on dactyl-core's socket, for scale. there is no `dcore` command that does this job

## the server

| | python | blood | blood, direct | no bridge |
| --- | --- | --- | --- | --- |
| start to first answered request, ms | 63.2 (58.9 to 64.4) | 5.2 (4.2 to 6.3) | 1.8 (1.8 to 2.6) | |
| attach to first screen, ms | 2.76 (2.56 to 3.39) | 2.27 (2.18 to 2.34) | 0.68 (0.66 to 0.72) | 0.51 (0.38 to 1.03) |
| first key press to echo, ms | 2.74 (2.61 to 4.02) | 2.57 (2.11 to 3.24) | 0.77 (0.63 to 1.12) | |
| later key presses to echo, ms | 0.44 (0.39 to 0.53) | 0.34 (0.32 to 0.35) | 0.31 (0.29 to 0.38) | |
| output of a busy terminal, mb/s | 63.0 (61.1 to 67.6) | 65.9 (64.6 to 67.7) | 69.4 (67.8 to 72.2) | 53.6 (52.2 to 54.7) |
| cpu per mb relayed, the server, ms | 9.4 (8.4 to 9.8) | 3.8 (3.7 to 3.9) | 4.1 (4.0 to 4.3) | |
| cpu per mb relayed, with its `dcore` children, ms | 12.9 (11.6 to 13.5) | 7.0 (6.9 to 7.2) | 4.1 (4.0 to 4.3) | |
| resident memory, 1 attached client, mb | 32.3 (32.2 to 32.3) | 5.0 (5.0 to 5.0) | 5.0 (4.9 to 5.0) | |
| resident memory, 20 attached clients, mb | 34.9 (34.8 to 34.9) | 5.2 (5.2 to 5.2) | 5.2 (5.2 to 5.2) | |
| memory with `dcore` children (pss), 1 client, mb | 27.7 (25.8 to 27.8) | 11.8 (11.8 to 11.9) | 3.1 (3.0 to 3.1) | |
| memory with `dcore` children (pss), 20 clients, mb | 79.9 (77.9 to 79.9) | 59.7 (57.8 to 61.6) | 3.3 (3.3 to 3.3) | |
| idle cpu with 1 client, ms per minute | 1.7 (1.4 to 3.2) | 0.0 (0.0 to 1.0) | 0.0 (0.0 to 0.8) | |

reading it:

- start-up is the clear win: 12x. i did not break python's 63 ms down; imports and compiling the script are my guess
- relaying takes 2.5x less cpu in the server, 1.9x less once the `dcore` children both designs need are counted
- throughput is a tie (the ranges overlap). a plain client with no bridge is no faster, so the bridge is not what limits it
- the first screen and the first key are close to a tie, because starting a `dcore connect` process is most of the wait. that process is also most of the memory at 20 clients (23 processes in both)
- skipping that process does more than changing the language does: `blood` to `blood, direct` is 3.3x on the first screen and 18x on memory at 20 clients. python could do the same; i did not try it
- a later key press gains 0.1 ms, which nobody will notice
- idle cpu is close to nothing in both. python wakes once a second to look for unused keyboards; blood sleeps until something is due
- "attach to first screen" counts asking for a ticket, the second websocket and the terminal's first paint (500 lines of history)
- the busy terminal prints 32 mb of short coloured lines. every server delivered all of it (1.012 bytes received per byte printed: carriage returns and frame headers)

## the message half of the bridge to a rex server

`link/` is the part of `compat/rex-bridge` that decodes websocket frames and json and builds the session model (`rexlink.py`'s `Link.remote`, `flatten`, `from_layout`, and the client in `dactyl-rex`). no network, no writing to dactyl-core.

- `link/record.py` makes up a recording: listings, session views, events, some messages in two frames
- `link/reference.py` runs the unchanged python code on it, with the recording in place of the socket
- both print each model as json, and the parsed output is the same for all 461 models
- whole command, start-up included

| | python | blood |
| --- | --- | --- |
| one model of 12 sessions (0.08 mb), ms | 56.6 (55.5 to 61.6) | 1.8 (1.4 to 2.6) |
| 400 models of 12 sessions (32.7 mb), ms | 614 (598 to 861) | 184 (177 to 211) |
| 60 models of 64 sessions (24.2 mb), ms | 573 (547 to 810) | 139 (137 to 143) |

- the first row is start-up. without it the python side takes about 1.4 ms for a model of 12 sessions and blood about 0.46 ms (3x)
- the bridge is a long-running process that builds a model a few times a second at most, so this saves nothing a person would see
- python turns every message into objects. blood checks that a message is valid json and then reads only the fields it needs. that is a different way to do the work, and the faster one is not open to python's `json` module

## what is ported

- http and websocket upgrade on a unix socket, peer check, 5 s handshake limit, message, backlog and connection limits
- sessions, windows and splits from the layout document and the terminal list, with the same ids as python
- events for new, closed, renamed and changed things, titles, foreground programs and agent status
- terminal streams: empty snapshot, first paint, live output, resize and exit notes, flow control
- input: text, keys, pastes (bracketed when the program asked for it)
- `format`, `blob_read`, `modes`, `size`, `title`, `process`, `program_status`, `pwd`, `write`, `resize`, `session.bootstrap`, focus, client listing
- lines without blanks and comments: python 1,567, blood 2,381 (plus 158 shared with the lua host) for less than the whole job
- `bin/dactyl-rexd-blood` is 761,064 bytes and builds from nothing in 0.85 s

## what is left out

- answer `method_not_found`: `session.create`, `new_window`, `new_split`, `destroy`, `close_window`, `set_label`, `set_window_label`, `set_block_label`, `block.close` and `target.resolve`. Rex's own command line needs some of these
- compression: never offered in the handshake. python compresses for a client that asks
- `-v` is accepted and logs nothing more; python also keeps a count of each client's methods whether or not `-v` is on
- one `--socket`, not several. no `--allow-destroy`
- fallbacks for a dactyl-core without `terminal_modes`

done differently:

- one thread and `poll`, where python has two or more threads for each client. a call to dactyl-core, opening a keyboard (about 2 ms) or a paste that waits for the first paint (up to 1 s) holds up every client for that time. in python it holds up fewer
- credit goes back to dactyl-core once per write to the client, where python sends it for every frame
- json has no spaces after `,` and `:`
- the user's name comes from `/etc/passwd` only, and `server.version` always says `linux_amd64`
- in `link/`, control and common format characters in labels become `?`; python checks every character's unicode category

## correctness

- `parity.py`: 481 of 481 checks pass, covering both blood columns: the answers to the same requests (errors included), typed bytes, 150,000 lines in order, 14 events for the same changes, a client that stops reading. ids, times and tickets that differ between any two runs are left out of the comparison, as are revision numbers
- the python bridge's own `test.py`, in a scratch copy with the blood server in place of python's: 85 passed, 5 failed
  - i cut the compression checks and the section that creates, splits, closes and renames, made unported calls return an empty answer, and loosened one stand-in that looked for python's json spacing
  - failed: `target.resolve` (not ported), two that expect a rename from the section i cut, two that read the `-v` log
  - `dactyl-rex attach`, the terminal client, works against the blood server in that run

## feasibility in blood 0.0.22

nothing blocked it:

- `std.crypto.sha1` and `std.enc.base64_*` cover the handshake
- no websocket or http server in std; frames are about 100 lines by hand
- `poll`, `accept4`, `signalfd` and `posix_spawn` through ffi

what went wrong:

- parity found two number differences, both mine to fix: python's `round()` works on the exact value of a float, and since 3.12 `sum()` carries rounding errors along
- `check` refused five places, all about borrowing or types, all with a usable message
- my first throughput run was wrong: the end mark of an earlier run was still in the terminal's history. each run has its own mark now

## not tested

- a real Rex client of any kind, phones, ssh from another machine
- days of uptime, memory growth, sanitizers, any machine but this one

## commands

- `BLOOD=/path/to/blood ./build.sh`
- `python3 -B parity.py PATH/TO/compat/rex-serve/dactyl-rexd`
- `python3 -B bench.py PATH/TO/compat/rex-serve/dactyl-rexd --out out.json` (about 3 minutes)
- `python3 -B link/check.py PATH/TO/compat/rex-bridge --out out.json`
- `DCORE` picks the dactyl-core binary. `RIG_DIR` names a short folder for the scratch home, since unix socket paths are limited to about 100 characters
