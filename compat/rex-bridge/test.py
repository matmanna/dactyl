#!/usr/bin/env python3
"""runs dactyl-rex against a fake rex server that reports api revision 31 or 57"""
import base64, contextlib, fcntl, importlib.machinery, importlib.util, io, json, os, pty, re, select, shutil, signal, socket, struct, subprocess, sys, tempfile, termios, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
BRIDGE = os.path.join(HERE, "dactyl-rex")
TERMINAL = "com.superlogical.terminal"
NONCE = 7
SHELL = {"block_id": "block:aaaa1111", "label": "shell", "creator_name": TERMINAL, "flavor": TERMINAL + ".shell"}
FILES = {"block_id": "block:bbbb2222", "label": "onboard", "creator_name": "com.superlogical.onboarding",
         "flavor": "com.superlogical.onboarding.page"}
NOTES = {"block_id": "block:cccc3333", "label": "notes", "creator_name": "com.example.notes", "flavor": "com.example.notes.page"}

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL: %s %s" % (name, str(detail)[:600]))


class Fake:
    opening = None  # messages a terminal's stream starts with, in place of the ones below

    def __init__(self, path, revision):
        self.revision, self.calls, self.data, self.evil = revision, [], None, False
        self.flood = self.mute = False
        self.portless = False
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.bind(path)
        self.sock.listen(8)
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(conn,), daemon=True).start()

    def serve(self, conn):
        f = conn.makefile("rb")
        path = f.readline().split()[1]
        while f.readline() not in (b"\r\n", b""):
            pass
        conn.sendall(b"HTTP/1.1 101 Switching Protocols\r\n\r\n")
        lock = threading.Lock()

        def send(op, body):
            n = len(body)
            head = bytes([0x80 | op]) + (bytes([n]) if n < 126 else bytes([126]) + struct.pack(">H", n))
            with lock:
                conn.sendall(head + body)

        def frames():
            while True:
                head = f.read(2)
                if len(head) < 2:
                    return
                n = head[1] & 0x7F
                if n == 126:
                    n = struct.unpack(">H", f.read(2))[0]
                elif n == 127:
                    n = struct.unpack(">Q", f.read(8))[0]
                mask, body = f.read(4), f.read(n)
                yield head[0] & 0x0F, bytes(b ^ mask[i & 3] for i, b in enumerate(body))

        try:
            for op, body in frames():
                if op == 8:
                    return
                if path == b"/api/data":
                    self.data = send
                    if self.opening:
                        for m in self.opening:
                            send(2, m)
                        continue
                    first = b"\x81" + bytes(23) + struct.pack("<Q", NONCE)
                    then = b"SNAPSHOT-BYTES\x1b_rex1;%d;{\"type\":\"size\"}\x1b\\live-output\r\n" % NONCE
                    conn.sendall(b"".join(bytes([0x82, len(m)]) + m for m in (first, then)))
                    if self.flood:
                        threading.Thread(target=self.pour, args=(send,), daemon=True).start()
                    continue
                self.control(json.loads(body), send)
        except OSError:
            pass
        finally:
            conn.close()

    def pour(self, send):
        n = 0
        try:
            while self.flood:
                n += 1
                send(2, b"line %d\r\n" % n)
                time.sleep(0.005)
        except OSError:
            pass

    def control(self, msg, send):
        def reply(payload=None, error=None):
            out = {"type": "response", "id": msg.get("id")}
            out.update({"error": error} if error else {"payload": payload or {}})
            send(1, json.dumps(out).encode())

        if msg["type"] == "hello":
            self.asked = msg["api_revision"]
            send(1, json.dumps({"type": "welcome", "protocol": "rex.control.v1",
                                "api_revision": min(msg["api_revision"], self.revision),
                                "api_server_revision": self.revision}).encode())
            return
        method, p = msg["method"], msg["payload"]
        self.calls.append((method, p))
        self.tell = send
        if self.mute:
            return
        blocks = [SHELL, FILES] + ([NOTES] if self.revision >= 57 else [])
        view = {"session_id": "session:s1", "label": "work", "windows": [
            {"window_id": "window:w1", "label": "one", "layers": [{"kind": "tiled", "blocks": blocks}]}]}
        if method in ("session.attach", "session.view") and self.evil:
            view["windows"][0]["layers"][0]["blocks"] = [dict(blocks[0], label="shell\x1b[2J")] + blocks[1:]
        if method == "session.list":
            return reply({"sessions": [{"session_id": "session:s1"}]})
        if method == "session.attach":
            return reply({"view": view})
        if method == "session.view":
            return reply(view)
        if method == "block_creator.list":
            return reply({"creators": [{"name": "com.example.notes", "flavors": [{"flavor": NOTES["flavor"], "ui": ["terminal"]}]},
                                       {"name": "com.superlogical.onboarding", "flavors": [{"flavor": FILES["flavor"]}]}]})
        if method == "data.connect":
            return reply({"ticket": base64.urlsafe_b64encode(bytes(16)).decode().rstrip("="), "expires_in_ms": 1000})
        block = next((b for b in blocks if b["block_id"] == p.get("block_id")), None)
        name = p.get("method") if method == "block.method" else method.rsplit(".", 1)[-1]
        if method.startswith(TERMINAL + ".") and block["creator_name"] != TERMINAL:
            return reply(error={"code": "conflict", "message": "made by another creator"})
        # a screen too big for one reply: the rest comes from blob_read, in `data`
        if name in ("format", "blob_read"):
            screen = "earlier screen of " + block["label"]
            if name == "format":
                return reply({"content": screen[:8], "id": 1, "total": len(screen), "eof": False})
            rest = screen[p["args"]["offset"]:]
            return reply({"id": 1, "data": rest, "total": len(screen), "eof": True})
        if name == "ports" and self.portless:
            return reply(error={"code": "method_not_found", "message": "method not found: ports"})
        if name == "write":
            self.data(2, b"wrote:" + p["args"]["data"].encode() + b"\r\n")
            if "Z" in p["args"]["data"]:
                self.data(8, struct.pack(">H", 1000))
        if name == "input":
            self.data(2, b"input:" + json.dumps(p["args"]["parts"]).encode() + b"\r\n")
            if any("Z" in part.get("text", "") for part in p["args"]["parts"]):
                time.sleep(0.05)
                self.data(8, struct.pack(">H", 1000))
        reply({})


class Many(Fake):
    """`count` sessions of one terminal. views are held until no more are asked for, then answered last first"""

    def __init__(self, path, count):
        self.ids = ["session:%d" % i for i in range(count)]
        self.where = {"block:%d" % i: sid for i, sid in enumerate(self.ids)}
        self.gone, self.broken, self.stale, self.resolves, self.drop = set(), set(), {}, True, None
        self.waiting, self.peak, self.timer, self.guard = [], 0, None, threading.Lock()
        super().__init__(path, 31)

    def view(self, sid):
        return {"session_id": sid, "label": "label " + sid, "windows": [
            {"window_id": "window:" + b, "label": "one", "layers": [
                {"kind": "tiled", "layout": {"block_id": b}, "blocks": [dict(SHELL, block_id=b)]}]}
            for b, at in self.where.items() if at == sid]}

    def flush(self):
        with self.guard:
            asked, self.waiting = self.waiting[::-1], []
        for answer in asked:
            answer()

    def control(self, msg, send):
        if msg["type"] == "hello":
            return super().control(msg, send)
        method, p = msg["method"], msg["payload"]
        self.calls.append((method, p))
        sid = p.get("session_id")

        def reply(payload=None, code=None):
            body = {"error": {"code": code, "message": "no"}} if code else {"payload": payload}
            send(1, json.dumps(dict(body, type="response", id=msg["id"])).encode())

        if method == self.drop:
            send(8, struct.pack(">H", 1001))
            raise OSError("dropped")
        if method == "session.list":
            return reply({"sessions": [{"session_id": i} for i in self.ids]})
        if method == "target.resolve":
            if not self.resolves:
                return reply(code="method_not_found")
            block = p["queries"][0]
            at = self.stale.get(block) or self.where.get(block)
            return reply({"results": [{"status": "resolved", "target": {"session_id": at}} if at else {"status": "not_found"}]})
        if method == "session.attach":
            return reply(code="session_not_found") if sid in self.gone else reply({"view": self.view(sid)})
        if method == "session.view":
            with self.guard:
                self.waiting.append(lambda: reply(code="session_not_found") if sid in self.gone
                                    else reply(code="internal") if sid in self.broken else reply(self.view(sid)))
                self.peak = max(self.peak, len(self.waiting))
                if self.timer:
                    self.timer.cancel()
                self.timer = threading.Timer(0.15, self.flush)
                self.timer.start()
            return
        reply({})


