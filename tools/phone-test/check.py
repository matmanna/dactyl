#!/usr/bin/env -S python3 -I
"""a stand-in for the phone app: check.py <private key> [host] [port]"""
import base64
import json
import os
import struct
import subprocess
import sys
import tempfile
import threading
import time

# the command the phone app runs, as quoted in herdrdev/herdr-app issues 933 and herdr-core 725
LINE = ("sh -c 'p=$(command -v herdr-core) || p=$HOME/.local/bin/herdr-core; [ -x \"$p\" ] || "
        "{ echo \"herdr-core is not installed here\" >&2; exit 127; }; exec \"$p\" %s'")
key = sys.argv[1]
host = sys.argv[2] if len(sys.argv) > 2 else "127.0.0.1"
port = sys.argv[3] if len(sys.argv) > 3 else "22870"
temporary = tempfile.TemporaryDirectory()
scratch = temporary.name
failed = []


def ssh(*extra, command):
    return ["ssh", "-F", "/dev/null", "-i", key, "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none",
            "-o", "BatchMode=yes", "-o", f"UserKnownHostsFile={scratch}/known_hosts",
            "-o", "StrictHostKeyChecking=accept-new", "-p", port, *extra, f"guest@{host}", command]


def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + (f": {detail}" if detail else ""))
    if not ok:
        failed.append(name)


class Phone:
    def __init__(self):
        self.p = subprocess.Popen(ssh(command=LINE % "connect"), stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        self.p.stdin.write(b'{"jsonrpc":"2.0","id":0,"method":"hello","params":{"framed":true,"generation":1}}\n')
        line = self.p.stdout.readline()
        if not line:
            raise RuntimeError("no hello: " + self.p.stderr.read().decode().strip())
        self.hello = json.loads(line)["result"]
        self.n, self.replies, self.data, self.eof = 0, {}, {}, False
        threading.Thread(target=self._read, daemon=True).start()

    def _exact(self, n):
        got = b""
        while len(got) < n:
            chunk = self.p.stdout.read(n - len(got))
            if not chunk:
                raise EOFError
            got += chunk
        return got

    def _read(self):
        try:
            while True:
                channel, kind, n = struct.unpack("<IBI", self._exact(9))
                body = self._exact(n)
                if channel == 0 and kind == 0:
                    message = json.loads(body)
                    if "id" in message:
                        self.replies[message["id"]] = message
                elif kind == 0:
                    self.data[channel] = self.data.get(channel, b"") + body
                    self.frame(channel, 1, struct.pack("<I", len(body)))
        except (OSError, EOFError, ValueError):
            self.eof = True

    def frame(self, channel, kind, body):
        self.p.stdin.write(struct.pack("<IBI", channel, kind, len(body)) + body)

    def call(self, method, **params):
        self.n += 1
        ident = self.n
        self.frame(0, 0, json.dumps({"jsonrpc": "2.0", "id": ident, "method": method, "params": params}).encode())
        end = time.time() + 15
        while ident not in self.replies:
            if self.eof or time.time() > end:
                raise RuntimeError(f"{method}: no reply")
            time.sleep(0.01)
        message = self.replies.pop(ident)
        if "error" in message:
            raise RuntimeError(f"{method}: {message['error']['message']}")
        return message["result"]


def wait(test, seconds=40):
    end = time.time() + seconds
    while time.time() < end:
        value = test()
        if value:
            return value
        time.sleep(0.2)


version = subprocess.run(ssh(command=LINE % "--version"), capture_output=True, text=True)
check("version line", version.stdout.startswith("hc "), (version.stdout + version.stderr).strip())
phone = Phone()
check("hello", phone.hello["generation"] == 1, f"version {phone.hello['version']}, name {phone.hello['core']['name']}")
listing = phone.call("terminal.list")["terminals"]
ids = {t.get("name"): t["address"] for t in listing}
check("five agents", {"builder", "planner", "runner", "reporter", "helper"} <= set(ids), " ".join(sorted(ids)))


def status(name):
    return phone.call("terminal.get", terminal=ids[name]).get("status") or {}


spaces = phone.call("doc.get", name="herdr-app")["value"]["spaces"]
check("spaces", len(spaces) == 5, " ".join(s["name"] for s in spaces))
check("builder needs permission", wait(lambda: status("builder").get("kind") == "permission"), status("builder").get("msg"))
check("planner asks a question", wait(lambda: status("planner").get("kind") == "question"), status("planner").get("msg"))
check("reporter done", status("reporter").get("state") == "done")
check("runner reports", status("runner").get("state") in ("working", "done"), status("runner").get("state"))

phone.call("terminal.keys", terminal=ids["builder"], keys=["y", "enter"])
check("answer y", wait(lambda: status("builder").get("msg") == "build passed"), status("builder").get("msg"))
phone.call("terminal.keys", terminal=ids["planner"], keys=["2", "enter"])
check("answer question", wait(lambda: status("planner").get("msg") == "button is blue"), status("planner").get("msg"))

attached = phone.call("terminal.attach", terminal=ids["helper"], cols=48, rows=30)
channel = attached["channel"]
phone.frame(channel, 0, b"hello from the phone\r")
check("type", wait(lambda: b"you said: hello from the phone" in phone.data.get(channel, b""), 10))
phone.frame(channel, 3, struct.pack("<HH", 90, 24))
check("resize", wait(lambda: b"now 24 90" in phone.data.get(channel, b""), 10))
put = phone.call("terminal.put", terminal=ids["helper"], name="photo.png",
                 data=base64.b64encode(os.urandom(5000)).decode())
phone.call("terminal.send", terminal=ids["helper"], text=put["path"])
check("photo", wait(lambda: b"got a file, 5000 bytes" in phone.data.get(channel, b""), 10), put["path"])
long = phone.call("terminal.read", terminal=ids["reporter"], lines=400)["text"]
check("scrollback", "line 001" in long and "line 300" in long)

new = phone.call("terminal.run", keep=True)["address"]
phone.call("terminal.send", terminal=new, text="echo $((6*7)) $(id -un) $(uname -n)")
check("new terminal", wait(lambda: "42 guest sandbox" in phone.call("terminal.read", terminal=new, lines=20)["text"], 10))
phone.call("terminal.kill", terminal=new)

phone.p.kill()
phone.p.wait()
again = Phone()
check("reconnect", len(again.call("terminal.list")["terminals"]) >= 5)
again.p.kill()
print(f"{len(failed)} failed" if failed else "all passed")
sys.exit(1 if failed else 0)
