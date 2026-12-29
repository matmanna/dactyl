#!/usr/bin/env python3
"""how coreconn.py reaches a throwaway dactyl-core, next to what `dcore connect` does with the same environment"""
import json
import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..")]
import coreconn
from harness import MAC, check, finish, until, ended, program

DCORE = shutil.which("dcore")
if not DCORE:
    sys.exit("dcore not found in PATH")
HELLO = b'{"jsonrpc":"2.0","id":1,"method":"%s","params":{}}\n'
# short, as a unix socket path is limited to 107 bytes
root = tempfile.mkdtemp(prefix="dcc")
for name in ("r", "s", "c", "c/dactyl-core", "h", "bin", "open"):
    os.mkdir(os.path.join(root, name), 0o700)
BASE = {"HOME": root + "/h", "XDG_RUNTIME_DIR": root + "/r", "XDG_STATE_HOME": root + "/s", "XDG_CONFIG_HOME": root + "/c",
        "PATH": root + "/bin:" + os.path.dirname(DCORE) + ":/usr/bin:/bin", "SHELL": "/bin/sh", "DC_SESSION": "one"}
with open(root + "/bin/systemctl", "w") as f:
    f.write("#!/bin/sh\nexit 1\n")
os.chmod(root + "/bin/systemctl", 0o755)
SOCK = root + "/r/dactyl-core/one.sock"
CONFIG = root + "/c/dactyl-core/config.toml"
started = set()


def env(**more):
    return {k: v for k, v in dict(BASE, **more).items() if v is not None}


def pid_of(proc):
    """the pid of the core at the other end, or what went wrong"""
    try:
        proc.stdin.write(HELLO % b"server.status")
        proc.stdin.flush()
        line = proc.stdout.readline()
        if line:
            pid = json.loads(line)["result"]["pid"]
            started.add(pid)
            return pid
    except OSError:
        pass
    end(proc)
    return proc.returncode, proc.stderr.read().decode()


