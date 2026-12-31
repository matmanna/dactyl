#!/usr/bin/env python3
"""`rex forward` to another machine, against a stand-in ssh and then a real sshd of its own on 127.0.0.1

needs no dactyl-core. nothing here reads ~/.ssh: the real ssh gets a config and keys from the scratch folder with -F
"""
import fcntl
import getpass
import http.server
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.realpath(__file__))
REX = os.path.join(HERE, "rex")
sys.path[:0] = [HERE, os.path.join(HERE, "..", "rex-lua")]
import sshforward

failed = 0


def check(name, ok, got=None):
    global failed
    failed += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok or got is None else "  got %r" % (got,)), flush=True)


def until(test, limit=15):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        got = test()
        if got:
            return got
        time.sleep(0.1)
    return test()


def free():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"hello")

    def log_message(self, *_):
        pass


def page(port, host="127.0.0.1"):
    try:
        return urllib.request.build_opener(urllib.request.ProxyHandler({})).open("http://%s:%s/" % (host, port), timeout=3).read()
    except OSError:
        return None


def alive(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    out = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(out) and not out.startswith("Z")


FAKE = r'''#!%(python)s -I
import json, os, re, socket, sys, threading, time
D = %(folder)r
at = lambda name: os.path.join(D, name)
with open(at("runs"), "a") as f:
    f.write(json.dumps({"pid": os.getpid(), "at": time.time(), "argv": sys.argv}) + "\n")
def say(text): sys.stderr.write(text + "\r\n"); sys.stderr.flush()
def die(*lines): [say(x) for x in lines]; os._exit(255)
say("debug1: OpenSSH_9.9p1, OpenSSL 3.4.0")
if os.path.exists(at("strange")): die("@@@@@@@@@@@@", "@    WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!     @", "Host key verification failed.")
if os.path.exists(at("locked")): die("me@box: Permission denied (publickey,password).")
if os.path.exists(at("off")): die("ssh: connect to host box port 22: Connection refused")
a = sys.argv[1:]
flag = "-L" if "-L" in a else "-R"
bind, port, host, to = (x.strip("[]") for x in re.match(r"(.*?):(\d+):(.*):(\d+)$", a[a.index(flag) + 1]).groups())
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
try: s.bind((bind, int(port)))
except OSError:
    if flag == "-R": say("debug1: remote forward failure for: listen %%s:%%s, connect %%s:%%s" %% (bind, port, host, to)); say("Warning: remote port forwarding failed for listen port " + port)
    else: say("debug1: Local connections to %%s:%%s forwarded" %% (bind, port)); say("bind [%%s]:%%s: Address already in use" %% (bind, port)); say("channel_setup_fwd_listener_tcpip: cannot listen to port: " + port)
    time.sleep(60)
s.listen(8)
say("Welcome to box")
say("debug1: Entering interactive session.")
if flag == "-R":
    time.sleep(0.2)
    say("debug1: remote forward success for: listen %%s:%%s, connect %%s:%%s" %% (bind, port, host, to))
    if port == "0": say("Allocated port %%d for remote forward to %%s:%%s" %% (s.getsockname()[1], host, to))
def pump(x, y):
    try:
        while (d := x.recv(65536)): y.sendall(d)
        y.shutdown(socket.SHUT_WR)
    except OSError: pass
def serve():
    while True:
        c, _ = s.accept()
        try: o = socket.create_connection((host, int(to)))
        except OSError: c.close(); continue
        for p in ((c, o), (o, c)): threading.Thread(target=pump, args=p, daemon=True).start()
threading.Thread(target=serve, daemon=True).start()
while not os.path.exists(at("off")): time.sleep(0.05)
die("client_loop: send disconnect: Broken pipe")
'''


class Fake:
    name = "stand-in"
    target = "me@box"

    def __init__(self, folder):
        self.folder = folder
        self.put("ssh", FAKE % {"python": sys.executable, "folder": folder})

    def put(self, name, text):
        path = os.path.join(self.folder, "bin", name)
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, 0o755)

    def flag(self, name, on):
        path = os.path.join(self.folder, name)
        if on:
            open(path, "w").close()
        elif os.path.exists(path):
            os.unlink(path)

    def drop(self):
        self.flag("off", True)
        time.sleep(0.3)

    def back(self):
        self.flag("off", False)

    def strange(self, on):
        self.flag("strange", on)

    def close(self):
        pass


