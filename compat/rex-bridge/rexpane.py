"""one Dactyl pane on one Rex terminal, kept there through dropped connections

what the pane's program, folder, status and title are comes from the server, so
everything from it is reduced to plain names and printable text before it is used
"""
import base64
import codecs
import ctypes
import hashlib
import json
import os
import re
import select
import signal
import sys
import termios
import time
import tty
from urllib.parse import quote

BACKOFF = (1, 2, 4, 8, 15, 30)
POLL, SLOW_POLL = 1.5, 15
# a terminal on its way to another session is in none for a moment
ON_ITS_WAY, AGAIN = 1.0, 0.03
GONE = "not_found", "block_not_found", "session_not_found"
PORT_EVENTS_REVISION = 16  # an older server tells of programs but not of ports
STATES = ("idle", "working", "done", "blocked", "error")
KINDS = ("permission", "question", "auth")
APPS = {"claude-code": "claude", "gemini-cli": "gemini"}

# questions a program asks its terminal. the Rex server has already answered them,
# and a second answer from this pane would arrive at the program as typing
QUERIES = re.compile(
    rb"\x1b\[[>=]?0?c|\x1b\[\??[56]n|\x1b\[\??[0-9;]*\$p|\x1b\[>0?q|\x1b\[\?u|\x1b\[1[468]t"
    rb"|\x1b\](?:1[0-9]|4;[0-9]+);\?(?:\x07|\x1b\\)|\x1bP[$+]q[^\x1b]*\x1b\\|\x1b\[\?996n")
FOCUS_MODE = re.compile(rb"\x1b\[\?1004([hl])")
PARTIAL = re.compile(rb"\x1b(?:\[[?>=]?[0-9;]*\$?|\](?:[0-9]{0,2};?[0-9]{0,3};?\??\x1b?)|P[$+]?q?[^\x1b]{0,64}\x1b?)?\Z")


def printable(text, limit=200):
    return "".join(ch for ch in str(text or "") if ch.isprintable())[:limit]


def word(text, limit=15):
    """a program name that is safe as a process name"""
    return re.sub(r"[^A-Za-z0-9._+-]", "", os.path.basename(str(text or "")))[:limit].lstrip("-.")


class Output:
    """the terminal's bytes on their way to this pane"""

    def __init__(self):
        self.hold = b""
        self.wants_focus = False

    def feed(self, data):
        data = self.hold + data
        self.hold = b""
        m = PARTIAL.search(data, max(0, len(data) - 96))
        if m and m.group():
            data, self.hold = data[:m.start()], data[m.start():]
        for mode in FOCUS_MODE.finditer(data):
            self.wants_focus = mode.group(1) == b"h"
        if FOCUS_MODE.search(data):
            # the pane keeps focus reports on: typing and focus are when it takes the size
            data = FOCUS_MODE.sub(b"", data) + b"\x1b[?1004h"
        return QUERIES.sub(b"", data)


def status_report(state=None, key="", kind=None, progress=None, app="", title="", msg=""):
    """one OSC 7501 report built only from checked values"""
    fields = ["state=" + (state if state in STATES + ("clear",) else "idle")]
    key = re.sub(r"[^A-Za-z0-9._/-]", "", str(key or ""))[:128]
    if key:
        fields.append("id=" + key)
    if kind in KINDS:
        fields.append("kind=" + kind)
    if isinstance(progress, int) and 0 <= progress <= 100:
        fields.append("progress=%d" % progress)
    app = word(app, 32)
    if app:
        fields.append("app=" + app)
    for name, value in (("title", title), ("msg", msg)):
        value = printable(value)
        if value:
            fields.append(name + "=" + base64.b64encode(value.encode()).decode())
    return ("\x1b]7501;%s\x1b\\" % ":".join(fields)).encode()


