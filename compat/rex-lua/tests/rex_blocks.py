#!/usr/bin/env python3
"""block plugins shaped like the public ones for rex: a type table that is added to, methods with keys, cut frames and
callbacks that wait. run by smoke.sh, which sets up the throwaway server"""
import fcntl, json, os, pty, select, signal, struct, subprocess, sys, termios, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
BLOCK = os.path.join(HERE, "..", "dactyl-block")
REX = os.path.join(HERE, "..", "..", "rex-cli", "rex")
CONFIG = os.path.join(HERE, "rexblocks", "init.lua")
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from harness import check, finish, run, until
from screen import Screen
if os.environ.get("DC_SESSION") != "rexlua" or os.environ["XDG_RUNTIME_DIR"].startswith("/run/"):
    sys.exit("run this through smoke.sh")


class Term:
    last = None

    def __init__(self, *argv):
        Term.last = self
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.execv(sys.executable, [sys.executable, "-B", BLOCK, "run"] + list(argv))
        self.screen = Screen(60, 12)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 12, 60, 0, 0))
        self.seen = b""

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

    def row(self, n):
        return self.screen.lines()[n - 1]

    def has(self, want, seconds=8):
        until(lambda: (self.pump(), want in self.frame())[1], seconds)
        return want in self.frame()

    def press(self, text):
        os.write(self.fd, text.encode())

    def quit(self, signum=signal.SIGTERM):
        os.kill(self.pid, signum)
        end = time.monotonic() + 8
        while time.monotonic() < end:
            self.pump()
            pid, status = os.waitpid(self.pid, os.WNOHANG)
            if pid:
                return os.waitstatus_to_exitcode(status)
        os.kill(self.pid, signal.SIGKILL)
        os.waitpid(self.pid, 0)


def opened(flavor, ident, *more):
    return Term(flavor, "--config", CONFIG, "--id", ident, *more)