class Real(Fake):
    name = "sshd"

    def __init__(self, folder):
        self.folder, self.port, self.sshd = folder, free(), None
        self.target = "127.0.0.1:%d" % self.port
        at = lambda name: os.path.join(folder, name)
        for key in ("hostkey", "otherkey", "id"):
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", at(key)], check=True, stdin=subprocess.DEVNULL)
        shutil.copy(at("id.pub"), at("authorized"))
        with open(at("ssh_config"), "w") as f:
            f.write("Host *\n  User %s\n  IdentityFile %s\n  IdentitiesOnly yes\n  IdentityAgent none\n  UserKnownHostsFile %s\n  GlobalKnownHostsFile none\n" % (
                getpass.getuser(), at("id"), at("known")))
        self.strange(False)
        self.put("ssh", '#!/bin/sh\necho "{\\"pid\\": $$}" >>"%s"\nexec "%s" -F "%s" "$@"\n' % (at("runs"), shutil.which("ssh"), at("ssh_config")))
        self.back()

    def strange(self, on):
        with open(os.path.join(self.folder, "otherkey.pub" if on else "hostkey.pub")) as f:
            key = " ".join(f.read().split()[:2])
        with open(os.path.join(self.folder, "known"), "w") as f:
            f.write("[127.0.0.1]:%d %s\n" % (self.port, key))

    def back(self):
        at = lambda name: os.path.join(self.folder, name)
        with open(at("sshd_config"), "w") as f:
            f.write("Port %d\nListenAddress 127.0.0.1\nHostKey %s\nAuthorizedKeysFile %s\nPidFile none\nUsePAM no\nStrictModes no\n"
                    "PermitUserRC no\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n" % (self.port, at("hostkey"), at("authorized")))
        self.sshd = subprocess.Popen([SSHD, "-D", "-f", at("sshd_config"), "-E", at("sshd.log")])

        def answers():
            try:
                socket.create_connection(("127.0.0.1", self.port), 1).close()
                return True
            except OSError:
                return self.sshd.poll() is not None
        until(answers)
        if self.sshd.poll() is not None:
            raise OSError("sshd did not start")

    def drop(self):
        if self.sshd:
            rows = [line.split() for line in subprocess.run(["ps", "-A", "-o", "pid=,ppid="], capture_output=True, text=True).stdout.splitlines()]
            family = [self.sshd.pid]
            for parent in family:
                family += [int(pid) for pid, up in rows if int(up) == parent]
            for pid in family:
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass
            self.sshd.wait()
            self.sshd = None

    close = drop


SSHD = shutil.which("sshd") or next((p for p in ("/usr/sbin/sshd",) if os.path.exists(p)), None)


class Run:
    def __init__(self, folder):
        self.folder = folder
        self.env = {"HOME": os.path.join(folder, "home"), "XDG_STATE_HOME": os.path.join(folder, "state"),
                    "XDG_RUNTIME_DIR": os.path.join(folder, "run"), "DC_SESSION": "forward-test", "LC_ALL": "C.UTF-8",
                    "PATH": os.path.join(folder, "bin") + ":" + os.environ["PATH"], "REX_OPENER": "true"}
        self.started = []

    def rex(self, *args):
        return subprocess.run([sys.executable, REX, *args], env=self.env, capture_output=True, text=True, timeout=60)

    def start(self, *args):
        log = open(os.path.join(self.folder, "log%d" % len(self.started)), "w+")
        p = subprocess.Popen([sys.executable, REX, *args], env=self.env, stdout=log, stderr=log, stdin=subprocess.DEVNULL)
        p.said = lambda: open(log.name).read()
        self.started.append(p)
        return p

    def list(self):
        return json.loads(self.rex("forward", "ls", "--json").stdout)["forwards"]

    def state(self, wanted, n=1):
        return until(lambda: (lambda f: f if len(f) == n and all(x["state"] == wanted for x in f) else None)(self.list()), 25)

    def runs(self):
        try:
            with open(os.path.join(self.folder, "runs")) as f:
                return [json.loads(line) for line in f]
        except OSError:
            return []

    def left(self):
        return [r["pid"] for r in self.runs() if alive(r["pid"])]

    def none_left(self):
        return until(lambda: not self.left(), 6)


