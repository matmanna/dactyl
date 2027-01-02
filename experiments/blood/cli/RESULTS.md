# cli and block host

_the `dactyl` commands an agent runs most, and a small lua block host, in blood. measured 2026-12-24_

an experiment. nothing here ships. same machine and versions as [../RESULTS.md](../RESULTS.md); every number is also in [results.json](results.json).

## what is compared

- `python`: `compat/rex-cli/dactyl`, the launcher that keeps bytecode in a cache folder, from the `beta8-fixes` branch at 26fc532. faster than what is on main
- `blood`: `dactyl-blood`, one binary with `version`, `ls`, `send`, `wait` and `capture`. it connects to the core's socket itself
- `blood, dcore connect`: the same binary told to reach the core the way the python does, through a `dcore connect` child. this column is the like-for-like one; the gap between it and `blood` is a design choice python could make too
- `dcore`: the nearest rust command. it does not do the same work: `dcore ls` lists terminals and not sessions, `dcore wait` does not exit with the program's status, `dcore --version` prints only its own version. there is no `dcore` command that types text without enter
- 7 rounds, tools taking turns, 10 runs per round (2 for `send --submit`). cells are the median of all runs, then min and max. the loops and the time after a program ends have 7 runs, memory has 3
- 1-minute load average before and after each part: commands 0.78 and 0.83; loop 2.43 and 3.01; submit 5.28 and 3.44; block 4.56 and 4.16. other work was running on the machine

## commands

whole command, ms:

| | python | blood | blood, dcore connect | dcore |
| --- | --- | --- | --- | --- |
| version | 28.62 (27.43-33.52) | 1.89 (1.45-2.32) |  | 1.09 (0.79-1.30) |
| ls --json, 4 sessions | 30.73 (29.42-33.95) | 0.86 (0.56-1.27) | 2.38 (1.84-3.38) | 1.47 (1.08-2.93) |
| ls --json, 100 sessions | 34.90 (33.20-40.24) | 4.05 (3.69-4.81) | 5.91 (5.26-6.45) | 5.74 (4.92-7.74) |
| send TEXT | 38.34 (33.96-44.97) | 1.20 (0.89-1.85) | 4.57 (3.76-7.04) |  |
| send --submit TEXT | 233.78 (232.63-239.38) | 202.77 (201.81-203.70) | 204.24 (203.41-205.22) | 203.05 (202.08-203.84) |
| wait for a program that has ended | 35.92 (33.20-40.69) | 0.99 (0.68-1.46) | 3.91 (3.35-5.72) | 1.32 (0.91-1.56) |
| capture, 2000 lines | 31.56 (30.06-36.16) | 1.28 (0.96-1.86) | 3.06 (2.61-3.33) | 1.73 (1.29-3.72) |
| wait: from the program's last act to the command's exit | 9.66 (9.33-10.35) | 0.95 (0.83-1.05) | 2.80 (2.19-3.13) | 3.04 (2.90-3.40) |

- `/usr/bin/true` takes about 0.35 ms here
- `send --submit` waits about 200 ms inside dactyl-core, whichever program asks. python is about 31 ms slower than blood there, 1.15x and no more
- `version` runs `dcore --version` in both
- the last row starts at the time the program writes just before it ends, so it includes the end of the program itself

## an agent's loop

each round types a line into a waiting program, waits for it to end with status 3 and reads what it printed. ms for the whole loop:

| | python | blood | blood, dcore connect | dcore |
| --- | --- | --- | --- | --- |
| 50 rounds of `send`, `wait`, `capture` (150 commands) | 7124 (6681-8386) | 542 (520-746) | 1066 (1059-1199) |  |
| 10 rounds of `send --submit`, `wait`, `capture` (30 commands) | 3708 (3683-3806) | 2594 (2589-2600) |  | 2591 (2590-2600) |

- the first loop types with plain `send`. the second uses `send --submit`, so 10 rounds hold about 2,000 ms of dactyl-core's own wait
- the 50-round loop was run three times, 7 loops each, because the machine was busy. medians, python against blood: 8417 and 530 ms, 8259 and 603, 7124 and 542. the table has the run with the lowest load
- the loop also includes the shell program's own time between the line and its exit

## memory

mb. the first rows are the peak resident memory of the command's largest process; `python` and `dcore connect` run two or three processes at once, so their total is higher:

