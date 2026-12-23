#!/usr/bin/env python3
"""drives dactyl-block in a pty and in a dactyl-core terminal. run by smoke.sh, which sets up the throwaway server"""
import fcntl, json, os, pty, select, signal, stat, struct, subprocess, sys, termios, time

HERE = os.path.dirname(os.path.abspath(__file__))
BLOCK = os.path.join(HERE, "..", "dactyl-block")
LUA = os.path.join(HERE, "..", "dactyl-lua")
REX = os.path.join(HERE, "..", "..", "rex-cli", "rex")
FILES = os.path.abspath(os.path.join(HERE, "..", "examples", "files.lua"))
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
        self.resize(60, 16)
        self.seen, self.status = b"", None

    def resize(self, cols, rows):
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    def pump(self, seconds=0.05):
        if select.select([self.fd], [], [], seconds)[0]:
            try:
                self.seen += os.read(self.fd, 65536)
            except OSError:
                time.sleep(seconds)

    def frame(self):
        return self.seen[self.seen.rfind(b"\x1b[H"):].decode("utf-8", "replace")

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
check("state restored", t.expect("> beta/") and root in t.frame(), t.frame())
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
    addr = json.loads(out)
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

print("blocks passed: %d, failed: %d" % (passed, failed))
sys.exit(1 if failed else 0)