def run(env, *args):
    p = subprocess.run([sys.executable, "-B", BRIDGE] + list(args), env=env, capture_output=True, text=True, timeout=20)
    return p.returncode, p.stdout, p.stderr


def together(root):
    """many sessions: what a sync and a pane ask for, and what they do when some of it fails"""
    sys.dont_write_bytecode = True
    sys.path.insert(0, HERE)
    import rexlink
    loader = importlib.machinery.SourceFileLoader("bridge", BRIDGE)
    rx = importlib.util.module_from_spec(importlib.util.spec_from_loader("bridge", loader))
    loader.exec_module(rx)

    def server(count):
        path = os.path.join(root, "many%d.sock" % count)
        if os.path.exists(path):
            os.unlink(path)
        return Many(path, count), "unix://" + path

    def asked(fake):
        got = [m for m, _ in fake.calls]
        del fake.calls[:]
        return got

    def refused(ask):
        try:
            ask()
        except (rx.Fail, OSError) as e:
            return e

    fake, target = server(20)
    link = rexlink.Link(rx, root, "x")
    link.entry = {"target": target}
    link.connect()
    got = link.remote()
    check("views are asked for together", fake.peak == 20, fake.peak)
    check("each answer goes to its session", list(got) == fake.ids and all(
        s["label"] == "label " + sid and s["windows"][0]["tree"]["b"] == "block:" + sid.split(":")[1] for sid, s in got.items()), got)
    check("a sync attaches to no session", "session.attach" not in asked(fake), fake.calls)
    fake.gone = {"session:3", "session:19"}
    check("a session that ended is left out", list(link.remote()) == [i for i in fake.ids if i not in fake.gone])
    fake.broken = {"session:5"}
    error = refused(link.remote)
    check("another refusal is not an ended session", getattr(error, "code", None) == "internal", error)
    fake.broken = set()
    check("and the connection still works", len(link.remote()) == 18)
    fake.drop = "session.view"
    check("a connection lost during a sync is an error", refused(link.remote))
    fake.drop = None

    def pane(block):
        ctl = rx.Control(target, "rex")
        del fake.calls[:]
        hit = rx.locate(ctl, block)
        joined = [p["session_id"] for m, p in fake.calls if m == "session.attach"]
        return hit and (hit[0]["session_id"], hit[1]["block_id"]), joined, asked(fake)

    hit, joined, calls = pane("block:7")
    check("a pane asks for its own session only", hit == ("session:7", "block:7") and calls == ["target.resolve", "session.attach"], calls)
    fake.stale = {"block:7": "session:8"}
    hit, joined, calls = pane("block:7")
    check("a block that moved is found again", hit == ("session:7", "block:7") and joined[-1] == "session:7", (hit, joined))
    fake.stale = {"block:7": "session:3"}
    check("also when its old session ended", pane("block:7")[0] == ("session:7", "block:7"))
    fake.stale = {}
    check("a block that closed is not found", pane("block:99")[0] is None)
    fake.resolves = False
    hit, joined, calls = pane("block:7")
    check("a server without target.resolve", hit == ("session:7", "block:7") and joined == ["session:7"], (hit, calls))
    fake.resolves = True
    for method in ("target.resolve", "session.attach", "session.view"):
        fake.drop, fake.stale = method, {"block:7": "session:8"}
        check("a connection lost at %s is an error" % method, refused(lambda: pane("block:7")))
    fake.sock.close()

    fake, target = server(150)
    ctl = rx.Control(target, "rex")
    views = rx.survey(ctl)
    check("no more than 64 at once", fake.peak == 64 and [v["session_id"] for v in views] == fake.ids, (fake.peak, len(views)))
    ctl.ws.close()
    fake.sock.close()


def read_until(fd, want, seen=b""):
    end = time.monotonic() + 8
    while want not in seen and time.monotonic() < end:
        if select.select([fd], [], [], 0.1)[0]:
            try:
                chunk = os.read(fd, 65536)
            except OSError:
                break
            if not chunk:
                break
            seen += chunk
    return seen


def attach(env, server, block, typed, want):
    pid, fd = pty.fork()
    if pid == 0:
        os.execvpe(sys.executable, [sys.executable, "-B", BRIDGE, "attach", "-S", server, block], env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
    seen = read_until(fd, b"live-output")
    for chunk in typed:
        os.write(fd, chunk)
        time.sleep(0.05)
    seen = read_until(fd, want, seen)
    read_until(fd, b"never")
    code = os.waitpid(pid, 0)[1]
    os.close(fd)
    return code, seen


def follow_busy(env, server, fake):
    """a terminal that never stops printing is still drawn, typed into and closed"""
    fake.flood = True
    pid, fd = pty.fork()
    if pid == 0:
        os.execvpe(sys.executable, [sys.executable, "-B", BRIDGE, "attach", "--follow", "-S", server, SHELL["block_id"]], env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
    seen = read_until(fd, b"earlier screen of shell")
    check("a busy terminal is drawn", b"earlier screen of shell" in seen, seen[-300:])
    os.write(fd, b"hi")
    seen = read_until(fd, b"wrote:hi", seen)
    check("and typed into", b"wrote:hi" in seen, seen[-300:])
    for _ in range(20):
        if not re.search(rb"line \d+\r\n", seen):
            seen += read_until(fd, b"\n")
    last = max(map(int, re.findall(rb"line (\d+)\r\n", seen)), default=0) + 50
    seen = read_until(fd, b"line %d\r\n" % last, seen)
    rows = [int(n) for n in re.findall(rb"line (\d+)\r\n", seen)]
    check("with no output missing", len(rows) >= 50 and rows == list(range(rows[0], rows[0] + len(rows))), rows[:50])
    os.kill(pid, signal.SIGTERM)
    end, done = time.monotonic() + 5, 0
    while not done and time.monotonic() < end:
        drain(fd)
        done = os.waitpid(pid, os.WNOHANG)[0]
    check("and closed", done == pid)
    if not done:
        os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)
    os.close(fd)
    fake.flood = False


def drain(fd):
    try:
        if select.select([fd], [], [], 0.05)[0]:
            os.read(fd, 65536)
    except OSError:
        time.sleep(0.05)


def remote_text():
    """nothing a server says can become an escape sequence, a second report or another program's input"""
    sys.dont_write_bytecode = True
    sys.path.insert(0, HERE)
    import rexpane, rexlink

    evil = "x\x1b]7501;state=blocked\x1b\\\x07\n:app=other"
    got = rexpane.status_report(evil, evil, evil, evil, evil, evil, evil)
    body = got[len(b"\x1b]7501;"):-2]
    check("a report stays one report", got.count(b"\x1b") == 2 and b"\x07" not in got and b"\n" not in got, got)
    check("with only known states and kinds", body.startswith(b"state=idle:") and b"kind=" not in body, got)
    check("and one app field", body.count(b":app=") == 1, got)
    check("a program name is a plain word", rexpane.word("../../-rf \x1b[2J;sh") == "rf2Jsh", rexpane.word("../../-rf \x1b[2J;sh"))

    out = rexpane.Output()
    asked = b"a\x1b[c\x1b[>c\x1b[6n\x1b]11;?\x07\x1b[?2026$pb"
    check("questions are not asked twice", out.feed(asked) == b"ab", out.feed(asked))
    split = rexpane.Output()
    check("nor when split between reads", split.feed(b"a\x1b[6") + split.feed(b"nb") == b"ab")
    mode = rexpane.Output()
    kept = mode.feed(b"\x1b[?1004l")
    check("focus reports stay on for the pane", kept == b"\x1b[?1004h" and not mode.wants_focus, kept)

    bridge = load_bridge()
    a, b = "block:01a2a4fe-cec7-7a8b-a7fd-e5f7f0ea0ee9", "block:01a2a4fe-fa07-7529-8040-b9cd854094e3"
    got = (bridge.short(a), bridge.short(b), bridge.matches(a, bridge.short(a)), bridge.matches(b, "01a2a4fe-fa07"))
    check("ids made together stay apart", got == ("f0ea0ee9", "854094e3", True, True), got)
    for bad in ("-oProxyCommand=id", "user@-oProxyCommand=id", "-l@host", "host name", "a;b", "$(id)"):
        check("not a server: " + bad, not bridge.SERVER.fullmatch(bad))
    with tempfile.TemporaryDirectory() as folder:
        config = os.path.join(folder, "config")
        with open(config, "w") as f:
            f.write("Host one two *.lan !no -bad\n  User me\nHost=three\n")
        check("ssh config gives host names only", rexlink.ssh_hosts(config) == ["one", "two", "three"], rexlink.ssh_hosts(config))

    tree = {"t": "row", "w": 1, "c": [{"b": "a", "w": 0.6}, {"t": "row", "w": 0.4, "c": [{"b": "b", "w": 0.5}, {"b": "c", "w": 0.5}]}]}
    flat = rexlink.flatten(tree)
    check("rows in rows become one row", [k["w"] for k in flat["c"]] == [0.6, 0.2, 0.2], flat)


def load_bridge():
    loader = importlib.machinery.SourceFileLoader("dactyl_rex", BRIDGE)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("dactyl_rex", loader))
    loader.exec_module(module)
    return module


