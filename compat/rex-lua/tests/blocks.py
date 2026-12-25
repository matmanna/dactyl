#!/usr/bin/env python3
"""drives dactyl-block in a pty and in a dactyl-core terminal. run by smoke.sh, which sets up the throwaway server"""
import fcntl, json, os, pty, select, signal, stat, struct, subprocess, sys, termios, time

HERE = os.path.dirname(os.path.abspath(__file__))
BLOCK = os.path.join(HERE, "..", "dactyl-block")
LUA = os.path.join(HERE, "..", "dactyl-lua")
REX = os.path.join(HERE, "..", "..", "rex-cli", "rex")
FILES = os.path.abspath(os.path.join(HERE, "..", "examples", "files.lua"))
TASKS = os.path.abspath(os.path.join(HERE, "..", "examples", "tasks.lua"))
READING = os.path.abspath(os.path.join(HERE, "..", "examples", "reading.lua"))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from screen import Screen
RUNTIME, STATE = os.environ["XDG_RUNTIME_DIR"], os.environ["XDG_STATE_HOME"]
if os.environ.get("DC_SESSION") != "rexlua" or RUNTIME.startswith("/run/"):
    sys.exit("run this through smoke.sh")

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL: %s %s" % (name, str(detail)[-700:]))


def run(*argv):
    p = subprocess.run(list(argv), capture_output=True, text=True, timeout=30)
    return p.returncode, p.stdout, p.stderr


def until(test, seconds=8):
    end = time.monotonic() + seconds
    while True:
        value = test()
        if value or time.monotonic() > end:
            return value
        time.sleep(0.05)


class Term:
    def __init__(self, *argv):
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.execv(sys.executable, [sys.executable, "-B", BLOCK, "run"] + list(argv))
        self.screen = Screen(60, 16)
        self.resize(60, 16)
        self.seen, self.status = b"", None

    def resize(self, cols, rows):
        self.screen.resize(cols, rows)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    def pump(self, seconds=0.05):
        if select.select([self.fd], [], [], seconds)[0]:
            try:
                data = os.read(self.fd, 65536)
                self.seen += data
                self.screen.feed(data)
            except OSError:
                time.sleep(seconds)

    def frame(self):
        return self.screen.text()

    def expect(self, want, seconds=8):
        end = time.monotonic() + seconds
        while want not in self.frame() and time.monotonic() < end:
            self.pump()
        return want in self.frame()

    def press(self, text):
        self.seen = self.seen[-4096:]
        os.write(self.fd, text.encode())

    def wait(self, seconds=8):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.pump()
            pid, status = os.waitpid(self.pid, os.WNOHANG)
            if pid:
                self.pump()
                return os.waitstatus_to_exitcode(status)
        os.kill(self.pid, signal.SIGKILL)
        os.waitpid(self.pid, 0)


def call(ident, method, args=None):
    code, out, err = run(BLOCK, "call", "--id", ident, method, json.dumps(args or {}))
    return (json.loads(out) if out.strip() else None) if code == 0 else err


root = os.path.abspath("tree")
os.makedirs(root + "/beta/inner")
os.makedirs(root + "/alpha")
for name in ("zed.txt", ".secret", "bad\x1b[31mname"):
    open(os.path.join(root, name), "w").close()
options = json.dumps({"working_dir": root})

t = Term(FILES, "--id", "files", "--options", options)
check("draws the folder", t.expect("> alpha/") and "zed.txt" in t.frame() and "enter open" in t.frame(), t.frame())
check("hides dot files", ".secret" not in t.frame())
check("control bytes in names are replaced", "bad?[31mname" in t.frame(), t.frame())
sock = os.path.join(RUNTIME, "dactyl-block", "files.sock")
check("socket is owner only", stat.S_IMODE(os.stat(sock).st_mode) == 0o600
      and stat.S_IMODE(os.stat(os.path.dirname(sock)).st_mode) == 0o700)
t.press("j")
check("key moves", t.expect("> beta/"), t.frame())
t.press("\r")
check("enter opens a folder", t.expect("> inner/"), t.frame())
t.press("h")
check("parent keeps the place", t.expect("> beta/"), t.frame())
t.press("/ze")
check("filter", t.expect("filter: ze_") and "> zed.txt" in t.frame() and "alpha" not in t.frame(), t.frame())
t.press("\x7f\x7f")
check("filter erases", t.expect("alpha/"), t.frame())
t.press("\x1b")
check("esc clears the filter", until(lambda: (t.pump(), "filter:" not in t.frame() and "alpha/" in t.frame())[1]), t.frame())
t.press(".")
check("shows dot files", t.expect(".secret"), t.frame())
t.resize(30, 8)
os.kill(t.pid, signal.SIGWINCH)
check("redraws after a resize", t.expect("enter open  h up  / filter"), t.frame())

events = subprocess.Popen([BLOCK, "events", "--id", "files"], stdout=subprocess.PIPE, text=True)
time.sleep(0.5)
check("call a method", call("files", "go_to", {"path": root + "/beta"}) == {"dir": root + "/beta"})
check("a call redraws", t.expect("> inner/"), t.frame())
check("method error", "not a folder" in str(call("files", "go_to", {"path": "nope"})))
check("unknown method", "no method named" in str(call("files", "nope")))
check("list", "files" in run(BLOCK, "list")[1].split())
call("files", "go_to", {"path": root})
call("files", "filter", {"text": "zed"})
call("files", "open")
got = events.stdout.readline() if until(lambda: select.select([events.stdout], [], [], 0)[0]) else ""
check("emitted event reaches a listener", '"picked"' in got and "zed.txt" in got, got)
events.kill()
events.wait()
saved = os.path.join(STATE, "dactyl", "blocks", "files.json")
check("state saved while running", until(lambda: os.path.exists(saved) and '"zed.txt"' in open(saved).read()))
call("files", "filter", {})
call("files", "go_to", {"path": root})
call("files", "down")
t.press("q")
check("q quits and restores the screen", t.wait() == 0 and b"\x1b[?25h\x1b[?1049l" in t.seen, t.seen[-200:])
check("socket removed", not os.path.exists(sock))