class Identity:
    """makes this process look like the program that runs on the server, to whoever reads /proc"""

    def __init__(self):
        self.now, self.area = None, None
        try:
            self.libc = ctypes.CDLL(None, use_errno=True)
            with open("/proc/self/stat") as f:
                fields = f.read().rsplit(")", 1)[1].split()
            start, end = int(fields[45]), int(fields[46])
            if 0 < start < end:
                self.area = (start, end - start)
            # unreadable /proc/<pid>/cwd makes dactyl-core use the folder reported with OSC 7
            self.libc.prctl(4, 0, 0, 0, 0)
        except (OSError, ValueError, IndexError):
            self.libc = None

    def set(self, name, script=""):
        if not self.libc or not name or (name, script) == self.now:
            return
        self.now = (name, script)
        self.libc.prctl(15, name.encode(), 0, 0, 0)
        if self.area:
            start, size = self.area
            line = "\0".join([name] + ([script] if script else [])).encode()[:size - 1]
            ctypes.memmove(start, line + b"\0" * (size - len(line)), size)


def resume_report(argv):
    """OSC 7577: after dactyl-core loses the program, it starts this pane again instead of a shell"""
    token = os.environ.get("OSC7577_TOKEN")
    if not token:
        return b""
    words = ",".join(base64.b64encode(a.encode()).decode() for a in argv)
    body = "pid=%d:time=%d:argv=%s" % (os.getpid(), time.time(), words)
    mac = hashlib.sha256(("%s:%s" % (body, token)).encode()).hexdigest()
    return ("\x1b]7577;%s:mac=%s\x1b\\" % (body, mac)).encode()


class Lost(Exception):
    pass


class Closed(Exception):
    """the terminal is gone from its session. final: its program ended, so it is in no other one"""

    def __init__(self, final=False):
        super().__init__()
        self.final = final


