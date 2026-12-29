"""dactyl pane-api: starts a program with a socket on which it can find, split, focus and type into the panes of this machine.
protocol 1 of TERMINAL_BROWSER_TERMINAL_SOCKET: one json line asked, one answered, per connection"""

import json
import os
import re
import secrets
import signal
import socket
import struct
import subprocess
import threading
import time

import coreconn
import rexlayout
from sendagent import deliver, focus, here, type_into

VARIABLE = "TERMINAL_BROWSER_TERMINAL_SOCKET"
# clients of this protocol take a terminal with these for another program's, and leave the socket alone
HIDDEN = ("HC_TERMINAL_ID", "HC_TERMINAL_SOCKET")
SIDES = {"right": "right", "left": "left", "down": "below", "up": "above"}
MAX_REQUEST = 1 << 20
PATIENCE = 10
PASTE_KEY = "\x16"


class Refused(Exception):
    pass


def view(b):
    return {"id": b["id"], "tab": b["window"]["id"]}


class Panes:
    """the answers to one request"""

    def __init__(self, rex, caller):
        self.rex, self.caller = rex, caller
        self.ctx = rex.Ctx({})

    def close(self):
        if self.ctx._core is not None:
            self.ctx._core.close()

    def blocks(self):
        return [b for b in self.ctx.world.visible_blocks() if b["window"] and here(b)]

    def pane(self, value):
        ident = value.get("id") if isinstance(value, dict) else value
        found = next((b for b in self.blocks() if b["id"] == ident), None)
        if not found:
            raise Refused("there is no such pane on this machine")
        return found

    def side(self, params):
        side = params.get("direction")
        if not isinstance(side, str) or side not in SIDES:
            raise Refused("direction is right, left, down or up")
        return SIDES[side]

    def processes(self):
        """{pid: (parent, tty or None)}"""
        try:
            listed = subprocess.run(["ps", "-A", "-o", "pid=", "-o", "ppid=", "-o", "tty="], capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            return {}
        rows = [line.split() for line in listed.splitlines()]
        return {int(r[0]): (int(r[1]), None if r[2].startswith("?") else "/dev/" + r[2]) for r in rows if len(r) == 3}

    def hello(self, params):
        return {"name": "dactyl", "methods": [m for m in METHODS if m != "hello"]}

    def getCurrentPane(self, params):
        known = self.processes()
        owners = {known[b["rec"]["pid"]][1]: b for b in self.blocks() if b["rec"].get("pid") in known}
        owners.pop(None, None)
        found, pid = owners.get(params.get("tty")), self.caller.get("pid")
        seen = set()
        while not found and pid in known and pid not in seen:
            seen.add(pid)
            pid, tty = known[pid]
            found = owners.get(tty)
        return {"pane": view(found) if found else None}

    def listPanes(self, params):
        known = self.processes()
        return {"panes": [{**view(b), "tty": known.get(b["rec"].get("pid"), (0, None))[1],
                           "command": " ".join((b["rec"].get("foreground") or {}).get("argv") or []) or None} for b in self.blocks()]}

    def neighbor(self, params):
        b, side = self.pane(params.get("from")), self.side(params)
        root = (self.ctx.world.doc_tabs.get(b["window"]["raw"]) or {}).get("root") or {}
        address = rexlayout.neighbor(root, b["addr"], side)
        return {"pane": next((view(x) for x in self.blocks() if x["addr"] == address), None)}

    def split(self, params):
        b, side, argv, size = self.pane(params.get("from")), self.side(params), params.get("command"), params.get("size")
        if not isinstance(argv, list) or not argv or not all(isinstance(a, str) and "\0" not in a for a in argv) or not argv[0]:
            raise Refused("command is a list of strings, and the first is a program")
        if size is not None and (isinstance(size, bool) or not isinstance(size, (int, float)) or not 0 < size < 1):
            raise Refused("size is a fraction between 0 and 1, or null")
        me = os.path.join(self.rex.HERE, "dactyl")
        cwd = self.caller.get("cwd")
        cwd = cwd if isinstance(cwd, str) and os.path.isabs(cwd) and os.path.isdir(cwd) else os.getcwd()
        ratio = [] if size is None else ["--ratio", str(min(99, max(1, round(size * 100))))]
        done = subprocess.run([me, "split", "-b", b["id"], "--split", side, *ratio, "--cwd", cwd, "--", me, "pane-api", "--", *argv],
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=30)
        if done.returncode:
            raise Refused(done.stderr.strip() or "the pane was not split")
        return {}

    def sendText(self, params):
        text = params.get("text")
        if not isinstance(text, str):
            raise Refused("text is a string")
        b = self.pane(params.get("pane"))
        if text:
            deliver(self.rex, self.ctx, b, text)
        return {}

    def pasteKey(self, params):
        type_into(self.rex, self.ctx, self.pane(params.get("pane")), lambda pastes: PASTE_KEY)
        return {}

    def focusPane(self, params):
        focus(self.rex, self.ctx, self.pane(params.get("pane")))
        return {}


METHODS = ("hello", "getCurrentPane", "split", "listPanes", "neighbor", "sendText", "pasteKey", "focusPane")


def answer(rex, line):
    try:
        request = json.loads(line)
    except ValueError:
        request = None
    if not isinstance(request, dict):
        return {"id": None, "error": {"message": "the request is not a json object"}}
    ident, method = request.get("id"), request.get("method")
    if method not in METHODS:
        return {"id": ident, "error": {"message": "there is no such method"}}
    params, caller = (v if isinstance(v, dict) else {} for v in (request.get("params"), request.get("caller")))
    panes = Panes(rex, caller)
    try:
        return {"id": ident, "result": getattr(panes, method)(params)}
    except (rex.Fail, Refused) as e:
        return {"id": ident, "error": {"message": re.sub("^(rex|Error): ", "", str(e))}}
    except Exception as e:
        return {"id": ident, "error": {"message": f"{method} failed: {type(e).__name__}"}}
    finally:
        panes.close()


def mine(connection):
    """whether the program at the other end belongs to this user. elsewhere than on linux the folder's mode says so"""
    if not hasattr(socket, "SO_PEERCRED"):
        return True
    said = connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    return struct.unpack("3i", said)[1] == os.geteuid()


def talk(rex, connection):
    with connection:
        try:
            if not mine(connection):
                return
            data, end = b"", time.monotonic() + PATIENCE
            while b"\n" not in data:
                connection.settimeout(max(0.01, end - time.monotonic()))
                chunk = connection.recv(65536)
                if not chunk or len(data) > MAX_REQUEST:
                    return
                data += chunk
            reply = answer(rex, data.split(b"\n", 1)[0])
            connection.settimeout(PATIENCE)
            connection.sendall(json.dumps(reply).encode() + b"\n")
        except OSError:
            pass


def folder():
    base = os.environ.get("XDG_RUNTIME_DIR")
    return coreconn.private_dir(os.path.join(base, "dactyl-pane-api") if base else os.path.expanduser("~/.local/state/dactyl/pane-api"))


def listen():
    """a socket only this user can open, and its path. ones left by a killed server are removed"""
    home = folder()
    for name in os.listdir(home):
        old = os.path.join(home, name)
        try:
            with socket.socket(socket.AF_UNIX) as s:
                s.connect(old)
        except ConnectionRefusedError:
            try:
                os.unlink(old)
            except OSError:
                pass
        except OSError:
            pass
    path = os.path.join(home, f"{os.getpid()}-{secrets.token_hex(4)}.sock")
    server = socket.socket(socket.AF_UNIX)
    before = os.umask(0o177)
    try:
        server.bind(path)
    finally:
        os.umask(before)
    server.listen(16)
    return server, path


def running(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def serve(rex, server, path, program):
    """answer until the program that was given the socket has ended"""
    def stop(*_):
        remove(path)
        os._exit(0)

    signal.signal(signal.SIGTERM, stop)
    server.settimeout(1)
    try:
        while running(program):
            try:
                connection, _ = server.accept()
            except TimeoutError:
                continue
            threading.Thread(target=talk, args=(rex, connection), daemon=True).start()
    finally:
        remove(path)


def remove(path):
    try:
        os.unlink(path)
    except OSError:
        pass


def command(rex, verb, ctx, opts, pos):
    if not pos:
        raise rex.Fail(rex.USAGE, "rex: pane-api takes -- COMMAND")
    if ctx.machine:
        raise rex.unsupported("pane-api on another machine")
    if not rex.env_block(ctx, ctx.world.visible_blocks()):
        raise rex.Fail(rex.NOT_FOUND, "Error: pane-api runs in a dactyl terminal, and this is not one")
    ctx._core.close()
    ctx._core = None
    try:
        server, path = listen()
    except OSError as e:
        raise rex.Fail(rex.FAILED, f"rex: cannot listen on a socket: {e.strerror or e}")
    program = os.getpid()
    first = os.fork()
    if not first:
        # a grandchild, so the program never finds a child it did not start
        code = 1
        try:
            os.setsid()
            if os.fork():
                code = 0
            else:
                null = os.open(os.devnull, os.O_RDWR)
                for n in range(3):
                    os.dup2(null, n)
                serve(rex, server, path, program)
                code = 0
        finally:
            os._exit(code)
    os.waitpid(first, 0)
    server.close()
    env = {k: v for k, v in os.environ.items() if k not in HIDDEN}
    env[VARIABLE] = path
    try:
        os.execvpe(pos[0], pos, env)
    except OSError as e:
        raise rex.Fail(rex.FAILED, f"rex: cannot run {rex.shown(pos[0])}: {e.strerror}")