t = Term(FILES, "--id", "files")
check("state restored", t.expect("> beta/") and root[:50] in t.frame(), t.frame())
check("state file is owner only", stat.S_IMODE(os.stat(saved).st_mode) == 0o600)
second = run(sys.executable, "-c", "import pty,sys,os; sys.exit(os.waitstatus_to_exitcode(pty.spawn(sys.argv[1:])))",
             BLOCK, "run", FILES, "--id", "files")
check("a second block with the same id is refused", second[0] != 0 and "already running" in second[1], second)
os.kill(t.pid, signal.SIGTERM)
check("sigterm exits cleanly", t.wait() == 0 and b"\x1b[?1049l" in t.seen)

with open("probe.lua", "w") as f:
    f.write("""rex.block_type{
  name = "test.probe",
  init = function(self)
    self.state.ticks, self.state.seen = 0, {}
    rex.every(0.1, function() self.state.ticks = self.state.ticks + 1 end)
  end,
  events = {
    ping = function(self, ev) self.state.seen[#self.state.seen + 1] = "ping " .. tostring(ev.n) end,
    block_created = function(self) self.created = true end,
  },
  methods = {
    get = function(self) return { ticks = self.state.ticks, seen = self.state.seen, created = self.created or false } end,
    boom = function() error("boom") end,
  },
  keys = { x = function(self) error("key failed") end },
  draw = function(self)
    rex.fs.list("/")
    return rex.tui.text("never")
  end,
}
""")
t = Term(os.path.abspath("probe.lua"), "--id", "probe")
check("draw cannot use the disk", t.expect("rex.fs cannot be used in draw"), t.frame())
t.press("x")
check("a key error is shown", t.expect("key failed"), t.frame())
check("send an event", run(BLOCK, "send", "--id", "probe", "ping", '{"n": 3}')[0] == 0)
run("dcore", "run", "--bg", "--no-parent", "--", "sleep", "5")
check("timers, sent events and terminal events", until(lambda: (lambda r: isinstance(r, dict) and r["ticks"] > 1
      and r["seen"] == ["ping 3"] and r["created"])(call("probe", "get"))), call("probe", "get"))
check("a failing method answers", "boom" in str(call("probe", "boom")))
t.press("\x03")
check("ctrl+c quits", t.wait() == 0)

eager = os.path.abspath("eager.lua")
with open(eager, "w") as f:
    f.write('rex.block_type{ name = "test.eager", init = function() rex.every(0.000001, function() end) end,\n'
            '  events = { block_created = function(self) self.created = "heard one" end },\n'
            '  draw = function(self) return rex.tui.text(self.created or "ready") end }\n')
t = Term(eager, "--id", "eager")
t.expect("ready")
run("dcore", "run", "--bg", "--no-parent", "--", "sleep", "1")
check("a timer that is always due does not keep events out", t.expect("heard one"), t.frame())
t.press("\x03")
t.wait()

stuck = os.path.join(os.environ["XDG_CONFIG_HOME"], "stuck.lua")
with open(stuck, "w") as f:
    f.write('rex.block_type{ name = "test.stuck", draw = function() return rex.tui.text("ready") end,\n'
            '  on_key = function(self, key) if key == "x" then while true do end end end }\n')
for how in ("ctrl+c", signal.SIGTERM, signal.SIGHUP):
    t = Term(stuck, "--id", "stuck")
    drew = t.expect("ready")
    t.press("x")
    time.sleep(0.3)
    if how == "ctrl+c":
        t.press("\x03")
    else:
        os.kill(t.pid, how)
    check("a stuck block stops on %s" % how, drew and t.wait() == 1, t.status)
    check("and removes its socket", not run(BLOCK, "list")[1].strip())

def lua_file(name, text):
    with open(name, "w") as f:
        f.write(text)
    return os.path.abspath(name)


def pid_gone(pid):
    try:
        with open("/proc/%d/stat" % pid) as f:
            return f.read().rsplit(")", 1)[1].split()[0] == "Z"
    except OSError:
        return True


def reaches(t, want, seconds=8):
    return until(lambda: (t.pump(), want in t.frame())[1], seconds)


# a file named like a type, in the current folder, must not run in its place
lua_file("test.named", 'rex.block_type{ name = "test.named", draw = function() return rex.tui.text("planted") end }\n')
real = lua_file("named.lua", 'rex.block_type{ name = "test.named", draw = function() return rex.tui.text("genuine") end }\n')
t = Term("test.named", "--config", real)
check("a type name is not read as a file", t.expect("genuine") and "planted" not in t.frame(), t.frame())
t.press("\x03")
t.wait()
code, out, err = run(sys.executable, "-c", "import pty,sys,os; sys.exit(os.waitstatus_to_exitcode(pty.spawn(sys.argv[1:])))",
                     BLOCK, "run", "test.named")
check("without --config a bare name is still a type", "planted" not in out and "no such file" in out + err, out + err)
os.unlink("test.named")