def refusal(rx, ask):
    try:
        ask()
    except rx.Fail as e:
        return str(e)


def size_limits():
    """a connection is closed when one of the size limits is passed, and what fits still arrives"""
    rx = load_bridge()

    def frame(first, n, body=b""):
        return bytes([first, 127]) + struct.pack(">Q", n) + body

    def talk(*sent, head=b"HTTP/1.1 101 Switching Protocols\r\n\r\n"):
        """(messages, error, whether the pipe was closed, the close code sent) for a server that sends these bytes"""
        class Pipe:
            rfd, wrote, shut = -1, b"", False
            left = [head] + [part[i:i + 65536] for part in sent for i in range(0, len(part), 65536)]

            def write(self, data):
                self.wrote += data

            def ready(self, seconds):
                return True

            def read(self):
                return self.left.pop(0) if self.left else b""

            def close(self):
                self.shut = True

        pipe, got = Pipe(), []

        def go():
            ws = rx.WS(pipe, "/", "x")
            pipe.wrote = b""
            while pipe.left:
                got.extend(ws.pump())

        error = refusal(rx, go)
        code = None
        if pipe.wrote[:1] == b"\x88":
            code = struct.unpack(">H", bytes(b ^ pipe.wrote[2 + i] for i, b in enumerate(pipe.wrote[6:8])))[0]
        return got, error, pipe.shut, code

    most = rx.MAX_MESSAGE
    got, error, shut, _ = talk(frame(0x82, most, bytes(most)))
    check("a message of exactly the limit arrives", [(op, len(raw)) for op, raw in got] == [(2, most)] and not error and not shut, error)
    got, error, shut, _ = talk(b"\x01\x02ab\x89\x01p\x00\x00\x80\x01c\x81\x01d")
    check("a message in parts arrives", got == [(1, b"abc"), (1, b"d")] and not error, (got, error))
    got, error, shut, code = talk(frame(0x82, most + 1))
    check("a longer frame closes the connection before it is read", error and str(most) in error and shut and code == 1009, (error, shut, code))
    half = most // 2 + 1
    got, error, shut, code = talk(frame(0x02, half, bytes(half)), frame(0x80, half))
    check("so do parts that are longer together", error and str(most) in error and shut and code == 1009, (error, shut, code))
    got, error, shut, code = talk(frame(0x89, most + 1))
    check("and a longer ping", error and shut and code == 1009, (error, shut, code))
    got, error, shut, _ = talk(head=b"HTTP/1.1 101 x\r\n" + b"a: b\r\n" * rx.MAX_HEAD)
    check("a first reply longer than the limit closes the connection", error and str(rx.MAX_HEAD) in error and shut, (error, shut))

    stream = rx.Stream(NONCE)
    mark = b"\x1b_rex1;%d;" % NONCE
    stream.feed(mark + b"{}\x1b\\")
    check("a note that is not finished is held", stream.feed(b"a" + mark + b'{"type":') == (b"a", [])
          and stream.feed(b'"theme"}\x1b\\b') == (b"b", [{"type": "theme"}]))
    error = refusal(rx, lambda: [stream.feed(part) for part in [mark] + [bytes(65536)] * (rx.MAX_NOTE // 65536 + 1)])
    check("one longer than the limit is an error", error and str(rx.MAX_NOTE) in error, error)

    rx.MAX_SCREEN = 1000
    ctl = type("Ctl", (), {"block": lambda self, *a: {"id": 1, "content": "x" * 300, "data": "x" * 300}})()
    error = refusal(rx, lambda: rx.screen(ctl, "s", "b"))
    check("a screen that never ends is an error", error and "1000" in error, error)


def event(name, pad=""):
    return json.dumps({"type": "event", "payload": {"type": "session_event", "payload": {
        "session_id": "session:s1", "event": {"type": "block_event", "payload": {
            "block_id": SHELL["block_id"], "name": name, "payload": {"x": pad}}}}}}).encode()


def events_kept(root):
    """events that nobody has read are kept up to a limit, and past it the connection ends"""
    rx = load_bridge()
    path = os.path.join(root, "kept.sock")
    fake = Fake(path, 31)
    ctl = rx.Control("unix://" + path, "rex")
    rx.MAX_EVENTS = 100
    for _ in range(3):
        for _ in range(100):
            ctl.take(event("title_changed"))
        ctl.events.clear()
    check("events that are read do not add up", not ctl.ws.closed)
    error = refusal(rx, lambda: [ctl.take(event("title_changed")) for _ in range(101)])
    check("too many at once end the connection", error and "100 events" in error and ctl.ws.closed[0] == 1009 and len(ctl.events) == 100, error)
    ctl = rx.Control("unix://" + path, "rex")
    big = event("title_changed", "x" * (1 << 20))
    error = refusal(rx, lambda: [ctl.take(big) for _ in range(9)])
    check("so do too many bytes", error and str(rx.MAX_MESSAGE) in error and len(ctl.events) == 7, (error, len(ctl.events)))
    fake.sock.close()


def no_answer(root):
    """a server that stops answering ends the connection, wherever the wait is"""
    rx = load_bridge()
    rx.FIRST_WAIT = rx.QUIET_WAIT = 0.5
    path = os.path.join(root, "mute.sock")
    target = "unix://" + path

    def timed(ask):
        began = time.monotonic()
        return refusal(rx, ask), time.monotonic() - began

    held = socket.socket(socket.AF_UNIX)
    held.bind(path)
    held.listen(0)
    error, took = timed(lambda: rx.Control(target, "rex"))
    check("no first reply", error and "stopped answering" in error and 0.4 < took < 3, (error, took))
    full = []
    for _ in range(3):
        full.append(socket.socket(socket.AF_UNIX))
        full[-1].setblocking(False)
        full[-1].connect_ex(path)
    error, took = timed(lambda: rx.Control(target, "rex"))
    # macos lets a connection past a full queue, so there it is the answer that does not come
    check("a server that takes no connection", error and ("cannot reach" in error or sys.platform == "darwin" and "stopped answering" in error) and 0.4 < took < 3, (error, took))
    for one in full + [held]:
        one.close()
    os.unlink(path)

    fake = Fake(path, 31)
    ctl = rx.Control(target, "rex")
    check("an answer leaves nothing open", ctl.call("session.view") and not ctl.asked, ctl.asked)
    fake.mute = True
    error, took = timed(lambda: ctl.call("session.list"))
    check("a request without an answer", error and "stopped answering" in error and ctl.ws.closed and 0.4 < took < 3, (error, took))

    ctl = rx.Control(target, "rex")
    rx.ANSWER_WAIT = 1.5
    ctl.request("session.list")
    end = time.monotonic() + 5
    while not hasattr(fake, "tell") or len(fake.calls) < 3 and time.monotonic() < end:
        time.sleep(0.01)
    tell, going = fake.tell, [True]

    def trickle():
        try:
            while going:
                tell(1, event("title_changed"))
                time.sleep(0.1)
        except OSError:
            pass

    threading.Thread(target=trickle, daemon=True).start()
    error, took = timed(lambda: ctl.call("session.list"))
    check("events do not count as an answer", error and "stopped answering" in error and 1.4 < took < 4, (error, took))
    going.clear()

    ctl = rx.Control(target, "rex")
    ctl.request("session.list")
    ctl.overdue()
    time.sleep(1.6)
    error = refusal(rx, ctl.overdue)
    check("a request nobody waits for", error and "stopped answering" in error and ctl.ws.closed, error)
    fake.sock.close()
    os.unlink(path)

    near, far = socket.socketpair()
    near.setblocking(False)
    pipe = rx.Pipe.__new__(rx.Pipe)
    pipe.proc, pipe.sock, pipe.patience = None, near, rx.QUIET_WAIT
    pipe.rfd = pipe.wfd = near.fileno()
    ws = rx.WS.__new__(rx.WS)
    ws.pipe, ws.closed = pipe, None
    error, took = timed(lambda: ws.send(1, bytes(4 << 20)))
    check("a server that reads nothing", error and "stopped answering" in error and ws.closed and 0.4 < took < 3, (error, took))
    far.close()


def comes_back():
    """a pane waits longer after each connection that fails"""
    import rexpane
    kept, handlers = rexpane.Identity, {n: signal.getsignal(n) for n in (signal.SIGWINCH, signal.SIGTERM, signal.SIGHUP, signal.SIGUSR1)}
    rexpane.Identity = type("Identity", (), {"set": lambda *a: None})
    rx = load_bridge()
    pane = rexpane.Pane(rx, type("Args", (), {"block": "b", "server": "host", "state": None})())
    pane.fd_in, pane.fd_out = os.open(os.devnull, os.O_RDONLY), os.open(os.devnull, os.O_WRONLY)
    waits = []

    def fails():
        raise rx.Fail("no")

    pane.connect, pane.wait = fails, lambda seconds: waits.append(seconds) or len(waits) < 8
    try:
        pane.run()
    finally:
        rexpane.Identity = kept
        for number, handler in handlers.items():
            signal.signal(number, handler)
    check("a pane waits longer after each failure", waits == [1, 2, 4, 8, 15, 30, 30, 30], waits)


def folders(root):
    """a folder that a server names is not mistaken for one on this computer"""
    rx = load_bridge()
    real = os.path.realpath(root)
    away = "/nowhere-%d/api" % os.getpid()
    for path, want in ((away, away), (real, "/box:" + real), ("/", "/box:/"), (away + "/../.." + real, "/box:" + real),
                       ("/" + real, "/box:" + real), ("/\x1b" + real[1:], "/box:" + real), ("work", ""), ("~", ""), (None, ""), (7, "")):
        got = rx.folder_of("ssh://me@box:22", path)
        check("the folder %r" % (path,), got == want and not (got and os.path.lexists(got)), got)
    check("a server on this computer keeps its folders", rx.folder_of("unix:///x", real) == real)


def hosts_of_plugins(rx):
    """a host that a plugin registers: its address, and the words for how it is reached"""
    import rexhost
    place = rx.ssh_place
    check("a socket path is kept apart", place("ssh://me@box:2222/run/user/1000/rex/server.sock") == ("me@box", "2222", "/run/user/1000/rex/server.sock"))
    check("an address with none", place("ssh://box") == ("box", None, "") and place("ssh://box/") == ("box", None, ""), place("ssh://box/"))
    check("an option is no host", place("ssh://-oProxyCommand=id") is None and place("ssh://box/a\nb") is None)
    check("the host's name leaves the path out", rx.host_of("ssh://me@box/run/user/1000/rex/server.sock") == "box")
    words = rexhost.ssh_words(rx, "ssh://me@box:2222/run/user/1000/rex/server.sock", "-t")
    check("ssh gets the host after --", words[-2:] == ["--", "me@box"] and words[words.index("-p") + 1] == "2222" and "-t" in words, words)
    check("leaving the other screen keeps the cursor", rexhost.RESET.startswith("\x1b7\x1b[?1049l"))


def private_folders(root):
    """the folder of the shared ssh connection is this user's own"""
    import rexlink
    before = os.environ.get("XDG_RUNTIME_DIR")
    folder = os.path.join(root, "own")
    os.mkdir(folder)
    os.environ["XDG_RUNTIME_DIR"] = folder
    base = os.path.join(folder, "dactyl-rex")
    said, sys.stderr = sys.stderr, open(os.devnull, "w")
    try:
        path = rexlink.control_path(root, "s1")
        check("the folder is made for this user only", os.path.dirname(path) == base and os.stat(base).st_mode & 0o777 == 0o700, path)
        os.chmod(base, 0o755)
        rexlink.control_path(root, "s1")
        check("and is closed to others when it was open", os.stat(base).st_mode & 0o777 == 0o700)
        owner = os.getuid
        os.getuid = lambda: owner() + 1
        try:
            check("a folder of another user is not used", rexlink.control_path(root, "s1") == "")
        finally:
            os.getuid = owner
        os.rename(base, base + ".real")
        os.symlink(base + ".real", base)
        check("nor is a link", rexlink.control_path(root, "s1") == "")
        os.unlink(base)
        open(base, "w").close()
        check("nor is a file", rexlink.control_path(root, "s1") == "")
    finally:
        sys.stderr.close()
        sys.stderr = said
        os.environ.pop("XDG_RUNTIME_DIR")
        if before is not None:
            os.environ["XDG_RUNTIME_DIR"] = before


def looks(root):
    """how often a pane asks what runs in its terminal"""
    import rexpane
    kept = rexpane.POLL, rexpane.SLOW_POLL, rexpane.Identity
    rexpane.POLL, rexpane.SLOW_POLL = 0.3, 60
    rexpane.Identity = type("Identity", (), {"set": lambda *a: None})
    rx = load_bridge()

    def watch(revision, events, typed=b"", portless=False):
        """how many looks in the 1.5 seconds after the events, and after typing when something is typed"""
        path = os.path.join(root, "looks.sock")
        fake = Fake(path, revision)
        fake.portless = portless
        args = type("Args", (), {"block": SHELL["block_id"], "server": "unix://" + path, "rex": "rex", "watch": False,
                                 "state": root, "server_id": "s1"})()
        pane = rexpane.Pane(rx, args)
        (pane.fd_in, keys), pane.fd_out = os.pipe(), os.open(os.devnull, os.O_WRONLY)
        pane.connect()
        thread = threading.Thread(target=pane.run_connected, daemon=True)
        thread.start()
        count = lambda: tuple(sum(m == TERMINAL + "." + name for m, _ in fake.calls) for name in ("process", "ports"))
        for name in events:
            fake.tell(1, event(name))
        time.sleep(0.5)
        first = count()
        if typed:
            os.write(keys, typed)
        time.sleep(1.5)
        got = tuple(b - a for a, b in zip(first, count()))
        os.write(pane.wake_w, b"q")
        thread.join(5)
        pane.drop()
        for fd in (pane.fd_in, keys, pane.fd_out, pane.wake_r, pane.wake_w):
            os.close(fd)
        fake.sock.close()
        os.unlink(path)
        return first, got

    try:
        first, got = watch(31, [])
        check("a server that sends no events is asked on the short timer", min(got) >= 3, got)
        for name in ("process_changed", "ports_changed"):
            first, got = watch(31, [name])
            check("%s is followed by a look, then the long timer" % name, min(first) >= 2 and got == (0, 0), (first, got))
        first, got = watch(31, ["pwd_changed", "title_changed"])
        check("another event leaves the short timer", min(got) >= 3, got)
        first, got = watch(15, ["process_changed"])
        check("so does a server too old to tell of ports", min(got) >= 3, got)
        first, got = watch(31, ["process_changed"], b"cd /\r")
        check("a line typed here is followed by one look", got == (1, 1), got)
        first, got = watch(31, ["process_changed"], b"cd /")
        check("a line not finished is not", got == (0, 0), got)
        first, got = watch(31, [], portless=True)
        check("a server with no ports method is asked for ports once", first[1] == 1 and got[1] == 0 and got[0] >= 3, (first, got))
    finally:
        rexpane.POLL, rexpane.SLOW_POLL, rexpane.Identity = kept


def core_lines():
    """what the core sends is read without waiting, and a lost core is noticed"""
    import rexlink
    with tempfile.TemporaryDirectory() as folder:
        fake = os.path.join(folder, "core")
        with open(fake, "w") as f:
            f.write("#!/bin/sh\nprintf '%s\\n' '{\"id\":1}' '{\"params\":{\"type\":\"doc\"}}'\nread -r line\n")
        os.chmod(fake, 0o755)
        core = rexlink.Core(fake)
        core.open()
        select.select([core.proc.stdout], [], [], 5)
        time.sleep(0.1)
        got = list(core.lines(0))
        check("events are read when they arrive", [(g.get("params") or {}).get("type") for g in got] == [None, "doc"], got)
        began = time.monotonic()
        check("and nothing is waited for", list(core.lines(0)) == [] and time.monotonic() - began < 1)
        core.proc.stdin.write(b"\n")
        select.select([core.proc.stdout], [], [], 5)
        try:
            lost = list(core.lines(0))
        except OSError:
            lost = "lost"
        check("a closed core is noticed", lost == "lost", lost)
        core.close()


def changes_settle():
    """a change that ends a wait still gets its quarter second, so a pane closed in two steps is seen whole"""
    import rexlink
    with tempfile.TemporaryDirectory() as folder:
        fake = os.path.join(folder, "core")
        with open(fake, "w") as f:
            f.write("#!/bin/sh\nsleep 0.6\nprintf '%s\\n' '{\"params\":{\"type\":\"doc\"}}'\nread -r line\nread -r line\n")
        os.chmod(fake, 0o755)
        link = rexlink.Link(None, folder, "s1")
        link.core = rexlink.Core(fake)
        quiet, end = os.pipe()
        link.wake, wake = os.pipe()
        ws = type("Ws", (), {"fileno": lambda self: quiet, "held": [], "closed": False})()
        link.ctl = type("Ctl", (), {"ws": ws, "events": []})()
        link.wanted = lambda: None
        synced = []

        def sync():
            synced.append(time.monotonic())
            if len(synced) == 2:
                raise rexlink.Stop()

        link.sync = sync
        try:
            link.follow()
        except rexlink.Stop:
            pass
        for fd in (quiet, end, link.wake, wake):
            os.close(fd)
        gap = synced[1] - synced[0]
        check("a change settles before it is synced", 0.8 < gap < 4, gap)


def moved_tabs(root):
    """a tab dragged to another place here moves the window on the server"""
    import rexlink
    moves = rexlink.order_moves
    check("a tab moved left is one move", moves(list("abcd"), list("dabc")) == [("d", "a")], moves(list("abcd"), list("dabc")))
    check("a tab moved to the end is one move", moves(list("abcd"), list("bcda")) == [("a", None)], moves(list("abcd"), list("bcda")))
    check("the same order is none", moves(list("abcd"), list("abcd")) == [])
    have = list("abcd")
    for w, before in moves(have, list("dcba")):
        have.remove(w)
        have.insert(have.index(before) if before else len(have), w)
    check("any order is reached", have == list("dcba"), have)

    link = rexlink.Link(None, root, "s1")
    asked = []
    link.rex = lambda method, payload: asked.append((method, payload)) or {}
    leaf = {"t": "leaf", "w": 1, "b": "block:x"}

    def session(*ids):
        return {"session:a": {"label": "a", "windows": [{"id": "window:" + i, "label": "", "tree": leaf, "layout": None} for i in ids]}}

    def doc(*ids):
        return {"spaces": [{"id": "rxs1-a", "name": "a", "tabs": [{"id": i, "root": {}} for i in ids]}]}

    link.known["remote"] = session("1", "2", "3")
    link.push_edits(session("1", "2", "3"), doc("rxts1-3", "mine", "rxts1-1", "rxts1-2"), {})
    check("the server is asked to move the window", asked == [("session.move_window", {
        "session_id": "session:a", "window_id": "window:3", "before_window_id": "window:1"})], asked)
    asked.clear()
    link.push_edits(session("2", "1", "3"), doc("rxts1-3", "rxts1-1", "rxts1-2"), {})
    check("an order changed on the server wins", asked == [], asked)
    link.push_edits(session("1", "2", "3"), doc("rxts1-3", "rxts1-1"), {})
    check("a tab not in the window yet waits", asked == [], asked)


def moved_shells(root):
    """only a shell with nothing running in it is moved to the server"""
    import rexlink
    binary = rexlink.core_binary("")
    if not binary:
        return print("skipped: moved shells need dactyl-core")
    drop = ("DC_", "HC_", "DACTYL_", "HERDR_")
    env = {k: v for k, v in os.environ.items() if not k.startswith(drop)}
    env.update(HOME=root, XDG_RUNTIME_DIR=root, XDG_CONFIG_HOME=root, XDG_STATE_HOME=root, DC_SESSION="bridge-moved",
               DC_FOREGROUND_MS="100", PS1="$ ")
    before = dict(os.environ)
    os.environ.clear()
    os.environ.update(env)
    core = None
    try:
        subprocess.run([binary, "server", "start"], capture_output=True, timeout=30, check=True)
        link = rexlink.Link(None, root, "s1")
        core = link.core = rexlink.Core(binary)
        run = lambda: core.call("terminal.run", {"argv": ["sh", "-i"], "no_parent": True, "cwd": root})["address"]
        shells = {name: run() for name in ("idle", "front", "back", "exec")}
        for name, typed in (("front", "sleep 300"), ("back", "sleep 300 &"), ("exec", "exec sleep 300")):
            subprocess.run([binary, "send", shells[name], typed], capture_output=True, timeout=30, check=True)
        moved = []
        link.adopt = lambda sid, wid, space, tab, address, panes: moved.append(address) or True
        doc = {"spaces": [{"id": "rxs1-a", "tabs": [
            {"id": "t", "root": {"type": "row", "children": [{"content": {"terminal": a}} for a in shells.values()]}}]}]}
        remote = {"session:a": {"label": "a", "windows": []}}
        end = time.monotonic() + 10
        names = {}
        while time.monotonic() < end:
            names = {n: (link.records()[a].get("foreground") or {}).get("name") for n, a in shells.items()}
            if names["front"] == names["exec"] == "sleep" and names["idle"] and names["back"] and names["back"] != "sleep":
                break
            time.sleep(0.1)
        link.push_new(remote, doc, link.records())
        check("only the idle shell is moved", moved == [shells["idle"]], (moved, shells, names))
        fresh = dict(link.records()[shells["idle"]], foreground=None)
        check("a shell not looked at yet waits", not link.idle(fresh))

        late = shells["front"]
        tab = {"id": "t", "name": "", "root": {"id": "t", "type": "row", "children": [
            {"id": "p", "type": "block", "content": {"terminal": late}}]}}
        rexlink.rexlayout.edit(core.call, lambda d: d["spaces"].append({"id": "rxs1-a", "tabs": [tab]}))
        link.rx = type("Rx", (), {"SHELL_FLAVOR": "shell"})
        link.rex = lambda method, payload: {"window_id": "window:w", "block_ids": ["block:b"]}
        link.app = lambda *args: True
        new = shells["remote"] = run()
        link.spawn = lambda *args: new
        rexlink.Link.adopt(link, "session:a", None, "rxs1-a", tab, late, {})
        placed = rexlink.rexlayout.leaves(link.document()["spaces"][0]["tabs"][0]["root"])
        check("a job started during the move goes on beside the new shell",
              link.records()[late]["state"] == "live" and placed == [new, late], (placed, new, late))
        for address in shells.values():
            core.call("terminal.kill", {"terminal": address})
    finally:
        if core:
            core.close()
        subprocess.run([binary, "server", "stop"], capture_output=True, timeout=30)
        os.environ.clear()
        os.environ.update(before)


class Model:
    """a rex server's sessions, windows and blocks, for the calls that move them"""

    def __init__(self, rx, sessions):
        self.rx, self.n, self.asked, self.lacks, self.cut = rx, 0, [], set(), None
        self.rival, self.probed = None, 0
        self.ws = type("Ws", (), {"closed": False})()
        self.sessions = {sid: [[w, self.node(t)] for w, t in windows.items()] for sid, windows in sessions.items()}
        self.names = {b: b for s in self.sessions.values() for _, t in s for b in self.ids(t)}
        self.labels = {}

    def node(self, t):
        return {"block_id": t} if isinstance(t, str) else {"split": {"direction": t[0], "ratio": t[1], "before": self.node(t[2]), "after": self.node(t[3])}}

    def ids(self, t):
        return [t["block_id"]] if "block_id" in t else self.ids(t["split"]["before"]) + self.ids(t["split"]["after"])

    def shown(self):
        def plain(t):
            return t["block_id"] if "block_id" in t else (t["split"]["direction"][0], round(t["split"]["ratio"], 2), plain(t["split"]["before"]), plain(t["split"]["after"]))
        return {sid: [(self.labels.get(w, w), plain(t)) for w, t in windows] for sid, windows in self.sessions.items()}

    def fail(self, code):
        raise self.rx.Fail("%s (%s)" % (code, code), code)

    def drop(self, sid, block):
        from rexmove import without
        for window in self.sessions[sid]:
            if block in self.ids(window[1]):
                window[1] = without(window[1], block)
                self.sessions[sid] = [w for w in self.sessions[sid] if w[1]]
                return
        self.fail("not_found")

    def call(self, method, p=None):
        p = p or {}
        if method in self.lacks:
            self.fail("method_not_found")
        if method == "session.list":
            return {"sessions": [{"session_id": s} for s in self.sessions]}
        if method == "session.view":
            return {"session_id": p["session_id"], "windows": [{"window_id": w, "label": self.labels.get(w, w), "layers": [{"kind": "tiled", "layout": t, "blocks": [
                {"block_id": b, "label": self.names[b]} for b in self.ids(t)]}]} for w, t in self.sessions[p["session_id"]]]}
        if not p:
            self.probed += 1
            self.fail("bad_request")
        self.asked.append(method)
        if p["session_id"] not in self.sessions or p.get("to_session_id", p["session_id"]) not in self.sessions:
            self.fail("session_not_found")
        windows = self.sessions[p["session_id"]]
        if method == "session.transfer_window":
            hit = next((w for w in windows if w[0] == p["window_id"]), None) or self.fail("not_found")
            windows.remove(hit)
            self.put(self.sessions[p["to_session_id"]], hit, p)
        elif method == "session.move_window":
            hit = next((w for w in windows if w[0] == p["window_id"]), None) or self.fail("not_found")
            windows.remove(hit)
            self.put(windows, hit, p)
        elif method == "session.new_window":
            self.n += 1
            window, block = "new%d" % self.n, "made%d" % self.n
            self.names[block], self.labels[window] = p["layout"]["block"]["label"], p.get("window_label", window)
            windows.append([window, {"block_id": block}])
            return {"window_id": window, "block_ids": [block]}
        elif method == "block.close":
            self.drop(p["session_id"], p["block_id"])
        elif method == "session.move_block":
            if not any(p["anchor_block_id"] in self.ids(t) for _, t in windows):
                self.fail("not_found")
            self.drop(p["session_id"], p["block_id"])
            one, two = {"block_id": p["block_id"]}, {"block_id": p["anchor_block_id"]}
            pair = {"split": {"direction": p["direction"], "ratio": p["ratio"], "before": one if p["side"] == "before" else two, "after": two if p["side"] == "before" else one}}

            def swap(t):
                if "block_id" in t:
                    return pair if t["block_id"] == p["anchor_block_id"] else t
                return {"split": dict(t["split"], before=swap(t["split"]["before"]), after=swap(t["split"]["after"]))}
            for w in self.sessions[p["session_id"]]:
                w[1] = swap(w[1])
        return {}

    def put(self, windows, window, p):
        at = next((i for i, w in enumerate(windows) if w[0] == p.get("before_window_id")), len(windows))
        windows.insert(at, window)

    def call_all(self, method, payloads):
        return [self.call(method, p) for p in payloads]

    def lose(self):
        self.ws.closed = True
        raise self.rx.Fail("lost the connection")

    def together(self, calls):
        cut, self.cut = self.cut, None
        if cut == "before":
            self.lose()
        if self.rival:
            rival, self.rival = self.rival, None
            rival()
        out = []
        for method, p in calls:
            try:
                out.append(self.call(method, p))
            except self.rx.Fail as e:
                out.append(e)
        if cut == "after":
            self.lose()
        return out


def moved_on_the_server():
    """windows and blocks moved by calls that keep their programs, taken back, and cut off in between"""
    import rexmove
    rx = load_bridge()
    tree = ("horizontal", 0.3, "a", ("vertical", 0.6, "b", "c"))
    start = {"s1": {"one": tree, "two": ("horizontal", 0.7, "d", "e"), "three": "f"}, "s2": {"four": "g"}}

    def server(cut=None, lacks=()):
        model = Model(rx, start)
        model.cut, model.lacks = cut, set(lacks)

        def dial():
            model.ws.closed = False
            return model
        return model, rexmove.Mover(rx, model, dial)

    jobs = {
        "a window to another session": lambda m: m.transfer("two", "s2"),
        "a window to a place there": lambda m: m.transfer("two", "s2", "four"),
        "the last window of a session": lambda m: m.transfer("four", "s1"),
        "a window into a split": lambda m: m.join("three", "above", "c"),
        "a split window into a split": lambda m: m.join("two", "left", "a", 0.4),
        "the first of a window to the right": lambda m: m.join("one", "right", "f"),
        "a block to its own window": lambda m: m.part("b"),
        "a block in front of another window": lambda m: m.part("a", None, "one", "named"),
        "a block to another session": lambda m: m.part("c", "s2"),
    }
    gone = {}
    for name, job in jobs.items():
        results = []
        for cut in (None, "before", "after"):
            model, mover = server(cut)
            was = model.shown()
            got = job(mover)
            now = model.shown()
            results.append(now)
            model.cut = cut
            mover.undo(json.loads(json.dumps(got["undo"])))
            check("%s, and back (cut %s)" % (name, cut), now != was and model.shown() == was, (now, model.shown()))
            check("%s ends no block (cut %s)" % (name, cut), model.asked.count("block.close") == model.asked.count("session.new_window"), model.asked)
        check("%s: a cut changes nothing of it" % name, results[0] == results[1] == results[2], results)
        gone[name] = results[0]
    check("a split goes in whole, with its sizes", gone["a split window into a split"]["s1"][0][1] == (
        "h", 0.3, ("h", 0.4, ("h", 0.7, "d", "e"), "a"), ("v", 0.6, "b", "c")), gone["a split window into a split"])
    check("a block in front stands first and has its name", gone["a block in front of another window"]["s1"][0] == ("named", "a"), gone)
    check("the last of a session goes last", [w for w, _ in gone["the last window of a session"]["s1"]] == ["one", "two", "three", "four"] and gone["the last window of a session"]["s2"] == [])

    def why(job, **more):
        model, mover = server(**more)
        was = model.shown()
        try:
            job(mover)
        except rexmove.Refused as e:
            return str(e) if model.shown() == was else "changed"
    old = {"lacks": ["session.transfer_window", "session.move_block"]}
    check("an older server is refused before anything changes", [why(jobs[n], **old) for n in ("a window to another session", "a window into a split", "a block to another session")] == [
        "this Rex server cannot move tabs between sessions", "this Rex server cannot move panes", "this Rex server cannot move panes"])
    check("so is what makes no sense", all(why(j) for j in (lambda m: m.join("one", "left", "a"), lambda m: m.part("f"), lambda m: m.transfer("one", "s1"), lambda m: m.join("four", "left", "a"))))

    model, mover = server()
    undo = mover.join("three", "above", "c")["undo"]
    model.call("session.move_block", beside_args("s1", "a", "f"))
    mover.look()
    try:
        mover.undo(undo)
        said = None
    except rexmove.Refused as e:
        said = str(e)
    check("an undo after another change is refused", said == rexmove.CHANGED, said)
    model, mover = server()
    model.cut, mover.dial = "after", None
    try:
        mover.transfer("two", "s2")
        said = None
    except rexmove.Unsure as e:
        said = str(e)
    check("a server that stays away is not guessed about", "not known" in str(said), said)


def moved_while_others_change():
    """a pane that closes, a session that closes or a window that goes at the very moment of a move"""
    import rexmove
    rx = load_bridge()
    tree = ("horizontal", 0.3, "a", ("vertical", 0.6, "b", "c"))

    def server(job, rival, first=None):
        model = Model(rx, {"s1": {"one": tree, "two": ("horizontal", 0.7, "d", "e")}, "s2": {"four": "g"}})
        mover = rexmove.Mover(rx, model, lambda: model)
        given = first and first(mover)
        model.rival = lambda: rival(model)
        with contextlib.redirect_stderr(io.StringIO()):
            try:
                got = job(mover, given)
            except rexmove.Refused as e:
                got = str(e)
        return got, model.shown(), model, mover

    def closes(block, sid="s1"):
        return lambda m: m.call("block.close", {"session_id": sid, "block_id": block})

    join = lambda m, _=None: m.join("one", "left", "d")
    got, now, model, mover = server(join, closes("b"))
    check("a tab whose pane closes goes whole without it", isinstance(got, dict) and now["s1"] == [("two", ("h", 0.7, ("h", 0.5, ("h", 0.3, "a", "c"), "d"), "e"))], (got, now))
    mover.undo(got["undo"])
    check("and comes back", sorted(t for _, t in model.shown()["s1"]) == [("h", 0.3, "a", "c"), ("h", 0.7, "d", "e")], model.shown())
    got, now, _, _ = server(join, closes("a"))
    check("also without its first", now["s1"] == [("two", ("h", 0.7, ("h", 0.5, ("v", 0.6, "b", "c"), "d"), "e"))], (got, now))
    got, now, _, _ = server(join, closes("d"))
    check("the pane it goes beside is gone, and so it stays", got == "that pane is closed" and now["s1"] == [("one", ("h", 0.3, "a", ("v", 0.6, "b", "c"))), ("two", "e")], (got, now))
    got, now, _, _ = server(lambda m, given: m.undo(given["undo"]), closes("b"), join)
    check("so for taking it back", isinstance(got, dict) and sorted(t for _, t in now["s1"]) == [("h", 0.3, "a", "c"), ("h", 0.7, "d", "e")], (got, now))

    def stuck(model):
        """c cannot move to the other tab"""
        call = model.call

        def refuse(method, p=None):
            away = "a" in model.ids(next(t for w, t in model.sessions["s1"] if w == "two"))
            return model.fail("conflict") if method == "session.move_block" and p and p["block_id"] == "c" and away else call(method, p)
        model.call = refuse
    got, now, _, _ = server(join, stuck)
    check("a tab that cannot go whole stays whole", got == "the Rex server is busy with it, or the session is full" and sorted(t for _, t in now["s1"]) == [("h", 0.3, "a", ("v", 0.6, "b", "c")), ("h", 0.7, "d", "e")], (got, now))

    got, now, _, _ = server(lambda m, _: m.part("a", "s2"), lambda m: m.sessions.pop("s2"))
    check("a pane whose new session closes goes back", got == "that session is closed" and now == {"s1": [("one", ("h", 0.3, "a", ("v", 0.6, "b", "c"))), ("two", ("h", 0.7, "d", "e"))]}, (got, now))
    got, now, _, _ = server(lambda m, given: m.undo(given["undo"]), closes("b"), lambda m: m.part("a", "s2"))
    check("taken back beside what is left", got is None and now["s1"][0][1] == ("h", 0.3, "a", "c") and len(now["s2"]) == 1, (got, now))
    got, now, _, _ = server(lambda m, _: m.transfer("two", "s2"), lambda m: [closes(b)(m) for b in "de"])
    check("a tab that closes is told in plain words", got in ("that tab is closed", "it was closed meanwhile"), got)

    def taken(model):
        model.call("session.move_block", beside_args("s1", "a", "e"))
    model = Model(rx, {"s1": {"one": tree, "two": ("horizontal", 0.7, "d", "e")}})
    mover = rexmove.Mover(rx, model, lambda: setattr(model.ws, "closed", False) or model)
    model.cut = None
    model.rival = lambda: (taken(model), model.lose())
    got = mover.part("a")
    check("a window of someone else is not taken for the new one", got["window"] != "two" and ("h", 0.7, "d", "e") in [t for _, t in model.shown()["s1"]], (got, model.shown()))

    model = Model(rx, {"s1": {"one": tree, "two": ("horizontal", 0.7, "d", "e")}})
    mover = rexmove.Mover(rx, model, None)
    look, looks = mover.look, []

    def later():
        looks.append(1)
        if len(looks) == 2:
            for block in "de":
                closes(block)(model)
            for block in "abc":
                closes(block)(model)
        look()
    mover.make = lambda calls, done: (model.together(calls()), later(), later())
    with contextlib.redirect_stderr(io.StringIO()):
        try:
            got = mover.join("one", "left", "d")
        except rexmove.Refused as e:
            got = str(e)
    check("one that closes right after it took the tab", got == "that tab is closed", got)

    mover = server(join, lambda m: None)[3]
    before = mover.ctl.probed
    mover.can("split"), mover.can("session")
    check("what a server can do is asked once for a connection", mover.ctl.probed == before, (before, mover.ctl.probed))


def others_at_the_same_moment():
    """what is said of a move that someone else got in the way of, or that the connection broke"""
    import rexmove
    rx = load_bridge()
    tree = ("horizontal", 0.3, "a", ("vertical", 0.6, "b", "c"))

    def server():
        model = Model(rx, {"s1": {"one": tree, "two": ("horizontal", 0.7, "d", "e")}, "s2": {"four": "g"}, "s3": {"five": "h"}})
        return model, rexmove.Mover(rx, model, lambda: setattr(model.ws, "closed", False) or model)

    def said(job):
        with contextlib.redirect_stderr(io.StringIO()):
            try:
                return job()
            except (rexmove.Refused, rexmove.Unsure) as e:
                return str(e)

    def windows(model, sid="s1"):
        return {w: sorted(model.ids(t)) for w, t in model.sessions[sid]}

    model, mover = server()

    def split():
        window, stand = next((w, t["block_id"]) for w, t in model.sessions["s1"] if t.get("block_id", "").startswith("made"))
        model.names["z"] = "z"
        for entry in model.sessions["s1"]:
            if entry[0] == window:
                entry[1] = {"split": {"direction": "horizontal", "ratio": 0.5, "before": {"block_id": stand}, "after": {"block_id": "z"}}}
    model.rival = split
    got = said(lambda: mover.part("a"))
    check("a pane whose new tab someone splits has moved", isinstance(got, dict) and windows(model)[got["window"]] == ["a", "z"], (got, windows(model)))

    def transfer(window, to="s3"):
        return lambda model: model.call("session.transfer_window", {"session_id": "s1", "window_id": window, "to_session_id": to})

    for name, rival, job, want in (
            ("the pane a tab goes beside is in another session", transfer("two"), lambda m: m.join("one", "left", "d"), "that pane was moved meanwhile"),
            ("the tab that goes is in another session", transfer("one"), lambda m: m.join("one", "left", "d"), "that tab was moved meanwhile"),
            ("a tab that someone else moves first", transfer("two"), lambda m: m.transfer("two", "s2"), "it was moved meanwhile"),
            ("a pane that someone else moves first", transfer("one"), lambda m: m.part("a"), "that pane was moved meanwhile")):
        model, mover = server()
        model.rival = lambda: rival(model)
        got = said(lambda: job(mover))
        check(name, got == want, got)

    busy = "the Rex server is busy with it, or the session is full"

    def stuck(model):
        """c cannot move to the other tab"""
        call = model.call

        def refuse(method, p=None):
            away = "a" in model.ids(next(t for w, t in model.sessions["s1"] if w == "two"))
            return model.fail("conflict") if method == "session.move_block" and p and p["block_id"] == "c" and away else call(method, p)
        model.call = refuse
    whole = lambda model: ["a", "b", "c"] in windows(model).values()

    def writes(spoil):
        """spoil(number) gives True for a write that the server never gets"""
        model, mover = server()
        stuck(model)
        together, n = model.together, []

        def send(calls):
            n.append(1)
            return [] if spoil(model, len(n)) else together(calls)
        model.together = send
        return model, mover

    model, mover = writes(lambda model, n: n in (2, 3))
    got = said(lambda: mover.join("one", "left", "d"))
    check("a tab that the last write made whole is not said to be torn", got == busy and whole(model), (got, windows(model)))

    model, mover = writes(lambda model, n: n == 2 and model.lose())
    got = said(lambda: mover.join("one", "left", "d"))
    check("the connection is made again before a tab is made whole", got == busy and whole(model), (got, windows(model)))

    def cut_after_the_answer(mover, model):
        look = mover.look

        def looked():
            if model.ws.closed:
                raise rx.Fail("lost the connection")
            look()
        mover.look = looked

        def make(calls, done):
            model.together(calls())
            model.ws.closed = True
            raise rx.Fail("conflict (conflict)", "conflict")
        mover.make = make

    model, mover = writes(lambda model, n: False)
    cut_after_the_answer(mover, model)
    got = said(lambda: mover.join("one", "left", "d"))
    check("a cut right after a refusal still leaves the tab whole", got == busy and whole(model), (got, windows(model)))
    model, mover = writes(lambda model, n: False)
    cut_after_the_answer(mover, model)
    mover.dial = None
    got = said(lambda: mover.join("one", "left", "d"))
    check("and with no server to reach it is not known", "not known" in str(got), got)


def pane_on_its_way():
    """a terminal that is in no session for a moment, one that ended, and one whose server went"""
    import rexpane
    rx = load_bridge()

    def moved(closed, finds):
        pane = rexpane.Pane.__new__(rexpane.Pane)
        asked = []

        def locate(ctl, want):
            asked.append(want)
            got = finds[min(len(asked), len(finds)) - 1]
            if isinstance(got, Exception):
                ctl.ws.closed = got.args[0] == "cut"
                raise got
            return got
        pane.rx = type("Rx", (), {"locate": staticmethod(locate), "Fail": rx.Fail})
        pane.ctl, pane.data, pane.want = type("Ctl", (), {"ws": type("Ws", (), {"closed": False})()})(), None, "block:a"
        pane.wake_r, wake_w = os.pipe()
        pane.drop, pane.quit, pane.code = lambda: None, False, None
        began = time.monotonic()
        try:
            out = pane.moved(closed)
        except rexpane.Lost:
            out = "lost"
        os.close(pane.wake_r), os.close(wake_w)
        return out, len(asked), time.monotonic() - began

    out, asked, _ = moved(rexpane.Closed(), [None, None, rx.Fail("gone", "not_found"), ("view", "block")])
    check("a terminal on its way is asked for again", out is True and asked == 4, (out, asked))
    out, asked, took = moved(rexpane.Closed(True), [None])
    check("one whose program ended is not", out is False and not asked and took < 0.1, (out, asked, took))
    out, _, took = moved(rexpane.Closed(), [None])
    check("one that stays away is closed after a second", out is False and 0.9 < took < 1.5, (out, took))
    check("and is asked for less and less often", moved(rexpane.Closed(), [None])[1] <= 6, moved(rexpane.Closed(), [None])[1])
    check("a lost connection is no end", moved(rexpane.Closed(), [None, rx.Fail("cut")])[0] == "lost")


def sessions_read_again():
    """a block with a pane that is in no session, or in two, is on its way"""
    import rexlink
    at = lambda *blocks: {"label": "x", "windows": [{"id": "w" + b, "tree": {"b": b, "w": 1}} for b in blocks]}
    link = rexlink.Link.__new__(rexlink.Link)
    link.ident, link.known = "s9", {"remote": {"s1": at("a", "b"), "s2": at()}}
    live = {n: {"state": "live", "labels": {"rex.server": "s9", "rex.block": n}} for n in "ab"}
    link.records = lambda: live
    for name, reads, count in (("in none for a moment", [{"s1": at("b"), "s2": at()}, {"s1": at("b"), "s2": at("a")}], 2),
                               ("in two for a moment", [{"s1": at("a", "b"), "s2": at("a")}, {"s1": at("b"), "s2": at("a")}], 2),
                               ("all there", [{"s1": at("a", "b"), "s2": at()}], 1), ("one that really closed", [{"s1": at("b"), "s2": at()}] * 9, 4)):
        seen = []
        link.remote = lambda: seen.append(1) or reads[len(seen) - 1]
        got = link.settled()
        check(name, len(seen) == count and got is reads[count - 1], (name, len(seen)))
    del live["a"]
    seen = []
    link.remote = lambda: seen.append(1) or {"s1": at("b"), "s2": at()}
    link.settled()
    check("one without a pane is not waited for", len(seen) == 1, seen)


def beside_args(sid, block, anchor):
    return {"session_id": sid, "block_id": block, "anchor_block_id": anchor, "direction": "horizontal", "side": "after", "ratio": 0.5}


def moved_windows(root):
    """a window that went to another session takes its tab along, and a session it left empty keeps its place"""
    import rexlink
    sh = lambda *t: {"id": "x", "type": "row", "children": [{"id": "p" + a, "type": "block", "content": {"terminal": a}} for a in t]}
    docs = {"value": {"spaces": [
        {"id": "rxs9-a", "name": "a", "color": "red", "tabs": [{"id": "rxts9-1", "name": "one", "root": sh("t1")}]},
        {"id": "rxs9-b", "name": "b", "tabs": [{"id": "rxts9-2", "name": "two", "root": sh("t2", "own")}]}, {"id": "mine", "name": "mine", "tabs": []}]}, "version": 1}
    terms = {a: {"address": a, "state": "live", "labels": {"rex.server": "s9", "rex.block": "block:" + a, "rex.session": "session:" + s, "rex.window": "window:" + w}}
             for a, s, w in (("t1", "a", "1"), ("t2", "b", "2"))}
    terms["own"] = {"address": "own", "state": "live", "labels": {}}
    ended = []

    class Core:
        def call(self, method, p=None):
            if method == "doc.get":
                return json.loads(json.dumps(docs))
            if method == "doc.set":
                docs.update(value=p["value"], version=docs["version"] + 1)
            if method == "terminal.list":
                return {"terminals": list(terms.values())}
            if method == "terminal.label":
                terms[p["terminal"]]["labels"].update(p["labels"])
            if method in ("terminal.kill", "terminal.run"):
                ended.append((method, p))
            return {}

    link = rexlink.Link(None, root, "s9")
    link.core, link.entry = Core(), {"target": "x"}
    window = lambda n: {"id": "window:" + n, "label": {"1": "one", "2": "two"}[n], "layout": None, "tree": {"b": "block:t" + n, "w": 1}}
    remote = lambda a, b: {"session:a": {"label": "a", "windows": [window(n) for n in a]}, "session:b": {"label": "b", "windows": [window(n) for n in b]}}
    tabs = lambda: [(s["id"], [(t["id"], rexlink.rexlayout.leaves(t["root"])) for t in s["tabs"]]) for s in docs["value"]["spaces"]]
    link.known["remote"] = remote("1", "2")
    link.apply(remote("12", ""))
    check("the tab is in its new session only, with what else was in it", tabs() == [("rxs9-a", [("rxts9-1", ["t1"]), ("rxts9-2", ["t2", "own"])]), ("mine", [])], tabs())
    check("its terminal says where it is, and goes on", terms["t2"]["labels"]["rex.session"] == "session:a" and terms["t2"]["labels"]["herdr.space"] == "rxs9-a" and not ended, (terms["t2"], ended))
    link.apply(remote("2", "1"))
    check("two at once", tabs() == [("rxs9-a", [("rxts9-2", ["t2", "own"])]), ("rxs9-b", [("rxts9-1", ["t1"])]), ("mine", [])], tabs())
    link.apply(remote("", "12"))
    check("the first session is left empty", [s for s, _ in tabs()] == ["rxs9-b", "mine"], tabs())
    link.apply(remote("1", "2"))
    check("and comes back to its place as it was", tabs()[0] == ("rxs9-a", [("rxts9-1", ["t1"])]) and docs["value"]["spaces"][0]["color"] == "red" and not ended, docs)

    class Ctl:
        kind = staticmethod(lambda b: "shell")
    link.ctl = Ctl()
    views = {"session:a": {"label": "a", "windows": [{"window_id": "window:1", "label": "one", "layers": [{"layout": {"block_id": "block:x"}, "blocks": [
        {"block_id": "block:x", "label": rexlink.STANDIN + "-12ab"}]}]}]}}
    link.rx = type("Rx", (), {"views_of": staticmethod(lambda ctl: views), "clean": staticmethod(str)})
    check("a stand-in never becomes a tab", link.remote()["session:a"]["windows"] == [], link.remote())


def main():
    root = tempfile.mkdtemp(prefix="dr")
    env = {"PATH": os.environ["PATH"], "HOME": root, "XDG_RUNTIME_DIR": root, "XDG_CONFIG_HOME": root,
           "XDG_STATE_HOME": root, "DC_SESSION": "bridge-test", "TERM": "xterm"}
    together(root)
    for revision in (31, 57):
        path = os.path.join(root, "%d.sock" % revision)
        fake, server, tag = Fake(path, revision), "unix://" + path, "r%d " % revision

        fake.evil = True
        code, out, err = run(env, "ls", "-S", server)
        fake.evil = False
        check(tag + "ls", code == 0 and "terminal  shell" in out, out + err)
        check(tag + "asks for 57", fake.asked == 57)
        check(tag + "ls marks a block with no terminal", "(no terminal)" in out, out)
        check(tag + "ls cleans server text", "\x1b" not in out and "shell?[2J" in out, repr(out))
        listed = any(m == "block_creator.list" for m, _ in fake.calls)
        check(tag + "creator list only from 57", listed == (revision == 57), fake.calls)

        code, out, err = run(env, "open", "-S", server, "--dry-run")
        check(tag + "open includes the shell", "block:aaaa1111" in out, out + err)
        check(tag + "open skips with a reason", "skipped bbbb2222: a com.superlogical.onboarding block has no terminal" in err, err)
        check(tag + "open and plugin terminal", ("block:cccc3333" in out) == (revision == 57), out)

        refuses = os.path.join(root, "refuses")
        with open(refuses, "w") as f:
            f.write("#!/bin/sh\nprintf 'no \\033[2Jroom\\n' >&2\nexit 1\n")
        os.chmod(refuses, 0o755)
        code, out, err = run(env, "open", "-S", server, "--dcore", refuses)
        check(tag + "open cleans an error", "aaaa1111: no ?[2Jroom" in err and "\x1b" not in err, repr(err))

        code, out, err = run(env, "attach", "-S", server, "bbbb2222")
        check(tag + "attach refuses no terminal", code == 1 and "with no terminal" in err, err)

        del fake.calls[:]
        code, seen = attach(env, server, "aaaa1111", [b"hi", b"Z"], b"wrote:Z")
        check(tag + "attach draws the screen", b"earlier screen of shell" in seen, seen)
        check(tag + "attach drops the snapshot", b"SNAPSHOT-BYTES" not in seen and b"rex1;" not in seen, seen)
        check(tag + "attach types", code == 0 and b"wrote:hi" in seen, seen)
        methods = [m for m, _ in fake.calls]
        check(tag + "shell uses full names", TERMINAL + ".write" in methods and TERMINAL + ".resize" in methods
              and "block.method" not in methods, methods)

        if revision == 57:
            follow_busy(env, server, fake)
            del fake.calls[:]
            code, seen = attach(env, server, "cccc3333", [b"ab\x1b[B\r", b"Z"], b'"Z"')
            check("plugin attach draws", b"earlier screen of notes" in seen, seen)
            check("plugin input parts", b'[{"text": "ab"}, {"key": "down"}, {"key": "enter"}]' in seen, seen)
            short = [p["method"] for m, p in fake.calls if m == "block.method"]
            check("plugin uses short names", {"format", "resize", "input"} <= set(short)
                  and not any(m.startswith(TERMINAL) for m, _ in fake.calls), fake.calls)
        fake.sock.close()
    remote_text()
    size_limits()
    events_kept(root)
    no_answer(root)
    hosts_of_plugins(load_bridge())
    private_folders(root)
    folders(root)
    looks(root)
    comes_back()
    core_lines()
    changes_settle()
    moved_tabs(root)
    moved_on_the_server()
    moved_while_others_change()
    others_at_the_same_moment()
    pane_on_its_way()
    sessions_read_again()
    moved_windows(root)
    moved_shells(root)
    shutil.rmtree(root, ignore_errors=True)
    print("passed: %d, failed: %d" % (passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
