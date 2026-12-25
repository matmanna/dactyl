# blood

_parts of dactyl rewritten in blood, to measure them_

an experiment, kept on the `x-blood` branch. nothing here ships and nothing in dactyl uses it. [blood](https://github.com/anomalyco/blood) is anomaly's systems language (pre-alpha, 0.0.22 here). the numbers are in [RESULTS.md](RESULTS.md) and [results.json](results.json).

## what it does

- `host/`: the lua host (`compat/rex-lua/luahost.py`) in blood
  - `bin/dactyl-lua-blood do FILE` and `do -e CODE` run a script against a running dactyl-core
  - starts `luajit` on the unchanged `compat/rex-lua/rex.lua` and speaks the same one-json-line-per-request protocol as the python host
  - ported: arguments and options of `do`, `rex.call`, `rex.on`, `rex.wait`, timers, `rex.sleep`, `rex.fs.*`, `rex.exec`, `rex.exec.start`, block lookup, block methods, rex-style terminal events
  - not ported: every `rex.session.*` layout method, the sandbox, plugins, `dcore connect` for other machines (see RESULTS.md)
- `host-embed/`: the same host with luajit inside the process
  - `lua.blood` is the only file that differs: it calls `libluajit-5.1.so` through blood's ffi
  - `rex.lua` runs in a lua coroutine and yields each request to the host, so there are no pipes and no second process
- `pieces/stitch/`: the row-matching functions of `core/crates/dactyl-core/src/stitch.rs` (rust) in blood
- `pieces/get/`: `dcore get TERMINAL` (rust) in blood, for a whole-command comparison
- `cli/`: `version`, `ls`, `send`, `wait` and `capture` of the `dactyl` command, and a small block host. see [cli/RESULTS.md](cli/RESULTS.md)
- `core/`: message framing, the output relay and the input gate of `dactyl-core` (rust), and a small server the real `dcore` can use. see [core/RESULTS.md](core/RESULTS.md)
- `serve/`: the part of the rex server bridge a client uses to look at and type into a terminal, and the message half of the bridge to a rex server. see [serve/RESULTS.md](serve/RESULTS.md)
- `bench/`: a copy of `bench/lua/bench.py` with two more columns, `dactyl-blood` and `dactyl-blood-embed`
- `tests/`: scripts that must print the same under the python host and both blood hosts

## build

- needs: `blood` 0.0.22, `clang`, `luajit` with its shared library, `rustc` for the rust side of `pieces/`
- `BLOOD=/path/to/blood ./build.sh` builds both hosts into `bin/`
- `BLOOD=/path/to/blood ./pieces/build.sh` builds `bin/stitch-blood`, `bin/stitch-rust`, `bin/dcget`
- `host-embed/` gets its shared sources copied from `host/` by `build.sh` (blood does not load symlinked files)

## run

- a dactyl-core must be running; the host finds it through `DC_SOCKET`, or `XDG_RUNTIME_DIR` and `DC_SESSION`
- `bin/dactyl-lua-blood do -e 'return rex.call("server.status").pid'`
- `bin/dactyl-lua-blood-embed do ../../bench/lua/programs/method_calls.lua`
- `DACTYL_LUA_DIR` names the folder holding `rex.lua` when the binary is moved

## tests

- `tests/parity.sh`: runs each script in `tests/` under `dactyl-lua` and both blood hosts and compares the output. point the environment at a throwaway dactyl-core first
- `python3 bench/bench.py --quick`: checks the answers of the 19 benchmark programs on every runtime
- `pieces/check.sh`: generates pages, runs the rust and blood stitch programs on them and compares the output

## benchmarks

- `python3 bench/bench.py --runs 5 --out out.json`: the lua table (starts its own throwaway dactyl-core and rex servers)
- `python3 pieces/bench.py`: the rust and blood pieces, taking turns

## code map

- `host/main.blood`: arguments, the boot message, starting the run
- `host/host.blood`: the request loop, events, timers, waits
- `host/ops.blood`: files and commands
- `host/block.blood`: block lookup and block methods
- `host/world.blood`: sessions as the python host derives them
- `host/conn.blood`, `host/json.blood`, `host/sys.blood`: the core connection, json helpers, libc declarations
- `host/lua.blood` and `host-embed/lua.blood`: the two ways to run lua
