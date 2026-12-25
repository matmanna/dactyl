"""scratch cores for the checks and timings: the real dactyl-core and the blood one, each in its own folders"""
import json
import os
import re
import shutil
import signal
import socket
import struct
import subprocess
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BLOOD = os.path.join(HERE, "..", "bin", "dcb-core")
RUST = os.environ.get("DACTYL_CORE_BIN", os.path.expanduser("~/.local/bin/dactyl-core"))
DROP = re.compile(r"^(DC_|HC_|HERDR|DACTYL|CLAUDE|SSH_|DBUS_|INVOCATION_ID$|JOURNAL_STREAM$)|_API_KEY$|_TOKEN$")
DATA, CREDIT, CLOSE, RESIZE, FOCUS, FACTS, AUTOMATIC = range(7)


class Core:
    """starts one core on a scratch socket and ends it, with everything it started, on close"""

    def __init__(self, which, folder=None):
        self.which = which
        self.root = tempfile.mkdtemp(prefix="c", dir=folder or os.environ.get("TMPDIR"))
        env = {k: v for k, v in os.environ.items() if not DROP.search(k)}
        for name in ["HOME", "XDG_RUNTIME_DIR", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "HERDR_APP_HOME", "TMPDIR"]:
            env[name] = os.path.join(self.root, name[-6:].lower())
            os.mkdir(env[name], 0o700)
        bin_dir = os.path.join(self.root, "bin")
        os.mkdir(bin_dir)
        for name in ["systemctl", "systemd-run", "loginctl"]:
            with open(os.path.join(bin_dir, name), "w") as f:
                f.write("#!/bin/sh\nexit 1\n")
            os.chmod(os.path.join(bin_dir, name), 0o755)
        self.cwd = env["HOME"]
        self.path = os.path.join(self.root, "s.sock")
        env.update(PATH=bin_dir + ":" + env["PATH"], SHELL="/bin/sh", DC_SESSION="x", DC_SOCKET=self.path, PWD=self.cwd, LC_ALL="C.UTF-8")
        self.env = env
        argv = [BLOOD, self.path] if which == "blood" else [RUST, "serve"]
        self.log = open(os.path.join(self.root, "log"), "wb")
        self.child = subprocess.Popen(argv, env=env, cwd=self.cwd, stdin=subprocess.DEVNULL, stdout=self.log, stderr=self.log, start_new_session=True)
        end = time.time() + 15
        while True:
            try:
                self.plain().s.close()
                return
            except OSError:
                if time.time() > end or self.child.poll() is not None:
                    raise SystemExit(f"{which} core did not start: see {self.root}/log")
                time.sleep(0.0005)

    def plain(self):
        return Plain(self.path)

    def framed(self):
        return Framed(self.path)

    def pids(self):
        """the core, and for the rust one its holder. programs in terminals are not counted"""
        got = [self.child.pid]
        for h in self.plain().call("server.status")["result"]["holders"]:
            got.append(h["pid"])
        return got

    def close(self):
        try:
            c = self.plain()
            c.s.settimeout(10)
            c.call("server.stop")
        except (OSError, ValueError):
            pass
        try:
            self.child.wait(5)
        except subprocess.TimeoutExpired:
            self.child.send_signal(signal.SIGTERM)
            self.child.wait(5)
        self.log.close()
        shutil.rmtree(self.root, ignore_errors=True)


class Plain:
    def __init__(self, path):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.settimeout(60)
        self.s.connect(path)
        self.f = self.s.makefile("rb")
        self.n = 0

    def raw(self, line):
        self.s.sendall(line + b"\n")
        return self.f.readline()

    def call(self, method, **params):
        self.n += 1
        return json.loads(self.raw(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params}).encode()))


class Framed:
    def __init__(self, path):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.settimeout(60)
        self.s.connect(path)
        self.s.sendall(b'{"id":0,"method":"hello","params":{"framed":true}}\n')
        self.f = self.s.makefile("rb", buffering=1 << 18)
        self.f.readline()
        self.n = 0
        self.kept = []

    def send(self, channel, kind, payload=b""):
        self.s.sendall(struct.pack("<IBI", channel, kind, len(payload)) + payload)

    def read(self):
        head = self.f.read(9)
        if len(head) < 9:
            return None
        channel, kind, n = struct.unpack("<IBI", head)
        return channel, kind, self.f.read(n)

    def next(self):
        return self.kept.pop(0) if self.kept else self.read()

    def call(self, method, **params):
        self.n += 1
        self.send(0, DATA, json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params}).encode())
        while True:
            channel, kind, payload = self.read()
            if channel == 0 and kind == DATA:
                return json.loads(payload)
            self.kept.append((channel, kind, payload))

    def stream(self, channel, until=None, quiet=None):
        """bytes of one channel, giving credit, up to `until`, its close, or a pause of `quiet` seconds"""
        got = bytearray()
        while True:
            if quiet and not self.kept:
                self.s.settimeout(quiet)
            try:
                frame = self.next()
            except TimeoutError:
                self.f = self.s.makefile("rb", buffering=1 << 18)
                self.s.settimeout(60)
                return bytes(got), None
            self.s.settimeout(60)
            if frame is None:
                return bytes(got), None
            ch, kind, payload = frame
            if ch != channel:
                continue
            if kind == CLOSE:
                return bytes(got), payload
            if kind == DATA:
                got += payload
                self.send(channel, CREDIT, struct.pack("<I", len(payload)))
                if until and until in got[-len(payload) - len(until):]:
                    return bytes(got), None