def cases(far, run, web):
    name = lambda text: "%s: %s" % (far.name, text)
    on = ("-S", "ssh://" + far.target)

    port = free()
    p = run.start(*on, "forward", "new", "-L", "%d:localhost:%d" % (port, web))
    f = run.state("active")
    check(name("-L is active"), bool(f) and f[0]["direction"] == "client -> server" and f[0]["listen"] == "127.0.0.1:%d" % port, f or p.said())
    check(name("-L carries tcp"), page(port) == b"hello")
    check(name("-L listens on 127.0.0.1 only"), page(port, "127.0.0.2") is None)
    check(name("it says nothing while it works"), p.said() == "", p.said())
    r = run.rex(*on, "forward", "new", "-L", "%d:localhost:%d" % (port, web))
    check(name("a port in use here"), r.returncode == 1 and r.stderr == "rex: cannot listen on 127.0.0.1:%d: Address already in use\n" % port, r.stderr)
    r = run.rex(*on, "forward", "new", "-R", "%d:localhost:%d" % (port, web))
    check(name("a port in use there"), r.returncode == 1 and "did not open port %d: it is in use there" % port in r.stderr and r.stderr.count("\n") == 1, r.stderr)
    p.send_signal(signal.SIGTERM)
    p.send_signal(signal.SIGTERM)
    check(name("a stopped one exits 130"), p.wait(10) == 130)
    check(name("and leaves no ssh and no entry"), run.none_left() and run.list() == [], run.left())

    port = free()
    p = run.start(*on, "forward", "new", "-R", "%d:localhost:%d" % (port, web))
    f = run.state("active")
    check(name("-R is active"), bool(f) and f[0]["direction"] == "server -> client", f or p.said())
    check(name("-R carries tcp"), page(port) == b"hello")
    check(name("-R listens on 127.0.0.1 only"), page(port, "127.0.0.2") is None)
    run.rex("forward", "close", "--all")
    check(name("closed from elsewhere, it ends"), p.wait(10) == 0 and run.none_left(), p.returncode)

    p = run.start(*on, "forward", "share", str(web))
    at = until(lambda: p.said().strip())
    check(name("share prints the port it was given there"), at.startswith("127.0.0.1:") and page(at.split(":")[1]) == b"hello", at)
    far.drop()
    f = run.state("away")
    check(name("after a drop it is trying again"), bool(f) and bool(f[0]["error"]) and f[0]["retry_ms"] > 0, f)
    check(name("it says so once"), p.said().count("trying again") == 1, p.said())
    check(name("ls says why"), "is trying again: " in run.rex("forward", "ls").stderr)
    far.back()
    check(name("it comes back"), bool(run.state("active")) and page(at.split(":")[1]) == b"hello", p.said())
    check(name("on the same port, and says so"), run.list()[0]["listen"] == at and "is back" in p.said(), p.said())

    far.drop()
    run.state("away")
    run.rex("forward", "close", "--all")
    check(name("stopped while trying"), p.wait(10) == 0 and run.none_left())
    tries = len(run.runs())
    far.back()
    time.sleep(3)
    check(name("a stopped one never comes back"), len(run.runs()) == tries and run.list() == [] and page(at.split(":")[1]) is None)

    p = run.start(*on, "forward", "new", "-L", "%d:localhost:%d" % (free(), web))
    run.state("active")
    far.strange(True)
    far.drop()
    far.back()
    check(name("a refused host key ends it"), p.wait(20) == 1 and "Host key verification failed" in p.said() and run.list() == [], p.said())
    r = run.rex(*on, "forward", "new", "-L", "%d:localhost:%d" % (free(), web))
    check(name("and is said on the first try, in one line"), r.returncode == 4 and "Host key verification failed" in r.stderr and r.stderr.count("\n") == 1, r.stderr)

    r = run.rex(*on, "forward", "new", "--detach", "-L", "%d:localhost:%d" % (free(), web))
    check(name("--detach says why it could not start"), r.returncode == 4 and "Host key verification failed" in r.stderr, r.stderr)
    far.strange(False)
    port, there = free(), free()
    r = run.rex(*on, "forward", "new", "--detach", "--json", "-L", "%d:localhost:%d" % (port, web), "-R", "%d:localhost:%d" % (there, web))
    made = json.loads(r.stdout or '{"forwards": []}')["forwards"]
    check(name("--detach returns once both are open"), len(made) == 2 and page(port) == page(there) == b"hello", r.stderr)
    far.strange(True)
    far.drop()
    far.back()
    f = run.state("failed", 2)
    check(name("a detached one that failed stays listed with its reason"), bool(f) and "Host key" in f[0]["error"], f or run.list())
    far.strange(False)
    run.rex("forward", "close", "--orphaned")
    check(name("until it is closed"), run.list() == [] and run.none_left())

    port = free()
    p = run.start(*on, "forward", "new", "-L", "%d:localhost:%d" % (port, web))
    run.state("active")
    p.kill()
    p.wait()
    check(name("a killed rex leaves an orphan"), [x["state"] for x in run.list()] == ["orphaned"])
    p = run.start(*on, "forward", "new", "-L", "%d:localhost:%d" % (port, web))
    check(name("the same forward takes its place"), bool(until(lambda: len(run.left()) == 1 and run.state("active"))) and page(port) == b"hello", p.said())
    p.kill()
    p.wait()
    run.rex("forward", "close", "--orphaned")
    check(name("closing an orphan ends its ssh"), run.none_left() and run.list() == [], run.left())