def call(ident, method, args=None):
    """its terminal is read meanwhile. macos holds little of what is not read, and a block that waits to draw cannot answer"""
    p = subprocess.Popen([BLOCK, "call", "--id", ident, method, json.dumps(args or {})], stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    said, end = [], time.monotonic() + 60
    reader = threading.Thread(target=lambda: said.extend(p.communicate()), daemon=True)
    reader.start()
    while reader.is_alive():
        Term.last.pump(0.02)
        if time.monotonic() > end:
            p.kill()
            reader.join()
            raise subprocess.TimeoutExpired(p.args, 60)
    out, err = said
    return (json.loads(out) if out.strip() else None) if p.returncode == 0 else err


code, out, err = run(BLOCK, "types", "--json", "--config", CONFIG)
types = {t["flavor"]: t for t in json.loads(out)["block_types"]}
check("types with a dash and types added to are all listed", set(types) == {
    "test.pack.board", "test.crew.roster", "test.meters.cpu", "test.meters.memory", "test.meters.disk",
    "test-music.deck.player", "test.ask-card.card", "test.duel.game", "test.panes.view",
    "test.late.view", "test.table.view"}, sorted(types))
check("a type that never gets a draw is an error", "draw must be a function" in err, err)
check("nothing else is reported", len(err.strip().splitlines()) == 1, err)
check("a method added later is listed with its arguments",
      types["test.pack.board"]["methods"]["pick"]["args"] == {"row": "integer", "note": "string?"}, types["test.pack.board"])
check("options in shorthand", types["test.panes.view"]["options_schema"]["properties"] == {"path": {"type": "string"}})

# the type table is returned and added to, and state comes back
t = opened("test.pack.board", "board")
check("a draw added to the type draws", t.has("> alpha") and "Board" in t.row(1), t.frame())
t.press("j\x1b[B")
check("keys added to the type, and a function of its own", t.has("> gamma"), t.frame())
t.press("k")
check("a second name for a key", t.has("> beta"), t.frame())
t.press("G")
check("shift+g is the capital", t.has("Board capital"), t.frame())
t.press("\x1b")
check("escape is esc", t.has("Board escaped"), t.frame())
check("a method's arguments are checked", "row" in str(call("board", "pick")), call("board", "pick"))
check("a method answers", call("board", "pick", {"row": 3, "note": "called"}) == {"row": "gamma"})
check("and what it did is drawn", t.has("> gamma") and "called" in t.frame(), t.frame())
check("the block ends", t.quit() == 0)
t = opened("test.pack.board", "board")
check("state is restored before create", t.has("> gamma"), t.frame())
t.quit()

# methods with keys and a caller, rex.on, rex.text and rex.time
t = opened("test.crew.roster", "roster")
check("rex.text cuts and pads to cells", t.has("a long na…  |…jects/thing|"), t.frame())
check("rex.time", "age young" in t.frame() and "1970-01-01T00:00:00Z 86400" in t.frame(), t.frame())
t.press("j")
check("a key's method is given a caller", t.has("at 2 by table"), t.frame())
run("dcore", "run", "--bg", "--no-parent", "--", "sleep", "1")
check("rex.on and rex.after in the module", until(lambda: call("roster", "heard") == {
    "count": 1, "first": "table table", "started": True}), call("roster", "heard"))
t.quit()

# a worker in a plugin timer that waits for as long as the block is open
t = opened("test.meters.memory", "meters")
check("settings and env reach the module", t.has("fast from env"), t.frame())
check("the worker goes on while the block draws what its command wrote", t.has("samples many, lines many"), t.frame())
t.press("  ")
check("keys are handled while the worker waits", t.has("taps 2", 3), t.frame())
first = call("meters", "stats")
check("and so are calls and the block's own timers", isinstance(first, dict) and first["exit"] == "running"
      and until(lambda: call("meters", "stats")["ticks"] > first["ticks"] + 2), (first, call("meters", "stats")))
t.press("p")
time.sleep(0.4)
t.pump()
check("another plugin timer waits its turn", "queued none" in t.frame(), t.frame())
t.press("x")
check("and runs when the worker is done", t.has("worker ended, queued ended"), t.frame())
t.press("\x7f")
check("backspace", t.has("taps 0"), t.frame())
check("the block ends after its worker", t.quit() == 0)
t = opened("test.meters.cpu", "meters")
t.has("samples many")
check("a block closes while its plugin waits", t.quit() == 0)

# a process waited for in a plugin timer, handlers assigned to on, and hints that say what was clicked
t = opened("test-music.deck.player", "deck")
check("output is drawn as it comes", t.has("track one -"), t.frame())
check("then the wait ends with the exit code", t.has("track two 3", 5), t.frame())
check("rex.exec in the same callback, and a timer set from output", t.has("track two 3 listed later"), t.frame())
check("set_title", b"\x1b]2;track two\x07" in t.seen, t.seen[-300:])
t.press("\x1b[1;2C\x1b[1;2CS\x1a")
check("shift+right, shift+s and ctrl+z", t.has("vol 7 shuffled undone"), t.frame())
check("hints in a cut frame", t.row(12) == " " * 20 + "space play \u00b7 S shuffle", t.row(12))
t.press("\x1b[<0;34;12M")
check("a click on a hint gives its key", t.has("hit S"), t.frame())
t.press("\x1b[<0;32;12M")
check("and between hints nothing", t.has("hit nil"), t.frame())
t.quit()
t = opened("test-music.deck.player", "deck")
check("state from a key is restored", t.has("vol 7"), t.frame())
t.quit()

# every printable key, paste, focus, a prompt and a timer that stops itself
t = opened("test.ask-card.card", "card")
check("a timer stops itself", t.has("left 0") and (time.sleep(0.3), t.pump(), "left 0" in t.frame())[2], t.frame())
t.press("aB~\x1b[5~")
check("printable keys and page_up", t.has("text aB~ page up"), t.frame())
t.press("\x1b[200~some text\x1b[201~\x1b[I")
check("on.paste and on.focus", t.has("pasted some text focus true"), t.frame())
t.press("/")
check("self:input from a key", t.has(" Reason"), t.frame())
t.press("too risky\r")
check("and its answer", t.has("reason too risky"), t.frame())
check("a link and a curly underline", b"\x1b]8;;https://example.com/a\x07\x1b[4:3mdocs\x1b[0m\x1b]8;;\x07" in t.seen, t.seen[-600:])
t.quit()

# fields given in the call, a key function, events, a mouse and an engine in the background
t = opened("test.duel.game", "duel")
t.has("at 1,1")
events = subprocess.Popen([BLOCK, "events", "--id", "duel"], stdout=subprocess.PIPE)
heard = b""


def hears(want):
    global heard
    while select.select([events.stdout], [], [], 0)[0]:
        data = os.read(events.stdout.fileno(), 4096)
        if not data:
            break
        heard += data
    return want in heard


check("a listener attaches", until(lambda: (call("duel", "ping"), hears(b'"ping"'))[1]), heard)
t.press("\x1b[C\r")
check("key gets the keys", t.has("moves b1") and t.has("reply reply b1"), t.frame())
check("an event it declares goes out", until(lambda: hears(b'"b1"')), heard)
events.kill()
events.wait()
t.press("\x1b[<0;5;4M")
check("a mouse press has the cell", t.has("at 5,4"), t.frame())
check("a method's third argument", call("duel", "history") == {"moves": ["b1"], "ctx": "table"}, call("duel", "history"))
check("ctrl+c closes it while its plugin sleeps", (t.press("\x03"), t.quit(0))[1] == 0
      and os.path.exists("duel-closed.txt") and open("duel-closed.txt").read() == "1")

# output that comes between a drawing and the wait for the next event
t = opened("test.late.view", "late")
t.has("got nothing")
t.press("g")
check("output that comes during a draw is drawn after it", t.has("got arrived", 4), t.frame())
t.quit()

# lists of several cells, the list a draw gives back, line numbers and a prompt that starts with text
t = opened("test.table.view", "table")
styles = lambda n: [s for _, s in t.screen.shown[n - 1]]
check("cells stand in columns, one of them on the right", t.has("4 last") and " 30" not in t.frame() and t.row(2)[:34].rstrip() == "  1 item 1                  p1"
      and t.row(4)[:34].rstrip() == "  3 item 3 with a long name p3", t.frame())
check("the selected row keeps its cells' own styles", styles(2)[0] == "7" and set(styles(2)[28:29]) == {"31;7"}
      and styles(2)[33] == "7" and styles(3)[28] == "31" and styles(2)[34] != "7", styles(2))
check("the widest a column gets, the least, and row's cells", t.row(8)[:34].rstrip() == "one.md        9"
      and t.row(9)[:34].rstrip() == "a longer   1200", (t.row(8), t.row(9)))
check("a span and a text of its own in a list of one column", t.row(8)[34:] == "ready" and styles(8)[34] == "32;7"
      and t.row(10)[34:] == "old" and styles(10)[34] == "1", (t.row(8), styles(8)[34], t.row(10)))
check("line numbers", [t.row(n)[34:].rstrip() for n in range(2, 7)] == ["1 alpha", "2 beta gamma", "  delta", "3", "4 last"]
      and styles(2)[34] == "2", t.frame())
check("the list says where it is", call("table", "info") == {
    "top": 1, "height": 6, "selected": 1, "kind": "rex.tui.list", "outside": True, "first": 1,
    "home": os.path.expanduser("~")}, call("table", "info"))
t.press("j" * 7)
check("move, with last keeping the place", t.has("item 8") and call("table", "info")["top"] == 3 and styles(7)[0] == "7", t.frame())
t.press("k")
check("moving back inside the view does not scroll", until(lambda: call("table", "info")["selected"] == 7)
      and call("table", "info")["top"] == 3, call("table", "info"))
t.press("\x1b[<0;5;4M")
check("at gives the item under the mouse", t.has("hit 5"), t.frame())
t.press("\x1b[<0;50;4M")
check("and nothing beside the list", t.has("hit nil"), t.frame())
t.press("s")
check("scroll moves the view and leaves the selection", until(lambda: call("table", "info")["top"] == 8)
      and call("table", "info")["selected"] == 7, call("table", "info"))
t.press("j")
check("which comes back into view when it moves", until(lambda: call("table", "info")["selected"] == 8)
      and call("table", "info")["top"] == 8, call("table", "info"))
t.press("J")
check("move stops at the last", until(lambda: call("table", "info")["selected"] == 30) and call("table", "info")["top"] == 25)
t.press("K")
check("and the first", until(lambda: call("table", "info")["selected"] == 1) and call("table", "info")["top"] == 1)
t.press("n")
check("a narrow frame takes from the widest column", t.has("  1 item 1  p1") and t.row(4)[:14] == "  3 item 3  p3", t.frame())
t.press("w")
check("line numbers can be turned off", until(lambda: (t.pump(), t.row(2)[14:].rstrip() == "alpha")[1]), t.frame())
t.press("e")
check("a prompt starts with its text", t.has("Name") and "old" in t.row(12), t.frame())
t.press("er\r")
check("which is typed on", t.has("said older"), t.frame())
t.press("e")
until(lambda: (t.pump(), "older" in t.row(12))[1])
t.press("\x15new\r")
check("or replaced", t.has("said new"), t.frame())
for columns, why in ((["wide"], 'column 1 must be a width, "auto" or a table'), ([{"align": "middle"}], "align must be"),
                     ([{"min_width": "2"}], "min_width must be a number")):
    call("table", "bad", {"columns": columns})
    check("a column that is not one: %s" % why, t.has(why[:36]), t.frame())
t.quit()

# a terminal that gets its size while the plugin still loads, as a new split does
os.environ["TABLE_SLOW"] = "1"
for how in (["test.table.view", "--config", CONFIG], [os.path.join(HERE, "rexblocks", "table_view.lua")]):
    t = Term(*how, "--id", "slow")
    time.sleep(0.7)
    fcntl.ioctl(t.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 11, 50, 0, 0))
    t.screen.resize(50, 11)
    check("a size that came while it loaded is used", t.has("hit") and call("slow", "info")["height"] == 6
          and until(lambda: (t.pump(), "9" in t.row(8))[1], 3) and call("slow", "size") == {"width": 50, "height": 11},
          (call("slow", "size"), t.frame()))
    t.quit()
