"""forwards between this computer and another machine: the command that carries one, and the thread that keeps it running

`rex forward` and the window's ports button both use this file, so the arguments given to ssh are made in one place
"""
import fcntl
import json
import os
import re
import select
import socket
import stat
import subprocess
import sys
import threading
import time

HERE_TO_THERE, THERE_TO_HERE = "server -> client", "client -> server"
# seconds before each new try after a drop. the last one repeats
PAUSES = (1, 2, 4, 8, 16, 32, 60)
# a forward that was up this long starts again with the shortest pause
STEADY = 30
# seconds for ssh to log in and open the port
LIMIT = 40
TICK = 0.2
SIZE = 8192

# ssh's own lines at -v that say a forward is open. it prints nothing without -v
OPEN_HERE = "debug1: Entering interactive session"
ASKED_HERE = "debug1: Local connections to "
CLOSED_HERE = re.compile(r"channel_setup_fwd_listener|unix_listener: ")
ANSWER_THERE = "debug1: remote forward %s for: listen %s,"
GIVEN = re.compile(r"Allocated port (\d+) for remote forward to (.*)")
NOISE = re.compile(r"debug\d: |OpenSSH_|Authenticated to |Transferred: |Bytes per second: |Allocated port |Warning: Permanently added "
                   r"|Could not request local forwarding|channel_setup_fwd_listener|@@@")
UNKNOWN_HOST = re.compile(r"Host key verification failed|REMOTE HOST IDENTIFICATION HAS CHANGED")
NO_LOGIN = re.compile(r"Permission denied \(|Too many authentication failures|No supported authentication methods")
BAD_SETUP = re.compile(r"Bad owner or permissions|[Bb]ad configuration option|bad configuration options|Bad .*forwarding specification")


class Refused(Exception):
    pass


def destination(target):
    """(user@host, port or None) of ME@HOST, ME@HOST:PORT, or either after ssh://"""
    text = str(target or "").removeprefix("ssh://").partition("/")[0]
    user, at, host = text.rpartition("@")
    port = None
    m = re.fullmatch(r"(\[[^\[\]]+\]|[^:\[\]]+):(\d{1,5})", host)
    if m:
        host, port = m[1], int(m[2])
    host = host.strip("[]")
    if not host or (at and not user) or host.startswith("-") or user.startswith("-") or re.search(r"[\s\x00-\x1f\x7f]", text) or port == 0 or (port or 0) > 65535:
        raise Refused("%s is not an ssh address" % (text or "nothing"))
    return user + at + host, port


def part(end):
    if "socket" in end:
        # ssh reads % and $ in a path as names of its own, and \ as an escape
        if not re.fullmatch(r"/[^%$\\:\x00-\x1f\x7f]+", end["socket"]):
            raise Refused("ssh cannot forward the socket %s: give its full path, without %% $ \\ or :" % end["socket"])
        return end["socket"]
    host = end["host"]
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*|[0-9A-Fa-f:.]*:[0-9A-Fa-f:.]*", host) or not 0 <= end["port"] <= 65535:
        raise Refused("%s:%s is not an address" % (host, end["port"]))
    return "%s:%d" % ("[%s]" % host if ":" in host else host, end["port"])


def named(end):
    """an end as ssh's own lines at -v write it"""
    return "%s:-2" % end["socket"] if "socket" in end else "%s:%d" % (end["host"], end["port"])


def command(machine, direction, listen, connect):
    """the program and arguments that carry one forward. nothing here goes through a shell on this computer"""
    if machine.get("network"):
        plain = direction == THERE_TO_HERE and listen.get("host") == "127.0.0.1" and connect.get("host") in ("localhost", "127.0.0.1")
        if not plain:
            raise Refused("%s is a Herdr Network machine: only one of its own ports can be opened, on 127.0.0.1 here" % machine["label"])
        if machine["name"].startswith("-") or not machine["name"]:
            raise Refused("%s is not a machine" % (machine["name"] or "nothing"))
        return [machine["dcore"], "forward", machine["name"], "%d:%d" % (listen["port"], connect["port"])]
    to, port = destination(machine["target"])
    return ["ssh", "-N", "-v",
            # ssh also opens the forwards of ~/.ssh/config, and with yes it ends when one of those is taken
            "-o", "BatchMode=yes", "-o", "ExitOnForwardFailure=no", "-o", "ConnectTimeout=15",
            "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
            # a forward asked of a shared connection stays open after this ssh ends
            "-o", "ControlMaster=no", "-o", "ControlPath=none",
            "-L" if direction == THERE_TO_HERE else "-R", part(listen) + ":" + part(connect),
            *(["-p", str(port)] if port else []), "--", to]