def refusals(run, web):
    before = len(run.runs())
    for target in ("-oProxyCommand=touch pwned", "me@-oProxyCommand=x", "-l@box", "bo x", "box:0", "@box"):
        r = run.rex("-S", "ssh://" + target, "forward", "new", "-L", "0:localhost:%d" % web)
        check("refused: %s" % target, r.returncode == 2 and "is not an ssh address" in r.stderr, r.stderr)
    for spec in ("0:-oX=y:80", "0:$(id):80", "-1:localhost:80", "0:localhost:70000", "0:/a%h/b"):
        r = run.rex("-S", "ssh://me@box", "forward", "new", "-L=" + spec)
        check("refused: %s" % spec, r.returncode == 2, r.stderr)
    r = run.rex("-S", "ssh://me@box", "forward", "new", "-R", "~/a.sock:localhost:80")
    check("a path there has to be whole", r.returncode == 2 and "full path" in r.stderr, r.stderr)
    check("none of them started ssh", len(run.runs()) == before)


def arguments():
    box = {"label": "box", "target": "me@box:2222"}
    here, there = {"host": "127.0.0.1", "port": 80}, {"host": "localhost", "port": 81}
    argv = sshforward.command(box, sshforward.THERE_TO_HERE, here, there)
    check("the port goes in as -p, and the host after --", argv[-6:] == ["-L", "127.0.0.1:80:localhost:81", "-p", "2222", "--", "me@box"], argv)
    check("the host key check is ssh's own", not any("HostKey" in a or "KnownHosts" in a for a in argv))
    check("nothing is typed for the person", "BatchMode=yes" in argv)
    check("ipv6", sshforward.command({"label": "b", "target": "me@[::1]:22"}, sshforward.HERE_TO_THERE, here, {"host": "::1", "port": 1})[-5:]
          == ["127.0.0.1:80:[::1]:1", "-p", "22", "--", "me@::1"])
    net = {"label": "pi", "name": "pi", "network": True, "dcore": "dcore"}
    check("a network machine goes through dcore", sshforward.command(net, sshforward.THERE_TO_HERE, here, there) == ["dcore", "forward", "pi", "80:81"])
    for direction, listen in ((sshforward.HERE_TO_THERE, here), (sshforward.THERE_TO_HERE, {"host": "0.0.0.0", "port": 80})):
        try:
            sshforward.command(net, direction, listen, there)
            check("and only opens its ports here", False)
        except sshforward.Refused:
            check("and only opens its ports here", True)
    lines = ["debug1: x", "bind [127.0.0.1]:80: Address already in use", "channel_setup_fwd_listener_tcpip: cannot listen to port: 80",
             "Could not request local forwarding.", "debug1: y"]
    check("the line that says why", sshforward.reason(lines, box) == "bind [127.0.0.1]:80: Address already in use")
    check("control characters are taken out", sshforward.reason(["a\x1b[2Jb"], box) == "a [2Jb")