bad = lua_file("bad.lua", r"""rex.block_type{
  name = "test.bad",
  init = function(self) self.state.kept = 1 end,
  methods = {
    nan = function() return { x = 0/0 } end,
    poison = function(self) self.state.x = 0/0 end,
    heal = function(self) self.state.x = nil end,
    emit = function(self) self:emit("x", { y = 1/0 }) end,
    shape = function(self) self.odd = true end,
    fail = function() return nil, "no \27[31mcolour" end,
    fs = function(self, args)
      local out = {}
      local _, a = rex.fs.read("pipe")
      local _, b = rex.fs.write("pipe", "x")
      local _, c = rex.fs.list()
      local _, d = rex.fs.write("kept.txt")
      return { a, b, c, d }
    end,
    rw = function()
      rex.fs.write("note.txt", "a longer first line")
      rex.fs.write("note.txt", "short")
      return { text = rex.fs.read("note.txt") }
    end,
    log = function() print("seen \27[2J") end,
    fds = function()
      for _ = 1, 30 do rex.exec({ "true" }) end
      return { n = #rex.fs.list("/proc/self/fd") }
    end,
  },
  draw = function(self)
    if self.odd then
      return { { kind = "list", items = { "a" }, selected = "x" }, { kind = "hints", hints = "no" },
        { kind = "hints", hints = { 1 } }, { kind = "text", text = "odd\tdrawn", style = { 1 }, wrap = true } }
    end
    return rex.tui.text("ready")
  end,
}
""")
os.mkfifo("pipe")
with open("kept.txt", "w") as f:
    f.write("untouched")
t = Term(bad, "--id", "bad")
t.expect("ready")
check("a result that is not json is an error", "not finite" in str(call("bad", "nan")))
check("and the block stays", "bad" in run(BLOCK, "list")[1].split())
call("bad", "poison")
check("state that cannot be saved is shown", reaches(t, "cannot draw or save"), t.frame())
call("bad", "heal")
check("a payload that is not json is an error", "not finite" in str(call("bad", "emit")))
call("bad", "shape")
check("a tree of the wrong shape still draws", reaches(t, "odd  drawn"), t.frame())
code, out, err = run(BLOCK, "call", "--id", "bad", "fail")
check("a method error cannot drive the terminal", "colour" in err and "\x1b" not in err, repr(err))
got = call("bad", "fs")
check("fs refuses pipes and missing arguments", isinstance(got, list) and "not a regular file" in got[0]
      and len(got) == 4, got)
check("a write without data keeps the file", open("kept.txt").read() == "untouched")
check("fs writes and reads a file", call("bad", "rw") == {"text": "short"})
call("bad", "log")
log = open(os.path.join(STATE, "dactyl", "blocks", "bad.log")).read()
check("the log holds no escapes", "seen ?[2J" in log and "\x1b" not in log, repr(log))
first, second = call("bad", "fds"), call("bad", "fds")
check("commands do not leak descriptors", isinstance(second, dict) and second["n"] - first["n"] < 10, (first, second))
s = __import__("socket").socket(__import__("socket").AF_UNIX)
s.settimeout(5)
s.connect(os.path.join(RUNTIME, "dactyl-block", "bad.sock"))
s.sendall(b"[" * 100000 + b"\n")
check("a deeply nested message is refused", b'"ok": false' in s.recv(4096))
s.close()
s = __import__("socket").socket(__import__("socket").AF_UNIX)
s.settimeout(5)
s.connect(os.path.join(RUNTIME, "dactyl-block", "bad.sock"))
s.sendall(b'{"method": "nan", "args": {"n": NaN}}\n')
check("a message that is not json is refused", b'"ok": false' in s.recv(4096))
s.close()
check("and the block is still up", "bad" in run(BLOCK, "list")[1].split())
t.press("\x03")
check("then quits", t.wait() == 0)

busy = lua_file("busy.lua", 'rex.block_type{ name = "test.busy", init = function() rex.every(0.000001, function() end) end,\n'
                '  draw = function() return rex.tui.text("ready") end }\n')
for how in ("ctrl+c", signal.SIGTERM):
    t = Term(busy, "--id", "busy")
    drew = t.expect("ready")
    if how == "ctrl+c":
        t.press("\x03")
    else:
        os.kill(t.pid, how)
    check("a timer that is always due does not block %s" % how, drew and t.wait() == 0)

keeper = lua_file("keeper.lua", r"""rex.block_type{
  name = "test.keeper",
  init = function(self)
    self.state.n = self.state.n or 0
    self.state.items = self.state.items or { { done = false }, { done = false } }
  end,
  keys = {
    j = function(self) self.state.n = self.state.n + 1 end,
    t = function(self) self.state.items[2].done = true end,
    d = function(self) self.state.n = nil table.remove(self.state.items, 1) end,
    e = function(self) self.state.n = self.state.n + 1 error("oops") end,
    h = function() while true do end end,
    s = function(self) self.state.n = self.state.n + 1 rex.sleep(0.3) self.state.n = 100 while true do end end,
    x = function(self) self.state.x = 0/0 end,
  },
  draw = function(self) return rex.tui.text("n " .. tostring(self.state.n) .. " " .. tostring(self.state.items[#self.state.items].done)) end,
}
""")
kept_file = os.path.join(STATE, "dactyl", "blocks", "keeper.json")


def kept():
    try:
        with open(kept_file) as f:
            return json.load(f)
    except OSError:
        return None


def keeping(keys, shows, end):
    """what is saved when the block gets the keys one by one and then the signal, or the key"""
    if os.path.exists(kept_file):
        os.unlink(kept_file)
    t = Term(keeper, "--id", "keeper")
    t.expect("n 0")
    for key, want in zip(keys, shows):
        t.press(key)
        t.expect(want)
    # long enough for a key that hangs to have been read
    time.sleep(0.2)
    if isinstance(end, str):
        t.press(end)
    else:
        os.kill(t.pid, end)
    t.wait()
    return kept()


