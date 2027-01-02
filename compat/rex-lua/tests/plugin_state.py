#!/usr/bin/env python3
"""blocks of one plugin share its lua state: tables, a worker, crashes, restarts and what is left behind. run by smoke.sh,
which sets up the throwaway server"""
import fcntl, json, os, pty, select, shutil, signal, struct, subprocess, sys, termios, time

HERE = os.path.dirname(os.path.abspath(__file__))
BLOCK = os.path.join(HERE, "..", "dactyl-block")
REX = os.path.join(HERE, "..", "..", "rex-cli", "rex")
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from harness import check, finish, run, until as wait, pids, program
from screen import Screen
if os.environ.get("DC_SESSION") != "rexlua" or os.environ["XDG_RUNTIME_DIR"].startswith("/run/"):
    sys.exit("run this through smoke.sh")

FOLDER = os.path.join(os.getcwd(), "shared")
shutil.copytree(os.path.join(HERE, "shared"), FOLDER)
os.chdir(FOLDER)
CONFIG = os.path.join(FOLDER, "init.lua")
terms = []


def read_all():
    for t in terms:
        if t.code is None:
            t.pump()


def until(test, seconds=10):
    # a block whose terminal nobody reads waits there, also while it starts again, and macos's holds little
    return wait(lambda: (read_all(), test())[1], seconds)


class Term:
    def __init__(self, flavor, ident, cwd="."):
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.chdir(cwd)
            os.execv(sys.executable, [sys.executable, "-B", BLOCK, "run", flavor, "--config", CONFIG, "--id", ident])
        self.screen = Screen(100, 8)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 8, 100, 0, 0))
        self.code = None
        self.seen = b""
        terms.append(self)

    def pump(self):
        while select.select([self.fd], [], [], 0)[0]:
            try:
                data = os.read(self.fd, 65536)
            except OSError:
                return
            if not data:
                return
            self.seen += data
            self.screen.feed(data)

    def has(self, want, seconds=8):
        return until(lambda: want in self.screen.text(), seconds)

    def lacks(self, want, seconds=8):
        return until(lambda: not self.has(want, 0), seconds)

    def frame(self):
        return self.screen.text()

    def press(self, text):
        os.write(self.fd, text.encode())

    def ended(self, seconds=8):
        def look():
            self.pump()
            pid, status = os.waitpid(self.pid, os.WNOHANG)
            if pid:
                self.code = os.waitstatus_to_exitcode(status)
                os.close(self.fd)
            return bool(pid)
        return self.code is not None or until(look, seconds)

    def quit(self, signum=signal.SIGTERM):
        if self.code is None:
            os.kill(self.pid, signum)
            if not self.ended():
                os.kill(self.pid, signal.SIGKILL)
                os.waitpid(self.pid, 0)
        return self.code


def call(ident, method, args=None):
    code, out, err = run(BLOCK, "call", "--id", ident, method, json.dumps(args or {}))
    return (json.loads(out) if out.strip() else None) if code == 0 else err


def processes():
    """pid -> arguments of what runs here"""
    out = {}
    for pid in pids():
        try:
            argv, env = program(pid)
            if env.get("XDG_RUNTIME_DIR") == os.environ["XDG_RUNTIME_DIR"]:
                out[pid] = argv
        except OSError:
            continue
    return out


def hosts(name):
    return [pid for pid, argv in processes().items() if any(a.endswith("sharedhost.py") for a in argv) and name in argv]


def luas():
    return [pid for pid, argv in processes().items() if argv and argv[-1].endswith("rex.lua")]


def left_over():
    return {pid: argv for pid, argv in processes().items()
            if any(a.endswith(("sharedhost.py", "rex.lua")) or "while read n" in a for a in argv)}


def started():
    try:
        return open("workers.txt").read().split().count("started")
    except OSError:
        return 0


# one state
left = Term("test.team.left", "left")
check("the first block draws", left.has("left taps 0 open 1"), left.frame())
right = Term("test.team.right", "right", "..")
check("a table of the module is shared", right.has("open 2") and left.has("open 2"), (left.frame(), right.frame()))
check("a plugin has one lua process", len(luas()) == 1, luas())
check("a method of one block", call("left", "add", {"by": 3}) == 3)
check("changes what the other draws", right.has("score 3"), right.frame())
check("and what its methods see", call("right", "add") == 4)
left.press("m")
check("a block reaches the other and has it drawn", right.has("mark from left"), right.frame())
check("the worker's output reaches both", left.has("worker runs") and right.has("worker runs"), (left.frame(), right.frame()))
third = Term("test.team.right", "third")
third.has("open 3")
time.sleep(0.5)
check("many blocks start one worker", started() == 1, started())
check("a command runs in the folder of its block", (call("left", "stats")["cwd"], call("right", "stats")["cwd"])
      == (FOLDER, os.path.dirname(FOLDER)), call("right", "stats"))

