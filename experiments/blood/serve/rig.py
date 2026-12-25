"""a throwaway dactyl-core with a few terminals, and a small websocket client for both servers"""
import base64, json, os, select, shutil, signal, socket, struct, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.realpath(__file__))
BLOOD = os.path.join(HERE, "bin", "dactyl-rexd-blood")
DCORE = os.path.realpath(os.environ.get("DCORE") or shutil.which("dcore") or os.path.expanduser("~/.local/bin/dcore"))
CONTROL, DATA = "rex.control.v1", "rex.data.terminal.v1"
SPACES = "herdr.space", "herdr.tab"


class Rig:
    def __init__(self, python):
        self.python = python
        base = os.environ.get("RIG_DIR") or tempfile.gettempdir()
        self.root = tempfile.mkdtemp(prefix="xs", dir=base)
        self.env = {"HOME": self.root + "/h", "XDG_RUNTIME_DIR": self.root + "/x", "XDG_STATE_HOME": self.root + "/h/s",
                    "XDG_CONFIG_HOME": self.root + "/h/c", "XDG_DATA_HOME": self.root + "/h/d", "XDG_CACHE_HOME": self.root + "/h/k",
                    "DC_SESSION": "xs", "SHELL": "/bin/sh", "PATH": self.root + "/bin:/usr/bin:/bin", "LANG": "C.UTF-8",
                    "TMPDIR": self.root, "DACTYL_CORE": self.root + "/bin/dcore", "PYTHONDONTWRITEBYTECODE": "1"}
        for d in ("h", "x", "bin"):
            os.makedirs(self.root + "/" + d, mode=0o700)
        os.symlink(DCORE, self.root + "/bin/dcore")
        with open(self.root + "/bin/systemctl", "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
        os.chmod(self.root + "/bin/systemctl", 0o755)
        subprocess.run([self.env["DACTYL_CORE"], "server", "start"], env=self.env, check=True, capture_output=True, timeout=20)
        self.core_socket = self.root + "/x/dactyl-core/xs.sock"
        self.servers = []

    def rpc(self, method, params):
        got = subprocess.run([self.env["DACTYL_CORE"], "connect"], env=self.env, text=True, capture_output=True, timeout=10,
                             input=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
        got = json.loads(got.stdout.splitlines()[0])
        if "result" not in got:
            raise RuntimeError(got)
        return got["result"]

    def term(self, name, argv, space="s1", tab="t1"):
        labels = {SPACES[0]: space, SPACES[1]: tab} if space else {}
        return self.rpc("terminal.run", {"name": name, "argv": argv, "cwd": self.env["HOME"], "keep": True, "no_parent": True,
                                         "labels": labels, "size": {"cols": 100, "rows": 30}})["address"]

    def argv(self, kind, path):
        if kind == "python":
            return [sys.executable, "-B", self.python, "--socket", path]
        return [BLOOD, "--socket", path] + (["--direct", self.core_socket] if kind == "blood-direct" else [])

    def start(self, kind):
        """starts a server and waits for its first answer; returns (process, socket path, seconds)"""
        folder = self.root + "/x/" + kind
        os.makedirs(folder, mode=0o700, exist_ok=True)
        path = folder + "/s"
        if os.path.exists(path):
            os.unlink(path)
        begin = time.perf_counter()
        proc = subprocess.Popen(self.argv(kind, path), env=self.env, stderr=open(self.root + "/" + kind + ".log", "ab"))
        while True:
            try:
                ctl = Control(path)
                ctl.call("session.list")
                break
            except (FileNotFoundError, ConnectionRefusedError):
                if proc.poll() is not None:
                    raise RuntimeError(open(self.root + "/" + kind + ".log").read())
                time.sleep(0.0002)
        took = time.perf_counter() - begin
        ctl.ws.sock.close()
        self.servers.append(proc)
        return proc, path, took

    def stop(self, proc):
        proc.terminate()
        proc.wait(5)
        self.servers.remove(proc)

    def end(self):
        for p in list(self.servers):
            self.stop(p)
        subprocess.run([self.env["DACTYL_CORE"], "server", "stop"], env=self.env, capture_output=True, timeout=20)
        shutil.rmtree(self.root, ignore_errors=True)


class WS:
    """asks for no compression, so both servers send plain messages"""

    def __init__(self, path, url, protocol):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(10)
        self.sock.connect(path)
        self.sock.sendall(("GET %s HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\n"
                           "Sec-WebSocket-Key: AAAAAAAAAAAAAAAAAAAAAA==\r\nSec-WebSocket-Protocol: %s\r\n\r\n" % (url, protocol)).encode())
        self.buf = bytearray()
        while b"\r\n\r\n" not in self.buf:
            self.more()
        end = self.buf.index(b"\r\n\r\n") + 4
        self.head = bytes(self.buf[:end])
        del self.buf[:end]

    def more(self):
        got = self.sock.recv(1 << 18)
        if not got:
            raise EOFError
        self.buf += got

    def send(self, op, data):
        n = len(data)
        size = bytes([0x80 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n) if n < 65536 else b"\xff" + struct.pack(">Q", n)
        mask = b"\x11\x22\x33\x44"
        data = bytes(b ^ mask[i & 3] for i, b in enumerate(data))
        self.sock.sendall(bytes([0x80 | op]) + size + mask + data)

    def next(self):
        """(opcode, payload)"""
        while True:
            b = self.buf
            if len(b) >= 2:
                n, at = b[1] & 127, 2
                if n == 126 and len(b) >= 4:
                    n, at = struct.unpack(">H", b[2:4])[0], 4
                elif n == 127 and len(b) >= 10:
                    n, at = struct.unpack(">Q", b[2:10])[0], 10
                elif n > 125:
                    n = 1 << 60
                if len(b) >= at + n:
                    out = b[0] & 15, bytes(b[at:at + n])
                    del b[:at + n]
                    return out
            self.more()


class Control:
    def __init__(self, path):
        self.path, self.ws, self.n, self.events = path, WS(path, "/api/control", CONTROL), 0, []
        self.ws.send(1, b'{"type":"hello","api_revision":31,"client":{"kind":"cli","name":"rig","version":"1"}}')
        self.welcome = json.loads(self.ws.next()[1])

    def ask(self, method, payload=None):
        """the whole answer, errors included"""
        self.n += 1
        self.ws.send(1, json.dumps({"type": "request", "id": str(self.n), "method": method, "payload": payload or {}}).encode())
        while True:
            op, raw = self.ws.next()
            if op == 8:
                raise EOFError(raw)
            got = json.loads(raw)
            if got["type"] == "event":
                self.events.append(got["payload"])
            elif got["id"] == str(self.n):
                return got

    def call(self, method, payload=None):
        got = self.ask(method, payload)
        if "error" in got:
            raise RuntimeError(got["error"])
        return got["payload"]

    def places(self):
        """block label -> {session_id, block_id}, after attaching to every session"""
        out = {}
        for s in self.call("session.list")["sessions"]:
            for w in self.call("session.attach", {"session_id": s["session_id"]})["view"]["windows"]:
                for b in w["layers"][0]["blocks"]:
                    out[b["label"]] = {"session_id": s["session_id"], "block_id": b["block_id"]}
        return out

    def stream(self, at):
        ticket = self.call("data.connect", dict(at, data_ref_id="terminal", subprotocol=DATA))["ticket"]
        ws = WS(self.path, "/api/data", DATA)
        ws.send(2, b"\x01" + base64.urlsafe_b64decode(ticket + "=" * (-len(ticket) % 4)))
        op, raw = ws.next()
        if raw[:1] != b"\x81":
            raise RuntimeError(raw)
        ws.nonce = struct.unpack("<Q", raw[24:32])[0]
        return ws