| | python | blood | blood, dcore connect | dcore |
| --- | --- | --- | --- | --- |
| version | 17.7 (17.7-17.9) | 4.5 (4.4-4.5) |  | 3.9 (3.8-3.9) |
| ls --json, 4 sessions | 17.8 (17.4-17.9) | 4.6 (4.6-4.6) | 6.6 (6.6-6.6) | 5.2 (5.2-5.2) |
| send TEXT | 17.7 (17.6-17.8) | 4.7 (4.5-4.7) | 6.6 (6.6-6.6) |  |
| wait for a program that has ended | 17.8 (17.6-17.9) | 4.7 (4.5-4.7) | 6.6 (6.6-6.6) | 4.9 (4.7-4.9) |
| capture, 2000 lines | 17.7 (17.6-17.8) | 4.6 (4.6-4.6) | 6.6 (6.6-6.6) | 4.8 (4.8-4.8) |
| held during `wait`, all its processes (pss) | 13.8 (13.8-13.8) | 2.8 (2.8-2.8) | 8.4 (6.4-8.4) | 0.9 (0.9-0.9) |

## block host

`dactyl-block-blood run FILE` against `dactyl-block run FILE`, with the unchanged `compat/rex-lua/examples/files.lua` on a folder of 241 entries, in an 80x24 pty:

| | python | blood |
| --- | --- | --- |
| start to first drawing, ms | 52.01 (47.66-155.00) | 7.85 (6.88-13.38) |
| key to redraw, ms | 0.40 (0.18-2.89) | 0.32 (0.13-7.85) |
| memory of the host and lua (pss), mb | 13.84 (13.81-13.96) | 5.05 (4.93-5.05) |

- both send the terminal the same bytes for the first drawing, 16 keys and quitting (`blockbench.py` checks this before it times anything)
- first drawing: 35 runs each. keys: 700 presses each
- the comparison is not even. the python host does these and the blood one does not:
  - keeps and restores the block's state
  - watches the block's file and reloads it
  - listens on a socket for `dactyl-block call`, `send` and `events`, and writes a log
  - puts limits on the lua process
- also not ported: the `frame` drawing calls, `self:input`, `self:copy`, mouse, focus and paste events, modified keys such as ctrl+left, `alt+` keys, options, a user's own key bindings, stopping lua that hangs. `examples/reading.lua` therefore does not run
- character widths outside ascii come from a short list of ranges, not from the unicode tables

## sizes

| | bytes |
| --- | --- |
| `dactyl-blood` | 603,800 |
| `dactyl-block-blood` | 764,888 |

- lines, non-blank and non-comment: 1,210 for the cli and 411 for the block host, plus files shared with `../host`

## correctness

- `parity.py`: 180 checks, all the same: standard output, standard error, exit status, and for `send` what arrived in the terminal
- the python's own `compat/rex-cli/test.sh` with these five commands served by blood (a wrapper script picks): 468 passed, 4 failed. all python: 472 passed. the 4:
  - `-S MACHINE` is not ported
  - with no `dcore` on disk python exits 4; blood reaches a running core without it
  - `rex version` when rex's apps are on belongs to the bridge, which the blood cli does not hand over to
  - `rex-open` failed because the wrapper lost the name it was called by, not because of the blood binary

## what the cli leaves out

- every other `rex` command, and the list `rex help` prints. `--help` on the five commands is there
- `-S MACHINE` (another machine) for `ls`, `send`, `wait` and `capture`. `-S PATH` works
- `capture` on a dactyl-core without `read_formats`
- `DC_TERMINAL_SOCKET`, which python looks at only with `--autostart=false`
- the ownership check `dcore` makes on the socket's folder
- `socket` in `config.toml` is read line by line, not with a toml parser
- text on standard input that is not utf-8 ends with status 1 in both, with a different message
- `-C`, `-v` and `--color` are accepted and change nothing, as in python for these commands

## what went wrong

- my first `send` turned `\r\n` into `\n` on standard input. python on linux does not; `parity.py` caught it
- my first loop benchmark left finished terminals listed, so later runs read ever longer lists. it now removes them. the numbers above are from after that
- a closure cannot be kept in a variable, and a cursor over a json list cannot be stored next to views taken from it. both needed a small rewrite
- only an entry function may `provide` services, so the block host needs `host/main.blood` without its `main`. `build.sh` cuts it out

## commands

- build: `BLOOD=/path/to/blood ./build.sh`
- `python3 parity.py`, `python3 bench.py commands|loop|submit --out out.json`, `python3 blockbench.py --out out.json`. each starts its own throwaway dactyl-core in a temporary folder and needs `dcore` on `PATH`
- `DACTYL_CLI` names another python launcher to compare with, `DACTYL_LUA_DIR` another `compat/rex-lua`
- `DACTYL_BLOOD_CONNECT=1` makes `dactyl-blood` use `dcore connect`
