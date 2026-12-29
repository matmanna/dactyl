#!/usr/bin/env python3
"""what a block emits reaches rex events, rex.wait and rex.on of its session. run by smoke.sh, which sets up the throwaway server"""
import json, os, shutil, signal, socket, subprocess, sys, time

from harness import check, finish, run, until

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
LUA = os.path.join(HERE, "..", "dactyl-lua")
REX = os.path.join(HERE, "..", "..", "rex-cli", "rex")
if os.environ.get("DC_SESSION") != "rexlua" or os.environ["XDG_RUNTIME_DIR"].startswith("/run/"):
    sys.exit("run this through smoke.sh")
import blockapi

config = os.path.join(os.environ["XDG_CONFIG_HOME"], "dactyl")
os.makedirs(config, exist_ok=True)
for name in ("init.lua", "signal.lua"):
    shutil.copy(os.path.join(HERE, "blockevents", name), os.path.join(config, name))


def rex(*argv):
    return run(sys.executable, "-B", REX, *argv)


def rexj(*argv):
    code, out, err = rex(*argv)
    return json.loads(out) if code == 0 and out.strip() else {"code": code, "err": err}


def call(block, method, args=None):
    return rexj("block", "call", "-b", block, method, json.dumps(args or {}))


class Running:
    """a program whose output is read while it runs"""
    def __init__(self, name, *argv):
        self.path = os.path.join(os.getcwd(), name + ".heard")
        self.file = open(self.path, "w")
        self.p = subprocess.Popen(list(argv), stdout=self.file, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)

    def text(self):
        with open(self.path) as f:
            return f.read()

    def has(self, want, seconds=8):
        return until(lambda: want in self.text(), seconds)

    def end(self):
        if self.p.poll() is None:
            self.p.send_signal(signal.SIGTERM)
        self.p.wait(10)
        self.file.close()
        return self.text()


def script(name, code, *more):
    return Running(name, LUA, "do", *more, "-e", code)


def made(base, flavor):
    block = rexj("block", "new", "-b", base, flavor, "--json")["block_ids"][0]
    until(lambda: blockapi.find(block.partition(":")[2])[0])
    return block


one = rexj("new", "orchard", "--json", "--", "sleep", "600")
two = rexj("new", "harbor", "--json", "--", "sleep", "600")
sid, other = one["session_id"], two["session_id"]
tally, light = made(one["block_ids"][0], "test.tally.counter"), made(one["block_ids"][0], "test.signal.light")
far = made(two["block_ids"][0], "test.tally.counter")

watching = {
    "all": Running("all", sys.executable, "-B", REX, "events", "--all", "--json"),
    "one": Running("one", sys.executable, "-B", REX, "events", "-s", "orchard", "--json"),
    "lines": Running("lines", sys.executable, "-B", REX, "events", "-s", "orchard"),
    "bare": Running("bare", sys.executable, "-B", REX, "events", "--json"),
}
SHOW = 'print(rex.json.encode({ ev = ev, ctx = ctx }))'
waiting = {
    "wait": script("wait", 'local ev, ctx = rex.wait("test.tally.bumped", nil, 20) ' + SHOW, "-s", "orchard"),
    "filter": script("filter", 'local ev, ctx = rex.wait("test.tally.bumped", { block_id = "%s", n = 2 }, 20) ' % tally + SHOW,
                     "-s", "orchard"),
    "any": script("any", 'local ev, ctx = rex.wait("block_event", function(ev) return ev.name == "bumped" end, 20) ' + SHOW,
                  "-s", "orchard"),
    "on": script("on", 'rex.on("test.signal.changed", function(ctx, ev) ' + SHOW + ' rex.stop(0) end)', "-s", "orchard"),
    "every": script("every", 'local n = 0 rex.on("test.tally.bumped", function(ctx, ev) print(ev.block_id) n = n + 1 '
                    'if n == 3 then rex.stop(0) end end)', "--all"),
    "short": script("short", 'print(rex.wait("bumped", nil, 4))', "-s", "orchard"),
}
time.sleep(2)
check("the block answers while it is heard", call(far, "bump") == 1)
time.sleep(0.5)
call(tally, "bump")
call(tally, "bump")
call(light, "turn", {"color": "amber"})

