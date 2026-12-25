"""command plugins written for rex: json lines over the two descriptors named in REX_PLUGIN_PIPES.

rex has not published this protocol. every message here was seen by running rex 1.1.0-preview.4 with a program
of our own on the other end. API.md describes it and says what is not confirmed. a rex plugin draws nothing in
a terminal, so its block shows what the program prints.
"""
import contextlib
import fcntl
import json
import os
import re
import select
import shutil
import signal
import socket
import subprocess
import tempfile
import time

import blockapi
import plugins

API_REVISION = 69
PROBE, START, CLOSE, SNAPSHOT, CALL = 5.0, 10.0, 1.0, 2.0, 30.0
MAX_LINE = 4 << 20
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*$")
CREATOR = re.compile(r"[a-z0-9_]+(\.[a-z0-9_]+)+$")


class Pipes:
    """one running program and the two pipes to it"""

    def __init__(self, argv, env, cwd, **more):
        theirs_in, self.wfd = os.pipe()
        self.rfd, theirs_out = os.pipe()

        def place():
            # clear of 3 and 4 first, in case a pipe already sits there
            a, b = fcntl.fcntl(theirs_in, fcntl.F_DUPFD, 10), fcntl.fcntl(theirs_out, fcntl.F_DUPFD, 10)
            os.dup2(a, 3)
            os.dup2(b, 4)
            os.close(a)
            os.close(b)

        env = dict(env, REX_PLUGIN_PIPES="3,4")
        env.pop("REX_SERVER", None)
        try:
            self.process = subprocess.Popen(argv, env=env, cwd=cwd, preexec_fn=place, close_fds=False,
                                            stdin=subprocess.DEVNULL, start_new_session=True, **more)
        except BaseException:
            self.close()
            raise
        finally:
            os.close(theirs_in)
            os.close(theirs_out)
        os.set_blocking(self.wfd, False)
        self.buffer, self.eof = b"", False

    def send(self, message):
        data = json.dumps(message).encode() + b"\n"
        end = time.monotonic() + 1
        while data and time.monotonic() < end:
            try:
                data = data[os.write(self.wfd, data):]
            except BlockingIOError:
                select.select([], [self.wfd], [], 0.05)
            except OSError:
                return

    def read(self):
        """the messages that have arrived. a line that is not a json object is dropped"""
        while not self.eof and select.select([self.rfd], [], [], 0)[0]:
            data = os.read(self.rfd, 65536)
            self.eof = not data
            self.buffer += data
        *lines, self.buffer = self.buffer.split(b"\n")
        if len(self.buffer) > MAX_LINE:
            self.buffer = b""
        out = []
        for line in lines:
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict):
                out.append(value)
        return out

    def close(self):
        for fd in (self.rfd, self.wfd):
            try:
                os.close(fd)
            except OSError:
                pass

    def end(self, grace):
        self.send({"type": "shutdown", "grace_ms": int(grace * 1000)})
        try:
            self.process.wait(grace)
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(self.process.pid, signal.SIGKILL)
        except OSError:
            pass
        self.process.wait()
        self.close()


def state_dir(name):
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    path = os.path.join(base, "dactyl", "plugins", name)
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def environment(decl):
    env = dict(os.environ)
    env.update({k: str(v) for k, v in (decl.get("env") or {}).items()})
    return env


def hello(name):
    folder = state_dir(name)
    scratch = os.path.join(plugins.runtime_dir(), "scratch-" + name)
    os.makedirs(scratch, mode=0o700, exist_ok=True)
    return {"type": "hello", "api_revision": API_REVISION, "rex_version": "1.1.0-preview.4", "name": name,
            "state_dir": folder, "scratch_dir": scratch, "host_id": "dactyl", "sessions_saved": True}


# ---- which contract a program speaks