def child(e):
    return subprocess.Popen([DCORE, "connect"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=e)


def end(proc):
    try:
        proc.stdin.close()
    except OSError:
        pass
    proc.wait(10)


def same(name, e, direct):
    """the way chosen, and the same core or the same refusal as dcore's own"""
    ours, theirs = coreconn.connect("dcore", e, stderr=subprocess.PIPE), child(e)
    was = isinstance(ours, coreconn.Direct)
    a, b = pid_of(ours), pid_of(theirs)
    check(name, a == b and was == (direct and not MAC), (was, a, b))
    for proc in (ours, theirs):
        if proc.returncode is None:
            end(proc)
    return a


def config(text):
    with open(CONFIG, "w") as f:
        f.write(text)


try:
    one = pid_of(child(env()))
    two = pid_of(child(env(DC_SESSION="two")))
    check("two cores to tell apart", isinstance(one, int) and isinstance(two, int) and one != two, (one, two))
    TWO = root + "/r/dactyl-core/two.sock"

    # which socket
    check("the session's core", same("plain", env(), True) == one)
    check("another session", same("session", env(DC_SESSION="two"), True) == two)
    same("spaces round a session", env(DC_SESSION=" one "), True)
    check("DC_SOCKET wins", same("DC_SOCKET", env(DC_SOCKET=TWO), True) == two)
    same("an empty DC_SOCKET", env(DC_SOCKET=""), True)
    check("DC_TERMINAL_SOCKET chooses nothing", same("DC_TERMINAL_SOCKET", env(DC_TERMINAL_SOCKET=TWO), True) == one)
    same("a session that is no folder name", env(DC_SESSION="a/b"), False)
    same("a path that is too long", env(DC_SOCKET="/" + "x" * 100), False)
    os.symlink(TWO, root + "/open/link.sock")
    same("a link to a socket", env(DC_SOCKET=root + "/open/link.sock"), False)
    for text, direct, want in (("socket = %s\n" % json.dumps(TWO), False, two), ("'socket' = '%s'\n" % TWO, False, two),
                               ('"\\u0073ocket" = %s\n' % json.dumps(TWO), False, two), ("# socket = '/x'\n", True, one),
                               ("history_mb = 5\n", True, one), ("socket = 5\n", False, one), ("broken [\n", True, one)):
        config(text)
        check("config: " + text.strip(), same("config " + text.strip(), env(), direct) == want)
    os.unlink(CONFIG)
    os.mkdir(root + "/h/.config")
    os.mkdir(root + "/h/.config/dactyl-core")
    with open(root + "/h/.config/dactyl-core/config.toml", "w") as f:
        f.write("socket = %s\n" % json.dumps(TWO))
    check("the config in HOME", same("config in HOME", env(XDG_CONFIG_HOME=None), False) == two)
    path = coreconn.socket_path
    check("no runtime folder in the environment", path(env(XDG_RUNTIME_DIR=None)) in (
        None, "/run/user/%d/dactyl-core/one.sock" % os.getuid()))
    check("no home and no config folder", path(env(HOME=None, XDG_CONFIG_HOME=None)) is None)
    check("a relative path", path(env(DC_SOCKET="x.sock")) is None and path(env(XDG_RUNTIME_DIR="r")) is None)

    # what is not trusted goes to dcore, which still answers as it always did
    folder = os.path.dirname(SOCK)
    for mode, direct in ((0o770, False), (0o707, False), (0o1777, False), (0o755, True), (0o700, True)):
        os.chmod(folder, mode)
        same("a folder with mode %o" % mode, env(), direct)
    os.symlink(folder, root + "/open/folder")
    same("a link to the folder", env(DC_SOCKET=root + "/open/folder/one.sock"), False)
    with open(root + "/open/file.sock", "w") as f:
        f.write("not a socket")
    check("a plain file", coreconn.direct(env(DC_SOCKET=root + "/open/file.sock")) is None)
    real, me = os.geteuid, os.geteuid()
    os.geteuid = lambda: me + 1
    check("a folder of another user", coreconn.direct(env()) is None)
    kept, coreconn.ours = coreconn.ours, lambda path: True
    check("a program of another user behind the socket", coreconn.direct(env()) is None)
    os.geteuid, coreconn.ours = real, kept
    check("and ours is taken again", MAC or isinstance(coreconn.direct(env()), coreconn.Direct))
    platform, sys.platform = sys.platform, "darwin"
    check("only on linux", coreconn.direct(env()) is None)
    sys.platform = platform

    # which program
    with open(root + "/bin/dcore", "w") as f:
        f.write('#!/bin/sh\nDC_SESSION=two exec "%s" "$@"\n' % DCORE)
    os.chmod(root + "/bin/dcore", 0o755)
    proc = coreconn.connect("dcore", env(), stderr=subprocess.PIPE)
    check("a script called dcore is run", isinstance(proc, subprocess.Popen) and pid_of(proc) == two)
    end(proc)
    os.unlink(root + "/bin/dcore")
    try:
        coreconn.connect(root + "/none", env())
        check("a missing program is an OSError", False)
    except OSError:
        check("a missing program is an OSError", True)

    # as the child does
    proc = coreconn.connect(DCORE, env(), bufsize=0)
    proc.stdin.write(b'{"jsonrpc":"2.0","id":1,"method":"hello","params":{"framed":true}}\n')
    line = json.loads(proc.stdout.readline())
    body = b'{"jsonrpc":"2.0","id":2,"method":"server.status","params":{}}'
    proc.stdin.write(struct.pack("<IBI", 0, 0, len(body)) + body)
    head = b""
    while len(head) < 9:
        head += proc.stdout.read(9 - len(head))
    channel, kind, size = struct.unpack("<IBI", head)
    body = b""
    while len(body) < size:
        body += proc.stdout.read(size - len(body))
    check("frames", line["result"]["framed"] and (channel, kind) == (0, 0) and json.loads(body)["result"]["pid"] == one)
    check("poll while it is open", proc.poll() is None)
    seen = []
    reader = threading.Thread(target=lambda: seen.append(proc.stdout.read(100)))
    reader.start()
    time.sleep(0.1)
    proc.kill()
    reader.join(5)
    check("kill ends a read in another thread", not reader.is_alive() and seen == [b""], seen)
    check("and the core lives on", same("after kill", env(), True) == one)
    proc = coreconn.connect(DCORE, env())
    proc.stdin.write(HELLO % b"hello")
    proc.stdin.close()
    check("input can end before the answer", b'"features"' in proc.stdout.readline())
    proc.wait(5)
    check("wait ends with the core's side", proc.poll() == 0)

    # no core: dcore starts it
    proc = coreconn.connect(DCORE, env())
    # a child has connected once it has answered
    proc.stdin.write(HELLO % b"hello")
    proc.stdin.flush()
    proc.stdout.readline()
    os.kill(one, signal.SIGKILL)
    check("a core that ended is noticed", until(lambda: proc.poll() is not None if MAC else proc.poll() == 0))
    check("its socket is still there", os.path.exists(SOCK))
    proc = coreconn.connect(DCORE, env(), stderr=subprocess.PIPE)
    again = pid_of(proc)
    check("a dead socket has dcore start the core", isinstance(proc, subprocess.Popen) and isinstance(again, int) and again != one, again)
    end(proc)
    proc = coreconn.connect(DCORE, env(DC_SESSION="three"), stderr=subprocess.PIPE)
    check("so does no socket", isinstance(proc, subprocess.Popen) and isinstance(pid_of(proc), int))
    end(proc)
    same("a core that cannot be started", env(DC_SESSION="four", XDG_STATE_HOME="/proc/none"), False)
finally:
    for pid in started:
        try:
            if program(pid)[1].get("XDG_RUNTIME_DIR") == root + "/r":
                os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    until(lambda: all(map(ended, started)), 5)
    shutil.rmtree(root, ignore_errors=True)
finish("connect")