class Pane:
    def __init__(self, rx, args):
        self.rx, self.args = rx, args
        self.want = args.block
        self.fd_in, self.fd_out = sys.stdin.fileno(), sys.stdout.fileno()
        self.ctl = self.data = None
        self.session = self.block = None
        self.kind = "shell"
        self.program = self.agent = ""
        self.sized = False
        self.identity = Identity()
        self.wake_r, self.wake_w = os.pipe()
        self.code, self.quit = None, False
        self.tab, self.renewed, self.noted = None, None, False
        if getattr(args, "host", False):
            import rexhost
            self.tab = rexhost.Tab(rx, args)
            self.tab.share()

    def out(self, data):
        while data:
            data = data[os.write(self.fd_out, data):]

    def call(self, name, args=None):
        return self.ctl.block(name, self.session, self.block, args, self.kind == "plugin")

    def send(self, name, args):
        self.ctl.request(*self.ctl.method(name, self.session, self.block, args, self.kind == "plugin"))

    # ---- one connection, from hello until it drops

    def connect(self):
        rx, args = self.rx, self.args
        self.ctl = rx.Control(args.server, args.rex)
        self.no_ports = False
        hit = rx.locate(self.ctl, self.want)
        if not hit and self.tab:
            self.want = self.renewed = self.tab.renew(self.ctl)
            self.report()
            hit = rx.locate(self.ctl, self.want)
        if not hit:
            raise Closed()
        view, blk = hit
        self.kind = self.ctl.kind(blk)
        self.session, self.block = view["session_id"], blk["block_id"]
        self.ctl.events.clear()
        self.owner = None
        size = self.call("size")
        self.owner = size.get("owner")
        self.me = (self.ctl.welcome.get("client") or {}).get("id")
        self.claim()
        self.data, nonce = rx.open_stream(self.ctl, args.server, args.rex, self.session, self.block)
        self.stream, self.filter = rx.Stream(nonce), Output()
        self.paint()
        if self.tab:
            self.tab.reached(self.session)
        if self.renewed:
            import rexhost
            self.banner(rexhost.RENEWED % rx.host_of(args.server))
            self.renewed, self.noted = None, True

    def paint(self):
        self.redraw()
        self.shown = {}
        self.out(status_report("clear"))
        self.records()
        title = printable(self.call("title").get("title"))
        if title:
            self.out(("\x1b]2;%s\x1b\\" % title).encode())
        self.cwd = None
        self.look()

    def redraw(self):
        """the whole screen and scrollback, once. output that arrived while it was
        being read is in it already, so the read is repeated until the terminal held still.
        the fifth read is drawn even so, and the output goes on from there"""
        early = list(getattr(self.data, "held", []))
        self.data.held = []
        for attempt in range(5):
            screen = self.rx.screen(self.ctl, self.session, self.block, self.kind == "plugin")
            if attempt == 4:
                break
            moved = bool(early)
            for op, raw in early:
                self.stream.feed(raw)
            early = []
            time.sleep(0.05 * attempt)
            end = time.monotonic() + 0.2
            while time.monotonic() < end and select.select([self.data], [], [], 0.03)[0]:
                moved = True
                for op, raw in self.data.pump():
                    self.stream.feed(raw)
                if self.data.closed:
                    raise Lost()
            if not moved:
                break
        self.out(self.filter.feed(screen) + b"\x1b[?1004h")

    def take(self):
        if self.args.watch or not self.me or self.owner == self.me:
            return
        self.ctl.request("session.own_block", {"session_id": self.session, "block_ids": [self.block], "mode": "take"})
        self.owner = self.me

    def resize(self):
        """asked for once a window has sized this pane, applied by the server only while no other
        client owns the terminal. a pane nobody has shown yet keeps the terminal as it is"""
        if self.args.watch or not self.sized or not os.isatty(self.fd_out):
            return
        cols, rows, cw, ch = self.rx.tty_size(self.fd_out)
        size = {"columns": cols, "rows": rows}
        if cw and ch:
            size.update(cell_width_px=cw, cell_height_px=ch)
        self.send("resize", size)

    def claim(self):
        self.resize()
        if self.sized and not self.owner:
            self.take()

    # ---- what runs there

    def look(self):
        """program, folder and ports"""
        if self.kind == "plugin":
            return
        got = self.call("process")
        front = got.get("foreground") or got.get("child") or {}
        self.program = word(front.get("name") or front.get("argv0"))
        self.pose()
        cwd = self.rx.folder_of(self.args.server, front.get("cwd"))
        if cwd and cwd != self.cwd:
            self.cwd = cwd
            self.out(("\x1b]7;file://localhost%s\x1b\\" % quote(cwd)).encode())
        self.ports()

    def ports(self):
        if not self.args.state:
            return
        if self.no_ports:
            return
        try:
            got = self.call("ports")
        except self.rx.Fail as e:
            if e.code != "method_not_found":
                raise
            self.no_ports, got = True, {}
        found = [{"port": p["port"], "address": re.sub(r"[^0-9a-fA-F:.%]", "", str(p.get("address")))}
                 for p in got.get("ports") or []
                 if p.get("protocol") == "tcp" and isinstance(p.get("port"), int) and 0 < p["port"] < 65536]
        if found == getattr(self, "found", None):
            return
        self.found = found
        path = os.path.join(self.args.state, "ports-%s-%s.json" % (self.args.server_id, word(self.block.split(":")[-1], 64)))
        try:
            with open(path + ".new", "w") as f:
                json.dump({"block": self.block, "ports": found}, f)
            os.replace(path + ".new", path)
        except OSError:
            pass

    def pose(self):
        """dactyl-core drops reports while a shell is in front, and a script shows up as its
        shell here, so a pane with a report poses as the program that made it"""
        self.identity.set(self.agent or self.program)

    def records(self):
        if self.kind == "plugin":
            return
        now = {}
        found = self.call("program_status").get("records") or []
        app = next((word(r.get("app") or r.get("effective_app")) for r in found if r.get("app") or r.get("effective_app")), "")
        self.agent = APPS.get(app, app) or ("agent" if found else "")
        self.pose()
        for r in found:
            key = str(r.get("id") or "")
            now[key] = status_report(r.get("state"), key, r.get("kind"), r.get("progress"),
                                     r.get("app") or r.get("effective_app"), r.get("title"), r.get("msg"))
        for key in [k for k in self.shown if k not in now]:
            self.out(status_report("clear", key))
        for key, report in now.items():
            if self.shown.get(key) != report:
                self.out(report)
        self.shown = now

    def events(self):
        for event in self.ctl.events:
            kind, payload = event.get("type"), event.get("payload") or {}
            if kind == "session_destroyed" and payload.get("session_id") == self.session:
                raise Closed()
            if kind != "session_event" or payload.get("session_id") != self.session:
                continue
            inner = payload.get("event") or {}
            what, body = inner.get("type"), inner.get("payload") or {}
            if body.get("block_id") != self.block:
                continue
            if what == "block_closed":
                raise Closed(body.get("reason") == "exit")
            if what == "block_owner_changed":
                self.owner = body.get("owner")
                # whoever had the size is gone: this pane's size applies now
                if not self.owner:
                    self.claim()
            if what == "block_event":
                name = str(body.get("name"))
                if name.startswith("program_status"):
                    self.dirty_records = True
                elif name in ("process_changed", "ports_changed", "pwd_changed"):
                    self.dirty_look = True
                    if name != "pwd_changed" and self.ctl.revision >= PORT_EVENTS_REVISION:
                        self.poll = SLOW_POLL
        self.ctl.events.clear()

    # ---- the pane

    def typed(self, data):
        focus = re.findall(rb"\x1b\[[IO]", data)
        rest = re.sub(rb"\x1b\[[IO]", b"", data)
        if rest or b"\x1b[I" in focus:
            self.take()
        if focus and self.filter.wants_focus:
            rest = data
        if rest and not self.args.watch:
            text = self.decode.decode(rest)
            if not text:
                return
            if self.kind == "plugin":
                self.send("input", {"parts": self.rx.input_parts(text)})
            else:
                self.send("write", {"data": text})
            if "\r" in text:
                # rex sends process_changed for a cd, dactyl-rexd sends nothing
                self.next_look = min(self.next_look, time.monotonic() + POLL)

    def run_connected(self):
        self.decode = codecs.getincrementaldecoder("utf-8")("replace")
        self.dirty_records = self.dirty_look = False
        self.poll = POLL
        self.next_look = time.monotonic() + self.poll
        while True:
            for op, raw in getattr(self.ctl.ws, "held", []):
                self.ctl.take(raw)
            self.ctl.ws.held = []
            self.events()
            if self.dirty_records:
                self.dirty_records = False
                self.records()
                continue
            if self.dirty_look or time.monotonic() >= self.next_look:
                self.dirty_look, self.next_look = False, time.monotonic() + self.poll
                self.look()
                continue
            ready, _, _ = select.select([self.data, self.ctl.ws, self.fd_in, self.wake_r], [], [], 0.3)
            if self.wake_r in ready:
                got = os.read(self.wake_r, 64)
                if b"q" in got:
                    self.code, self.quit = 0, True
                    return
                if b"w" not in got:
                    continue
                first, self.sized = not self.sized, True
                self.claim()
                # the first paint was made for a size nobody was looking at
                if first:
                    time.sleep(0.2)
                    self.redraw()
            if self.data in ready:
                for op, raw in self.data.pump():
                    out, notes = self.stream.feed(raw)
                    if out:
                        self.out(self.filter.feed(out))
                    for n in notes:
                        if n.get("type") == "child_exited":
                            self.code = int(n.get("exit_code") or 0)
                            return
                if self.data.closed:
                    if self.data.closed[0] == 4000:
                        raise Closed()
                    raise Lost()
            if self.ctl.ws in ready:
                for op, raw in self.ctl.ws.pump():
                    msg = self.ctl.take(raw)
                    error = (msg or {}).get("error") or {}
                    if error.get("code") == "session_not_found":
                        raise Closed()
                if self.ctl.ws.closed:
                    raise Lost()
            else:
                self.ctl.overdue()
            if self.fd_in in ready:
                data = os.read(self.fd_in, 65536)
                if not data:
                    self.code = 0
                    return
                if self.noted:
                    self.noted = False
                    self.redraw()
                self.typed(data)

    def drop(self):
        for ws in (self.data, self.ctl and self.ctl.ws):
            if ws:
                try:
                    ws.pipe.close()
                except OSError:
                    pass
        self.data = self.ctl = None

    def exited(self):
        """whether the program's end is what closed the stream. an older server gives no reason with block_closed"""
        end = time.monotonic() + 0.05
        while self.data and not self.data.closed and time.monotonic() < end:
            if not select.select([self.data], [], [], max(0, end - time.monotonic()))[0]:
                break
            for _, raw in self.data.pump():
                out, notes = self.stream.feed(raw)
                if out:
                    self.out(self.filter.feed(out))
                for n in notes:
                    if n.get("type") == "child_exited":
                        self.code = int(n.get("exit_code") or 0)
                        return True
        return False

    def moved(self, closed):
        """whether the terminal went to another session, where the pane goes after it"""
        if closed.final or self.exited():
            return False
        end = time.monotonic() + ON_ITS_WAY
        while True:
            try:
                if self.rx.locate(self.ctl, self.want):
                    self.drop()
                    return True
            except (self.rx.Fail, OSError) as e:
                if self.ctl.ws.closed or isinstance(e, OSError):
                    raise Lost()
            if time.monotonic() >= end:
                return False
            # what is typed meanwhile waits for the terminal
            if select.select([self.wake_r], [], [], AGAIN)[0]:
                got = os.read(self.wake_r, 64)
                self.sized = self.sized or b"w" in got
                if b"q" in got:
                    self.quit = True
                    return False

    def follow(self):
        """one connection. True when the terminal is somewhere else by now"""
        try:
            self.connect()
            self.run_connected()
        except Closed as e:
            return self.moved(e)
        except self.rx.Fail as e:
            if e.code not in GONE or not self.ctl or self.ctl.ws.closed:
                raise
            return self.moved(Closed())
        return False

    def banner(self, text):
        """on the last row, over the kept screen. the next full paint removes it"""
        cols, rows = self.rx.tty_size(self.fd_out)[:2] if os.isatty(self.fd_out) else (80, 24)
        line = printable(text)
        if len(line) > cols - 2:
            line = line[:max(0, cols - 5)] + "..."
        # autowrap off: a line that does not fit must not scroll the kept screen
        self.out(("\x1b7\x1b[?7l\x1b[%d;1H\x1b[0;7m\x1b[2K %s \x1b[0m\x1b[?7h\x1b8" % (rows, line)).encode())

    def wait(self, seconds):
        """False when the pane is closing. Enter or a signal ends the wait early"""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            ready, _, _ = select.select([self.fd_in, self.wake_r], [], [], max(0, end - time.monotonic()))
            if self.wake_r in ready:
                got = os.read(self.wake_r, 64)
                self.sized = self.sized or b"w" in got
                if b"q" in got:
                    self.quit = True
                    return False
                if b"r" in got:
                    return True
            if self.fd_in in ready:
                got = os.read(self.fd_in, 4096)
                if not got:
                    return False
                if b"\r" in got or b"\n" in got:
                    return True
        return True

    def report(self):
        argv = [self.want if a == self.args.block else a for a in sys.argv[1:]]
        self.out(resume_report([sys.executable, "-B", os.path.realpath(sys.argv[0])] + argv))

    def run(self):
        saved = termios.tcgetattr(self.fd_in) if os.isatty(self.fd_in) else None
        for number, byte in ((signal.SIGWINCH, b"w"), (signal.SIGTERM, b"q"), (signal.SIGHUP, b"q"), (signal.SIGUSR1, b"r")):
            signal.signal(number, lambda *_, b=byte: os.write(self.wake_w, b))
        failures = hops = 0
        try:
            if saved:
                tty.setraw(self.fd_in)
            self.identity.set("sh")
            if self.args.state or self.tab:
                self.report()
            while self.code is None:
                began = time.monotonic()
                try:
                    if self.follow():
                        # a terminal that is there and still refuses must not be asked without a pause
                        hops = hops + 1 if time.monotonic() - began < 1 else 0
                        if hops > 5 and not self.wait(1):
                            self.code = 0
                    elif self.code is None:
                        self.code = 0
                except (Lost, self.rx.Fail, OSError) as e:
                    reason = str(e) if isinstance(e, self.rx.Fail) else "Lost the connection to %s." % self.rx.host_of(self.args.server)
                    self.drop()
                    if self.tab:
                        self.tab.lost()
                    failures = 0 if time.monotonic() - began > 30 else failures
                    delay = BACKOFF[min(failures, len(BACKOFF) - 1)]
                    failures += 1
                    again = "Reconnecting..." if delay < 8 else "Trying again in %d s, or press Enter." % delay
                    self.banner("%s %s" % (reason, again))
                    if not self.wait(delay):
                        self.code = 0
        finally:
            if saved:
                termios.tcsetattr(self.fd_in, termios.TCSADRAIN, saved)
            self.drop()
            if self.tab and self.quit:
                self.tab.left(self.want)
        return self.code or 0
