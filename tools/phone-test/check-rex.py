#!/usr/bin/env -S python3 -I
"""brings the kit up on 127.0.0.1 three ways and checks the rex bridge and what ssh forwarding can reach

  check-rex.py [port]     REX=path for the rex command line, which is skipped when absent
"""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True
KIT = Path(__file__).resolve().parent
CLIENT = KIT.parents[1] / "compat/rex-bridge/dactyl-rex"
REX = os.environ.get("REX") or os.path.expanduser("~/.local/opt/rex/1.0.1/rex")
PORT = sys.argv[1] if len(sys.argv) > 1 else "22873"
# typed into a terminal below, and must not turn up in the log
MARKER = "zebra-marker-typed"

passed, failed = 0, []


def check(name, ok, detail=""):
    global passed
    if ok:
        passed += 1
    else:
        failed.append(name)
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok or not detail else f": {str(detail)[-500:]}"))


def kit(*argv):
    return subprocess.run([str(KIT / "phone-test"), *argv], capture_output=True, text=True, timeout=120)


if kit("status").stdout.strip() != "down":
    sys.exit("check-rex: the kit is already up; run phone-test down first")

(Path.home() / ".cache").mkdir(exist_ok=True)
scratch = Path(tempfile.mkdtemp(prefix="pt", dir=Path.home() / ".cache"))
key = scratch / "key"
subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "check", "-f", str(key)], check=True)
OPTIONS = ["-F", "/dev/null", "-i", str(key), "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none",
           "-o", "BatchMode=yes", "-o", f"UserKnownHostsFile={scratch}/known_hosts",
           "-o", "StrictHostKeyChecking=accept-new"]
(scratch / "bin").mkdir()
(scratch / "bin/ssh").write_text("#!/bin/sh\nexec /usr/bin/ssh %s \"$@\"\n" % " ".join(OPTIONS))
(scratch / "bin/ssh").chmod(0o755)
# for the clients below, which run ssh by name
os.environ["PATH"] = f"{scratch}/bin:{os.environ['PATH']}"
SERVER = f"ssh://guest@127.0.0.1:{PORT}"


def ssh(*extra, command=None, stdin=None):
    argv = ["/usr/bin/ssh", *OPTIONS, "-p", PORT, *extra, "guest@127.0.0.1"]
    if command:
        argv.append(command)
    return subprocess.run(argv, capture_output=True, text=True, timeout=30, input=stdin or "")


def up(*extra):
    (scratch / "known_hosts").unlink(missing_ok=True)
    got = kit("up", f"{key}.pub", "--port", PORT, "--minutes", "10", *extra)
    if got.returncode:
        sys.exit(f"check-rex: up failed: {got.stderr}")
    return got.stdout


def down():
    kit("down")
    log = Path.home() / ".cache/phone-test/last.log"
    return log.read_text(errors="replace") if log.exists() else ""


class Forward:
    """ssh -N with one forward, for as long as the block runs"""

    def __init__(self, flag, spec):
        self.argv = ["/usr/bin/ssh", *OPTIONS, "-p", PORT, "-N", "-o", "ExitOnForwardFailure=yes", flag, spec,
                     "guest@127.0.0.1"]

    def __enter__(self):
        self.p = subprocess.Popen(self.argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.PIPE, text=True)
        time.sleep(1.5)
        return self

    def __exit__(self, *a):
        self.p.kill()
        self.said = self.p.communicate()[1]


def answers(path):
    """what comes back when a forwarded local socket is asked for the bridge's status"""
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(5)
    try:
        s.connect(path)
        s.sendall(b"GET /dactyl/status HTTP/1.1\r\n\r\n")
        return s.recv(4096)
    except OSError:
        return b""
    finally:
        s.close()


def forward_unix(remote):
    local = f"{scratch}/f.sock"
    Path(local).unlink(missing_ok=True)
    with Forward("-L", f"{local}:{remote}") as f:
        got = answers(local)
    return got, f.said


class Listener:
    """something on this computer that must never be reached from the sandbox"""

    def __init__(self, family, address):
        self.hits = 0
        self.sock = socket.socket(family)
        self.sock.bind(address)
        self.sock.listen(8)
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            self.hits += 1
            conn.close()