for end in ("\x03", signal.SIGTERM, signal.SIGHUP):
    got = keeping("jt", ("n 1", "n 1 true"), end)
    check("the last change is saved when the block ends with %r" % end,
          got == {"n": 1, "items": [{"done": False}, {"done": True}]}, got)
check("what is taken out of the state is not saved", keeping("td", ("true", "n nil"), signal.SIGTERM) == {"items": [{"done": True}]}, kept())
check("a change before an error is saved", keeping("je", ("n 1", "n 2"), signal.SIGTERM)["n"] == 2, kept())
check("a change is saved when the next callback hangs", keeping("jjh", ("n 1", "n 2", ""), signal.SIGTERM)["n"] == 2, kept())
check("and one made before a wait in a callback that hangs", keeping("s", ("n 1",), signal.SIGTERM)["n"] == 1, kept())
check("a value that is not json keeps the last good state", keeping("jx", ("n 1", "cannot draw or save"), signal.SIGTERM)["n"] == 1, kept())
os.unlink(kept_file)
t = Term(keeper, "--id", "keeper")
t.expect("n 0")
t.press("j")
t.expect("n 1")
check("a change is saved while the block is idle", until(lambda: (t.pump(), (kept() or {}).get("n") == 1)[1], 5), kept())
os.kill(t.pid, signal.SIGKILL)
t.wait()
t = Term(keeper, "--id", "keeper")
check("and is there after kill -9", t.expect("n 1"), t.frame())
t.press("\x03")
t.wait()

sleeper = lua_file("sleeper.lua", 'rex.block_type{ name = "test.sleeper", init = function(self)\n'
                   '    self.pid = rex.exec.start({ "sleep", "60" }).pid end,\n'
                   '  draw = function(self) return rex.tui.text("pid " .. self.pid .. ".") end }\n')
t = Term(sleeper, "--id", "sleeper")
t.expect("pid ")
child = int(t.frame().split("pid ")[1].split(".")[0])
t.press("\x03")
t.wait()
check("a command ends with its block", until(lambda: pid_gone(child)), child)

lost = dict(os.environ, DACTYL_LUA_BIN="/nonexistent/lua")
for argv in (("types", "--config", busy), ("run", busy)):
    p = subprocess.run([sys.executable, "-c", "import pty,sys,os; sys.exit(os.waitstatus_to_exitcode(pty.spawn(sys.argv[1:])))",
                        BLOCK] + list(argv), env=lost, capture_output=True, text=True, timeout=30)
    check("%s without lua says so" % argv[0], p.returncode != 0 and "cannot start" in p.stdout + p.stderr
          and "Traceback" not in p.stdout + p.stderr, p.stdout + p.stderr)
p = subprocess.run([REX, "block", "types"], env=dict(lost, DACTYL_LUA_CONFIG=busy), capture_output=True, text=True, timeout=30)
check("rex says why it has no lua types", p.returncode == 0 and "could not read block types" in p.stderr, p.stderr)
loop = lua_file("loop.lua", "while true do end\n")
p = subprocess.run([BLOCK, "types", "--config", loop], env=dict(os.environ, DACTYL_BLOCK_LOAD_LIMIT="1"),
                   capture_output=True, text=True, timeout=30)
check("a file that never loads is given up on", p.returncode != 0 and "did not finish" in p.stderr, p.stderr)


def loops():
    found = []
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open("/proc/%s/environ" % pid, "rb") as f:
                env = f.read()
            with open("/proc/%s/cmdline" % pid, "rb") as f:
                if f.read().endswith(b"rex.lua\0") and ("XDG_RUNTIME_DIR=" + RUNTIME).encode() in env:
                    found.append(pid)
        except OSError:
            pass
    return found


check("and leaves no lua behind", until(lambda: not loops()), loops())
p = subprocess.run([REX, "block", "new", "-H", "box", "test.busy"], env=dict(os.environ, DACTYL_LUA_CONFIG=busy),
                   capture_output=True, text=True, timeout=30)
check("a lua block is not started on another machine", p.returncode != 0 and "another machine" in p.stderr, p.stderr)

config = os.path.join(os.environ["XDG_CONFIG_HOME"], "dactyl", "init.lua")
os.makedirs(os.path.dirname(config), exist_ok=True)
with open(config, "w") as f:
    f.write('dofile(%s)\nrex.action{ name = "files", title = "Files", run = function(ctx, args)\n'
            '  local w = rex.session.new_window{ layout = rex.layout.block{ flavor = "dactyl.files",\n'
            '    options = { working_dir = args.dir } } }\n  return w.block_ids[1]\nend }\n' % json.dumps(FILES))
code, out, err = run(BLOCK, "types", "--json")
check("types", code == 0 and [x["flavor"] for x in json.loads(out)["block_types"]] == ["dactyl.files"], out + err)
code, out, err = run(REX, "block", "types")
check("rex block types", code == 0 and "dactyl.files" in out and ".terminal.shell" in out, out + err)
code, out, err = run(LUA, "do", "files", "dir=" + root)
check("an action opens a block", code == 0, out + err)
if code == 0:
    addr = json.loads(out).split(":", 1)[1]
    screen = until(lambda: (lambda s: s if "alpha/" in s else "")(run("dcore", "read", addr)[1]), 15)
    check("the block draws in a dactyl terminal", "> alpha/" in screen, run("dcore", "read", addr))
    run("dcore", "kill", addr)
    check("killing the terminal removes its socket", until(lambda: not run(BLOCK, "list")[1].strip()), run(BLOCK, "list"))

