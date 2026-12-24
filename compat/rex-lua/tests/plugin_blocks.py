#!/usr/bin/env python3
"""block plugins and reloading, in a pty and in dactyl-core terminals. run by smoke.sh, which sets up the throwaway server"""
import fcntl, json, os, pty, select, shutil, signal, struct, subprocess, sys, termios, time

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..")
PLUGINS = os.path.join(TOP, "plugins.py")
BLOCK = os.path.join(TOP, "dactyl-block")
LUA = os.path.join(TOP, "dactyl-lua")
REX = os.path.join(TOP, "..", "rex-cli", "rex")
EXAMPLES = os.path.abspath(os.path.join(TOP, "examples", "plugins"))
if os.environ.get("DC_SESSION") != "rexlua" or os.environ["XDG_RUNTIME_DIR"].startswith("/run/"):
    sys.exit("run this through smoke.sh")

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL: %s %s" % (name, str(detail)[-900:]))


def run(*argv):
    p = subprocess.run(list(argv), capture_output=True, text=True, timeout=60)
    return p.returncode, p.stdout, p.stderr


def rex(*argv):
    return run(sys.executable, "-B", REX, *argv)


def rexj(*argv):
    code, out, err = rex(*argv)
    try:
        return json.loads(out)
    except ValueError:
        return {"code": code, "out": out, "err": err}


def until(test, seconds=10):
    end = time.monotonic() + seconds
    while True:
        value = test()
        if value or time.monotonic() > end:
            return value
        time.sleep(0.1)


class Term:
    def __init__(self, program, *argv):
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.execv(sys.executable, [sys.executable, "-B", program] + list(argv))
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 16, 70, 0, 0))
        self.seen, self.done = b"", None

    def pump(self, seconds=0.05):
        if select.select([self.fd], [], [], seconds)[0]:
            try:
                self.seen += os.read(self.fd, 65536)
            except OSError:
                time.sleep(seconds)
                return False
        return True

    def has(self, want, seconds=10):
        end = time.monotonic() + seconds
        while want.encode() not in self.seen and time.monotonic() < end:
            self.pump()
        return want.encode() in self.seen

    def press(self, text):
        os.write(self.fd, text.encode())

    def clear(self):
        while select.select([self.fd], [], [], 0)[0] and self.pump(0):
            pass
        self.seen = b""

    def wait(self, seconds=10):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.pump()
            pid, status = os.waitpid(self.pid, os.WNOHANG)
            if pid:
                self.done = os.waitstatus_to_exitcode(status)
                return self.done
        os.kill(self.pid, signal.SIGKILL)
        os.waitpid(self.pid, 0)

    def end(self):
        if self.done is None:
            os.kill(self.pid, signal.SIGHUP)
            self.wait()


def put(path, text, mode=None):
    with open(path + ".new", "w") as f:
        f.write(text)
    if mode:
        os.chmod(path + ".new", mode)
    os.replace(path + ".new", path)


root = os.path.abspath("plugins")
os.makedirs(root)
config = os.path.join(os.environ["XDG_CONFIG_HOME"], "dactyl", "init.lua")
os.makedirs(os.path.dirname(config), exist_ok=True)
probe = root + "/probe.sh"
put(probe, """#!/bin/sh
[ -e "$PROBE_DIR/break" ] && { echo broken-now; exit 3; }
env | grep -E '^(DACTYL|PROBE)' | sort > "$PROBE_DIR/env.$$"
echo "args: $*"
echo "up pid=$$ $PROBE_WORD"
trap 'echo saved >> "$PROBE_DIR/stopped"; exit 0' TERM
read line
[ "$line" = fail ] && exit 7
exit 0
""", 0o755)

BASE = '''rex.set("dactyl.plugin_backoff", "0.4,0.4")
rex.plugin{ name = "probe", command = { %s, "one", "{flavor}", %s },
  env = { PROBE_DIR = %s, PROBE_WORD = %s }, settings = { token = "s3cret" },
  flavors = { { flavor = "test.probe", options_schema = { type = "object" } } } }
'''


def configure(word="first", extra="two", more=""):
    q = json.dumps
    put(config, BASE % (q(probe), q(extra), q(root), q(word)) + more)