del os.environ["TABLE_SLOW"]

# frames cut into parts, each with its own edges
t = opened("test.panes.view", "panes", "--options", '{"path": "here"}')
check("cut_top and print_right", t.has("head here") and t.row(1).endswith("right!") and len(t.row(1)) == 60, t.frame())
check("a list stops at its frame's edge", t.row(2)[:14] == "first item ton", t.row(2))
check("the selected row is marked as far as its frame", [s for _, s in t.screen.shown[2]][:13].count("7") == 12,
      t.screen.shown[2])
check("a text view in the middle", t.row(2)[12:].startswith("one two three four five") and "six" in t.row(3), t.frame())
check("a field in a cut row", "query" in t.row(6) and t.row(6).index("query") == 12, t.row(6))
check("wrapped text on the right", t.row(2)[50:] == "wrap these" and t.row(3)[50:] == "words", t.frame())
check("text is cut on both sides", t.row(5)[50:] == "ip left an" and not t.row(5)[12:50].strip(), t.row(5))
check("a lock is held once", t.row(6)[50:] == "true busy", t.row(6))
check("apply adds to the cells that are there", {s for _, s in t.screen.shown[1][50:]} == {"3"}, t.screen.shown[1][50:])
check("a joined emoji takes two cells", b"\x1b[18G\x1b[K|" in t.seen, t.seen[-900:])
other = opened("test.panes.view", "panes2")
check("another block of the plugin sees the lock", other.has("false busy"), other.frame())
t.press("u")
check("release can be called twice", t.has("freed"), t.frame())
t.quit()
other.quit()