code, out, err = run(REX, "run", "--", "sleep", "30")
anchor = out.strip()
code, out, err = run(REX, "block", "new", "-b", anchor, "dactyl.files", options)
check("rex block new opens a block", code == 0 and until(lambda: run(BLOCK, "list")[1].strip(), 15), (anchor, out, err))
for ident in run(BLOCK, "list")[1].split():
    run(BLOCK, "call", "--id", ident, "quit")
check("a method can close the block", until(lambda: not run(BLOCK, "list")[1].strip()), run(BLOCK, "list"))

def settle(t, quiet=0.3):
    """read until nothing more arrives, then the screen as it stands"""
    size = -1
    while size != len(t.seen):
        size, end = len(t.seen), time.monotonic() + quiet
        while time.monotonic() < end:
            t.pump(0.02)
    return t.screen.shown


def repainted(t):
    """the screen after the block is made to draw all of it again"""
    before = t.seen.count(b"\x1b[H")
    os.kill(t.pid, signal.SIGWINCH)
    until(lambda: (t.pump(), t.seen.count(b"\x1b[H") > before)[1])
    return settle(t)


board = json.dumps({"count": 4000, "every": 0})
whole = json.dumps({"count": 4000, "every": 0, "all_rows": True})
few, every_row = Term(TASKS, "--id", "tasks", "--options", board), Term(TASKS, "--id", "tasks-whole", "--options", whole)
check("the task board draws", few.expect("4000 of 4000 tasks") and every_row.expect("4000 of 4000 tasks"), few.frame())
keys = ["j", "j", "k", "\x1b[6~", "\x1b[6~", "\x1b[6~", "\x1b[F", "k", "\x1b[H", " ", "p", "j", " ", "p", "s", "s", "/",
        "t", "i", "d", "e", "\r", "j", "\x1b", "s", "/", "z", "z", "z", "\x1b", "s"]
differs, partial = [], []
for number, key in enumerate(keys):
    for t in (few, every_row):
        t.press(key)
    shown = settle(few, 0.15)
    if shown != settle(every_row, 0.15):
        differs.append((number, key, few.frame(), every_row.frame()))
    if number % 3 == 0 and repainted(few) != shown:
        partial.append((number, key, few.frame()))
for ident in ("tasks", "tasks-whole"):
    call(ident, "refresh")
check("rows in view draw as every row does", not differs and settle(few) == settle(every_row), differs[:1])
check("changed rows leave the screen a full repaint would", not partial and repainted(few) == settle(few), partial[:1])
few.resize(40, 9)
every_row.resize(40, 9)
for t in (few, every_row):
    os.kill(t.pid, signal.SIGWINCH)
check("and after a resize", settle(few) == settle(every_row) and "tasks" in few.frame(), few.frame())
settle(few)
writes, before = few.screen.writes, call("tasks", "current")
os.write(few.fd, b"jjjjjjjj")
settle(few)
check("keys that arrive together make one redraw", few.screen.writes == writes + 1
      and call("tasks", "current")["id"] != before["id"], (few.screen.writes - writes, few.frame()))
for t in (few, every_row):
    t.press("q")
    t.wait()

long = lua_file("long.lua", r"""rex.block_type{
  name = "test.long",
  keys = { x = "shrink", j = "down" },
  init = function(self) self.at, self.total = 150, 200 end,
  methods = { shrink = function(self) self.total = 3 end, down = function(self) self.at = self.at + 40 end },
  draw = function(self)
    if self.total == 3 then
      return rex.tui.list{ count = 3, selected = 1, row = function(i)
        if i == 2 then return nil end
        if i == 3 then error("no third row") end
        return "one"
      end }
    end
    local items = {}
    for i = 1, self.total do items[i] = "item " .. i end
    return rex.tui.list{ items = items, selected = self.at }
  end,
}
""")
t = Term(long, "--id", "long")
check("a long list given as items shows the selected row", t.expect("> item 150"), t.frame())
t.press("j")
check("and scrolls", t.expect("> item 190") and "item 175" in t.frame(), t.frame())
t.press("x")
check("an error in a row function is shown", t.expect("draw failed") and "no third row" in t.frame(), t.frame())
t.press("\x03")
check("and the block still quits", t.wait() == 0)

# ---- method keys, self:input and the frame

t = Term(READING, "--id", "reading")
check("a draw prints into its frame", t.expect("[ ] the lua manual") and "2 items" in t.frame()
      and "a add" in t.frame().split("\n")[-1], t.frame())
t.press("a")
check("a method key asks on the bottom row", t.expect(" Add") and "a add" not in t.frame(), t.frame())
t.press("new bok\x1b[Do")
check("the prompt edits", t.expect("new book"), t.frame())
t.press("\r")
check("enter answers", t.expect("[ ] new book") and "3 items" in t.frame() and "a add" in t.frame(), t.frame())
t.press("r")
t.expect(" Rename new book")
t.press("nothing")
t.expect("nothing")
t.press("\x1b")
check("esc cancels", reaches(t, "a add") and "[ ] new book" in t.frame(), t.frame())
t.press("r")
t.expect(" Rename new book")
t.press("\x03")
check("ctrl+c closes the prompt and not the block", reaches(t, "a add") and "reading" in run(BLOCK, "list")[1].split(), t.frame())
t.press("azz\rk ")
check("keys typed with the answer go to the prompt, then to the block",
      t.expect("[x] new book") and "[ ] zz" in t.frame(), t.frame())
check("a call gives the arguments", call("reading", "add", {"text": "called"}) is None and t.expect("[ ] called"), t.frame())
check("a call without one is refused", "text" in str(call("reading", "add")) and "required" in str(call("reading", "add")))
t.press("q")
check("self:close from a method", t.wait() == 0)