with open(root + "/mod.lua", "w") as f:
    f.write('rex.block_type{ name = "test.mod.hello", title = "Hello", draw = function() return rex.tui.text("from a module") end }\n')
shutil.copy(root + "/mod.lua", os.path.join(os.path.dirname(config), "mod.lua"))
configure(more='rex.plugin{ name = "off", command = { "/bin/true" }, enabled = false }\nrex.plugin{ name = "wrong" }\n'
          'rex.plugin{ name = "old", program = "/bin/true" }\nrex.plugin{ name = "rel", command = { "true" } }\n'
          'rex.plugin{ name = "lua", module = "mod" }\n')

code, out, err = rex("config", "check")
check("check lists plugins", "plugins: 3" in out and "probe: " in out and "off: /bin/true, disabled" in out
      and "lua: Lua module mod, " in out, out + err)
check("check omits arguments, environment and settings", "s3cret" not in out and "two" not in out, out)
check("mistakes are noted and left out", "wrong: give one of command or module" in out and "old: unknown field program" in out
      and "must be an absolute path" in out and code == 0, out)
data = rexj("config", "check", "--json")
check("check json", [(p["name"], p["enabled"]) for p in data.get("plugins", [])] == [("probe", True), ("off", False), ("lua", True)], data)

types = {t["flavor"]: t for t in rexj("block", "types", "--json")["block_types"]}
check("block types lists plugin flavors", types.get("test.probe", {}).get("plugin") == "probe" and "test.mod.hello" in types
      and types.get("dactyl.plugin.off", {}).get("state") == "unavailable: plugin_disabled", types)


def creators():
    return {c["name"]: c for c in rexj("api", "call", "block_creator.list").get("creators", [])}


found = creators()
check("block_creator.list", found["test.probe"]["plugin"] == "probe" and "availability" not in found["test.probe"]
      and found["test.probe"]["flavors"][0]["options_schema"] == {"type": "object"}
      and found["test.mod"]["plugin"] == "lua" and found["test.mod"]["flavors"][0]["name"] == "hello"
      and found["dactyl.plugin"]["availability"]["reason"] == "plugin_disabled"
      and "plugin" not in found["com.superlogical.terminal"], found)
said = "print(\"a line\") io.write(\"half a line\")\n"
with open(config) as f:
    before = f.read()
put(config, said + before)
check("a file that prints still loads", sorted(creators()) == sorted(found), creators())
for argv in (["config", "check", "--json"], ["actions", "--json"], ["keymap", "--json"]):
    code, out, err = run(LUA, *argv)
    check("and %s prints json alone" % argv[0], out[:1] in "[{" and json.loads(out) is not None and "half a line" in err, (out, err))
code, out, err = run(BLOCK, "types", "--json")
check("and dactyl-block types", "test.mod.hello" in out and out[:1] == "{" and "a line" in err, (out, err))
put(config, before)
t = Term(BLOCK, "run", "test.mod.hello", "--config", config, "--id", "mod")
check("a lua module plugin's block runs", t.has("from a module"), t.seen)
t.press("\x03")
t.wait()
code, out, err = rex("block", "new", "dactyl.plugin.off")
check("a disabled plugin creates nothing", code == 1 and "block_unavailable" in err, err)
code, out, err = rex("api", "call", "server.plugin_restart", '{"name":"off"}')
check("restart of a disabled plugin", "plugin_disabled" in err, err)
code, out, err = rex("api", "call", "server.plugin_restart", '{"name":"nobody"}')
check("restart of an unknown plugin", code == 3 and "plugin_not_found" in err, err)

# in a pty: what the program is given, crashes, back-off, giving up and restarting
configure()


def block(flavor="test.probe", ident="probe-1", options='{"n": 5}'):
    return Term(PLUGINS, "run", flavor, "--config", config, "--id", ident, "--options", options)


def pids(t):
    return [w.split("=")[1] for w in t.seen.decode("utf-8", "replace").split() if w.startswith("pid=")]


