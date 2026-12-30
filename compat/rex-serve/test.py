#!/usr/bin/env python3
"""runs dactyl-rexd against a throwaway dactyl-core: its own home, runtime folder and session name

  DCORE=path REX=path python3 -B test.py
"""
import fcntl, importlib.machinery, importlib.util, json, os, pty, re, select, shutil, signal, socket, stat
import struct, subprocess, sys, tempfile, termios, threading, time, types, zlib

HERE = os.path.dirname(os.path.realpath(__file__))
DCORE = os.environ.get("DCORE") or shutil.which("dcore") or os.path.expanduser("~/.local/bin/dcore")
# rex is only ever run when asked for by path
REX = os.environ.get("REX", "")
CLIENT = os.path.join(HERE, "..", "rex-bridge", "dactyl-rex")

passed, failed = 0, []


def check(name, ok, detail=""):
    global passed
    if ok:
        passed += 1
    else:
        failed.append(name)
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, "" if ok or not detail else ": %s" % str(detail)[:400]))


def load(path, name):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


def wait(test, seconds=5):
    end = time.monotonic() + seconds
    while True:
        got = test()
        if got or time.monotonic() > end:
            return got
        time.sleep(0.05)


if not os.path.exists(DCORE):
    print("skip: no dcore at %s" % DCORE)
    sys.exit(0)

os.makedirs(os.path.expanduser("~/.cache"), exist_ok=True)
ROOT = tempfile.mkdtemp(prefix="rxd", dir=os.path.expanduser("~/.cache"))
BIN, HOME, RUN = ROOT + "/bin", ROOT + "/h", ROOT + "/x"
for folder in (BIN, HOME, RUN):
    os.makedirs(folder, mode=0o700)
# nothing is inherited, so a dactyl or rex terminal running this cannot point the test at itself
ENV = {"HOME": HOME, "XDG_RUNTIME_DIR": RUN, "XDG_STATE_HOME": HOME + "/state", "XDG_CONFIG_HOME": HOME + "/config",
       "XDG_DATA_HOME": HOME + "/data", "XDG_CACHE_HOME": HOME + "/cache", "DC_SESSION": "rexdtest", "SHELL": "/bin/sh",
       "PATH": BIN + ":/usr/bin:/bin", "LANG": "C.UTF-8", "REX_AUTOSTART": "0", "REX_RUNTIME_DIR": RUN + "/rex",
       "DACTYL_CORE": DCORE, "PYTHONDONTWRITEBYTECODE": "1"}
SOCK = RUN + "/dactyl-rexd/server.sock"
client = load(CLIENT, "dactyl_rex")


def run(*argv, **kw):
    return subprocess.run(argv, env=ENV, capture_output=True, text=True, timeout=30, **kw)


def dcore(*argv):
    got = run(DCORE, *argv)
    return got.stdout