asks = lua_file("asks.lua", r"""local answers = {}
local function shown(v) return v == nil and "nil" or "<" .. v .. ">" end
local function say(v) answers[#answers + 1] = v end
rex.block_type{
  name = "test.asks",
  create = function(self)
    self.cache.ticks = 0
    say("created " .. shown(self:input{ title = "Start" }))
    self:every(0.1, function() self.cache.ticks = self.cache.ticks + 1 end)
    self:after(0.1, function(block)
      say("timer got " .. shown(block:input{ title = "From a timer" }))
    end)
  end,
  draw = function(self, frame)
    local ok, err = pcall(self.input, self, { title = "no" })
    frame:print(1, 1, "ticks " .. self.cache.ticks .. (ok and " asked" or tostring(err):match(" draw cannot wait") or ""))
    for i, v in ipairs(answers) do frame:print(1, i + 1, v) end
    return "ignored"
  end,
  key = function(self, ev) say("key " .. ev.key .. " " .. shown(ev.text)) end,
  close = function(self) rex.fs.write("closed.txt", "closed") end,
  keys = { z = function() say("block z") end, ["?"] = "help", ["shift+/"] = "never", m = "never", Y = "yes" },
  methods = {
    help = function() say("help") end,
    never = function() say("never") end,
    yes = function() say("yes") end,
    p = { title = "P", keys = { "p", { key = "shift+y", args = { n = 1 } }, { key = "n", args = { n = "preset" } } },
      run = function(self, args)
        local ok, v = pcall(function() return self:input{ title = "In pcall", value = "x" } end)
        say("pcall " .. tostring(ok) .. " " .. shown(v) .. " " .. tostring(args.n))
      end },
    m = { title = "Meta", keys = "m", run = function(self)
      local t = setmetatable({}, { __index = function() return self:input{ title = "In metamethod" } end })
      say("meta " .. shown(t.anything))
    end },
    two = { title = "Two", keys = "w", run = function(self)
      say("two " .. shown(self:input{ title = "First" }) .. " " .. shown(self:input{ title = "Second" }))
    end },
  },
}
""")
t = Term(asks, "--id", "asks")
check("create can ask before the first draw", t.expect(" Start"), t.frame())
t.press("go\r")
check("and gets the answer", t.expect("created <go>"), t.frame())
check("a timer can ask", t.expect(" From a timer"), t.frame())
t.press("tm\r")
check("and is given the block", t.expect("timer got <tm>"), t.frame())
check("draw cannot ask", "draw cannot wait" in t.frame(), t.frame())
t.press("v")
check("key gets the key and its text", t.expect("key v <v>"), t.frame())
t.press("\x1b[A")
check("a named key has no text", t.expect("key up nil"), t.frame())
t.press("z?Y")
check("block keys come before key", t.expect("yes") and "block z" in t.frame() and "help" in t.frame()
      and "key z" not in t.frame() and "never" not in t.frame(), t.frame())