t = block()
check("the program runs in the terminal", t.has("first"), t.seen)
check("arguments and placeholders", t.has("args: one test.probe two"), t.seen)
env = dict(line.split("=", 1) for line in open("%s/env.%s" % (root, pids(t)[-1])).read().splitlines())
check("environment", env["DACTYL_BLOCK_FLAVOR"] == "test.probe" and json.loads(env["DACTYL_BLOCK_OPTIONS"]) == {"n": 5}
      and env["DACTYL_PLUGIN"] == "probe" and env["DACTYL_SESSION_ID"].startswith("session:")
      and env["DACTYL_BLOCK_ID"] and json.loads(env["DACTYL_PLUGIN_SETTINGS"]) == {"token": "s3cret"}
      and env["DACTYL_BLOCK_STATE"].endswith("probe-1.state"), env)

first = pids(t)[-1]
t.clear()
check("restart", rex("api", "call", "server.plugin_restart", '{"name":"probe"}')[0] == 0)
check("restart starts the program again in the same terminal", t.has("up pid=") and pids(t)[-1] != first, t.seen)
check("and lets the old one save first", os.path.exists(root + "/stopped"))

put(root + "/break", "")
t.clear()
t.press("fail\r")
check("a failing program is reported", t.has("probe crashed (exited with status 7). Starting again"), t.seen)
check("it gives up after the back-off", t.has("probe gave up after 3 crashes (exited with status 3)"), t.seen)
status = rexj("server", "status", "--json").get("plugins")
check("server status", status and status[0]["availability"]["reason"] == "plugin_failed" and status[0]["restarts"] == 3
      and "status 3" in status[0]["last_error"]["message"], status)
check("server status text", "plugin: probe: unavailable: plugin_failed" in rex("server", "status")[1])
check("creator is unavailable", creators()["test.probe"]["availability"]["reason"] == "plugin_failed", creators())
code, out, err = rex("block", "new", "test.probe")
check("block new is refused", code == 1 and "block_unavailable" in err, err)
code, out, err = run(LUA, "do", "-e", 'print(select(2, rex.session.new_window{ layout = rex.layout.block{ flavor = "test.probe" } }))')
check("a layout is refused", "block_unavailable" in out, out + err)
os.unlink(root + "/break")
t.clear()
t.press("r")
check("r tries again", t.has("up pid="), t.seen)
put(root + "/break", "")
t.press("fail\r")
check("it gives up again", t.has("gave up after 3 crashes"), t.seen)
os.unlink(root + "/break")
put(config, "rex.plugin{ name = \n")
t.has("init.lua:")
t.clear()
t.press("r")
check("r with a broken configuration file keeps the block and says why", t.has("The configuration was not loaded. init.lua:"), t.seen)
configure()
time.sleep(1)
t.clear()
t.press("r")
check("and works once the file is right", t.has("up pid="), t.seen)
check("and clears the count", until(lambda: "availability" not in rexj("server", "status", "--json")["plugins"][0]))
t.press("\r")
check("status 0 ends the block", t.wait() == 0, t.seen)

# watching and reloading
t = block()
t.has("first")
first = pids(t)[-1]
t.clear()
put(config, open(config).read() + "-- a comment\n")
time.sleep(1.5)
t.pump(0.2)
check("an unchanged declaration is left running", b"up pid=" not in t.seen and os.path.exists("/proc/" + first), t.seen)
t.clear()
configure(word="second")
check("a changed declaration restarts in place", t.has("second"), t.seen)
second = pids(t)[-1]
t.clear()
put(config, "rex.plugin{ name = \n")
check("a broken file keeps the old version", t.has("Still running the old version") and os.path.exists("/proc/" + second), t.seen)
code, out, err = rex("config", "reload")
check("reload reports the error", code == 1 and "error" in out, out + err)
configure(word="second", more='rex.set("dactyl.watch", false)\n')
time.sleep(1.2)
t.clear()
configure(word="third", more='rex.set("dactyl.watch", false)\n')
time.sleep(1.5)
t.pump(0.2)
check("watching can be turned off", b"third" not in t.seen, t.seen)
code, out, err = rex("config", "reload")
check("reload says its generation", code == 0 and out.startswith("generation: "), out + err)
check("reload applies the change", t.has("third"), t.seen)
third = pids(t)[-1]
t.clear()
with open(probe, "a") as f:
    f.write("# a new version\n")