def rpc(method, params):
    p = subprocess.run([DCORE, "connect"], env=ENV, text=True, capture_output=True, timeout=10,
                       input=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
    return json.loads(p.stdout.splitlines()[0])["result"]


# bash, as ubuntu's sh is dash, which drops the line sent after a ctrl-c
def term(name, labels):
    params = {"name": name, "argv": ["bash", "--norc", "--noprofile"], "cwd": HOME, "keep": True, "no_parent": True, "labels": labels}
    return rpc("terminal.run", params)["address"]


def size_of(addr):
    got = rpc("terminal.get", {"terminal": addr})
    return got["cols"], got["rows"]


def screen_has(addr, text):
    return wait(lambda: text in (rpc("terminal.read", {"terminal": addr, "lines": 200}).get("text") or ""))


class Control(client.Control):
    def __init__(self):
        super().__init__("unix://" + SOCK, "rex")

    def fails(self, method, payload=None):
        try:
            self.call(method, payload)
        except client.Fail as e:
            return str(e)
        return ""

    def until(self, test, seconds=5):
        """reads events until one matches"""
        end = time.monotonic() + seconds
        while True:
            for e in self.events:
                if test(e):
                    self.events.remove(e)
                    return e
            if time.monotonic() > end:
                return None
            if getattr(self.ws, "held", []) or select.select([self.ws.fileno()], [], [], 0.1)[0]:
                self.take(take(self.ws)[1])


def take(ws):
    """the next message; the client parks the rest of a read in `held`"""
    if not getattr(ws, "held", []):
        ws.held = ws.frames()
    return ws.held.pop(0) if ws.held else ws.next()


def inner(e):
    return (e.get("payload") or {}).get("event") or {} if e.get("type") == "session_event" else {}


def raw_hello(extra, then=None, hello=None):
    ws = client.WS(client.Pipe("unix://" + SOCK), "/api/control", client.CONTROL)
    ws.send(1, json.dumps(hello or dict({"type": "hello", "client": {"kind": "cli"}}, **extra)).encode())
    try:
        op, raw = ws.next()
        if then is not None:
            ws.send(1, then)
            op, raw = ws.next()
        return json.loads(raw)
    except (client.Fail, OSError) as e:
        return {"closed": getattr(ws, "closed", None) or str(e)}


def stream_of(ctl, sid, bid):
    data, nonce = client.open_stream(ctl, "unix://" + SOCK, "rex", sid, bid)
    mark = b"\x1b_rex1;%d;" % nonce
    return data, mark, bytearray()


def read_until(data, got, needle, seconds=5):
    end = time.monotonic() + seconds
    while needle not in got and time.monotonic() < end:
        if getattr(data, "held", []) or select.select([data.fileno()], [], [], 0.1)[0]:
            try:
                got.extend(take(data)[1])
            except client.Fail:
                break
    return needle in got


class Raw:
    """a websocket on /api/control that shows its frames, to look at compression"""

    def __init__(self, *offers):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(5)
        self.sock.connect(SOCK)
        self.file = self.sock.makefile("rb")
        lines = ["GET /api/control HTTP/1.1", "Host: x", "Upgrade: websocket", "Connection: Upgrade",
                 "Sec-WebSocket-Key: AAAAAAAAAAAAAAAAAAAAAA==", "Sec-WebSocket-Protocol: " + client.CONTROL]
        lines += ["Sec-WebSocket-Extensions: " + o for o in offers]
        self.sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
        self.answer, self.z = None, zlib.compressobj(9, zlib.DEFLATED, -15)
        while (line := self.file.readline().strip()):
            if line.lower().startswith(b"sec-websocket-extensions:"):
                self.answer = line.split(b":", 1)[1].strip().decode()

    def frame(self, first, data):
        n = len(data)
        size = bytes([0x80 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n) if n < 65536 else b"\xff" + struct.pack(">Q", n)
        self.sock.sendall(bytes([first]) + size + bytes(4) + data)

    def packed(self, data, fresh=True):
        if fresh:
            self.z = zlib.compressobj(9, zlib.DEFLATED, -15)
        return (self.z.compress(data) + self.z.flush(zlib.Z_SYNC_FLUSH))[:-4]

    def next(self):
        """(first byte, payload on the wire, payload) of the next frame that is not an event"""
        while True:
            first, n = self.file.read(2)
            n = struct.unpack(">H", self.file.read(2))[0] if n == 126 else struct.unpack(">Q", self.file.read(8))[0] if n == 127 else n
            data = self.file.read(n)
            whole = zlib.decompressobj(-15).decompress(data + b"\0\0\xff\xff") if first & 0x40 else data
            # an attached session can report a change at any time
            if first & 15 != 1 or json.loads(whole).get("type") != "event":
                return first, data, whole
            print("     passed over an event: %s" % json.loads(whole)["payload"].get("type"))

    def hello(self):
        self.frame(0x81, b'{"type":"hello","api_revision":31,"client":{"kind":"cli"}}')
        return self.next()

    def ended(self):
        """the close code"""
        while True:
            first, data, _ = self.next()
            if first == 0x88:
                return struct.unpack(">H", data[:2])[0]


def peak(pid):
    """the most memory the process has held since the last reset, in MB"""
    return int(re.search(r"VmHWM:\s+(\d+)", open("/proc/%d/status" % pid).read()).group(1)) / 1024


def compression(sid, pid):
    print("# compression")
    both = "permessage-deflate; client_no_context_takeover; server_no_context_takeover"
    ask = lambda i, pad=0: json.dumps({"type": "request", "id": i, "method": "server.status", "payload": {"x": "a" * pad}}).encode()
    for offers, answer in (((), None), ((both,), both), (("permessage-deflate",), "permessage-deflate"),
                           (("permessage-deflate; client_max_window_bits",), "permessage-deflate"),
                           (("permessage-deflate; server_max_window_bits=10",), "permessage-deflate; server_max_window_bits=10"),
                           (("permessage-deflate; server_max_window_bits=8, permessage-deflate",), "permessage-deflate"),
                           (("x-other", both), both), (("x-other",), None), (("permessage-deflate; level=9",), None),
                           (("permessage-deflate; server_max_window_bits=16",), None),
                           (("permessage-deflate; server_no_context_takeover; server_no_context_takeover",), None)):
        got = Raw(*offers).answer
        check("offer %s" % (", ".join(offers) or "nothing"), got == answer, got)
    plain, ws = Raw(), Raw(both)
    for one in (plain, ws):
        one.hello()
        one.frame(0x81, json.dumps({"type": "request", "id": "l", "method": "session.attach", "payload": {"session_id": sid}}).encode())
    (first, wire, whole), (first2, wire2, whole2) = plain.next(), ws.next()
    check("no offer, no compression", first == 0x81 and wire == whole and len(whole) > 256, (first, len(whole)))
    check("a large answer is compressed", first2 == 0xC1 and len(wire2) < len(whole2) * 0.7
          and json.loads(whole2)["payload"]["view"]["windows"], (first2, len(wire2), len(whole2)))
    ws.frame(0x81, b'{"type":"request","id":"s","method":"nope"}')
    first, wire, whole = ws.next()
    check("a small one is not", first == 0x81 and json.loads(whole)["id"] == "s", (first, whole))
    data = ws.packed(ask("f", 5000))
    ws.frame(0x41, data[:9])
    ws.frame(0x89, b"hi")
    ws.frame(0x00, data[9:20])
    ws.frame(0x80, data[20:])
    check("a ping inside a compressed message in parts", ws.next()[:2] == (0x8A, b"hi") and json.loads(ws.next()[2])["id"] == "f")
    z = zlib.compressobj(9, zlib.DEFLATED, -15)
    ws.frame(0xC1, z.compress(ask("e")) + z.flush() + b"\0")
    check("a compressed message with an end mark", json.loads(ws.next()[2])["id"] == "e")
    room = (1 << 20) - len(ask("m"))
    ws.frame(0xC1, ws.packed(ask("m", room)))
    check("a message of exactly the limit", json.loads(ws.next()[2])["id"] == "m")
    kept = Raw("permessage-deflate")
    kept.hello()
    sizes, ids = [], []
    for i in range(3):
        data = kept.packed(ask("k%d" % i, 40) + b" " * 9, fresh=False)
        sizes.append(len(data))
        kept.frame(0xC1, data)
        ids.append(json.loads(kept.next()[2])["id"])
    check("a client that keeps its window between messages", ids == ["k0", "k1", "k2"] and sizes[2] < sizes[0] / 2, (ids, sizes))
    if sys.platform == "linux":
        open("/proc/%d/clear_refs" % pid, "w").write("5")
        held = peak(pid)
    for name, first, data, code in (
            ("too large once inflated", 0xC1, ws.packed(b" " * (64 << 20)), 1009), ("not deflate", 0xC1, b"\xff" * 40, 1007),
            ("cut short", 0xC1, ws.packed(ask("c", 500) + os.urandom(300))[:-60], 1007),
            ("endless small streams", 0xC1, b"\3\0" * 1000, 1007), ("a compressed ping", 0xC9, b"x", 1002)):
        bad = Raw(both)
        bad.hello()
        bad.frame(first, data)
        got = bad.ended()
        check("%s closes with %d" % (name, code), got == code, got)
    if sys.platform == "linux":
        check("64 MB in a small message is not held in memory", peak(pid) - held < 16, (held, peak(pid)))
    else:
        print("skip 64 MB in a small message is not held in memory: needs /proc")
    bad = Raw()
    bad.hello()
    bad.frame(0xC1, ws.packed(ask("u")))
    check("compressed without an offer closes with 1002", bad.ended() == 1002)


def tty(argv, env=ENV):
    """a command on its own terminal, 90 by 30"""
    pid, fd = pty.fork()
    if pid == 0:
        os.execve(argv[0], argv, env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 30, 90, 0, 0))
    return pid, fd


def drop(pid, fd):
    """macos keeps a program that ended until its terminal is read or closed"""
    os.kill(pid, signal.SIGKILL)
    os.close(fd)
    os.waitpid(pid, 0)


def tty_until(fd, got, needle, seconds=8):
    end = time.monotonic() + seconds
    while needle not in got and time.monotonic() < end:
        if select.select([fd], [], [], 0.1)[0]:
            try:
                chunk = os.read(fd, 65536)
            except OSError:
                break
            if not chunk:
                break
            got.extend(chunk)
    return needle in got


def answers():
    """the socket's file is there a moment before the server listens"""
    with socket.socket(socket.AF_UNIX) as probe:
        return probe.connect_ex(SOCK) == 0


def bridge(*extra):
    log = open(ROOT + "/rexd.log", "ab")
    proc = subprocess.Popen([sys.executable, "-B", HERE + "/dactyl-rexd", "-v", *extra], env=ENV, stderr=log, stdout=log)
    wait(answers)
    return proc


def stop(proc):
    proc.terminate()
    proc.wait(5)


FAKE_SSH = r'''#!/usr/bin/env python3
# stands in for ssh: runs the remote command here, or forwards a unix socket as -L does
import os, socket, sys, threading, time
args, forward, rest, i = sys.argv[1:], None, [], 0
while i < len(args):
    a = args[i]
    if rest:
        rest.append(a)
        i += 1
        continue
    if a == "-L":
        forward = args[i + 1]
    if a in ("-L", "-o", "-p", "-i", "-l", "-F", "-J"):
        i += 2
        continue
    if a == "--" or a.startswith("-"):
        i += 1
        continue
    rest.append(a)
    i += 1
if not forward:
    os.environ["PATH"] = os.environ["HOME"] + "/.local/bin:" + os.environ["PATH"]
    os.execv("/bin/sh", ["sh", "-c", " ".join(a for a in rest[1:] if a != "--")])
local, remote = forward.split(":", 1)
server = socket.socket(socket.AF_UNIX)
server.bind(local)
server.listen(8)


def pipe(a, b):
    try:
        while data := a.recv(65536):
            b.sendall(data)
        b.shutdown(socket.SHUT_WR)
    except OSError:
        pass


def watch():
    parent = os.getppid()
    while os.getppid() == parent:
        time.sleep(0.2)
    os._exit(0)


threading.Thread(target=watch, daemon=True).start()
while True:
    near, _ = server.accept()
    far = socket.socket(socket.AF_UNIX)
    far.connect(remote)
    threading.Thread(target=pipe, args=(near, far), daemon=True).start()
    threading.Thread(target=pipe, args=(far, near), daemon=True).start()
'''

# stands in for a slow way to dactyl-core: what a terminal prints arrives late
SLOW_CORE = r'''#!/usr/bin/env python3
import os, struct, subprocess, sys, threading, time
core = subprocess.Popen([os.environ["DACTYL_CORE"], *sys.argv[1:]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
framed = False


def up():
    global framed
    while data := os.read(0, 65536):
        framed = framed or b'"framed": true' in data
        core.stdin.write(data)
    core.kill()
    os._exit(0)


threading.Thread(target=up, daemon=True).start()
got = os.fdopen(core.stdout.fileno(), "rb", closefd=False)
while line := got.readline():
    os.write(1, line)
    if framed:
        break
while len(head := got.read(9)) == 9:
    channel, kind, n = struct.unpack("<IBI", head)
    if channel and kind == 0:
        time.sleep(0.3)
    data = head + got.read(n)
    while data:
        data = data[os.write(1, data):]
'''


# prints the bytes it is given, with escape as E
SHOW_INPUT = r'''stty raw -echo; printf '\033[?2004hready:'; while :; do dd bs=4096 count=1 2>/dev/null | tr '\033\r' 'E.'; done'''


def first_input():
    print("# the first input into a terminal")
    global proc
    stop(proc)
    slow = BIN + "/slow-core"
    with open(slow, "w") as f:
        f.write(SLOW_CORE)
    os.chmod(slow, 0o755)
    made = {}
    for name in ["show-%d" % i for i in range(7)]:
        made[name] = rpc("terminal.run", {"name": name, "argv": ["sh", "-c", SHOW_INPUT], "cwd": HOME, "keep": False,
                                          "no_parent": True, "labels": {"herdr.space": "s9", "herdr.tab": name}})["address"]
        screen_has(made[name], "ready:")

    def join():
        ctl = Control()
        ctl.call("session.attach_all", {"event_scope": "all"})
        at = {}
        for s in ctl.call("session.list")["sessions"]:
            for w in ctl.call("session.view", {"session_id": s["session_id"]})["windows"]:
                for b in w["layers"][0]["blocks"]:
                    at[b["label"]] = {"session_id": s["session_id"], "block_id": b["block_id"]}
        return ctl, at

    def join_with(label):
        found = []

        def look():
            found[:] = join()
            return label in found[1]
        check("%s is listed" % label, wait(look))
        return found

    proc = bridge()
    ctl, at = join()
    took = []
    for i in range(5):
        start = time.monotonic()
        ctl.call("com.superlogical.terminal.write", dict(at["show-%d" % i], args={"data": "k"}))
        took.append(time.monotonic() - start)
    if sys.platform == "darwin":
        print("skip a first key does not wait for the screen: made to measure on linux,", took)
    else:
        check("a first key does not wait for the screen", min(took) < 0.045, took)
    check("first keys arrive once", all(screen_has(made["show-%d" % i], "ready:k") for i in range(5)))
    ctl.call("block.event", dict(at["show-5"], event={"type": "paste", "payload": {"text": "a\nb"}}))
    check("a first paste is bracketed", screen_has(made["show-5"], "ready:E[200~a.bE[201~"))
    stop(proc)
    proc = bridge("--dcore", slow)
    ctl, at = join()
    ctl.call("block.event", dict(at["show-6"], event={"type": "paste", "payload": {"text": "a\nb"}}))
    ctl.call("com.superlogical.terminal.write", dict(at["show-6"], args={"data": "c"}))
    check("also when the screen comes late", screen_has(made["show-6"], "ready:E[200~a.bE[201~c"),
          rpc("terminal.read", {"terminal": made["show-6"], "lines": 5}))
    def paste(text):
        return dict(at[label], event={"type": "paste", "payload": {"text": text}})

    for argv in (["dash"], ["bash", "--norc", "--noprofile", "--noediting"]):
        if not shutil.which(argv[0]):
            print("skip a paste in %s: not here" % argv[0])
            continue
        label = "plain-" + argv[0]
        addr = rpc("terminal.run", {"name": label, "argv": argv, "cwd": HOME, "keep": False, "no_parent": True,
                                    "env": {"PS1": "at-prompt "}, "labels": {"herdr.space": "s9", "herdr.tab": "plain"}})["address"]
        screen_has(addr, "at-prompt")
        ctl, at = join_with(label)
        screen = lambda: rpc("terminal.read", {"terminal": addr, "lines": 20})
        refused = ctl.fails("block.event", paste("echo two-$((1+1))\necho three-$((1+1))\n"))
        check("%s: a paste with more lines is refused" % argv[0], "paste_refused" in refused, refused)
        ctl.call("block.event", paste("echo one-$((1+1))\n"))
        check("%s: a pasted line arrives" % argv[0], screen_has(addr, "echo one-$((1+1))"), screen())
        time.sleep(0.4)
        check("%s: and waits for enter" % argv[0], not any(t in json.dumps(screen()) for t in ("one-2", "two-", "three-")), screen())
        ctl.call("com.superlogical.terminal.write", dict(at[label], args={"data": "\r"}))
        check("%s: enter runs it" % argv[0], screen_has(addr, "one-2"), screen())
        dcore("kill", addr)
    stop(proc)
    for addr in made.values():
        dcore("kill", addr)
    proc = bridge()


def rex_apps(link):
    print("# dactyl rex-apps: the linked cli hands rex's apps to the bridge")
    cli = os.path.realpath(HERE + "/../rex-cli/dactyl")
    dactyl = BIN + "/dactyl"
    os.symlink(cli, dactyl)
    env = dict(ENV, PATH=BIN + ":" + HOME + "/.local/bin:/usr/bin:/bin", REX_DCORE=DCORE)

    def call(*argv, input=None, **more):
        return subprocess.run(argv, input=input, env=dict(env, **more), capture_output=True, text=True, timeout=30)

    def apps(verb):
        got = call(dactyl, "rex-apps", verb, "--json")
        return got, json.loads(got.stdout) if got.returncode == 0 else {}

    def is_bridge():
        return "+dactyl-rexd" in call(link, "version").stdout

    os.unlink(link)
    got, st = apps("status")
    check("off by default", st.get("on") is False and st.get("problem") is None, got)
    got, st = apps("on")
    check("on links rex to the cli", st.get("on") is True and os.path.realpath(link) == cli, got)
    check("rex version is the bridge's", is_bridge())
    check("dactyl version stays the cli's", "dactyl rex-cli" in call(dactyl, "version").stdout)
    got = call(link, "server", "status", "--json")
    check("rex server status asks the bridge", got.returncode == 1 and "not running" in got.stderr, got)
    got = call(link, "ls")
    check("other commands stay the cli's", got.returncode == 0 and "job" in got.stdout, got)
    got = call(dactyl, "server", "status", "--json")
    check("dactyl server status is dactyl-core's", "dactyl-core" in json.loads(got.stdout)["address"], got)
    got = call(link, "-S", RUN + "/dactyl-core/rexdtest.sock", "server", "status", "--json")
    check("a named dactyl-core socket stays the cli's", got.returncode == 0 and "dactyl-core" in got.stdout, got)
    got = call(link, "__internal", "autostart-status", REX_AUTOSTART="1")
    pid = json.loads(got.stdout or "{}").get("pid")
    check("a client starts the bridge", pid and apps("status")[1]["running"], got)
    check("its socket is private", stat.S_IMODE(os.stat(SOCK).st_mode) == 0o600
          and stat.S_IMODE(os.stat(os.path.dirname(SOCK)).st_mode) == 0o700)
    got = call(link, "-S", "unix://" + SOCK, "__internal", "dial-stdio", input="GET /dactyl/status HTTP/1.1\r\n\r\n")
    check("dial-stdio goes to the bridge", '"rex_version"' in got.stdout, got)
    got, st = apps("off")
    check("off removes the link it made", st.get("on") is False and not os.path.lexists(link), got)
    check("and stops the bridge it started", st.get("running") is False and wait(lambda: not os.path.exists(SOCK)), got)

    os.symlink(cli, link)
    apps("on")
    own = bridge()
    got, st = apps("off")
    check("a link that was there stays", os.path.realpath(link) == cli and not is_bridge(), got)
    check("a bridge started by hand keeps running", own.poll() is None and st.get("running") is True, got)
    stop(own)

    os.unlink(link)
    os.symlink(HERE + "/rex", link)
    got, st = apps("on")
    check("a hand-made link to the stand-in moves to the cli", st.get("on") and os.path.realpath(link) == cli, got)
    apps("off")

    # as an install from before the dactyl file left it
    old = os.path.join(os.path.dirname(cli), "rex")
    os.unlink(link)
    os.symlink(old, link)
    got, st = apps("on")
    check("a link to the older name is accepted", st.get("on") and st.get("problem") is None and is_bridge(), got)
    flag = os.path.join(env["XDG_STATE_HOME"], "dactyl", "rex-apps.json")
    with open(flag, "w") as f:
        json.dump({"made": old}, f)
    os.unlink(link)
    os.symlink(cli, link)
    apps("off")
    check("off removes a link it made that an update moved", not os.path.lexists(link))

    mine = "#!/bin/sh\necho someone else's rex\n"
    for where in (link, BIN + "/rex"):
        if os.path.lexists(link):
            os.unlink(link)
        with open(where, "w") as f:
            f.write(mine)
        os.chmod(where, 0o755)
        got, _ = apps("on")
        check("another rex at %s is refused" % where.removeprefix(ROOT), got.returncode == 1 and where.removeprefix(HOME) in got.stderr, got)
        with open(where) as f:
            check("and left as it was", f.read() == mine and not os.path.islink(where))
        check("and nothing is turned on", apps("status")[1]["on"] is False)
        os.unlink(where)
    os.unlink(dactyl)
    os.symlink(HERE + "/rex", link)


proc = None
try:
    run(DCORE, "server", "start")
    one = term("one", {"herdr.space": "s1", "herdr.tab": "t1"})
    two = term("two", {"herdr.space": "s1", "herdr.tab": "t1"})
    three = term("three", {"herdr.space": "s1", "herdr.tab": "t2"})
    loose = term("loose", {})
    leaf = lambda i, a, w: {"id": i, "type": "block", "content": {"terminal": a}, "size": {"weight": w}}
    doc = {"spaces": [{"id": "s1", "name": "work", "folder": HOME, "machine": "local", "tabs": [
        {"id": "t1", "name": "code", "root": {"id": "r1", "type": "row", "size": {"weight": 1},
                                              "children": [leaf("b1", one, 3), leaf("b2", two, 1)]}},
        {"id": "t2", "name": "logs", "root": leaf("b3", three, 1)}]}]}
    version = rpc("doc.get", {"name": "herdr-app"}).get("version", 0)
    rpc("doc.set", {"name": "herdr-app", "value": doc, "version": version})
    proc = bridge()

    print("# socket and handshake")
    check("socket is 0600", stat.S_IMODE(os.stat(SOCK).st_mode) == 0o600, oct(os.stat(SOCK).st_mode))
    check("folder is 0700", stat.S_IMODE(os.stat(os.path.dirname(SOCK)).st_mode) == 0o700)
    ctl = Control()
    check("welcome", ctl.welcome["protocol"] == "rex.control.v1" and ctl.welcome["api_revision"] == 31, ctl.welcome)
    check("an older client's revision is used", raw_hello({"api_revision": 24, "api_min_revision": 12}).get("api_revision") == 24)
    check("a newer client gets 31", raw_hello({"api_revision": 90}).get("api_revision") == 31)
    check("no common revision closes", "closed" in raw_hello({"api_revision": 90, "api_min_revision": 80}))
    check("unknown method", "method_not_found" in ctl.fails("session.teleport"))
    check("wrong payload type", "bad_request" in ctl.fails("session.view", {"session_id": 5}))
    check("not json closes", "closed" in raw_hello({"api_revision": 31}, b"{nope"))
    big = {"type": "request", "id": "1", "method": "server.status", "payload": {"pad": "x" * (1 << 20)}}
    check("an oversized message closes", "closed" in raw_hello({"api_revision": 31}, json.dumps(big).encode()))
    check("a revision that is not a number closes", "closed" in raw_hello({"api_revision": "x"}))
    check("a hello that is not an object closes", "closed" in raw_hello({}, hello=["hello"]))
    check("still serving", ctl.call("server.status")["api_revision"] == 31)

    print("# key bindings")
    check("no configuration file, no bindings", ctl.call("client.keymap")["bindings"] == [])
    config = os.path.join(ENV["XDG_CONFIG_HOME"], "rex", "init.lua")
    os.makedirs(os.path.dirname(config))
    with open(config, "w") as f:
        f.write('rex.action{ name = "prune", title = "Prune", run = function() end }\nrex.bind("ctrl+a>p", "prune")\n')
    keymap = ctl.call("client.keymap")
    check("the configuration file's bindings", [(b["keys"], b["action"]) for b in keymap["bindings"]] == [(["ctrl+a", "p"], "prune")], keymap)
    check("its actions, and where it is", [a["name"] for a in keymap["actions"]] == ["prune"] and keymap["config"]["path"] == config, keymap)
    os.remove(config)

    print("# sessions, windows, splits")
    listed = ctl.call("session.list")["sessions"]
    by_label = {s["label"]: s["session_id"] for s in listed}
    check("sessions from the document and the loose terminals", sorted(by_label) == ["terminals", "work"], listed)
    sid = by_label["work"]
    check("a method needs an attach", "conflict" in ctl.fails("session.view", {"session_id": sid}))
    view = ctl.call("session.attach", {"session_id": sid})["view"]
    windows = view["windows"]
    check("windows are tabs", [w["label"] for w in windows] == ["code", "logs"], windows)
    split = windows[0]["layers"][0]["layout"].get("split") or {}
    check("split direction and ratio", split.get("direction") == "horizontal" and split.get("ratio") == 0.75, split)
    blocks = {b["label"]: b["block_id"] for w in windows for b in w["layers"][0]["blocks"]}
    check("blocks are terminals", sorted(blocks) == ["one", "three", "two"], blocks)
    clients = ctl.call("client.list")["clients"]
    desktop = [c for c in clients if c["info"].get("name") == "Dactyl"]
    owner = windows[0]["layers"][0]["blocks"][0]["owner"]
    check("the dactyl window owns every block", desktop and owner == desktop[0]["client_id"], clients)
    at = lambda name, **kw: dict({"session_id": sid, "block_id": blocks[name]}, **kw)
    check("unknown block method", "method_not_found" in ctl.fails("block.method", at("one", method="launch")))
    check("describe block", ctl.call("session.describe_block", at("one"))["block"]["window_id"] == windows[0]["window_id"])
    got = ctl.call("target.resolve", {"kinds": ["block"], "queries": ["two", "nothing", blocks["one"][-6:]]})["results"]
    check("target.resolve", [r["status"] for r in got] == ["resolved", "not_found", "resolved"], got)

    print("# terminal")
    ctl.call("session.attach_all", {"event_scope": "all"})
    before = size_of(one)
    data, mark, seen = stream_of(ctl, sid, blocks["one"])
    check("stream opens with a snapshot and a size", read_until(data, seen, mark) and seen.startswith(b"GHOSTSNP"), bytes(seen[:40]))
    check("the size is the dactyl terminal's",
          read_until(data, seen, b'"cols":%d,"rows":%d' % before), bytes(seen[-200:]))
    ctl.call("com.superlogical.terminal.write", at("one", args={"data": "echo written-$((40+2))"}))
    ctl.call("client.key", at("one", key={"key": "enter", "mods": "", "action": "press"}))
    check("input reaches the terminal", screen_has(one, "written-42"))
    check("output streams live", read_until(data, seen, b"written-42"))
    dcore("send", one, "echo from-$((1+1))-dcore")
    check("dcore input shows on the rex stream", read_until(data, seen, b"from-2-dcore"))
    ctl.call("block.event", at("one", event={"type": "paste", "payload": {"text": "echo pasted-$((2+3))"}}))
    ctl.call("client.key", at("one", key={"key": "enter", "mods": "", "action": "press"}))
    check("paste", screen_has(one, "pasted-5"))
    ctl.call("client.key", at("one", key={"key": "c", "mods": "ctrl", "action": "press", "unshifted_codepoint": 99}))
    ctl.call("com.superlogical.terminal.resize", at("one", args={"columns": 40, "rows": 12}))
    ctl.call("session.own_block", {"session_id": sid, "block_ids": [blocks["one"]], "mode": "take"})
    time.sleep(0.3)
    check("a client cannot resize the pane", size_of(one) == before, size_of(one))
    got = ctl.call("com.superlogical.terminal.format", at("one", args={"format": "text"}))
    check("format text", "written-42" in got["content"], got)
    got = ctl.call("com.superlogical.terminal.format", at("one", args={"format": "vt"}))
    check("format vt", "pasted-5" in got["content"], got["content"][-200:])
    got = ctl.call("com.superlogical.terminal.format", at("one", args={"format": "text", "max_bytes": 64}))
    rest = ctl.call("com.superlogical.terminal.blob_read", at("one", args={"id": got["id"], "offset": len(got["content"].encode())}))
    check("large results are paged", not got["eof"] and rest["data"] and rest["total"] == got["total"], (got, rest))
    dcore("send", loose, "python3 -c \"print(('\\u2500' * 190 + '\\n') * 1500 + 'boxes-' + 'drawn')\"")
    check("a screen of box drawing", screen_has(loose, "boxes-drawn"))
    far = ctl.call("session.attach", {"session_id": by_label["terminals"]})["view"]
    box = {"session_id": by_label["terminals"], "block_id": far["windows"][0]["layers"][0]["blocks"][0]["block_id"]}
    got = ctl.call("com.superlogical.terminal.format", dict(box, args={"format": "text"}))["content"]
    check("it fits in one reply", got.count("\u2500") >= 190 * 1400, len(got))
    got = client.screen(ctl, box["session_id"], box["block_id"]).decode()
    check("and is read whole as pages", got.count("\u2500") >= 190 * 1400 and "boxes-drawn" in got, len(got))
    newer = "read_formats" in (rpc("hello", {}).get("features") or [])
    if newer:
        got = ctl.call("com.superlogical.terminal.format", at("one", args={"format": "html"}))
        check("format html", "<" in got["content"] and "written-42" in got["content"], got["content"][:200])
    else:
        check("html needs a newer core", "not_supported" in ctl.fails("com.superlogical.terminal.format",
                                                                     at("one", args={"format": "html"})))
    # turned off again at the end: the bash of a mac is too old to do that itself, and would not take what is pasted next
    dcore("send", one, "sh -c \"trap 'exit 0' INT; printf '\\033[?2004h'; sleep 3\"; printf '\\033[?2004l'")
    check("bracketed paste mode is reported", wait(lambda: any(
        m["name"] == "bracketed_paste" and m["set"]
        for m in ctl.call("com.superlogical.terminal.modes", at("one"))["modes"]), 3))
    ctl.call("client.key", at("one", key={"key": "c", "mods": "ctrl", "action": "press", "unshifted_codepoint": 99}))
    check("size", ctl.call("com.superlogical.terminal.size", at("one"))["columns"] == before[0])
    got = ctl.call("com.superlogical.terminal.process", at("one"))
    check("process", got["child"]["pid"] > 0, got)
    check("modes", ctl.call("com.superlogical.terminal.modes", at("one"))["screen"] == "primary")

    stuck = Control()
    stuck.call("session.attach", {"session_id": sid})
    # an id comes back in its reply, so long ids fill the socket and then the 8 MB backlog
    def pile(count):
        try:
            for _ in range(count):
                stuck.send({"type": "request", "id": "x" * 500000, "method": "server.version"})
        except (client.Fail, OSError):
            pass

    pile(10)
    check("a client that stops reading does not stall the others", ctl.call("session.list")["sessions"])
    pile(10)
    try:
        for _ in range(20):
            stuck.ws.next()
        dropped = False
    except (client.Fail, OSError):
        dropped = True
    check("and is dropped once its backlog is full", dropped)
    compression(sid, proc.pid)
    print("# events and agent status")
    ctl.events.clear()
    # what a program said is forgotten once the shell is back in front
    dcore("send", one, "sh -c \"printf '\\033]7501;state=blocked:kind=permission:app=testagent:msg=bWF5IEk=\\033\\\\\\\\'; sleep 3\"")
    got = ctl.until(lambda e: inner(e).get("type") == "block_event" and inner(e)["payload"]["name"] == "program_status_changed")
    record = got and inner(got)["payload"]["payload"]["record"]
    check("agent status event", record and record["state"] == "blocked", record)
    got = ctl.call("com.superlogical.terminal.program_status", at("one"))["records"]
    check("agent status listed", got and got[0]["state"] == "blocked", got)
    dcore("send", "--force", one, "printf '\\033]2;new title\\007'; sleep 2")
    got = ctl.until(lambda e: inner(e).get("type") == "block_event" and inner(e)["payload"]["name"] == "title_changed"
                    and inner(e)["payload"]["payload"]["title"] == "new title")
    check("title event", got)
    four = term("four", {"herdr.space": "s1", "herdr.tab": "t3"})
    check("a new terminal is announced", ctl.until(lambda e: inner(e).get("type") == "window_created"))
    dcore("kill", four)
    dcore("rm", four)
    check("a removed one too", ctl.until(lambda e: inner(e).get("type") == "window_closed"))

    print("# changes, written back")
    shell = {"block": {"flavor": "com.superlogical.terminal.shell", "options": {}}}
    tabs = lambda: rpc("doc.get", {"name": "herdr-app"})["value"]["spaces"][0]["tabs"]
    made = ctl.call("session.new_split", {"session_id": sid, "anchor_id": blocks["three"], "direction": "vertical",
                                          "side": "after", "ratio": 0.5, "layout": shell, "focus": True})
    root = next(t for t in tabs() if t["id"] == "t2")["root"]
    check("split is in the document", root.get("type") == "column" and len(root["children"]) == 2, root)
    view = ctl.call("session.view", {"session_id": sid})
    check("split is in the view", "split" in view["windows"][1]["layers"][0]["layout"], view["windows"][1])
    ctl.call("block.close", {"session_id": sid, "block_id": made["block_ids"][0]})
    root = next(t for t in tabs() if t["id"] == "t2")["root"]
    check("close removes it from the document", [c["content"]["terminal"] for c in root.get("children", [root])] == [three], root)
    made = ctl.call("session.new_window", {"session_id": sid, "window_label": "extra", "layout": shell})
    check("new window is a new tab", [t["name"] for t in tabs()][-1] == "extra", tabs())
    ctl.call("session.set_window_label", {"session_id": sid, "window_id": made["window_id"], "label": "renamed"})
    check("window rename", [t["name"] for t in tabs()][-1] == "renamed", tabs())
    ctl.call("session.set_block_label", {"session_id": sid, "block_id": made["block_ids"][0], "label": "mine"})
    view = ctl.call("session.view", {"session_id": sid})
    check("block rename", view["windows"][-1]["layers"][0]["blocks"][0]["label"] == "mine", view["windows"][-1])
    ctl.call("session.close_window", {"session_id": sid, "window_id": made["window_id"]})
    check("window close", [t["id"] for t in tabs()] == ["t1", "t2"], tabs())
    ctl.call("session.set_label", {"session_id": sid, "label": "job"})
    check("session rename", rpc("doc.get", {"name": "herdr-app"})["value"]["spaces"][0]["name"] == "job")
    sized = {"block": dict(shell["block"], options={"size": {"columns": 50, "rows": 20}})}
    made = ctl.call("session.create", {"label": "fresh", "initial_windows": [{"layout": sized}]})
    newest = max(int(x["address"][1:]) for x in rpc("terminal.list", {"all": True})["terminals"])
    check("a new terminal takes the size the client asked for", size_of("t%d" % newest) == (50, 20))
    spaces = rpc("doc.get", {"name": "herdr-app"})["value"]["spaces"]
    check("session create", [s["name"] for s in spaces] == ["job", "fresh"], spaces)
    ctl.call("session.attach", {"session_id": made["session_id"]})
    fresh = made["session_id"]
    labels = lambda: [s["label"] for s in ctl.call("session.list")["sessions"]]
    check("destroying a session is refused", "(refused)" in ctl.fails("session.destroy", {"session_id": fresh}))
    check("and its program keeps running", "fresh" in labels())
    ctl.call("session.new_split", {"session_id": fresh, "direction": "vertical", "side": "after", "layout": shell})
    window = ctl.call("session.view", {"session_id": fresh})["windows"][0]
    check("closing a session's only window with two terminals too",
          "(refused)" in ctl.fails("session.close_window", {"session_id": fresh, "window_id": window["window_id"]}))
    pair = [b["block_id"] for b in window["layers"][0]["blocks"]]
    ctl.call("block.close", {"session_id": fresh, "block_id": pair[1]})
    check("one terminal still closes",
          len(ctl.call("session.view", {"session_id": fresh})["windows"][0]["layers"][0]["blocks"]) == 1)
    ctl.call("block.close", {"session_id": fresh, "block_id": pair[0]})
    check("closing the last one ends the session", "fresh" not in labels())
    stop(proc)
    proc = bridge("--allow-destroy")
    ctl = Control()
    ctl.call("session.attach_all", {"event_scope": "all"})
    made = ctl.call("session.create", {"label": "doomed", "initial_windows": [{"layout": shell}]})
    ctl.call("session.destroy", {"session_id": made["session_id"]})
    check("--allow-destroy destroys", "doomed" not in labels())

    first_input()

    print("# a stop right after the start")
    stop(proc)
    late = []
    for _ in range(15):
        fresh = bridge()
        fresh.terminate()
        try:
            fresh.wait(5)
        except subprocess.TimeoutExpired:
            late.append("still running")
            fresh.kill()
            fresh.wait()
        if os.path.exists(SOCK):
            late.append("left its socket")
    check("a server stopped as it starts ends at once and removes its socket", not late, late)

    print("# ids and the end of a program")
    proc = bridge()
    again = Control()
    view = again.call("session.attach", {"session_id": sid})["view"]
    check("ids survive a restart", view["windows"][0]["layers"][0]["blocks"][0]["block_id"] == blocks["one"])
    data, mark, seen = stream_of(again, sid, blocks["two"])
    read_until(data, seen, mark)
    again.call("com.superlogical.terminal.write", {"session_id": sid, "block_id": blocks["two"], "args": {"data": "exit 3\r"}})
    check("child_exited", read_until(data, seen, b'"type":"child_exited","exit_code":3'), bytes(seen[-300:]))

    layout = load(os.path.join(HERE, "..", "rex-lua", "rexlayout.py"), "rexlayout")
    first = rpc("terminal.get", {"terminal": "t1"})["labels"]
    kept = rpc("terminal.run", {"argv": layout.held(["sh", "-c", "read x; seq 20000; echo last-line; exit 5"], DCORE), "no_parent": True, "rm": True,
                                "labels": dict({k: first[k] for k in ("herdr.space", "herdr.tab")}, **{"rex.label": "kept", "rex.keep_open": "1"})})
    find = lambda: next((b["block_id"] for w in again.call("session.view", {"session_id": sid})["windows"]
                         for b in w["layers"][0]["blocks"] if b["label"] == "kept"), None)
    data, mark, seen = stream_of(again, sid, wait(find))
    read_until(data, seen, mark)
    rpc("terminal.keys", {"terminal": kept["address"], "keys": ["enter"]})
    check("child_exited of one kept open", read_until(data, seen, b'"type":"child_exited","exit_code":5'), bytes(seen[-300:]))
    check("after its last output", 0 <= seen.find(b"last-line") < seen.find(b'"type":"child_exited"'), bytes(seen[-300:]))
    check("which stays in its session", find())
    data, mark, seen = stream_of(again, sid, find())
    check("a stream opened later says so too", read_until(data, seen, b'"type":"child_exited","exit_code":5'), bytes(seen[-300:]))
    check("after the screen it left", 0 <= seen.find(b"last-line") < seen.find(b'"type":"child_exited"'), bytes(seen[:300]))
    check("which is still there to read", "last-line" in rpc("terminal.read", {"terminal": kept["address"]}).get("text", ""))
    rexd = load(os.path.join(HERE, "dactyl-rexd"), "dactyl_rexd")
    late = types.SimpleNamespace(guard=threading.Lock(), model=types.SimpleNamespace(
        blocks={"b": {"id": "b", "rec": {"state": "finished", "exit_code": 5}}}))
    told = types.SimpleNamespace(got=b"", send=lambda op, data: setattr(told, "got", told.got + data))
    stream = rexd.Stream(late, told)
    stream.block, stream.nonce, stream.resize = {"id": "b"}, 1, lambda *size: None
    stream.attach = types.SimpleNamespace(frames=lambda: iter([(rexd.DATA, b"last-line")]), consumed=lambda n: None)
    threading.Thread(target=stream.pump, args=(1, {"cols": 80, "rows": 24, "state": "live"}), daemon=True).start()
    check("an end between opening a stream and listing it is told", wait(lambda: b'"exit_code":5' in told.got, 2), told.got)
    stream.done.set()
    dcore("kill", kept["address"])
    check("until it is closed", wait(lambda: not find()))

    print("# as a remote client arrives: rex wrapper, stand-in ssh")
    os.makedirs(HOME + "/.local/bin")
    os.symlink(HERE + "/rex", HOME + "/.local/bin/rex")
    with open(BIN + "/ssh", "w") as f:
        f.write(FAKE_SSH)
    os.chmod(BIN + "/ssh", 0o755)
    got = run(HOME + "/.local/bin/rex", "server", "status", "--json")
    check("wrapper status", got.returncode == 0 and json.loads(got.stdout)["endpoint"] == "unix://" + SOCK, got)
    got = run(HOME + "/.local/bin/rex", "-S", SOCK, "__internal", "dial-stdio", "--autostart=false",
              input="GET /dactyl/status HTTP/1.1\r\n\r\n")
    check("dial-stdio with a named socket, as rex over openssh asks", '"rex_version"' in got.stdout, got)
    got = run(sys.executable, "-B", CLIENT, "ls", "--server", "ssh://someone@here")
    check("list over ssh and dial-stdio", got.returncode == 0 and "job" in got.stdout, got)
    pid, fd = tty([sys.executable, CLIENT, "attach", blocks["one"].split(":")[1][:13], "--server", "ssh://here"])
    shown = bytearray()
    check("attach over dial-stdio shows the screen", tty_until(fd, shown, b"written-42"), bytes(shown[-300:]))
    time.sleep(0.5)
    os.write(fd, b"clear; echo typed-$((6*7))\r")
    # its output has to be read, or it waits before it gets to what is typed
    came = tty_until(fd, shown, b"typed-42")
    check("typing in the attached client reaches dactyl", screen_has(one, "typed-42"))
    check("and comes back to it", came, bytes(shown[-300:]))
    check("attaching did not resize the pane", size_of(one) == before, size_of(one))
    drop(pid, fd)
    used = lambda: open(ROOT + "/rexd.log").read().count(" connected: ")
    earlier = used()
    pid, fd = tty([sys.executable, CLIENT, "attach", "--follow", "--state", HOME, "--server-id", "s1",
                   "--server", "unix://" + SOCK, blocks["one"]])
    shown = bytearray()
    check("a pane that follows shows the screen", tty_until(fd, shown, b"typed-42"), bytes(shown[-300:]))
    tty_until(fd, shown, b"Reconnecting", 5)
    check("and stays on its first connection", used() - earlier == 1 and b"Reconnecting" not in shown,
          (used() - earlier, bytes(shown[-300:])))
    drop(pid, fd)
    pid, fd = tty([sys.executable, CLIENT, "attach", "--follow", "--server", "ssh://here", blocks["one"]])
    shown = bytearray()
    check("a folder that is also here is shown with the server's name", tty_until(fd, shown, b"\x1b]7;file://localhost/here%3A/"),
          bytes(shown[-300:]))
    drop(pid, fd)
    stop(proc)
    proc = None
    got = run(HOME + "/.local/bin/rex", "server", "status", "--json")
    check("wrapper says when nothing runs", got.returncode == 1 and "not running" in got.stderr, got)
    auto = dict(ENV, REX_AUTOSTART="1")
    got = subprocess.run([HOME + "/.local/bin/rex", "__internal", "autostart-status"], env=auto, capture_output=True,
                         text=True, timeout=20)
    started = json.loads(got.stdout or "{}")
    check("wrapper starts the bridge", started.get("pid"), got)
    if started.get("pid"):
        os.kill(started["pid"], signal.SIGTERM)
        wait(lambda: not os.path.exists(SOCK))

    rex_apps(HOME + "/.local/bin/rex")

    tree = HERE + "/../.."
    if os.path.exists(tree + "/.git"):
        got = subprocess.run("git -C %s archive --worktree-attributes HEAD compat | tar -t" % tree, shell=True,
                             capture_output=True, text=True).stdout.split()
        check("the download has the bridge", {"compat/rex-serve/" + n for n in ("rex", "dactyl-rexd", "snapshot.py")} <= set(got))
        check("and not its tests", not {"compat/rex-serve/test.py", "compat/rex-serve/phone-slot.sh"} & set(got))

    out = ROOT + "/slot"
    got = run(HERE + "/phone-slot.sh", out)
    check("phone slot is written", got.returncode == 0 and os.access(out + "/start", os.X_OK)
          and sorted(os.listdir(out + "/app")) == ["coreconn.py", "dactyl-rexd", "hostos.py", "pastes.py", "rex", "rexlayout.py", "snapshot.py"], got)
    got = run(sys.executable, "-B", out + "/app/dactyl-rexd", "--version")
    check("its copy of the bridge runs on its own", got.returncode == 0, got)
    print("# the rex command line")
    if not os.access(REX, os.X_OK):
        print("skip: the rex command line checks need REX=/path/to/rex")
    else:
        proc = bridge()

        def rex(*argv, server="unix://" + SOCK):
            return run(REX, "-S", server, *argv)

        def ok(name, got, text=""):
            check(name, got.returncode == 0 and text in got.stdout, (got.returncode, got.stdout[-300:], got.stderr[-300:]))

        ok("rex ls", rex("ls"), "job")
        ok("rex capture", rex("capture", "-b", "one"), "typed-42")
        ok("rex send", rex("send", "-b", "one", "echo cli-$((8*8))"))
        ok("rex send-key", rex("send-key", "-b", "one", "enter"))
        check("dcore sees what rex typed", screen_has(one, "cli-64"))
        ok("rex window ls", rex("window", "ls", "-s", "job"), "logs")
        ok("rex block ls", rex("block", "ls", "-s", "job"), "three")
        ok("rex split", rex("split", "-b", "three"))
        ok("rex window new", rex("window", "new", "-s", "job"))
        ok("rex new", rex("new", "spare", "--", "sh"))
        ok("rex client ls", rex("client", "ls"), "Dactyl")
        ok("rex server status", rex("server", "status"), "unix://" + SOCK)
        watch = subprocess.Popen([REX, "-S", "unix://" + SOCK, "events", "--all", "--json"], env=ENV,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        time.sleep(0.5)
        term("five", {"herdr.space": "s1", "herdr.tab": "t5"})
        seen = bytearray()
        check("rex events", tty_until(watch.stdout.fileno(), seen, b"window_created"), bytes(seen[-300:]))
        watch.kill()
        watch.wait()
        ok("rex ls over ssh with socket forwarding", rex("ls", server="ssh://here"), "job")
        ok("rex capture over ssh", rex("capture", "-b", "one", server="ssh://here"), "cli-64")
    log = open(ROOT + "/rexd.log").read()
    check("the log says what was used and what was refused", "session.teleport refused method_not_found" in log
          and "session.destroy refused refused" in log and " connected: cli" in log, log[-800:])
    check("and which clients get compressed messages", "revision 0..31 compressed" in log and "revision 0..31\n" in log, log[:800])
    check("no traceback in the log", "Traceback" not in log, log[-800:])
    check("no typed text in the log", "written-" not in log and "pasted-" not in log)
finally:
    if proc:
        stop(proc)
    run(DCORE, "server", "stop")
    if failed or os.environ.get("KEEP"):
        print("kept: %s" % ROOT)
    else:
        shutil.rmtree(ROOT, ignore_errors=True)

print("%d passed, %d failed" % (passed, len(failed)))
sys.exit(1 if failed else 0)