want = {"type": "session_event", "payload": {"session_id": sid, "event": {"type": "block_event", "payload": {
    "block_id": tally, "creator_name": "test.tally", "name": "bumped", "payload": {"by": "key", "n": 1}}}}}
line = json.dumps(want, separators=(",", ":"))
check("rex events -s prints it as a block event", watching["one"].has(line), watching["one"].text())
check("rex events --all prints it", watching["all"].has(line), watching["all"].text())
check("and one of another session", watching["all"].has(far) and other in watching["all"].text(), watching["all"].text())
check("a block of a plugin's process is heard", watching["one"].has('"creator_name":"test.signal","name":"changed"'),
      watching["one"].text())
check("rex events prints it on a line", watching["lines"].has("test.tally.bumped {\"by\":\"key\",\"n\":1}"), watching["lines"].text())
got = {name: w.end() for name, w in watching.items()}
check("rex events -s leaves the other session out", far not in got["one"], got["one"])
check("each event is printed once", got["one"].count('"name":"bumped"') == 2, got["one"])
check("rex events without a session has no block events", "block_event" not in got["bare"], got["bare"])


def first(name):
    waiting[name].p.wait(25)
    text = waiting[name].end()
    try:
        return json.loads(text.splitlines()[0])
    except (IndexError, ValueError):
        return {"ev": {}, "ctx": {}, "text": text}


got = first("wait")
check("rex.wait gives rex's fields", got["ev"] == {
    "type": "block_event", "session_id": sid, "block_id": tally, "creator_name": "test.tally", "name": "bumped",
    "n": 1, "by": "key", "payload": {"n": 1, "by": "key"}}, got)
check("and its context", got["ctx"] == {"session_id": sid, "block_id": tally, "origin": "event"}, got)
check("rex.wait with a table filter", first("filter")["ev"].get("n") == 2)
check("block_event stands for every one", first("any")["ev"].get("block_id") == tally)
check("rex.on", first("on")["ev"].get("color") == "amber")
waiting["every"].p.wait(25)
check("rex.on --all hears every session", waiting["every"].end().split() == [far, tally, tally], waiting["every"].text())
waiting["short"].p.wait(25)
check("a name without its creator is not one", "timeout" in waiting["short"].end(), waiting["short"].text())

code, out, err = run(LUA, "do", "-s", "orchard", "-e", 'rex.call("block.method", { block_id = "%s", method = "bump" }) '
                     'return rex.wait("test.tally.bumped", nil, 5).n' % tally)
check("a script that calls first and then waits", out.strip() == "3", (out, err))

heard = until(lambda: (lambda h: h.get("count") == 3 and h)(call(light, "heard"))) or call(light, "heard")
check("a plugin's rex.on hears its session's blocks", heard["bumps"][:1] == [{"n": 1, "creator": "test.tally", "origin": "event"}]
      and heard["count"] == 3, heard)
check("and its own block, once", heard["changed"] == 1, heard)
check("a block type's on", until(lambda: call(tally, "heard") == {"lights": 1, "last": "amber " + sid}), call(tally, "heard"))
check("a block in another session hears nothing", call(far, "heard")["lights"] == 0, call(far, "heard"))
asking = Running("await", sys.executable, "-B", REX, "block", "call", "-b", light, "await")
time.sleep(1)
call(tally, "bump")
asking.p.wait(15)
check("rex.wait in a plugin's method", '"n":4' in asking.end().replace(" ", ""), asking.text())

code, out, err = run(LUA, "do", "-s", "orchard", "-e", """local out = {}
for _, b in ipairs(rex.call("session.list_blocks", {}).blocks) do out[b.block_id] = b.creator_name .. " " .. b.flavor end
return out""")
kinds = json.loads(out or "{}")
check("a list of blocks says what made each", (kinds.get(tally), kinds.get(light), kinds.get(one["block_ids"][0])) == (
    "test.tally test.tally.counter", "test.signal test.signal.light",
    "com.superlogical.terminal com.superlogical.terminal.shell"), (kinds, err))