def only_fake(far, run, web):
    port = free()
    p = run.start("-S", "ssh://me@box", "forward", "new", "-L", "%d:localhost:%d" % (port, web))
    run.state("active")
    n = len(run.runs())
    far.drop()
    until(lambda: len(run.runs()) >= n + 3, 20)
    at = [r["at"] for r in run.runs()[n:]]
    check("the pauses grow", len(at) == 3 and at[2] - at[1] > at[1] - at[0] + 0.7, at)
    far.flag("locked", True)
    check("a password ends it", p.wait(20) == 1 and "it needs a key or an agent" in p.said(), p.said())
    far.flag("locked", False)
    far.back()
    port, (r, w) = free(), os.pipe()
    p = subprocess.Popen([sys.executable, REX, "-S", "ssh://me@box", "forward", "new", "-L", "%d:localhost:%d" % (port, web)],
                         env=run.env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=w)
    p.said = str
    run.started.append(p)
    os.close(w)
    run.state("active")
    os.close(r)
    far.drop()
    away = run.state("away")
    far.back()
    check("it comes back when nobody reads what it says", bool(away and run.state("active")) and page(port) == b"hello", p.poll())
    p.terminate()
    p.wait(10)
    r = run.rex("-S", "ssh://me@[::1]:22", "forward", "share", "--detach", "-b", "*", str(web))
    check("share names a machine by its ipv6 address", r.stdout.startswith("[::1]:"), r)
    r = run.rex("-S", "ssh://me@box", "forward", "open", "--detach", "--url-only", "http://[::1]:%d/x" % web)
    check("open takes an ipv6 address", r.returncode == 0 and "[::1]:%d" % web in [f["connect"] for f in run.list()], r)
    run.rex("forward", "close", "--all")
    for args, words in ((["share", str(web), "-b", "*"], "every network interface of box"),
                        (["open", str(web), "-b", "*", "--url-only"], "listens on every network interface, not only this computer")):
        p = run.start("-S", "ssh://me@box", "forward", *args)
        check("a wide address is said: " + args[0], bool(until(lambda: words in p.said())), p.said())
        f = run.state("active")
        check("and listed: " + args[0], bool(f) and f[0]["listen"].startswith("0.0.0.0:"), f)
        p.terminate()
        p.wait(10)


def here(run, web):
    """forwards on this computer only, and closing in general"""
    for name, on in (("here", ()), ("to a machine", ("-S", "ssh://me@box"))):
        port, bad = free(), []
        for _ in range(5):
            r = run.rex(*on, "forward", "new", "--detach", "-L", "%d:localhost:%d" % (port, web))
            bad += [r.stderr] if r.returncode else []
            run.rex("forward", "close", "--all")
        check("the port is free once close returns: " + name, not bad, bad)
    lock, port = os.path.join(run.folder, "lock"), free()
    with open(lock, "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        subprocess.run([sys.executable, REX, "-S", "ssh://me@box", "forward", "new", "--detach", "-L", "%d:localhost:%d" % (port, web)],
                       env=run.env, pass_fds=(f.fileno(),), stdout=subprocess.DEVNULL, timeout=60)
    with open(lock) as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            free_again = True
        except OSError:
            free_again = False
    check("--detach keeps no file of its caller open", free_again and page(port) == b"hello")
    run.rex("forward", "close", "--all")
    first, second, path = free(), free(), os.path.join(run.folder, "a.sock")
    r = run.rex("forward", "new", "--detach", "-L", "%d:localhost:%d" % (first, web), "-L", "%d:localhost:%d" % (second, web), "-L", "%s:localhost:%d" % (path, web))
    ids = r.stdout.split()
    run.rex("forward", "close", ids[0], ids[2])
    check("one of several is closed by itself", page(first) is None and page(second) == b"hello" and not os.path.exists(path) and len(run.list()) == 1, run.list())
    run.rex("forward", "close", "--all")
    p = run.start("forward", "new", "-L", "%s:localhost:%d" % (path, web))
    run.state("active")
    p.terminate()
    check("a stopped one takes its socket with it", p.wait(10) == 130 and not os.path.exists(path) and run.list() == [])
    with open(path, "w"):
        pass
    r = run.rex("-S", "ssh://me@box", "forward", "new", "-L", "%s:localhost:%d" % (path, web))
    check("a file in the place of a socket is a failure here", r.returncode == 1 and "is not a socket" in r.stderr and os.path.exists(path), r)
    os.unlink(path)


