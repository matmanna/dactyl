#!/usr/bin/env python3
"""drives dactyl-block in a pty and in a dactyl-core terminal. run by smoke.sh, which sets up the throwaway server"""
import fcntl, json, os, pty, select, signal, stat, struct, subprocess, sys, termios, time

HERE = os.path.dirname(os.path.abspath(__file__))
BLOCK = os.path.join(HERE, "..", "dactyl-block")
LUA = os.path.join(HERE, "..", "dactyl-lua")
REX = os.path.join(HERE, "..", "..", "rex-cli", "rex")
FILES = os.path.abspath(os.path.join(HERE, "..", "examples", "files.lua"))
TASKS = os.path.abspath(os.path.join(HERE, "..", "examples", "tasks.lua"))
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

print("blocks passed: %d, failed: %d" % (passed, failed))
sys.exit(1 if failed else 0)