def lasting(line):
    """what a person has to do before another try can work, or None"""
    if UNKNOWN_HOST.search(line):
        return "Connect to it once with ssh yourself and check its key"
    if NO_LOGIN.search(line):
        return "A forward cannot type a password, it needs a key or an agent"
    if BAD_SETUP.search(line):
        return "Its ssh settings have to be put right first"


def reason(lines, machine):
    """the one line of ssh's that says why it ended"""
    for wanted in (UNKNOWN_HOST, NO_LOGIN, BAD_SETUP):
        found = next((x for x in reversed(lines) if wanted.search(x) and not x.startswith("debug")), None)
        if found:
            break
    else:
        found = next((x for x in reversed(lines) if x.strip() and not NOISE.match(x)), None)
    if not found:
        return "the connection ended"
    refused = re.search(r"remote port forwarding failed for listen (port \d+|path .*)", found)
    if refused:
        return "%s did not open %s: it is in use there, or its ssh server does not allow it" % (machine["label"], refused[1].removeprefix("path "))
    return re.sub(r"[\x00-\x1f\x7f-\x9f]+", " ", found).strip()[:300]


def clear_socket(path):
    """makes room for a socket at path. only a socket that nothing listens on is removed"""
    if os.path.lexists(path):
        if not stat.S_ISSOCK(os.lstat(path).st_mode):
            raise Refused(path + " exists and is not a socket")
        probe = socket.socket(socket.AF_UNIX)
        try:
            probe.connect(path)
            raise Refused(path + " is in use")
        except ConnectionRefusedError:
            os.unlink(path)
        except OSError as e:
            raise Refused("cannot listen on %s: %s" % (path, e.strerror))
        finally:
            probe.close()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)


def tcp_listener(host, port):
    s = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((host, port))
    except OSError as e:
        s.close()
        raise Refused("cannot listen on %s:%d: %s" % (host, port, e.strerror))
    return s


def write(path, record, new=False):
    """a forward's file. it is changed in place, so one that was closed is never made again"""
    data = json.dumps(record).encode()
    fd = os.open(path, os.O_WRONLY | (os.O_CREAT | os.O_EXCL if new else 0), 0o600)
    try:
        # readers see one write or the other, never a mix of lengths
        os.write(fd, data.ljust(SIZE))
    finally:
        os.close(fd)


def read(path):
    for _ in range(5):
        try:
            with open(path, "rb") as f:
                return json.loads(f.read())
        except ValueError:
            time.sleep(0.01)
        except OSError:
            break


def arguments(pid):
    try:
        if sys.platform == "darwin":
            import macproc
            return list(macproc.arguments(pid)[0])
        with open("/proc/%d/cmdline" % pid, "rb") as f:
            return f.read().decode(errors="replace").split("\0")[:-1]
    except (OSError, ValueError):
        return []


