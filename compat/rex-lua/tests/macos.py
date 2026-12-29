#!/usr/bin/env python3
"""where sockets go with no XDG_RUNTIME_DIR, and how the answers of macos's process calls are read. the macos part runs here on made-up answers"""
import errno
import os
import socket
import struct
import subprocess
import sys
import tempfile

from harness import check, finish

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), ".."))
import hostos
import macproc
import rexlayout
import sandbox

real_isdir = os.path.isdir
with tempfile.TemporaryDirectory() as top:
    env = {"HOME": top}
    check("the folder that is set wins", hostos.runtime_dir({"XDG_RUNTIME_DIR": "/r", "HOME": top}) == "/r")
    check("and dactyl-core's socket is in it", hostos.core_socket({"XDG_RUNTIME_DIR": "/r"}) == "/r/dactyl-core/default.sock")
    check("DC_SOCKET wins over both", hostos.core_socket({"XDG_RUNTIME_DIR": "/r", "DC_SOCKET": "/x"}) == "/x")
    os.path.isdir = lambda p: False if str(p).startswith("/run/user/") else real_isdir(p)
    try:
        run = hostos.runtime_dir(env)
        check("with none it is beside the state", run == os.path.join(top, ".local/state/dactyl/run"), run)
        check("and private", os.stat(run).st_mode & 0o777 == 0o700)
        os.chmod(run, 0o755)
        check("one that others can read is closed", hostos.runtime_dir(env) == run and os.stat(run).st_mode & 0o777 == 0o700)
        check("XDG_STATE_HOME moves it", hostos.runtime_dir({"HOME": top, "XDG_STATE_HOME": top + "/s"}) == top + "/s/dactyl/run")
        check("dactyl-core's socket is in its session's state", hostos.core_socket({"HOME": top, "DC_SESSION": "one"})
              == top + "/.local/state/dactyl-core/one/one.sock")
        # macos has 104 bytes for a socket's path, its closing zero included
        longest = "/Users/" + "n" * 20 + "/.local/state/dactyl/run/dactyl-plugins/" + "f" * 16 + ".sock"
        check("a socket path fits on macos", len(longest) < 104, len(longest))
        os.rmdir(run)
        os.symlink(top, run)
        try:
            hostos.runtime_dir(env)
            check("a link in its place is refused", False)
        except PermissionError:
            check("a link in its place is refused", True)
    finally:
        os.path.isdir = real_isdir

a, b = socket.socketpair()
check("the process at the other end of a socket", hostos.peer(a) == (os.getpid(), os.getuid(), os.getgid()), hostos.peer(a))


class MacSocket:
    def __init__(self, version=0):
        self.version = version

    def getsockopt(self, level, name, size):
        return {1: struct.pack("=2Ih2x16I", self.version, 501, 2, 20, 12, *[0] * 14), 2: struct.pack("i", 77)}[name][:size]


hostos.MAC = True
check("macos tells its pid, user and group", hostos.peer(MacSocket()) == (77, 501, 20), hostos.peer(MacSocket()))
try:
    hostos.peer(MacSocket(1))
    check("an answer in another form is refused", False)
except OSError:
    check("an answer in another form is refused", True)
check("macos opens links with open", hostos.opener() == "open")

ENV = (b"\3\0\0\0/usr/local/bin/node\0\0\0\0node\0/opt/bin/codex\0\0HOME=/h\0OSC7577_TOKEN=a=b\0\0ptr_munge=\0")


