#!/bin/sh
set -eu
here=$(cd "$(dirname "$0")" && pwd)
lua="$here/../dactyl-lua"
failed=
# a file that fails does not keep the later ones from running
py() { python3 -B "$here/$1" || failed="$failed $1"; }
py layout.py
py draw.py
py launch.py
py waiting.py
py connect.py
py keyevent.py
py sharedpictures.py
py plugincheck.py
py comeback.py
py installed.py
py keys.py
py managers.py
sh "$here/ext/run.sh"
# macos's mktemp does not look at TMPDIR by itself
dir=$(mktemp -d "${TMPDIR:-/tmp}/tmp.XXXXXXXXXX")
mkdir -p "$dir/config" "$dir/state" "$dir/run"
chmod 700 "$dir/run" "$dir/state"
export DACTYL_LUA_HERDR_APP=false HERDR_APP_HOME="$dir/app"
export XDG_CONFIG_HOME="$dir/config" XDG_STATE_HOME="$dir/state" XDG_RUNTIME_DIR="$dir/run" DC_SESSION=rexlua
unset DC_TERMINAL_ID DC_TERMINAL_SOCKET OSC7577_TOKEN REX_BLOCK DC_SCOPE DC_RUNTIME DC_SOCKET HC_TERMINAL_ID HC_TERMINAL_SOCKET HC_SCOPE HC_RUNTIME DACTYL_LUA_WINDOW

status=$(dcore server status --json) || { rm -rf "$dir"; exit 1; }
pid=$(printf '%s' "$status" | python3 -c 'import json,sys; print(json.load(sys.stdin)["pid"])')
stop() {
  # a live terminal's holder outlives the server
  for t in $(dcore ls --json | python3 -c 'import json,sys; print(*[t["address"] for t in json.load(sys.stdin)["terminals"]])'); do
    dcore kill "$t" >/dev/null 2>&1 || true
  done
  # a test may have started it again
  pid=$(dcore server status --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["pid"])')
  if [ "$(uname -s)" = Darwin ]; then
    dcore server stop >/dev/null 2>&1 || true
  elif tr '\0' '\n' < "/proc/$pid/environ" 2>/dev/null | grep -qx "XDG_RUNTIME_DIR=$dir/run"; then
    kill "$pid"
    for _ in $(seq 50); do kill -0 "$pid" 2>/dev/null || break; sleep 0.1; done
  fi
  rm -rf "$dir"
}
trap stop EXIT
if [ "$(dcore ls --all --json)" != '{"hidden_finished":0,"terminals":[]}' ]; then
  echo "the test server is not empty, stopping" >&2
  exit 1
fi

py asks.py
py askers.py
cd "$dir"
"$lua" do --fail-fast "$here/api.lua" n=2 name=x > api.out 2> api.err || echo "FAIL api.lua: $(cat api.err)" >> api.out
cat api.out
"$lua" do "$here/events.lua" > events.out 2> events.err
cat events.out
"$lua" do --fail-fast "$here/more.lua" > more.out 2> more.err || echo "FAIL more.lua: $(cat more.err)" >> more.out
"$lua" do --fail-fast "$here/clipboard.lua" >> more.out 2>> more.err || echo "FAIL clipboard.lua" >> more.out
"$lua" do --fail-fast "$here/clipboard.lua" ask=yes >> more.out 2>> more.err || echo "FAIL clipboard.lua ask=yes" >> more.out
mkdir -p list/.hid list/One list/two && touch list/file.txt && ln -s two list/link && ln -s none list/dead
"$lua" do --fail-fast "$here/calls.lua" dir="$dir/list" >> more.out 2>> more.err || echo "FAIL calls.lua: $(cat more.err)" >> more.out
cat more.out
# -s picks the session calls default to, and --all hears the others
dcore server status >/dev/null
"$lua" do -e 'rex.session.new_window{ window_label = "m", layout = rex.layout.block{ flavor = "shell", options = { command = { "sleep", "600" } } } } rex.session.set_label{ label = "mine" }' > s.out 2> s.err
"$lua" do -s mine -e 'print(rex.session.view{}.label, rex.session.view{}.windows[#rex.session.view{}.windows].label)' > s.out 2>> s.err
grep -q "^mine" s.out || { echo "FAIL -s by label" >> more.out; }
if "$lua" do -s no-such-session -e 'return 1' >/dev/null 2>&1; then echo "FAIL -s unknown session" >> more.out; fi
for all in "" --all; do
  "$lua" do -s mine $all -e 'rex.on("session_created", function() end) rex.on("block_created", function(c) print("heard") end) rex.after(2, function() rex.stop(0) end)' > "all$all.out" 2>> s.err &
  listener=$!
  sleep 0.7
  "$lua" do -e 'rex.call("terminal.run", { argv = { "sleep", "1" }, labels = { ["herdr.space"] = "spother", ["herdr.tab"] = "tbother" }, rm = true, no_parent = true })'
  wait "$listener"