# opened, ended and restarted while something listens
late = Running("late", sys.executable, "-B", REX, "events", "-s", "orchard", "--json")
time.sleep(1)
new = made(one["block_ids"][0], "test.tally.counter")
time.sleep(0.6)
call(new, "bump")
check("a block opened later is heard", late.has(new) and late.has('"name":"bumped"'), late.text())
rex("block", "send-key", "-b", new, "b")
check("and what a key of it does", late.has('"n":2'), late.text())
rex("block", "close", new)
time.sleep(0.6)
call(tally, "bump")
check("the others are heard after one ends", late.has('"n":5'), late.text())
path = blockapi.find(tally.partition(":")[2])[0]
before = os.stat(path).st_ctime_ns
with open(os.path.join(config, "init.lua"), "a") as f:
    f.write("-- changed\n")
check("a changed file restarts the block on a new socket", until(lambda: os.path.exists(path) and os.stat(path).st_ctime_ns != before))
until(lambda: call(tally, "heard") == {"lights": 0, "last": ""})
time.sleep(0.6)
call(tally, "bump")
check("a block that restarted is heard", late.has('"n":6'), late.text())

# sockets that are not a block of this core
folder = blockapi.socket_dir()
quiet = socket.socket(socket.AF_UNIX)
quiet.bind(os.path.join(folder, "quiet.sock"))
quiet.listen(1)
gone = socket.socket(socket.AF_UNIX)
gone.bind(os.path.join(folder, "gone.sock"))
gone.close()
time.sleep(0.6)
conn, _ = quiet.accept()
conn.sendall(b'{"ok": true, "core": "/elsewhere", "block_id": "%s", "flavor": "test.tally.counter"}\n'
             b'{"event": "bumped", "payload": {"n": 99}}\n' % tally.encode())
time.sleep(0.4)
call(tally, "bump")
check("a block that ended without a word does no harm", late.has('"n":7'), late.text())
check("a block of another core is not heard", '"n":99' not in late.end(), late.text())
quiet.close()

# a core whose socket is named in config.toml, beside the first one
own = os.path.join(os.getcwd(), "own")
os.makedirs(os.path.join(own, "config", "dactyl-core"))
shutil.copytree(config, os.path.join(own, "config", "dactyl"))
os.mkdir(os.path.join(own, "run"), 0o700)
with open(os.path.join(own, "config", "dactyl-core", "config.toml"), "w") as f:
    f.write("socket = %s\n" % json.dumps(os.path.join(own, "run", "own.sock")))
kept = dict(os.environ)
os.environ.update(XDG_CONFIG_HOME=os.path.join(own, "config"), XDG_STATE_HOME=os.path.join(own, "state"))
core = json.loads(run("dcore", "server", "status", "--json")[1])["pid"]
try:
    check("config.toml chooses the other core", "orchard" not in json.dumps(rexj("ls", "--json")))
    block = made(rexj("new", "cove", "--json", "--", "sleep", "600")["block_ids"][0], "test.tally.counter")
    listening = {"rex events": Running("own-events", sys.executable, "-B", REX, "events", "--all", "--json"),
                 "rex.wait": script("own-wait", 'print("n is", rex.wait("test.tally.bumped", nil, 10).n)', "-s", "cove")}
    time.sleep(1.5)
    check("a method of a block there", call(block, "bump") == 1)
    check("rex events there", listening["rex events"].has('"name":"bumped"'), listening["rex events"].text())
    check("rex.wait there", listening["rex.wait"].has("n is"), listening["rex.wait"].text())
    for listener in listening.values():
        listener.end()
    rex("kill", "cove")
finally:
    os.kill(core, signal.SIGTERM)
    os.environ.clear()
    os.environ.update(kept)

for session in ("orchard", "harbor"):
    rex("kill", session)
shutil.rmtree(config)
finish("block events")