# waiting and mistakes
left.press("  ")
check("state belongs to one block", left.has("left taps 2") and "taps 0" in right.frame(), (left.frame(), right.frame()))
left.press("s")
right.has("note sleeping")
at = time.monotonic()
right.press(" ")
check("a block that waits does not hold the others", right.has("right taps 1", 2) and call("right", "add") == 5
      and time.monotonic() - at < 2.5, right.frame())
check("and it is drawn meanwhile", left.has("score 5", 1) and "note sleeping" in left.frame(), left.frame())
left.press(" ")
check("its own keys come after", left.has("note awake") and left.has("taps 3"), left.frame())
left.press("w")
check("a coroutine of the plugin can wait", right.has("note true one two"), right.frame())
left.press("e")
check("a mistake is shown in its block", left.has("a mistake of left") and "mistake" not in right.frame(), (left.frame(), right.frame()))
right.press("o")
check("one of the plugin in all of them", left.has("a mistake of the plugin") and right.has("a mistake of the plugin"),
      (left.frame(), right.frame()))
left.press(" ")
check("and they go on", left.has("taps 4") and left.lacks("mistake"), left.frame())

# output for one block that comes while another draws
near, far = Term("test.late.view", "near"), Term("test.late.view", "far")
near.has("got nothing")
far.has("got nothing")
far.press("x")
far.has("busy")
for n in range(3):
    near.press("g")
    far.press("x")
    check("output that comes while another block draws is drawn, try %d" % (n + 1), near.has("got arrived", 4), near.frame())
    near.quit()
    near = Term("test.late.view", "near")
    near.has("got nothing")
near.press("x")
near.has("busy")
near.press("g")
check("and while its own block does", near.has("got arrived busy", 4), near.frame())
near.quit()
far.quit()

# one plugin beside another
calm = Term("test.calm.view", "calm")
check("a plugin runs beside one that does not load", calm.has("calm"), calm.frame())
check("in a process of its own", len(luas()) == 2, luas())
second = Term("test.calm.view", "calm2")
second.has("calm")
run("dcore", "run", "--bg", "--no-parent", "--", "sleep", "1")
check("rex.on is called once for all blocks", until(lambda: call("calm", "events") == 1)
      and (time.sleep(0.3), call("calm2", "events"))[1] == 1, call("calm2", "events"))
second.quit()
bad = Term("test.faulty.view", "bad")
check("which is an error of its own block", bad.ended() and bad.code == 1, bad.frame())
sleeping = lambda: ["sleep", "271"] in processes().values()
check("a lock is held for the plugin", call("third", "hold") is True and call("left", "hold") is False and sleeping())
check("closing a block runs its close", third.quit() == 0 and left.has("open 2") and left.has("note right left"), left.frame())

check("and frees its lock", call("right", "hold") is True)
check("a command ends with its block", len([a for a in processes().values() if a == ["sleep", "271"]]) == 2, processes())

# what comes from other scripts and terminals
LISTENS = "import socket, time; s = socket.create_server(('127.0.0.1', 0)); time.sleep(600)"
listener = run("dcore", "run", "--bg", "--no-parent", "--", sys.executable, "-c", LISTENS)[1]
listener = json.loads(listener)["address"]
SCRIPT = [os.path.join(HERE, "..", "dactyl-lua"), "do", "-e"]
PORTS = 'local b = rex.block(rex.args.id) for _ = 1, 50 do if #b:ports().ports > 0 then print("listens") return end rex.sleep(0.1) end'
check("a program listens", run(*SCRIPT, PORTS, "id=" + listener)[1].split()[:1] == ["listens"], listener)
asked, beside = Term("test.asked.view", "asked"), Term("test.asked.view", "beside")
check("two blocks of a plugin that is asked", asked.has("keys 0") and beside.has("keys 0"), asked.frame())
check("a plugin has a label and actions", call("asked", "name") == [True, True], call("asked", "name"))
ASK = """for _, c in ipairs(rex.call("client.list", {}).clients) do if c.info.label == "plugin" then
  local r, e = rex.call("client.perform", { client_id = c.client_id, action = "up", args = { word = "hey" }, timeout_ms = 3000 })
  print(r and r.result.word or e) end end"""