done
if grep -q heard all.out; then echo "FAIL events from another session without --all" >> more.out; else echo "ok   another session is not heard" >> more.out; fi
if grep -q heard all--all.out; then echo "ok   --all hears every session" >> more.out; else echo "FAIL --all" >> more.out; fi
for t in $("$lua" do -e 'for _, t in ipairs(rex.call("terminal.list", {}).terminals) do if (t.labels or {})["herdr.space"] then print(t.address) end end'); do
  "$lua" do -e 'rex.call("block.close", { block_id = rex.args.id })' id="$t" >/dev/null
done

"$lua" do --fail-fast "$here/paste.lua" > paste.out 2> paste.err || echo "FAIL paste.lua: $(cat paste.err)" >> paste.out
cat paste.out

"$lua" do --fail-fast "$here/layers.lua" > layers.out 2> layers.err || echo "FAIL layers.lua: $(cat layers.err)" >> layers.out
cat layers.out

mkdir -p "$dir/app"
DC_SESSION=rexlua DACTYL_LUA_HERDR_APP="$here/herdr-stub.py" DACTYL_LUA_WINDOW=1 \
  "$lua" do --fail-fast "$here/window.lua" log="$dir/app/calls.log" focus="$dir/app/focus" > window.out 2> window.err ||
  echo "FAIL window.lua: $(cat window.err)" >> window.out
cat window.out
# clients.lua and cli.py start from an empty core
for t in $(dcore ls --all --json | python3 -c 'import json,sys; print(*[t["address"] for t in json.load(sys.stdin)["terminals"]])'); do
  dcore kill "$t" >/dev/null 2>&1 || true
  dcore rm "$t" >/dev/null 2>&1 || true
done
rm -f "$dir/app/calls.log"
DACTYL_LUA_HERDR_APP="$here/window-state.py" DACTYL_LUA_WINDOW=1 \
  "$lua" do --fail-fast "$here/clients.lua" app="$dir/app" > clients.out 2> clients.err || echo "FAIL clients.lua: $(cat clients.err)" >> clients.out
cat clients.out
py cli.py
"$lua" run "$here/../examples/checks.lua"
# the example that watches exits, hearing every session
"$lua" run "$here/../examples/exits.lua" count=1 every=30 log="$dir/exits.log" --all 2> exits.err &
watcher=$!
sleep 0.8
dcore run --bg --no-parent --cwd "$dir" -- sh -c 'exit 5' >/dev/null
for _ in $(seq 100); do kill -0 "$watcher" 2>/dev/null || break; sleep 0.1; done
kill "$watcher" 2>/dev/null && echo "FAIL exits.lua did not stop" >> more.out
wait "$watcher" || true
grep -q "(block:t[0-9a-z]*) exited with 5" "$dir/exits.log" && echo "ok   exits.lua" >> more.out || echo "FAIL exits.lua: $(cat "$dir/exits.log")" >> more.out

"$lua" do "$here/host.lua" >> more.out 2>> more.err || echo "FAIL host.lua" >> more.out
# the runner opens the socket itself, and goes through dcore when told which dcore to use
direct=$("$lua" do -e 'return rex.call("server.status").pid')
[ "$(DACTYL_LUA_DCORE=$(command -v dcore) "$lua" do -e 'return rex.call("server.status").pid')" = "$direct" ] && [ -n "$direct" ] &&
  echo "ok   the same server with and without dcore connect" >> more.out || echo "FAIL dcore connect: $direct" >> more.out

# the two ways the dactyl-scripts mod calls the runner
mkdir -p "$dir/config/dactyl"
echo 'rex.action{ name = "hello", title = "Hello", run = function() return "hi" end }' > "$dir/config/dactyl/init.lua"
"$lua" actions --json | grep -q '"name": *"hello"' && echo "ok   actions --json for the mod" >> more.out || echo "FAIL actions --json" >> more.out
[ "$("$lua" do hello --origin palette --window)" = '"hi"' ] && echo "ok   do NAME --origin palette --window" >> more.out || echo "FAIL do from the palette" >> more.out
rm "$dir/config/dactyl/init.lua"

# what ext.lua adds is there for a script under each interpreter
for interpreter in luajit lua5.1; do
  command -v "$interpreter" >/dev/null || continue
  got=$(DACTYL_LUA_BIN=$interpreter "$lua" do -e 'return utf8.len(string.pack("z", utf8.char(233))) == 2 and #table.pack(1) == 1 and buffer.create(2):len() == 2 and bit.band(3, 1) == 1 and table.move ~= nil')
  [ "$got" = true ] && echo "ok   extensions under $interpreter" >> more.out || echo "FAIL extensions under $interpreter: $got" >> more.out