rex("config", "reload")
check("reload restarts a changed program", t.has("up pid=") and pids(t)[-1] != third, t.seen)
t.clear()
put(config, "-- nothing\n")
rex("config", "reload")
check("a removed plugin stops and keeps its pane", t.has("no longer declared"), t.seen)
configure()
check("declaring it again brings it back", t.has("up pid="), t.seen)
t.end()
check("closing the terminal ends the program", until(lambda: not os.path.exists("/proc/" + pids(t)[-1])))

# in dactyl-core terminals
base = rexj("new", "plugins", "--json", "--", "sleep", "600")["block_ids"][0]
code, out, err = rex("block", "new", "-b", base, "test.probe", '{"n": 1}', "--json")
made = json.loads(out)["block_ids"][0] if code == 0 else ""
check("block new", made.startswith("block:t"), out + err)


def screen():
    return rex("block", "capture", "-b", made)[1]


check("it draws there", until(lambda: "up pid=" in screen()), screen())
argv = rexj("block", "new", "test.probe", "--print").get("argv", [])
check("the program line carries the block's title", argv[3:7] == ["run", "test.probe", "--title", "Probe"], argv)
listen = subprocess.Popen([LUA, "do", "-e", 'for _, n in ipairs{"plugins_changed", "block_creators_changed"} do '
                           'rex.on(n, function(c, e) print(e.type) io.stdout:flush() end) end', "--for", "20s"],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
events = subprocess.Popen([sys.executable, "-B", REX, "events", "--json"], stdout=subprocess.PIPE, text=True)
time.sleep(1.5)
rex("block", "send", "-b", made, "--submit", "fail")
heard, seen = set(), ""
end = time.monotonic() + 10
while time.monotonic() < end and len(heard) < 2:
    if select.select([listen.stdout], [], [], 0.2)[0]:
        heard.add(listen.stdout.readline().strip())
check("scripts hear the two events", heard >= {"plugins_changed", "block_creators_changed"}, heard)
while select.select([events.stdout], [], [], 1)[0] and "plugins_changed" not in seen:
    seen += os.read(events.stdout.fileno(), 65536).decode()
check("rex events shows them", "plugins_changed" in seen, seen)
listen.kill()
events.kill()
listen.wait()
events.wait()
check("the crashed block comes back in its pane", until(lambda: screen().count("up pid=") >= 2), screen())
ls = rexj("block", "ls", "-A", "--json")["blocks"]
check("it is still the same block", made in [b["block_id"] for b in ls], ls)
rex("block", "close", made, base)

# a lua block
counter = os.path.join(root, "counter.lua")


def lua_block(word):
    put(counter, '''rex.block_type{ name = "test.counter",
  init = function(self) self.state.starts = (self.state.starts or 0) + 1 end,
  keys = { x = function(self) self.state.pressed = (self.state.pressed or 0) + 1 end },
  draw = function(self)
    return rex.tui.text("%s starts=" .. self.state.starts .. " pressed=" .. (self.state.pressed or 0) .. " opt=" .. tostring(self.options.tag))
  end }
''' % word)


lua_block("alpha")
put(config, 'dofile(%s)\n' % json.dumps(counter))
t = Term(BLOCK, "run", "test.counter", "--config", config, "--id", "counter", "--options", '{"tag": "kept"}')
check("lua block runs", t.has("alpha starts=1 pressed=0 opt=kept"), t.seen)
t.press("x")
t.has("pressed=1")
t.clear()
lua_block("beta")
check("a changed lua file restarts the block with its options and state", t.has("beta starts=2 pressed=1 opt=kept"), t.seen)
check("with a notice", t.has("Reloaded."), t.seen)
t.clear()
put(counter, "rex.block_type{ name = \n")
check("a broken lua file keeps the old block", t.has("Still running the old version"), t.seen)
t.press("x")
check("which still works", t.has("pressed=2"), t.seen)
t.clear()
lua_block("beta")
time.sleep(1.5)
t.pump(0.2)
check("restoring the file does not restart it", b"starts=3" not in t.seen, t.seen)
rex("config", "reload")
time.sleep(1)
t.pump(0.2)
check("reload leaves an unchanged block running", b"starts=3" not in t.seen, t.seen)
t.press("\x03")
check("ctrl+c still quits after a reload", t.wait() == 0, t.seen)

# a plugin written for rex: the same file runs on rex, see API.md
wire = os.path.join(HERE, "rex_plugin.py")
log = root + "/wire.log"
ran = root + "/plain.ran"
plain = root + "/plain.sh"
put(plain, "#!/bin/sh\necho x >> %s\n" % ran, 0o755)
WIRED = ("rex.plugin{ name = \"wire\", command = { %s }, env = { WIRE_LOG = %s } }\n" % (json.dumps(wire), json.dumps(log))
         + "rex.plugin{ name = \"plain\", command = { %s } }\n" % json.dumps(plain))
put(config, WIRED)


def received():
    try:
        with open(log) as f:
            found = [json.loads(line) for line in f]
    except OSError:
        return []
    return [m["type"] + (":" + m["method"] if "method" in m else "") for m in found if m["type"] not in ("ping", "block.event")]


found = creators()
made_by = found.get("example.wire", {})
check("a rex plugin offers the creators it names", made_by.get("plugin") == "wire" and made_by["flavors"][0]["flavor"] == "example.wire.counter"
      and made_by["flavors"][0]["options_schema"]["properties"]["from"] == {"type": "integer"}
      and (made_by["title"], made_by["description"]) == ("Wire", "counts, over rex's plugin pipes")
      and sorted(made_by["api"]["methods"]) == ["add", "leave", "refuse"], found)
check("and their schemas as it wrote them", {k: m.get("input_schema") for k, m in made_by["api"]["methods"].items()}
      == {"add": {"type": "object"}, "refuse": {"properties": {}}, "leave": {}}, made_by)
check("a program that says nothing keeps dactyl's flavor", found.get("dactyl.plugin", {}).get("plugin") == "plain", found)
creators()
check("and it was asked once", open(ran).read() == "x\n", open(ran).read())


def starts(text):
    """the plugins started by reading the file, and the creators it offers"""
    for name in ("quiet", "loud"):
        if os.path.exists(root + "/%s.ran" % name):
            os.unlink(root + "/%s.ran" % name)
    put(config, text)
    offers = creators()
    rex("block", "types")
    rex("server", "status")
    rex("config", "reload")
    return [n for n in ("quiet", "loud") if os.path.exists(root + "/%s.ran" % n)], offers


def entry(name, more="", program=None):
    # a new argument each time, so no earlier answer is reused
    entry.count += 1
    return "rex.plugin{ name = %s, command = { %s, \"%d\" }%s }\n" % (
        json.dumps(name), json.dumps(program or root + "/%s.sh" % name), entry.count, more)


entry.count = 0
for name in ("quiet", "loud"):
    put(root + "/%s.sh" % name, "#!/bin/sh\necho x >> %s/%s.ran\necho %s is up\nread line\n" % (root, name, name), 0o755)
ran_now, offers = starts(entry("quiet", ", probe = false") + entry("loud"))
check("probe = false keeps a program from being started", ran_now == ["loud"], ran_now)
check("and it is listed under dactyl's contract", "quiet" in [f["name"] for f in offers.get("dactyl.plugin", {}).get("flavors", [])], offers)
t = block("dactyl.plugin.quiet", "quiet", "{}")
check("its block starts it", t.has("quiet is up") and os.path.exists(root + "/quiet.ran"), t.seen)
t.end()
off = 'rex.set("dactyl.plugin_probe", false)\n'
ran_now, offers = starts(entry("quiet") + entry("loud", ", probe = true") + off)
check("the setting covers every entry that has no probe of its own", ran_now == ["loud"], ran_now)
ran_now, offers = starts(entry("quiet", ', probe = true, flavors = { "dactyl.plugin.quiet" }') + entry("loud"))
check("an entry with flavors is never probed", ran_now == ["loud"], ran_now)
ran_now, offers = starts(entry("wire", ", probe = false", wire))
check("a rex plugin that is not probed is taken for dactyl's contract", "example.wire" not in offers
      and offers.get("dactyl.plugin", {}).get("plugin") == "wire", offers)
put(config, entry("quiet", ", probe = 1") + 'rex.plugin{ name = "lua", module = "mod", probe = false }\n')
out = rex("config", "check")[1]
check("a wrong probe is noted", "quiet: probe is true or false" in out and "lua: probe is for a command" in out, out)
put(config, WIRED)
open(log, "w").close()
base = rexj("new", "wire", "--json", "--", "sleep", "600")["block_ids"][0]
code, out, err = rex("block", "new", "-b", base, "example.wire.counter", '{"from": 5}', "--json")
made = json.loads(out)["block_ids"][0] if code == 0 else ""
check("a block of a rex plugin", made.startswith("block:t"), out + err)


def call(*argv):
    return rex("block", "call", *argv, "-b", made)


check("the pane shows what it prints", until(lambda: "counter from 5" in screen()), screen())
check("a method answers", until(lambda: call("add", '{"n": 2}')[1].strip() == '{"count":7}'), call("add", '{"n": 0}'))
code, out, err = call("refuse")
check("a method's error is shown", code == 1 and "bad_request: not this time" in err, err)
code, out, err = call("nosuch")
check("an unknown method", code == 1 and "nosuch" in err, err)
check("inspect lists the methods", "refuse" in rex("block", "inspect", made)[1], rex("block", "inspect", made))
check("restart of a rex plugin", rex("api", "call", "server.plugin_restart", '{"name":"wire"}')[0] == 0)
check("it is restored with what it saved", until(lambda: "counter back at 7" in screen()), screen())
check("and answers again", until(lambda: call("add")[1].strip() == '{"count":8}'), call("add"))
code, out, err = call("leave")
check("an exit is a crash", code == 1 and until(lambda: "crashed (exited with status 3)" in screen()), err + screen())
check("and it comes back", until(lambda: received().count("block.restore") == 2 and "counter back at 7" in screen()), screen())
until(lambda: received().count("block.snapshot") >= 3)
check("the messages it got", received()[:3] == ["hello", "block.create", "block.snapshot"]
      and {"block.call:add", "block.call:refuse", "block.call:leave", "shutdown"} <= set(received()), received())
rex("block", "send-key", "-b", made, "q")
check("q closes the block", until(lambda: "block.close" in received()), received())
rex("block", "close", base)

# the examples
put(config, 'dofile(%s)\n' % json.dumps(EXAMPLES + "/init.lua"))
t = block("example.demo.clock", "clock", '{"zones": ["UTC", "Asia/Tokyo"]}')
check("clock example", t.has("World clock") and t.has("Tokyo"), t.seen)
t.press("q")
check("clock quits", t.wait() == 0, t.seen)
t = block("example.demo.meter", "meter", '{"demo": true}')
check("meter example", t.has("/data") and t.has(" 92%"), t.seen)
t.press("q")
check("meter quits", t.wait() == 0, t.seen)
if shutil.which("go"):
    built = os.path.join(root, "go")
    os.makedirs(built)
    shutil.copy(EXAMPLES + "/logtail.go", built)
    env = dict(os.environ, GOCACHE=built + "/cache", GOPATH=built + "/path", GOPROXY="off", GOTOOLCHAIN="local", GOFLAGS="")
    p = subprocess.run(["go", "build", "-o", "logtail", "logtail.go"], cwd=built, env=env, capture_output=True, text=True, timeout=180)
    check("go example builds", p.returncode == 0, p.stderr)
    put(built + "/demo.log", "alpha started\nbeta failed\n")
    put(config, 'rex.plugin{ name = "tail", command = { %s } }\n' % json.dumps(built + "/logtail"))
    t = block("dactyl.plugin.tail", "tail", json.dumps({"file": built + "/demo.log"}))
    check("log tail example", t.has("beta failed"), t.seen)
    t.clear()
    t.press("/fail\r")
    check("it filters", t.has("filter: fail") and t.has("beta failed"), t.seen)
    t.clear()
    t.press("q")
    check("log tail quits", t.wait() == 0, t.seen)
else:
    print("skipped: the go example, no go on PATH")

os.unlink(config)
if failed:
    print("FAIL: %d of %d plugin checks" % (failed, passed + failed))
    sys.exit(1)
print("ok   %d plugin checks" % passed)