def hold(path):
    """locks a forward's file until the descriptor is closed: `close` waits for that, as the port is free then"""
    fd = os.open(path, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        # some network filesystems have no locks
        pass
    return fd


def close(found, limit=5):
    """ends these forwards and returns once their ports are free"""
    held = []
    for f in found:
        try:
            held.append(os.open(f["path"], os.O_RDONLY))
            os.unlink(f["path"])
        except OSError:
            pass
        if f["state"] == "orphaned":
            end_child(f)
    until = time.monotonic() + limit
    for fd in held:
        while time.monotonic() < until:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(0.05)
            except OSError:
                break
        os.close(fd)


def end_child(record):
    """ends the ssh that a killed `rex forward` left behind, if that pid still runs the same command"""
    child = record.get("child") or {}
    pid, argv = child.get("pid"), child.get("argv")
    # the end only: an ssh that is a script has its interpreter in front
    if pid and argv and arguments(pid)[1 - len(argv):] == argv[1:]:
        until = time.monotonic() + 3
        try:
            os.kill(pid, 15)
            # its port is free once it is gone
            while time.monotonic() < until:
                time.sleep(0.05)
                os.kill(pid, 0)
        except OSError:
            pass


class Keeper(threading.Thread):
    """runs one forward until its file is gone or stop is set, and starts it again after a drop"""

    def __init__(self, machine, record, path, held, listen, connect, say, env):
        super().__init__(daemon=True)
        self.held = held
        self.machine, self.record, self.path, self.say, self.env = machine, record, path, say, env
        self.listen, self.connect = dict(listen), connect
        self.halt, self.settled = threading.Event(), threading.Event()
        self.was_up = False
        self.failed = None
        # the port is what it failed on, and not the way to the machine
        self.denied = False

    def wanted(self):
        return not self.halt.is_set() and os.path.exists(self.path)

    def note(self, **values):
        self.record.update(values)
        try:
            write(self.path, self.record)
        except OSError:
            self.halt.set()

    def run(self):
        try:
            self.keep()
        except Exception as e:
            self.failed = str(e) or type(e).__name__
        finally:
            os.close(self.held)
            self.settled.set()

    def keep(self):
        tries = 0
        while self.wanted():
            lived, why = self.once()
            if not self.wanted():
                return
            todo = lasting(why)
            if todo or not self.was_up:
                self.failed = why.rstrip(".") + ". " + todo if todo else why
                return self.note(state="failed", error=self.failed, child=None, retry_ms=None)
            tries = 0 if lived >= STEADY else tries
            pause = PAUSES[min(tries, len(PAUSES) - 1)]
            tries += 1
            if self.record["state"] != "away":
                self.say("lost %s, trying again: %s" % (self.machine["label"], why))
            self.note(state="away", error=why, child=None, retry_ms=int((time.time() + pause) * 1000))
            # by the clock on the wall, so a computer that slept tries at once
            until, latest = time.time() + pause, time.monotonic() + pause
            while self.wanted() and time.time() < until and time.monotonic() < latest:
                self.halt.wait(TICK)

    def once(self):
        """one run of ssh: (seconds it was up, why it ended)"""
        try:
            if "socket" in self.listen and self.record["direction"] == THERE_TO_HERE:
                clear_socket(self.listen["socket"])
            argv = command(self.machine, self.record["direction"], self.listen, self.connect)
            child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=self.env)
        except Refused as e:
            self.denied = True
            return 0, str(e)
        except OSError as e:
            return 0, "cannot run ssh: %s" % e.strerror
        began, up, lines, rest = time.monotonic(), None, [], b""
        self.asked, self.denied = 0, False
        try:
            self.note(child={"pid": child.pid, "argv": argv})
            fd = child.stderr.fileno()
            while self.wanted():
                gone = child.poll() is not None
                if select.select([fd], [], [], 0 if gone else TICK)[0]:
                    chunk = os.read(fd, 65536)
                    *found, rest = (rest + chunk).split(b"\n")
                    if not chunk:
                        found, rest = [rest], b""
                    for line in (x.decode(errors="replace").strip() for x in found):
                        lines = lines[-40:] + [line]
                        opens = self.opens(line) if up is None else None
                        if opens:
                            up = time.monotonic()
                            self.opened()
                        elif opens is False:
                            self.denied = True
                            break
                    if self.denied:
                        if self.record["direction"] == HERE_TO_THERE:
                            at = self.listen
                            lines.append("remote port forwarding failed for listen " + ("path " + at["socket"] if "socket" in at else "port %d" % at["port"]))
                        break
                    if chunk:
                        continue
                    if not gone:
                        self.halt.wait(TICK)
                if gone:
                    break
                if up is None and time.monotonic() - began > LIMIT:
                    lines.append("no answer from %s within %d s" % (self.machine["label"], LIMIT))
                    break
        finally:
            self.end(child)
        return (time.monotonic() - up if up else 0), reason(lines, self.machine)

    def opens(self, line):
        """True when this line says that the forward is open, False when it says that it cannot be"""
        if self.machine.get("network"):
            return line.startswith("127.0.0.1:%d -> " % self.listen["port"]) or None
        if self.record["direction"] == THERE_TO_HERE:
            # ssh opens the forward of its arguments before those of its settings
            self.asked += line.startswith(ASKED_HERE)
            if self.asked == 1 and CLOSED_HERE.match(line):
                return False
            return line.startswith(OPEN_HERE) or None
        if line.startswith(ANSWER_THERE % ("failure", named(self.listen))):
            return False
        if self.listen.get("port") == 0:
            given = GIVEN.match(line)
            if not given or given[2] != named(self.connect):
                return None
            self.listen["port"] = int(given[1])
            self.record["listen"] = part(self.listen)
            return True
        return line.startswith(ANSWER_THERE % ("success", named(self.listen))) or None

    def opened(self):
        if self.was_up:
            self.say("%s is back" % self.machine["label"])
        self.was_up = True
        self.note(state="active", error=None, retry_ms=None)
        self.settled.set()

    def end(self, child):
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        child.stderr.close()
        if "socket" in self.listen and self.record["direction"] == THERE_TO_HERE:
            try:
                os.unlink(self.listen["socket"])
            except OSError:
                pass