done

# rex.json gives the same bytes under each interpreter
for interpreter in luajit lua5.1 lua; do
  command -v "$interpreter" >/dev/null || continue
  DACTYL_LUA_BIN=$interpreter "$lua" do "$here/json.lua" 2>/dev/null | cmp -s - "$here/json.out" &&
    echo "ok   json under $interpreter" >> more.out || echo "FAIL json under $interpreter" >> more.out
done

# and the lines between it and the host carry awkward values both ways
for interpreter in luajit lua5.1 lua; do
  command -v "$interpreter" >/dev/null || continue
  got=$(DACTYL_LUA_BIN=$interpreter python3 -B "$here/wire.py" 2>&1) &&
    echo "ok   values cross the host under $interpreter" >> more.out || echo "FAIL host values under $interpreter: $got" >> more.out
done

cp "$here/limits.lua" "$dir/config/dactyl/init.lua"
# name, exit status, part of the output, command
limited() {
  name=$1 want=$2 part=$3
  shift 3
  status=0
  out=$(DACTYL_LUA_ACTION_LIMIT=1 DACTYL_LUA_KEY_LIMIT=0.5 timeout 20 "$lua" "$@" 2>&1) || status=$?
  if [ "$status" = "$want" ] && printf '%s' "$out" | grep -qF -- "$part"; then
    echo "ok   $name" >> more.out
  else
    echo "FAIL $name: status $status, $out" >> more.out
  fi
}
limited "a busy action is stopped" 1 "Error: timeout: action busy ran longer than 1 s" do busy
limited "the wait counts" 1 "action sleeps ran longer than 1 s" do sleeps
limited "a command counts" 1 "action runs ran longer than 1 s" do runs
limited "a command that does not read its input counts" 1 "action feeds ran longer than 1 s" do feeds
limited "an array argument" 0 "got 2" do lists --args '{"items":[1,2]}'
limited "an empty array argument" 0 "got 0" do lists --args '{"items":[]}'
limited "an object is not an array" 1 'argument "items" must be a array' do lists --args '{"items":{"a":1}}'
limited "arguments typed as the action declares them" 0 "string 007 number boolean table" do typed branch=007 n=2 on=true 'list=[1,2]'
limited "a wrong type is still refused" 1 'argument "n" must be a integer' do typed branch=x n=two
limited "a json schema's string argument" 0 "string 1" do schema to=1
limited "a json schema's enum" 1 'argument "to" must be one of' do schema to=3
limited "a json schema's limit" 1 'argument "n" must be at most 5' do schema to=1 n=9
limited "a json schema's required argument" 1 'argument "to" is required' do schema
limited "a json schema refuses other names" 1 'no argument named "x"' do schema to=1 x=2
limited "a quick action has time left" 0 "in time" do quick
limited "a busy key function is stopped" 1 "timeout: the function bound to ctrl+b ran longer than 0.5 s" do --key key-ctrl-b
limited "a key function that waits is stopped" 1 "the function bound to ctrl+s ran longer than 0.5 s" do --key key-ctrl-s
limited "a key bound to an action has the action limit" 0 "in time" do --key key-ctrl-q
limited "rex.log in an action" 0 "[warn] from the action" do logs
limited "rex.log in a key function" 0 "[info] from the key" do --key key-ctrl-l
limited "rex.log in an action of a file" 0 "[warn] from the action" do "$here/limits.lua" --action logs
"$lua" do logs 2>&1 | grep -q "while the file loads" && echo "FAIL rex.log while the configuration loads" >> more.out ||
  echo "ok   rex.log is quiet while the configuration loads" >> more.out
limited "a script has no limit" 0 "inf" do -e 'rex.sleep(1.2) return tostring(rex.time_left())'
limited "login_path" 0 "/" do -e 'return rex.exec.login_path()'
rm "$dir/config/dactyl/init.lua"

py blocks.py
py rex_blocks.py
py plugin_state.py
py plugin_blocks.py
py block_events.py
py streams.py
py sandbox.py
for f in api events more window; do grep -q '^ok' $f.out || echo "FAIL $f.lua printed no results" >> $f.out; done
if grep -h '^FAIL' api.out events.out more.out paste.out layers.out window.out clients.out; then exit 1; fi
if [ -n "$failed" ]; then echo "FAIL:$failed"; exit 1; fi
echo "passed: $(cat api.out events.out more.out paste.out layers.out window.out clients.out | grep -c '^ok') checks"