t.press("p")
check("self:input pauses inside pcall", t.expect(" In pcall"), t.frame())
before = t.frame().split("\n")[0]
until(lambda: t.pump(), 0.5)
check("timers wait while it waits", t.frame().split("\n")[0] == before, t.frame())
t.press("\r")
check("an empty answer is an empty string", t.expect("pcall true <> nil"), t.frame())
t.press("n")
t.expect(" In pcall")
t.press("\x1b")
check("a key's arguments reach the method", t.expect("pcall true nil preset"), t.frame())
t.press("m")
t.expect(" In metamethod")
t.press("deep\r")
check("self:input pauses inside a metamethod", t.expect("meta <deep>"), t.frame())
t.press("w1\r2\r")
check("two questions in a row", t.expect("two <1> <2>"), t.frame())
asking = subprocess.Popen([BLOCK, "call", "--id", "asks", "two"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
check("a called method can ask", t.expect(" First"), t.frame())
t.press("a\rb\r")
check("and the call returns after the answer", t.expect("two <a> <b>") and asking.wait(10) == 0, t.frame())
asking.communicate()
t.press("\x03")
check("ctrl+c reaches close", t.wait() == 0 and open("closed.txt").read() == "closed")
code, out, err = run(BLOCK, "types", "--json", "--config", asks)
keys = {k["key"]: k["action"] for k in json.loads(out)["block_types"][0]["keys"]}
check("types lists the default keys", keys == {"p": "p", "n": "p", "m": "m", "w": "two", "?": "help", "Y": "yes"}, keys)
check("shift with a character is refused with the character to write", '"shift+y" is ignored' in err and 'write "Y"' in err
      and 'write "?"' in err, err)

for bad_method, want in (('{ title = "T" }', "run is required"), ('{ keys = "a", run = print }', "needs a title"),
                         ('{ run = print, args = { a = "nope" } }', "unknown type")):
    code, out, err = run(BLOCK, "types", "--json", "--config", lua_file(
        "method.lua", 'rex.block_type{ name = "test.method", draw = print, methods = { x = %s } }\n' % bad_method))
    check("a method table with %s" % want, want in err and json.loads(out)["block_types"] == [], out + err)

framed = lua_file("framed.lua", r"""local ran
rex.block_type{
  name = "test.framed",
  draw = function(self, frame)
    local bold, blue = rex.tui.style{ bold = true }, rex.tui.style{ fg = "#0000ff", bg = 4 }
    local x = frame:print(1, 1, "wide ", "宽", bold("!"), 7)
    frame:print(x, 1, "|")
    frame:print(-2, 2, "cut off")
    frame:print(frame.width - 2, 2, "edges")
    frame:print(1, 3, bold, "styled ", blue("blue"))
    frame:print(1, 99, "below")
    frame:row(4):print(1, 1, "row four")
    frame:row(4):print(1, 2, "not in a row")
    frame:row(5):fill(blue)
    local sub = frame:row(6)
    sub:list{ items = { "a", "b", "c" }, selected = 3 }
    frame:row(7):print(1, 1, sub.width .. "x" .. sub.height .. " in " .. frame.width .. "x" .. frame.height)
    local ok, err = pcall(frame.print, frame, 1.5, 1, "no")
    frame:row(8):print(1, 1, ok and "?" or err:match("whole number") or err)
  end,
}
""")
t = Term(framed, "--id", "framed")
t.expect("whole number")
rows = t.frame().split("\n")
check("frame:print places text and returns the next column", rows[0] == "wide 宽!7|", rows)
check("text off either edge is cut", rows[1].startswith(" off") and b"edg\x1b[K" in t.seen and b"edge" not in t.seen, rows)
check("styles are written", b"\x1b[1mstyled " in t.seen and b"\x1b[38;2;0;0;255;48;5;4mblue" in t.seen, t.seen[-900:])
check("a row is one row high", rows[3] == "row four" and "not in a row" not in t.frame() and "below" not in t.frame(), rows)
check("a list in a row scrolls to the selected item", rows[5] == "c" and rows[6] == "60x1 in 60x16", rows)
t.press("\x03")
t.wait()

# ---- rex.bind and rex.unbind change a block's keys

with open(config, "w") as f:
    f.write('rex.unbind("q", "dactyl.examples.reading.quit")\nrex.bind("x", "dactyl.examples.reading.quit")\n'
            'rex.unbind("d")\nrex.bind("A", "dactyl.examples.reading.add", { text = "bound" })\n'
            'rex.unbind("a", "dactyl.examples.reading.remove")\n')
t = Term(READING, "--id", "rebound")
t.expect("[ ] a tide table")
t.press("qdA")
check("a bound key runs the method with its arguments", t.expect("[ ] bound"), t.frame())
check("an unbound key does nothing", "the lua manual" in t.frame() and "rebound" in run(BLOCK, "list")[1].split(), t.frame())
t.press("a")
check("unbind with another method's name keeps the key", t.expect(" Add"), t.frame())
t.press("\x1b")
reaches(t, "a add")
with open(config, "w") as f:
    f.write('rex.bind("g", "dactyl.examples.reading.quit")\n')
check("a changed configuration file is read again", t.expect("Reloaded.", 15), t.frame())
t.press("g")
check("and its keys apply", t.wait() == 0)
listed = 'dofile(%s)\nrex.bind("g", "dactyl.examples.reading.quit")\n' % json.dumps(READING)
with open(config, "w") as f:
    f.write(listed)
code, out, err = run(LUA, "keymap")
check("dactyl-lua keymap names the block type", "in the block dactyl.examples.reading" in out, out + err)
code, out, err = run(REX, "block", "types", "--json")
found = json.loads(out)
check("rex block types --json has default keys", any(k["key"] == "space" and k["action"] == "done"
      for b in found["block_types"] for k in b.get("keys", [])), out)
code, out, err = run(REX, "api", "call", "block_creator.list")
creator = [c for c in json.loads(out)["creators"] if c["name"] == "dactyl.examples"]
check("block_creator.list has them too", creator and {"key": "a", "action": "add", "title": "Add"} in creator[0]["api"]["keys"]
      and creator[0]["api"]["methods"]["add"]["input_schema"]["required"] == ["text"], out)
os.unlink(config)

# ---- the field, the text view, paste, copy and declarations
NOTES = os.path.abspath(os.path.join(HERE, "..", "examples", "notes.lua"))


def paste(t, text):
    t.press("\x1b[200~" + text + "\x1b[201~")


t = Term(NOTES, "--id", "notes")
check("notes draws", t.expect("1 notes, 3 ticks"), t.frame())
check("hints have a dot between them", "a add \u00b7 enter read" in t.frame(), t.frame())
check("bracketed paste is asked for", b"\x1b[?2004h" in t.seen, t.seen[:200])
t.press("a")
t.press("helo w\u00f6rld\x1b[D\x1b[1;5D\x1b[D\x1b[Dl")
t.press("\r")
check("the field takes keys and moves the cursor", t.expect("\nhello w\u00f6rld"), t.frame())
t.press("a")
paste(t, "in\r\nthe field")
t.press("\r")
check("a paste into a field loses its newlines", t.expect("inthe field"), t.frame())
paste(t, "first pasted\nsecond pasted")
check("on.paste gets a paste", t.expect("4 notes") and "first pasted" in t.frame(), t.frame())
t.press("\r")
check("the text view shows both lines", t.expect("second pasted") and "esc back" in t.frame(), t.frame())
t.press("q")
t.press("y")
check("copy is said", t.expect("copied"), t.frame())
check("and written as osc 52", b"\x1b]52;c;Zmlyc3QgcGFzdGVkCnNlY29uZCBwYXN0ZWQ=\x07" in t.seen, t.seen[-300:])
t.press("s")
check("the block draws while it sleeps", t.expect("saving...", 0.9), t.frame())
t.press("k")
check("a key pressed meanwhile is handled after", t.expect("saved"), t.frame())
t.press("\x1b[200~x")
time.sleep(0.2)
t.press("y\x1b[201~")
check("a paste split over two reads is one paste", t.expect("5 notes") and "\nxy" in t.frame(), t.frame())
t.press("t")
check("a timer asks", t.expect(" Note"), t.frame())
paste(t, "ab\ncd\tef\n")
check("a paste into a prompt does not submit it", t.expect("abcdef") and " Note" in t.frame(), t.frame())
t.press("\r")
check("and loses newlines and tabs", t.expect("6 notes") and "\nabcdef" in t.frame(), t.frame())
check("method arguments are checked", "at least 1" in str(call("notes", "go", {"n": 0}))
      and "required" in str(call("notes", "go")) and "integer" in str(call("notes", "go", {"n": "2"})))
check("and extras pass", call("notes", "go", {"n": 1, "more": True})["at"] == 1)
asking = subprocess.Popen([BLOCK, "call", "--id", "notes", "ask"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
check("a method asks in the block", t.expect(" Answer"), t.frame())
waiting = subprocess.Popen([BLOCK, "call", "--id", "notes", "count"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
time.sleep(0.5)
check("another call waits for the answer", waiting.poll() is None and " Answer" in t.frame(), t.frame())
t.press("yes\r")
check("then both return", json.loads(asking.communicate(timeout=10)[0]) == {"got": "yes"}
      and json.loads(waiting.communicate(timeout=10)[0])["notes"] == 6)
t.press("q")
check("notes quits", t.wait() == 0)
t = Term(NOTES, "--id", "notes2", "--options", '{"nope":1}')
check("options that do not match the schema are refused", t.wait() != 0 and b"nope" in t.seen, t.seen[-400:])
code, out, err = run(BLOCK, "types", "--json", "--config", NOTES)
kind = json.loads(out)["block_types"][0]
check("types has the options schema and events", kind["options_schema"] == {
    "type": "object", "properties": {"title": {"type": "string"}}, "additionalProperties": False}
    and kind["events"]["added"]["required"] == ["text"], out)

more = lua_file("more.lua", r"""local said = {}
local function say(v) said[#said + 1] = v end
local view = rex.tui.text_view{ text = "one two three four five six seven eight\nnine\tten", wrap = true }
local field = rex.tui.field{ text = string.rep("abcdefghij", 7) .. "z" }
rex.block_type{
  name = "test.more",
  options = { type = "object", properties = { n = { type = "integer", default = 7 } } },
  events = { plain = {}, tick = { n = "integer" } },
  create = function(self)
    say("n " .. self.options.n .. " " .. tostring(self.title) .. " " .. tostring(self.methods ~= nil))
  end,
  draw = function(self, frame)
    for i = math.max(1, #said - 7), #said do frame:print(1, i - math.max(0, #said - 8), said[i]) end
    frame:row(9):field(field)
    for i = 1, 3 do frame:row(9 + i):print(1, 1, "") end
    frame:row(10):text_view(view)
    frame:row(12):print(1, 1, rex.tui.style{ fg = { light = "red", dark = "green" } }("colour"))
  end,
  on = {
    mouse = function(self, ev) say("mouse " .. ev.kind .. " " .. ev.x .. "," .. ev.y .. " " .. tostring(ev.button or ev.dy)) end,
    focus = function(self, ev) say("focus " .. tostring(ev.focused)) end,
    resize = function(self, ev) say("resize " .. ev.width .. "x" .. ev.height) end,
  },
  keys = { ["alt+left"] = function() say("alt+left") end, ["alt+backspace"] = function() say("alt+backspace") end },
  key = function(self, ev)
    if ev.key == "u" then
      for _, call in ipairs{ function() self:emit("other") end, function() self:emit("plain", { x = 1 }) end,
          function() self:emit("tick", { n = "one" }) end, function() self:every(0, print) end } do
        say(pcall(call) and "allowed" or "refused")
      end
      say("emitted " .. tostring(pcall(self.emit, self, "tick", { n = 1 })))
    else
      view:key(ev)
      say("key " .. ev.key)
    end
  end,
}
""")
t = Term(more, "--id", "more")
check("option defaults are given, and self reads the declaration", t.expect("n 7 nil true"), t.frame())
rows = t.frame().split("\n")
check("a long field keeps the cursor in view", rows[8].startswith("\u2026") and rows[8].rstrip().endswith("z"), rows[8])
check("a text view in one row shows the first", rows[9].startswith("one two three"), rows[9])
check("a light and dark colour starts dark", b"32mcolour" in t.seen.replace(b"0;", b""), t.seen[-500:])
check("mouse and focus reports are asked for", b"\x1b[?1006h" in t.seen and b"\x1b[?1004h" in t.seen)
t.press("u")
check("emit and every are checked", t.expect("emitted true") and t.frame().count("refused") == 4, t.frame())
t.press("j")
check("the view scrolls", until(lambda: (t.pump(), t.frame().split("\n")[9].startswith("nine    ten"))[1]), t.frame())
t.press("\x1b]11;rgb:ffff/ffff/ffff\x1b\\")
check("a light background picks the light colour", until(lambda: (t.pump(), b"31mcolour" in t.seen.replace(b"0;", b""))[1]),
      t.seen[-500:])
t.press("\x1b[<0;3;2M\x1b[<65;1;1M\x1b[I\x1b[1;3D\x1b\x7f")
check("on.mouse, on.focus and modified keys", t.expect("alt+backspace") and "mouse press 3,2 left" in t.frame()
      and "mouse wheel 1,1 1" in t.frame() and "focus true" in t.frame() and "alt+left" in t.frame(), t.frame())
t.resize(50, 16)
os.kill(t.pid, signal.SIGWINCH)
check("on.resize", t.expect("resize 50x16"), t.frame())
os.kill(t.pid, signal.SIGTERM)
t.wait()

print("blocks passed: %d, failed: %d" % (passed, failed))
sys.exit(1 if failed else 0)