def only_real(far, run, web):
    path = os.path.join(far.folder, "ssh_config")
    with open(path) as f:
        plain = f.read()
    other = socket.socket()
    other.bind(("127.0.0.1", 0))
    other.listen()
    taken = other.getsockname()[1]
    with open(path, "w") as f:
        f.write(plain + "  LocalForward 127.0.0.1:%d localhost:%d\n  RemoteForward 127.0.0.1:%d localhost:%d\n" % (taken, web, taken, web))
    for flag in ("-L", "-R"):
        port = free()
        r = run.rex("-S", "ssh://" + far.target, "forward", "new", "--detach", flag, "%d:localhost:%d" % (port, web))
        check("a taken port in the person's ssh config does not stop %s" % flag, r.returncode == 0 and page(port) == b"hello", r.stderr)
        r = run.rex("-S", "ssh://" + far.target, "forward", "new", flag, "%d:localhost:%d" % (port, web))
        check("and one of its own does", r.returncode == 1 and "in use" in r.stderr and str(port) in r.stderr, r.stderr)
    run.rex("forward", "close", "--all")
    other.close()
    r = run.rex("-S", "ssh://" + far.target, "forward", "new", "--detach", "-L", "%d:localhost:%d" % (taken, web))
    check("nor does the same port in both", r.returncode == 0 and page(taken) == b"hello", r.stderr)
    far.drop()
    run.state("away")
    far.back()
    check("and it comes back", bool(run.state("active")) and page(taken) == b"hello", run.list())
    r = run.rex("-S", "ssh://" + far.target, "forward", "share", "--detach", "-b", "::1", str(web))
    check("a port given on an ipv6 address", r.returncode == 0 and page(r.stdout.strip().rpartition(":")[2], "[::1]") == b"hello" and r.stdout.strip() in [f["listen"] for f in run.list()], r)
    run.rex("forward", "close", "--all")
    with open(path, "w") as f:
        f.write(plain)


def main():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    web = server.server_address[1]
    arguments()
    for kind in (Fake, Real):
        if kind is Real and not (SSHD and shutil.which("ssh") and shutil.which("ssh-keygen")):
            print("skipped: sshd is not installed")
            continue
        folder = tempfile.mkdtemp(prefix="fwd-")
        for name in ("home", "state", "run", "bin"):
            os.mkdir(os.path.join(folder, name), 0o700)
        run, far = Run(folder), None
        try:
            try:
                far = kind(folder)
            except (OSError, subprocess.CalledProcessError) as e:
                print("skipped: %s" % e)
                continue
            cases(far, run, web)
            if kind is Fake:
                refusals(run, web)
                only_fake(far, run, web)
                here(run, web)
            else:
                only_real(far, run, web)
            run.rex("forward", "close", "--all")
            check(far.name + ": no ssh is left", run.none_left(), run.left())
        finally:
            for p in run.started:
                if p.poll() is None:
                    p.terminate()
                    p.wait()
            for pid in run.left():
                os.kill(pid, signal.SIGKILL)
            if far:
                far.close()
            shutil.rmtree(folder, ignore_errors=True)
    print("%d failed" % failed if failed else "all passed")
    sys.exit(bool(failed))


main()