anchor = run(REX, "run", "--", "sleep", "30")[1].strip()
env = dict(os.environ, DACTYL_LUA_CONFIG=CONFIG)
made = subprocess.run([REX, "block", "new", "-b", anchor, "test-music.deck.player"], env=env, capture_output=True, text=True, timeout=30)
address = made.stdout.strip()
opened_here = [address]
check("rex block new opens a type with a dash", made.returncode == 0
      and until(lambda: "track two 3" in run("dcore", "read", address.split(":")[-1])[1], 15),
      (made.stdout, made.stderr, run("dcore", "read", address.split(":")[-1])))
made = subprocess.run([REX, "block", "new", "-b", anchor, "test.pack.board"], env=env, capture_output=True, text=True, timeout=30)
address = made.stdout.strip()
opened_here.append(address)
until(lambda: "> alpha" in run("dcore", "read", address.split(":")[-1])[1], 15)
called = subprocess.run([REX, "block", "call", "-b", address, "pick", '{"row": 2}'], env=env, capture_output=True, text=True, timeout=30)
check("rex block call reaches a method added later", called.returncode == 0 and "beta" in called.stdout, (called.stdout, called.stderr))
for given in (address, address.split(":")[-1]):
    called = subprocess.run([REX, "api", "call", "block.method", json.dumps({"block_id": given, "method": "pick", "args": {"row": 3}})],
                            env=env, capture_output=True, text=True, timeout=30)
    check("rex api call block.method with the id %s" % given, called.returncode == 0 and "gamma" in called.stdout,
          (called.stdout, called.stderr))
for address in opened_here + [anchor]:
    run("dcore", "kill", address.split(":")[-1])
check("closing the terminals ends their blocks", until(lambda: not run(BLOCK, "list")[1].strip()), run(BLOCK, "list"))

finish("rex blocks")