class Kernel:
    """what libproc answers for process 10, a shell, and 11, its child in front"""
    PIPES = {10: {5: (100, 200)}, 11: {1: (200, 100)}}

    def pids(self):
        return struct.pack("=4i", 0, 10, 11, 12)

    def info(self, pid, kind, size):
        if pid not in (10, 11):
            raise ProcessLookupError(errno.ESRCH, "gone")
        if kind == macproc.BSD:
            return macproc.BSD_INFO.pack(0, 2, 0, pid, {10: 1, 11: 10}[pid], os.getuid(), *[0] * 6, b"node", b"", 3, pid, 0, 16777218, 11, 0, 1000, 500000)
        if kind == macproc.VNODES:
            return (b"\0" * 152 + b"/h/work\0").ljust(size, b"\0")
        if kind == macproc.TASK:
            return struct.pack("=4Q", 0, 0, 24000000, 24000000).ljust(size, b"\0")
        return b"".join(struct.pack("=iI", fd, macproc.FD_PIPE) for fd in self.PIPES[pid]) + struct.pack("=iI", 7, macproc.FD_VNODE)

    def fd_info(self, pid, fd, kind, size):
        if kind == macproc.FD_PIPE_INFO:
            return b"\0" * macproc.PIPE_HANDLES + struct.pack("=3Q", *self.PIPES[pid][fd], 0)
        return struct.pack("=2Iq", 1, 0, 4096).ljust(176, b"\0") + b"/h/log.jsonl".ljust(1024, b"\0")

    def args(self, pid):
        return ENV

    def path(self, pid):
        return b"/usr/local/bin/node"

    def device(self, number):
        return "ttys002"

    def ticks(self):
        return 125 / 3


macproc.lib = Kernel()
shell, child = macproc.processes()
check("a process that ended is passed over", (shell.pid, child.pid) == (10, 11))
check("a process, its parent, group and start", (child.ppid, child.name, child.group, child.front, child.started) == (10, "node", 11, 11, 1000.5), child)
check("its terminal", macproc.tty(child.device) == "/dev/ttys002")
check("none for a process without one", macproc.tty(0xffffffff) is None)
check("its arguments, an empty one too", macproc.arguments(11)[0] == ["node", "/opt/bin/codex", ""], macproc.arguments(11))
check("its environment, up to where it ends", macproc.arguments(11)[1] == {"HOME": "/h", "OSC7577_TOKEN": "a=b"})
check("its folder", macproc.folder(11) == "/h/work")
check("its files and how far it is in them", list(macproc.files(11)) == [(7, "/h/log.jsonl", 4096)], list(macproc.files(11)))
check("its time on the processor", macproc.cpu_seconds(11) == 2.0, macproc.cpu_seconds(11))
check("the parents of all", dict(sandbox.parents()) == {10: 1, 11: 10})

sys.path.insert(1, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "rex-cli"))
import weblinks
real_platform, sys.platform = sys.platform, "darwin"
check("a page program is found below the program in front", weblinks.socket_of({"address": "t1", "foreground": {"pid": 10}}, {11: "x"}) == "x")
check("and not below another", weblinks.socket_of({"address": "t1", "foreground": {"pid": 12}}, {11: "x"}) is None)
sys.platform = real_platform
script = {"foreground": {"name": "Python", "argv": ["/usr/bin/python3", "/x/dactyl-browser", "https://a"]}}
check("the browser is known by its script", weblinks.runs(script, weblinks.BUILT_IN, "") is True)
check("an editor with that script is not one", not weblinks.runs({"foreground": {"name": "vi", "argv": ["vi", "-R", "/x/dactyl-browser"]}}, weblinks.BUILT_IN, ""))


class Output:
    def fileno(self):
        return 5


macproc_pipe = macproc.pipe
macproc.pipe = lambda pid, fd: macproc_pipe(10 if pid == os.getpid() else pid, fd)
check("who holds the other end of a pipe", list(sandbox.mac_holders([Output()])) == [11], list(sandbox.mac_holders([Output()])))
asked = []


def lsof(argv, **_):
    asked.append(argv)
    return subprocess.CompletedProcess(argv, 0, "p10\nf5\nn127.0.0.1:3000\nf6\nn[::1]:3000\np11\nf3\nn*:8080\n", "")


rexlayout.subprocess.run, real_run = lsof, subprocess.run
check("the ports of a terminal's programs", rexlayout.mac_ports([10, 11]) == [3000, 8080] and "10,11" in asked[0], asked)
rexlayout.subprocess.run = real_run
finish("macos")