code, out, err = run(*SCRIPT, ASK)
check("and answers a script, once", out.split("\n")[0] == "HEY" and call("asked", "heard")["answers"] == 1 and "problem" not in call("asked", "heard"), (out, err, call("asked", "heard")))
check("its errors end with their code", "code=bad_request" in call("asked", "wrong") and "code=not_found" in call("asked", "unknown"), (call("asked", "wrong"), call("asked", "unknown")))
run("dcore", "run", "--bg", "--no-parent", "--", "sh", "-c", "sleep 0.3; printf '\\033]52;c;aGVsbG8=\\007'; sleep 1")
check("it reads a copy that it heard", until(lambda: call("asked", "heard")["copies"]) == ["hello"], call("asked", "heard"))
time.sleep(2.5)
check("ports that were open before it are no change", not call("asked", "heard")["ports"], call("asked", "heard"))
run("dcore", "kill", listener)
beside.quit()
os.set_blocking(asked.fd, False)
paste = b"\x1b[200~" + b"t" * 1200000
while paste:
    try:
        paste = paste[os.write(asked.fd, paste[:4096]):]
    except BlockingIOError:
        asked.pump()
        time.sleep(0.002)
os.set_blocking(asked.fd, True)
check("a paste over 1 MiB is left out in a plugin's block", asked.has("over 1 MiB"), asked.frame())
time.sleep(1.5)
asked.press("k")
check("and one that never ends does not take the keys", asked.has("keys 1"), asked.frame())
asked.quit()

# a callback that never comes back
right.press("b")
time.sleep(0.3)
left.press(" ")
check("the others say that the plugin hangs", left.has("team is not answering", 6), left.frame())
check("another plugin does not notice", (lambda a: (time.sleep(0.5), call("calm", "count"))[1] > a)(call("calm", "count")))
right.press("\x03")
check("ctrl+c closes the block that hangs", right.ended(5), right.frame())
check("the others say what happened", left.has("team crashed (it did not come back from a callback", 5), left.frame())
check("and start again with their state", left.has("left taps 4 open 1") and left.lacks("crashed"), left.frame())
check("with one worker more", until(lambda: started() == 2), started())
check("the shared table is new", "score 0" in left.frame(), left.frame())

# killed from outside
right = Term("test.team.right", "right")
check("a block opened again has its state", right.has("right taps 1 open 2"), right.frame())
count = call("calm", "count")
os.kill(hosts("team")[0], signal.SIGKILL)
check("a killed process is reported in each block", left.has("team crashed (its process was killed)") and
      right.has("team crashed (its process was killed)"), (left.frame(), right.frame()))
said = str(call("left", "add"))
check("a call says so", "stopped" in said or "crashed" in said, said)
check("the blocks come back with their state", left.lacks("crashed") and right.lacks("crashed") and left.has("left taps 4 open 2") and right.has("right taps 1 open 2"),
      (left.frame(), right.frame()))
check("in one process", len(hosts("team")) == 1 and len(luas()) == 2, (hosts("team"), luas()))
check("its commands did not stay", until(lambda: sum("while read n" in " ".join(a) for a in processes().values()) == 1),
      left_over())
check("the other plugin went on", call("calm", "count") > count)
os.kill(hosts("team")[0], signal.SIGKILL)
check("after the last try it gives up", left.has("team gave up after 3 crashes") and right.has("r tries again"), left.frame())
check("with nothing left", not hosts("team"))
right.press("r")
check("r starts it for all of them", left.has("open 2") and right.has("open 2") and right.lacks("gave up"),
      (left.frame(), right.frame()))

call("left", "add")
left.has("score 1")
code, out, err = run(REX, "api", "call", "server.plugin_restart", '{"name": "team"}') if os.environ.setdefault(
    "DACTYL_LUA_CONFIG", CONFIG) else None
check("rex can start it again", code == 0 and left.has("score 0") and left.has("left taps 4 open 2"), (out, err, left.frame()))

# the files change
module = open("team.lua").read()
with open("team.lua", "w") as f:
    f.write(module.replace('"score "', '"points "'))
