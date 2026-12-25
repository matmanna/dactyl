"""a throwaway dactyl-core in a temporary folder, for parity.py and bench.py"""
import json
import os
import shutil
import socket
import subprocess
import tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
PY = os.path.realpath(os.environ.get("DACTYL_CLI") or os.path.join(HERE, "..", "..", "..", "compat", "rex-cli", "dactyl"))
BLOOD = os.path.join(os.path.dirname(HERE), "bin", "dactyl-blood")


class Lab:
    def __init__(self):
        core = os.path.realpath(shutil.which("dactyl-core") or shutil.which("dcore"))
        self.dir = tempfile.mkdtemp(prefix="bc-")
        for name in ("home", "config", "state", "data", "cache", "bin", "app", "work", "tmp"):
            os.makedirs(f"{self.dir}/{name}")
        os.makedirs(self.dir + "/r", 0o700)
        self.script("systemctl", "exit 0")
        for name in ("dactyl-core", "dcore"):
            os.symlink(core, f"{self.dir}/bin/{name}")
        self.env = {
            "HOME": self.dir + "/home", "PATH": self.dir + "/bin:/usr/bin:/bin", "TERM": "xterm-256color", "SHELL": "/bin/sh",
            "LANG": "C.UTF-8", "XDG_CONFIG_HOME": self.dir + "/config", "XDG_STATE_HOME": self.dir + "/state",
            "XDG_DATA_HOME": self.dir + "/data", "XDG_CACHE_HOME": self.dir + "/cache", "XDG_RUNTIME_DIR": self.dir + "/r",
            "TMPDIR": self.dir + "/tmp", "DC_SESSION": "bc", "HERDR_APP_HOME": self.dir + "/app", "REX_HERDR_APP": self.dir + "/bin/none",
            "PS1": "$ ",
        }
        self.sock = self.dir + "/r/dactyl-core/bc.sock"
        self.core = os.path.join(self.dir, "bin", "dcore")
        self.pid = json.loads(self.run([self.core, "server", "start", "--json"])[1])["pid"]

    def script(self, name, body):
        path = f"{self.dir}/bin/{name}"
        with open(path, "w") as f:
            f.write("#!/bin/sh\n" + body + "\n")
        os.chmod(path, 0o755)
        return path

    def run(self, argv, env=None, stdin=b"", timeout=60):
        full = {k: v for k, v in {**self.env, **(env or {})}.items() if v is not None}
        done = subprocess.run(argv, env=full, input=stdin, capture_output=True, cwd=self.dir + "/work", timeout=timeout)
        return done.returncode, done.stdout.decode(), done.stderr.decode()

    def py(self, *argv, **more):
        code, out, err = self.run([PY, *argv], **more)
        if code:
            raise SystemExit(f"{argv}: {code} {err}")
        return out

    def new(self, *argv):
        return json.loads(self.py(*argv[:1], "--json", *argv[1:]))

    def call(self, method, params):
        with socket.socket(socket.AF_UNIX) as s:
            s.connect(self.sock)
            s.sendall(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode() + b"\n")
            reply = json.loads(s.makefile().readline())
        if "error" in reply:
            raise SystemExit(f"{method}: {reply['error']}")
        return reply["result"]

    def start(self, script, space="made", tab=None, label=None):
        """a terminal in a session, without the cost of a command line. returns block:ID"""
        labels = {"herdr.space": space, "herdr.tab": tab or space, "rex.session": space, "rex.keep_open": "1"}
        if label:
            labels["rex.label"] = label
        made = self.call("terminal.run", {"argv": ["sh", "-c", script], "cwd": "/", "no_parent": True, "labels": labels})
        return "block:" + made["address"]

    def close(self):
        self.run([self.core, "server", "stop"])
        try:
            os.kill(self.pid, 15)
        except OSError:
            pass
        shutil.rmtree(self.dir, ignore_errors=True)