def ask(decl):
    """start the program once, without a terminal, and return its welcome, or None"""
    try:
        pipes = Pipes(decl["command"], environment(decl), state_dir(decl["name"]),
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    try:
        pipes.send(hello(decl["name"]))
        end = time.monotonic() + PROBE
        while time.monotonic() < end:
            select.select([pipes.rfd], [], [], 0.05)
            for message in pipes.read():
                if message.get("type") == "welcome":
                    return message
            if pipes.eof or pipes.process.poll() is not None:
                return None
    finally:
        pipes.end(CLOSE)


def cache_file(name):
    return "contract-%s.json" % name


def forget(name):
    with contextlib.suppress(OSError):
        os.unlink(os.path.join(plugins.runtime_dir(), cache_file(name)))


def welcome_of(decl, config):
    """the welcome of a rex plugin, or None for a program that speaks dactyl's contract. asked once per program"""
    key = [plugins.fingerprint(decl), plugins.program_stamp(decl, config)]
    name = cache_file(decl["name"])
    with plugins.locked(name + ".lock"):
        seen = plugins.read(name)
        if seen.get("key") != key:
            welcome = ask(decl)
            seen = {"key": key, "contract": "rex" if welcome else "dactyl", "welcome": welcome}
            plugins.write(name, seen)
    return seen.get("welcome")


def flavor_entries(welcome, issues, at):
    """the block types a welcome offers, shaped as a declaration's flavors"""
    out = []
    for creator in welcome.get("creators") or []:
        if not isinstance(creator, dict):
            continue
        name, flavors = creator.get("name"), creator.get("flavors")
        why = None
        if not isinstance(name, str) or not CREATOR.match(name):
            why = "the creator name needs two or more labels"
        elif not creator.get("title") or not creator.get("description"):
            why = "a creator needs a title and a description"
        elif not isinstance(flavors, list) or not flavors:
            why = "the creator offers no flavors"
        elif not all(isinstance(f, dict) and NAME.match(str(f.get("name") or "")) for f in flavors):
            why = "a flavor name is not valid"
        if why:
            issues.append({"level": "warning", "at": at, "text": "left out the creator %s: %s" % (name, why)})
            continue
        api = creator.get("api") if isinstance(creator.get("api"), dict) else {}
        methods = {}
        for key, method in (api.get("methods") or {}).items():
            method = method if isinstance(method, dict) else {}
            methods[key] = {"description": method.get("description")}
            if isinstance(method.get("input_schema"), dict):
                methods[key]["input_schema"] = method["input_schema"]
        for f in flavors:
            out.append({"flavor": "%s.%s" % (name, f["name"]), "title": f.get("title"), "description": f.get("description"),
                        "options_schema": f.get("options_schema"), "methods": methods, "events": api.get("events"),
                        "creator": name, "creator_title": creator["title"], "creator_description": creator["description"],
                        "short": f["name"]})
    return out


def read_contracts(found, config):
    """give each rex plugin in a report the flavors its program offers"""
    default = plugins.setting(found, "dactyl.plugin_probe", True) is not False
    for decl in found["plugins"]:
        if not decl.get("command") or not decl.get("enabled", True) or not decl.get("probe", default):
            continue
        welcome = welcome_of(decl, config)
        if welcome:
            decl["contract"] = "rex"
            decl["flavors"] = flavor_entries(welcome, found["issues"], "rex.plugin " + decl["name"])


# ---- one block

class Block(plugins.Block):
    def __init__(self, *args):
        super().__init__(*args)
        self.pipes = self.server = self.log = None
        self.saved = os.path.join(self.folder, self.ident + ".snapshot")
        self.ready = self.closed_by_key = False

    def line(self, text):
        clean = "".join(c if c.isprintable() or c == "\t" else "?" for c in text)
        self.say(clean + "\x1b[K\r\n")

    def request(self, kind, then, timeout, **fields):
        self.number += 1
        self.waiting[self.number] = (then, time.monotonic() + timeout)
        self.pipes.send(dict({"type": kind, "id": self.number, "timeout_ms": int(timeout * 1000),
                              "block_id": self.block_id}, **fields))
        return self.number

    def event(self, kind, payload):
        if self.pipes and self.ready:
            self.seq += 1
            self.pipes.send({"type": "block.event", "block_id": self.block_id, "seq": self.seq,
                             "event": {"type": kind, "payload": payload}})

    def start(self):
        self.offer = plugins.flavors(self.found)[self.flavor][1]
        self.asked = plugins.state_of(self.decl).get("asked", 0)
        if plugins.state_of(self.decl)["crashes"]:
            plugins.change_state(self.decl, lambda st: st.update(state="ready"))
        self.shown, self.started = None, time.monotonic()
        self.take_terminal()
        self.number, self.seq, self.waiting, self.ready = 0, 0, {}, False
        self.say("\x1b]2;%s\x07\x1b[?1004h\x1b[H\x1b[2J" % self.title)
        self.line("%s speaks rex's plugin protocol." % self.decl["name"])
        self.line("Dactyl cannot draw its block, so this shows what the program prints.")
        self.line("Its methods work with rex block call. q or ctrl+c closes the block.")
        self.line("")
        output, theirs = os.pipe()
        try:
            self.pipes = Pipes(self.decl["command"], environment(self.decl), state_dir(self.decl["name"]),
                               stdout=theirs, stderr=theirs)
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            os.close(output)
            self.failed("cannot start: " + (getattr(e, "strerror", None) or str(e)))
            return
        finally:
            os.close(theirs)
        os.set_blocking(output, False)
        self.log, self.child = output, self.pipes.process
        self.pipes.send(hello(self.decl["name"]))

    def made(self):
        return os.path.exists(os.path.join(self.folder, self.ident + ".made"))

    def create(self):
        fields = {"session_id": self.session_id, "creator": self.offer["creator"], "flavor": self.offer["short"],
                  "options": self.options}
        kind = "block.create"
        if self.made():
            kind = "block.restore"
            fields["dir"] = tempfile.mkdtemp(prefix="restore-", dir=plugins.runtime_dir())
            if os.path.isdir(self.saved):
                shutil.copytree(self.saved, fields["dir"], dirs_exist_ok=True)

        def done(reply):
            if "dir" in fields:
                shutil.rmtree(fields["dir"], ignore_errors=True)
            if reply.get("error"):
                self.line("The plugin did not create the block: %s" % error_text(reply)[1])
                return
            self.ready = True
            open(os.path.join(self.folder, self.ident + ".made"), "w").close()
            self.listen()
            self.event("session_attached", {"session_id": self.session_id, "block_id": self.block_id})
            if kind == "block.create":
                self.snapshot()

        self.request(kind, done, plugins.GRACE * 15, **fields)

    def snapshot(self):
        folder = tempfile.mkdtemp(prefix="snapshot-", dir=self.folder)

        def done(reply):
            if reply.get("error"):
                shutil.rmtree(folder, ignore_errors=True)
                return
            shutil.rmtree(self.saved, ignore_errors=True)
            os.rename(folder, self.saved)

        return self.request("block.snapshot", done, SNAPSHOT, dir=folder)

    def handle(self, message):
        kind = message.get("type")
        if kind == "welcome":
            self.create()
        elif kind == "reply":
            then = self.waiting.pop(message.get("id"), None)
            if then:
                then[0](message)
        elif kind == "ping":
            self.pipes.send({"type": "reply", "id": message.get("id")})
        elif "id" in message:
            self.pipes.send({"type": "reply", "id": message["id"], "error": {
                "code": "unsupported", "message": "dactyl does not answer %s requests" % str(kind)[:80]}})

    def settle(self, number, seconds):
        """read until that request is answered or the time is up"""
        end = time.monotonic() + seconds
        while number in self.waiting and time.monotonic() < end and not self.pipes.eof:
            select.select([self.pipes.rfd], [], [], 0.05)
            for message in self.pipes.read():
                self.handle(message)

    def output(self):
        try:
            while True:
                data = os.read(self.log, 65536)
                if not data:
                    return
                self.say(data.decode("utf-8", "replace").replace("\r\n", "\n").replace("\n", "\r\n"))
        except (OSError, TypeError):
            pass

    def listen(self):
        if self.server:
            return
        folder = blockapi.socket_dir()
        os.makedirs(folder, mode=0o700, exist_ok=True)
        if os.path.islink(folder) or os.lstat(folder).st_uid != os.getuid():
            self.line("Its methods cannot be called: %s is not a folder of yours" % folder)
            return
        os.chmod(folder, 0o700)
        self.path = os.path.join(folder, self.ident + ".sock")
        with contextlib.suppress(OSError):
            os.unlink(self.path)
        self.server = socket.socket(socket.AF_UNIX)
        old = os.umask(0o177)
        try:
            self.server.bind(self.path)
        finally:
            os.umask(old)
        self.server.listen(8)
        self.callers = {}

    def answer(self, conn, message):
        with contextlib.suppress(OSError):
            conn.sendall(json.dumps(message).encode() + b"\n")
        self.callers.pop(conn, None)
        conn.close()

    def on_caller(self, conn):
        held = self.callers[conn]
        try:
            data = conn.recv(65536)
        except OSError:
            data = b""
        if not data or len(held[0]) + len(data) > MAX_LINE:
            # the caller gave up
            if held[1] and self.waiting.pop(held[1], None):
                self.pipes.send({"type": "cancel", "id": held[1], "cause": "abandoned"})
            self.callers.pop(conn)
            conn.close()
            return
        held[0] += data
        if held[1] or b"\n" not in held[0]:
            return
        try:
            message = json.loads(held[0].split(b"\n", 1)[0])
            name, args = message.get("method"), message.get("args") or {}
        except (ValueError, AttributeError):
            return self.answer(conn, {"ok": False, "error": "expected a method"})
        methods = self.offer.get("methods") or {}
        if message.get("info"):
            terminal = os.environ.get("DC_TERMINAL_SOCKET")
            return self.answer(conn, {"ok": True, "block_id": self.block_id, "flavor": self.flavor,
                                      "core": terminal and os.path.realpath(terminal), "api": {"methods": methods}})
        if name not in methods or not self.ready:
            return self.answer(conn, {"ok": False, "code": "method_not_found",
                                      "error": "the block has no method named %s" % name})

        def done(reply):
            if reply.get("error"):
                code, text = error_text(reply)
                self.answer(conn, {"ok": False, "code": code, "error": text})
            else:
                self.answer(conn, {"ok": True, "result": reply.get("result", {})})

        caller = {"client_id": "client:dactyl", "principal": {"kind": "peer", "transport": "unix", "uid": os.getuid()}}
        held[1] = self.request("block.call", done, CALL, method=name, args=args, caller=caller)

    def fds(self):
        if not self.child:
            return [0]
        return [0, self.pipes.rfd, *([self.log] if self.log is not None else []),
                *([self.server, *self.callers] if self.server else [])]

    def pump(self, ready):
        if not self.child:
            return
        if 0 in ready:
            data = os.read(0, 256)
            for mark, action in ((b"\x1b[I", "in"), (b"\x1b[O", "out")):
                if mark in data:
                    self.event("focus", {"action": action})
                    data = data.replace(mark, b"")
            if b"q" in data or b"\x03" in data:
                self.leaving = self.closed_by_key = True
        if self.log in ready:
            self.output()
        for message in self.pipes.read():
            self.handle(message)
        if self.server:
            if self.server in ready:
                conn = self.server.accept()[0]
                conn.settimeout(1)
                self.callers[conn] = [b"", None]
            for conn in [c for c in ready if c in self.callers]:
                self.on_caller(conn)
        for number, (then, end) in list(self.waiting.items()):
            if time.monotonic() > end:
                self.waiting.pop(number)
                self.pipes.send({"type": "cancel", "id": number, "cause": "timeout"})
                then({"error": {"code": "timeout", "message": "the plugin did not answer in time"}})

    def reap(self):
        code = self.child.poll()
        if code is None:
            if not self.number and time.monotonic() - self.started > START:
                self.drop()
                self.failed("no welcome within %d seconds" % START)
            return
        self.output()
        self.drop()
        # a rex plugin never ends by itself, so any exit is a crash
        self.failed("exited with status %d" % code if code >= 0 else "killed by signal %d" % -code)

    def drop(self):
        for conn in list(getattr(self, "callers", {})):
            self.answer(conn, {"ok": False, "code": "plugin_crashed", "error": "the plugin stopped"})
        if self.server:
            self.server.close()
            self.server = None
            with contextlib.suppress(OSError):
                os.unlink(self.path)
        if self.pipes:
            self.pipes.end(0)
        if self.log is not None:
            os.close(self.log)
        self.pipes = self.log = self.child = None
        self.say("\x1b[?1004l")

    def stop(self):
        if not self.child:
            return
        if self.ready:
            # only a close asked for here forgets the block: a signal may be a server that will bring it back
            if not self.closed_by_key:
                self.settle(self.snapshot(), SNAPSHOT)
            if self.leaving:
                self.settle(self.request("block.close", lambda _: None, CLOSE), CLOSE)
            if self.closed_by_key:
                shutil.rmtree(self.saved, ignore_errors=True)
                with contextlib.suppress(OSError):
                    os.unlink(os.path.join(self.folder, self.ident + ".made"))
        self.pipes.end(CLOSE)
        self.pipes = None
        self.drop()


def error_text(reply):
    error = reply.get("error")
    if not isinstance(error, dict):
        return "internal", str(error)
    return str(error.get("code") or "internal"), str(error.get("message") or "")