check("a changed module starts again in place", left.has("points 0") and right.has("points 0"), left.frame())
check("the state is kept", "left taps 4" in left.frame() and right.has("right taps 1"), (left.frame(), right.frame()))
check("in one process again", until(lambda: len(hosts("team")) == 1), hosts("team"))
with open("team.lua", "w") as f:
    f.write("return nothing.here")
check("a broken module leaves the old one running", left.has("Still running the old version. team.lua:1") and
      right.has("Still running the old version."), left.frame())
check("which still answers", call("left", "add") == 1)
with open("team.lua", "w") as f:
    f.write(module)
check("until it is mended", left.has("score 0"), left.frame())
code, out, err = run(BLOCK, "list")
config = open(CONFIG).read()
with open(CONFIG, "w") as f:
    f.write(config.replace('module = "team"', 'module = "team", enabled = false'))
check("a plugin that is turned off says so", left.has("team is disabled in init.lua.") and right.has("team is disabled"), left.frame())
check("and leaves no process", until(lambda: not hosts("team") and len(luas()) == 1), left_over())
with open(CONFIG, "w") as f:
    f.write(config)
check("turned on it comes back", left.has("left taps 4 open 2"), left.frame())

# blocks in terminals of the core
env = dict(os.environ, DACTYL_LUA_CONFIG=CONFIG)
anchor = run(REX, "run", "--", "sleep", "60")[1].strip()
ids = [subprocess.run([REX, "block", "new", "-b", anchor, "test.team." + side], env=env, capture_output=True, text=True,
                      timeout=30).stdout.strip() for side in ("left", "right")]


def shown(ident):
    read_all()
    return run("dcore", "read", ident.split(":")[-1])[1]


check("blocks in terminals join the others", until(lambda: all("open 4" in shown(i) for i in ids), 15), [shown(i) for i in ids])


def api(ident, method, args=None):
    r = subprocess.run([REX, "block", "call", "-b", ident, method, json.dumps(args or {})], env=env, capture_output=True,
                       text=True, timeout=40)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return r.stdout + r.stderr


check("self.id is the id that rex block takes", api(ids[0], "stats")["id"].split(":")[-1] == ids[0].split(":")[-1],
      (api(ids[0], "stats"), ids))
score = call("left", "add")
check("a method can call one of a block beside it", api(ids[0], "ask", {"id": ids[1]}) is not None
      and call("left", "add") == score + 11, api(ids[0], "stats"))
# the terminal of the block that started a process goes, and the process stays for the others
left.quit()
right.quit()
check("they go on without the first block", until(lambda: all("open 2" in shown(i) for i in ids)), [shown(i) for i in ids])
run("dcore", "kill", ids[0].split(":")[-1])
check("a closed terminal ends its block", until(lambda: "open 1" in shown(ids[1])), shown(ids[1]))
run("dcore", "kill", ids[1].split(":")[-1])
check("the process ends with the last block", until(lambda: not hosts("team")), left_over())
first = subprocess.run([REX, "block", "new", "-b", anchor, "test.team.right"], env=env, capture_output=True, text=True,
                       timeout=30).stdout.strip()
until(lambda: "open 1" in shown(first))
left = Term("test.team.left", "left")
left.has("open 2")
score, host = call("left", "add"), hosts("team")
run("dcore", "kill", first.split(":")[-1])
check("closing the terminal that started a process leaves it to the others", left.has("open 1") and (time.sleep(1), hosts("team"))[1]
      == host and call("left", "add") == score + 1, (host, hosts("team"), left.frame()))
left.quit()
run("dcore", "kill", anchor.split(":")[-1])

left = Term("test.team.left", "left")
check("everything closed and opened again", left.has("left taps 4 open 1"), left.frame())
one = started()
os.kill(left.pid, signal.SIGKILL)
left.ended()
check("a block that was killed leaves nothing", until(lambda: not hosts("team")), left_over())
together = [Term("test.team.left", "many%d" % n) for n in range(6)]
check("blocks opened at once share one process", all(t.has("open 6", 15) for t in together) and len(hosts("team")) == 1
      and started() == one + 1, (hosts("team"), started(), together[0].frame()))
for t in together:
    os.kill(t.pid, signal.SIGTERM)
check("and close at once", all(t.ended() and t.code == 0 for t in together), [t.code for t in together])
calm.quit()
check("no process stays", until(lambda: not left_over()), left_over())
finish("plugin state")