def host_addresses():
    """this computer's own addresses and its router, to name as targets"""
    found = []
    for argv, pick in ((["ip", "-j", "addr"], lambda d: [a["local"] for i in d for a in i.get("addr_info", [])]),
                       (["ip", "-j", "route"], lambda d: [r["gateway"] for r in d if r.get("gateway")])):
        if shutil.which("ip"):
            found += pick(json.loads(subprocess.run(argv, capture_output=True, text=True).stdout or "[]"))
    return sorted({a for a in found if not a.startswith(("127.", "fe80")) and a != "::1"})


GUEST_SOCKET = "/home/guest/.local/state/rex/run/server.sock"

try:
    print("# plain up")
    up()
    got, said = forward_unix(GUEST_SOCKET)
    check("unix forwarding is refused", not got, said)
    got = ssh("-W", "127.0.0.1:22")
    check("tcp forwarding is refused", got.returncode and "prohibited" in got.stderr, got.stderr)
    check("no rex", ssh(command="command -v rex").returncode != 0)
    check("commands are not recorded", "client ran:" not in down())

    print("# --rex")
    out = up("--rex")
    check("status names the address", SERVER in out and "refused" in out, out)
    got = ssh(command="rex server status --json")
    check("rex server status", got.returncode == 0 and '"endpoint"' in got.stdout, got.stderr)
    got = subprocess.run([sys.executable, "-B", str(CLIENT), "ls", "-S", SERVER], capture_output=True, text=True,
                         timeout=60)
    check("list over dial-stdio", got.returncode == 0 and "lantern-api" in got.stdout, got.stdout + got.stderr)
    loader = importlib.machinery.SourceFileLoader("dactyl_rex", str(CLIENT))
    client = importlib.util.module_from_spec(importlib.util.spec_from_loader("dactyl_rex", loader))
    loader.exec_module(client)
    ctl = client.Control(SERVER, "rex")
    views = client.survey(ctl)
    target = next(v for v in views if v["label"] == "orbit-docs")
    try:
        ctl.call("session.destroy", {"session_id": target["session_id"]})
        said = ""
    except client.Fail as e:
        said = str(e)
    check("destroying a session is refused", "(refused)" in said, said)
    check("and it is still there", len(ctl.call("session.list")["sessions"]) == 5)
    helper = next(b for _, _, b in client.blocks_of(target))
    got = ctl.call("com.superlogical.terminal.size", {"session_id": target["session_id"], "block_id": helper["block_id"]})
    check("the terminals are phone sized", (got["columns"], got["rows"]) == (60, 36), got)
    ctl.call("com.superlogical.terminal.write", {"session_id": target["session_id"], "block_id": helper["block_id"],
                                                 "args": {"data": MARKER + "\r"}})
    if os.access(REX, os.X_OK):
        home = scratch / "rexhome"
        home.mkdir()

        def rex(*argv):
            env = {"HOME": str(home), "PATH": f"{scratch}/bin:/usr/bin", "REX_AUTOSTART": "0"}
            return subprocess.run([REX, "-S", SERVER, *argv], env=env, capture_output=True, text=True, timeout=60)

        got = rex("ls")
        check("rex ls", got.returncode == 0 and "orbit-docs" in got.stdout, got.stderr)
        rex("send", "-b", "helper", MARKER)
        rex("send-key", "-b", "helper", "enter")
        time.sleep(2)
        got = rex("capture", "-b", "helper")
        check("rex capture shows what rex typed", f"you said: {MARKER}" in got.stdout, got.stdout + got.stderr)
    else:
        print("skip: no rex at " + REX)
    got, said = forward_unix(GUEST_SOCKET)
    check("unix forwarding is still refused", not got, said)
    got = ssh("-W", "127.0.0.1:22")
    check("tcp forwarding is still refused", got.returncode and "prohibited" in got.stderr, got.stderr)
    log = down()
    for name, text in (("the command rex's clients run", "client ran: rex server status --json"),
                       ("the relay command", "__internal dial-stdio"), ("who connected", " connected: cli"),
                       ("methods used", "session.list ok"), ("methods refused", "session.destroy refused refused")):
        check("last.log has " + name, text in log, log)
    check("last.log has nothing that was typed", MARKER not in log, [l for l in log.splitlines() if MARKER in l])

    print("# --rex --heeler")
    out = up("--rex", "--heeler")
    check("status says forwarding is on", "for heeler" in out, out)
    got, said = forward_unix(GUEST_SOCKET)
    check("the bridge answers through a forwarded socket", b"rex_version" in got, said)
    local = f"{scratch}/f.sock"
    os.unlink(local)
    with Forward("-L", f"{local}:{GUEST_SOCKET}"):
        client.REVISION = 24
        ctl = client.Control("unix://" + local, "rex")
        check("a revision 24 client lists sessions", len(ctl.call("session.list")["sessions"]) == 5)

    print("# what forwarding reaches")
    inside = ssh(command="tail -n +3 /proc/net/dev | cut -d: -f1; echo --; tail -n +2 /proc/net/route; echo --; "
                         "grep -h ^Uid /proc/[0-9]*/status | sort -u").stdout
    interfaces, routes, users = inside.split("--\n")
    check("the only interface is loopback", interfaces.split() == ["lo"], inside)
    check("there are no routes", not routes.strip(), inside)
    check("every process is the guest user", users.split() == ["Uid:", "1000", "1000", "1000", "1000"], inside)
    here = Listener(socket.AF_INET, ("127.0.0.1", 0))
    port = here.sock.getsockname()[1]
    probe = socket.create_connection(("127.0.0.1", port), timeout=5)
    probe.close()
    time.sleep(0.2)
    control = here.hits
    targets = [("127.0.0.1", port), ("localhost", port), ("::1", port), ("1.1.1.1", 443), ("192.0.2.1", 80),
               ("10.0.0.1", 80), ("169.254.169.254", 80)] + [(a, 22) for a in host_addresses()]
    reached = {}
    for host, target_port in targets:
        got = ssh("-W", f"[{host}]:{target_port}")
        if got.returncode == 0 or "connect failed" not in got.stderr:
            reached[f"{host}:{target_port}"] = got.stderr.strip()
    check(f"tcp fails to all {len(targets)} targets (loopback, this computer, its router, lan and internet)",
          not reached, reached)
    check("nothing on this computer was connected to", control == 1 and here.hits == 1, here.hits)
    for label, spec in (("tcp", "127.0.0.1:22999:127.0.0.1:22"), ("a unix socket", f"/tmp/back.sock:{scratch}/x")):
        with Forward("-R", spec) as f:
            time.sleep(0.5)
        check(f"remote forwarding of {label} is refused", "forwarding failed" in f.said, f.said)
    outside = Listener(socket.AF_UNIX, f"{scratch}/host.sock")
    for label, path in (("a socket of this computer", f"{scratch}/host.sock"),
                        ("this computer's session bus", f"/run/user/{os.getuid()}/bus")):
        got, said = forward_unix(path)
        check(f"{label} is not reachable", not got and "open failed" in said, said)
    check("that socket saw nothing", outside.hits == 0, outside.hits)
    # a socket the guest owns but has closed to itself: forwarding obeys the same permissions as its shell
    ssh(command="python3 -c 'import os, socket; s = socket.socket(socket.AF_UNIX); "
                "s.bind(\"/home/guest/shut.sock\"); s.listen(1); os.chmod(\"/home/guest/shut.sock\", 0)'")
    got, said = forward_unix("/home/guest/shut.sock")
    check("a socket the guest may not open stays shut", not got and "open failed" in said, said)
    reasons = [line.rsplit("failed: ", 1)[1].strip() for line in down().splitlines()
               if line.startswith("connect to ") and not line.startswith("connect to /") and "failed: " in line]
    check("sshd says each tcp target has no route", len(reasons) >= len(targets) and all(
        r in ("Network is unreachable", "Cannot assign requested address") for r in reasons), reasons)
finally:
    kit("down")
    shutil.rmtree(scratch, ignore_errors=True)

print(f"{passed} passed, {len(failed)} failed")
sys.exit(1 if failed else 0)
