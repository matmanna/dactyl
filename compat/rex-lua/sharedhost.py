"""the process behind all open blocks of one lua plugin

it runs the plugin's lua, with its timers, commands and server calls. each block is a sharedpane.py in its own terminal,
connected over a socket. the first block starts it and it ends with the last one. shared.lua is the lua side.
"""
import collections
import hashlib
import json
import os
import selectors
import signal
import socket
import subprocess
import sys
import threading
import time
import traceback
import uuid

import blockapi
import hostos
import luablock
import luahost as lua
import plugins
import sandbox

HERE = os.path.dirname(os.path.realpath(__file__))
CODE = ("sharedhost.py", "sharedpane.py", "luablock.py", "luahost.py", "rex.lua", "shared.lua", "helpers.lua")
REFRESH = 0.1
STUCK_AFTER, SILENT_AFTER = 1.0, 3.0
# what differs between the terminals of two blocks. os.getenv gives a block its own
TERMINAL = ("DC_TERMINAL_ID", "DC_TERMINAL_SOCKET", "PWD", "REX_BLOCK", "REX_SESSION")
MARK = "DACTYL_PLUGIN_HOST"
# events that a pane finds in its own input
LOCAL = {"mouse", "paste", "focus", "resize"}
# answered once what was asked for is over
LATER = object()


def key_of(config, name):
    """names the one process for a plugin: another core, configuration file, limit or version of dactyl has its own"""
    settings = sorted((k, v) for k, v in os.environ.items()
                      if k in ("DACTYL_LUA_BIN", "DACTYL_LUA_DCORE", "XDG_STATE_HOME", "XDG_CONFIG_HOME"))
    code = [plugins.stamp(os.path.join(HERE, f)) for f in CODE]
    text = json.dumps([os.path.realpath(config), name, blockapi.core_path(), settings, sandbox.settings(), HERE, code])
    return hashlib.sha256(text.encode()).hexdigest()[:24]


def connect(config, name):
    """a connection to the plugin's process, which is started when there is none"""
    key = key_of(config, name)
    path = os.path.join(plugins.runtime_dir(), key + ".sock")
    with plugins.locked(key + ".lock"):
        s = blockapi.connect(path, None)
        if s:
            return s
        if os.path.exists(path):
            os.unlink(path)
        server = socket.socket(socket.AF_UNIX)
        old = os.umask(0o177)
        try:
            server.bind(path)
        finally:
            os.umask(old)
        server.listen(64)
        start(server, config, name, key)
        server.close()
        return blockapi.connect(path, None)


def start(server, config, name, key):
    """a process that does not belong to the terminal of the block that happened to be first, also by its environment"""
    env = {k: v for k, v in os.environ.items() if k not in TERMINAL + ("DC_SCOPE",)}
    fd = server.fileno()
    child = os.fork()
    if child:
        os.waitpid(child, 0)
        return
    try:
        log = os.open(log_path(name), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        subprocess.Popen([sys.executable, "-B", os.path.join(HERE, "sharedhost.py"), str(fd), config, name, key], env=env,
                         stdin=subprocess.DEVNULL, stdout=log, stderr=log, pass_fds=(fd,), start_new_session=True)
    finally:
        os._exit(0)


def log_path(name):
    return os.path.join(luablock.private_dir(luablock.state_dir()), "plugin-%s.log" % name)


def over(macproc, pid):
    try:
        return macproc.process(pid).zombie
    except ProcessLookupError:
        return True
    except OSError:
        return False


def end_strays(pid, instance):
    """the commands of a plugin process that was killed. they are in its session and carry its mark"""
    if hostos.MAC:
        import macproc
        hidden = []
        for entry in macproc.pids():
            try:
                if entry == pid or os.getsid(entry) != pid:
                    continue
                env = macproc.arguments(entry)[1]
                if env.get(MARK) == instance:
                    os.kill(entry, signal.SIGTERM)
                elif not env:
                    hidden.append(entry)
            except OSError:
                continue
        # macos hides the environment of its own programs. the session of a process that has ended can only be the old one
        end = time.monotonic() + 1
        while hidden and not over(macproc, pid) and time.monotonic() < end:
            time.sleep(0.02)
        for entry in hidden if hidden and over(macproc, pid) else []:
            try:
                if os.getsid(entry) == pid:
                    os.kill(entry, signal.SIGTERM)
            except OSError:
                continue
        return
    mark = ("%s=%s" % (MARK, instance)).encode()
    for entry in os.listdir("/proc") if os.path.isdir("/proc") else []:
        try:
            if entry.isdigit() and os.getsid(int(entry)) == pid:
                with open("/proc/%s/environ" % entry, "rb") as f:
                    if mark in f.read().split(b"\0"):
                        os.kill(int(entry), signal.SIGTERM)
        except OSError:
            continue


class Pipe:
    """a descriptor that is written to as far as it takes it, and the rest later"""

    def __init__(self, sel, fd, lost, on_read=None):
        self.sel, self.fd, self.lost, self.on_read = sel, fd, lost, on_read
        self.left = bytearray()
        self.open = True
        os.set_blocking(fd, False)
        if on_read:
            sel.register(fd, selectors.EVENT_READ, self.ready)

    def ready(self):
        if self.left:
            self.push()
        if self.open and self.on_read:
            self.on_read()

    def send(self, line):
        if not self.open:
            return
        waiting = bool(self.left)
        self.left += line
        if not waiting:
            self.push()

    def push(self):
        waited = self.sel.get_map().get(self.fd)
        try:
            while self.left:
                del self.left[:os.write(self.fd, self.left)]
        except BlockingIOError:
            pass
        except OSError:
            self.left.clear()
            self.lost()
            return
        reading = selectors.EVENT_READ if self.on_read else 0
        want = reading | (selectors.EVENT_WRITE if self.left else 0)
        if not waited and want:
            self.sel.register(self.fd, want, self.ready)
        elif waited and not want:
            self.sel.unregister(self.fd)
        elif waited and waited.events != want:
            self.sel.modify(self.fd, want, self.ready)

    def close(self):
        if self.open:
            self.open = False
            if self.fd in self.sel.get_map():
                self.sel.unregister(self.fd)

    def flush(self, seconds):
        end = time.monotonic() + seconds
        while self.open and self.left and time.monotonic() < end:
            self.push()
            time.sleep(0.005)


class Pane:
    def __init__(self, number, sock):
        self.number, self.sock = number, sock
        self.pipe = None
        self.buf = b""
        self.env, self.cwd, self.space = {}, None, None
        self.opened = None
        # a session that is not there yet, so the block hears all of them
        self.pending = False
        # what came before the plugin had loaded
        self.early = []
        self.admitted = False
        self.gone_at = None
        self.events = set()


class Plugin(lua.Host):
    op_block_options = luablock.Block.op_block_options
    op_block_lock = luablock.Block.op_block_lock
    op_block_unlock = luablock.Block.op_block_unlock

    def __init__(self, server, config, name, key):
        super().__init__({"all": True})
        self.server, self.config, self.name, self.key = server, config, name, key
        self.instance = uuid.uuid4().hex
        self.panes, self.last_pane = {}, 0
        # the block a request is for, or None
        self.pane = None
        self.to_lua = None
        self.loaded = None
        self.decl = None
        self.locks = {}
        self.waits, self.event_waits = {}, {}
        self.recent = collections.deque(maxlen=256)
        self.began = {}
        self.busy_since = self.running = None
        self.heard_at = time.monotonic()
        self.cpu_at = self.cpu_look = None
        self.silent = False
        self.idles = 0
        self.refresh_at, self.refreshed = None, 0.0
        self.watch = None
        self.asked = 0
        self.reporting = False
        self.started = time.monotonic()
        self.settled = False
        self.spare, self.done = [], collections.deque()
        self.why = None
        self.ending = False
        self.feeds = {}
        self.wake, self.wake_end = os.pipe()
        os.set_blocking(self.wake, False)
        os.set_blocking(self.wake_end, False)

    # ---- its life

    def run(self):
        os.environ[MARK] = self.instance
        for name in TERMINAL:
            os.environ.pop(name, None)
        self.boot = {"mode": "block", "kind": "block", "plugin": self.name, "config": self.config, "origin": "block"}
        lua.add_managed(self.boot)
        self.box = sandbox.Box(self.boot)
        self.server.setblocking(False)
        self.sel.register(self.server, selectors.EVENT_READ, self.on_accept)
        self.sel.register(self.wake, selectors.EVENT_READ, self.on_wake)
        signal.signal(signal.SIGTERM, lambda *_: self.leave(True))
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        interpreter = lua.find_lua()
        try:
            self.lua, self.lua_r, lua_w = self.box.start(interpreter, os.path.join(HERE, "rex.lua"))
        except (OSError, subprocess.SubprocessError) as e:
            self.why = "cannot start %s: %s" % (interpreter, getattr(e, "strerror", None) or e)
            self.fall()
        self.lua_w = lua_w
        self.to_lua = Pipe(self.sel, lua_w, lambda: None)
        self.sel.register(self.lua_r, selectors.EVENT_READ, self.on_lua_bytes)
        while True:
            self.pump(self.tick())

    def tick(self):
        """do what is due, and return how long there is nothing to do"""
        now = time.monotonic()
        while self.cbq:
            cb, data = self.cbq.pop(0)
            self.tell({"cb": cb, "data": data})
        due = [self.check_lua(now), self.check_panes(now)]
        for rq in list(self.waits):
            ended, look_at = luablock.Block.waited(self, rq)
            if ended:
                del ended["kind"]
                self.tell(dict(ended, rq=rq))
            else:
                due.append(look_at)
        self.hand_out_events()
        for rq, w in list(self.event_waits.items()):
            if self.core_gone:
                del self.event_waits[rq]
                self.tell({"rq": rq, "ok": False, "err": "dactyl-core went away", "raise": True})
            elif w["end"] is not None and now >= w["end"]:
                del self.event_waits[rq]
                self.tell({"rq": rq, "ok": True})
            else:
                due.append(w["end"])
        for i, t in list(self.timers.items()):
            if t["active"] and t["due"] <= now:
                # one that lua has not come to yet is not sent again
                if t.get("sent") != self.idles or not self.busy_since:
                    t["sent"] = self.idles
                    self.tell({"timer": i})
                t["active"], t["due"] = bool(t["interval"]), now + (t["interval"] or 0)
            if t["active"]:
                due.append(t["due"])
            else:
                del self.timers[i]
        if self.refresh_at is not None and now >= self.refresh_at:
            self.refresh_at, self.refreshed = None, now
            self.tell({"refresh": True})
        due.append(self.refresh_at)
        if self.watch:
            self.look()
            due.append(self.watch.due)
        due = [at for at in due if at is not None]
        return max(0.0, min(due) - time.monotonic()) if due else None

    def check_lua(self, now):
        """end lua that only burns cpu, and say in the panes when it does not come back"""
        if self.busy_since is None:
            self.cpu_at = None
            return None
        # its last lines may be waiting to be read
        if now - self.heard_at >= SILENT_AFTER and not self.silent:
            self.silent = True
            self.notice("%s is not answering. ctrl+c closes this block." % self.name)
        limit = self.box.conf["cpu_seconds"]
        step = min(1.0, limit / 2) if limit else 1.0
        if limit and (self.cpu_look is None or now >= self.cpu_look):
            self.cpu_look = now + step
            used = self.box.cpu()
            if self.cpu_at is None:
                self.cpu_at = used
            elif used - self.cpu_at >= limit:
                self.box.end(self, "it ran for %d seconds of cpu time without returning to the host (cpu_seconds)" % limit)
        return min(now + step, self.cpu_look or now + step)

    def check_panes(self, now):
        """forget a block whose terminal is gone, also when its close callback does not end"""
        due = None
        for pane in list(self.panes.values()):
            if pane.gone_at is None:
                continue
            if now < pane.gone_at + STUCK_AFTER:
                due = min(due or pane.gone_at + STUCK_AFTER, pane.gone_at + STUCK_AFTER)
            elif self.running == pane.number and self.busy_since and now - self.heard_at >= STUCK_AFTER \
                    and any(p.gone_at is None for p in self.panes.values()):
                self.why = "it did not come back from a callback, and was stopped with ctrl+c"
                self.fall()
            else:
                self.tell({"to": pane.number, "forget": True})
                self.drop(pane, 1)
        return due

    def leave(self, now=False):
        """end with the last block. one that is opening at this moment is still taken"""
        if self.ending:
            return
        with plugins.locked(self.key + ".lock"):
            if not now:
                self.on_accept()
                if self.panes:
                    return
            self.ending = True
            self.unlisten()
        self.shutdown(0)

    def unlisten(self):
        try:
            os.unlink(os.path.join(plugins.runtime_dir(), self.key + ".sock"))
        except (OSError, plugins.Error):
            pass
        self.server.close()

    def broadcast(self, message):
        for pane in list(self.panes.values()):
            if pane.gone_at is None and pane.pipe:
                pane.pipe.send(json.dumps(message).encode() + b"\n")

    def notice(self, text):
        self.broadcast({"op": "notice", "text": text})

    def part(self, message):
        """end, with a last message to every block"""
        self.ending = True
        self.broadcast(message)
        with plugins.locked(self.key + ".lock"):
            self.unlisten()
        for pane in list(self.panes.values()):
            if pane.pipe:
                pane.pipe.flush(1)
        if self.lua and self.lua.poll() is None and message["op"] != "failed":
            self.lua.kill()
        super().shutdown(0)

    def fall(self):
        """the plugin's lua is gone or was ended"""
        why = self.why or "it stopped"
        self.op_block_log({"op": "", "text": "stopped: " + why})
        if self.decl:
            if any(p.gone_at is None for p in self.panes.values()):
                plugins.crashed(self.decl, {"settings": self.loaded["settings"]}, time.monotonic() - self.started, why,
                                plugins.program_stamp(self.decl, self.config), self.instance)
            self.part({"op": "crashed"})
        self.part({"op": "failed", "text": "%s stopped while it was loading: %s" % (self.name, why)})

    def shutdown(self, code):
        if not self.ending:
            self.fall()
        super().shutdown(code)

    # sandbox.Box takes a block off the screen before it says why it ends it
    def restore(self):
        pass

    def op_block_log(self, req):
        text = luablock.clean(req.get("text"))
        if "op" not in req:
            self.why = text.partition(" was ended: ")[2] or text
        with os.fdopen(os.open(log_path(self.name), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a") as f:
            f.write(time.strftime("%H:%M:%S ") + text + "\n")

    # ---- the configuration file

    def look(self):
        """start the plugin again when its files changed and still load, or it was asked for"""
        if time.monotonic() < self.watch.due:
            return
        why = self.watch.poll()
        st = plugins.state_of(self.decl)
        if not self.settled and time.monotonic() - self.started >= plugins.timing(self.loaded)[1]:
            self.settled = True
            if st["crashes"]:
                plugins.change_state(self.decl, plugins.healthy)
        if st.get("asked", 0) != self.asked:
            self.part({"op": "reload"})
        if not why or self.reporting:
            return
        if [plugins.digest(f) for f in self.watch.files] == self.digests:
            self.notice(None)
            return
        self.reporting = True

        def work():
            self.done.append(plugins.report(self.config))
            self.rouse()

        threading.Thread(target=work, daemon=True).start()

    def on_report(self, found):
        self.reporting = False
        mine = [i for i in found["issues"] if i.get("plugin") in (None, self.name)]
        broken = plugins.error_of({"issues": mine})
        if not broken and self.name in found["broken"]:
            broken = "the entry for %s has a mistake" % self.name
        if broken:
            text = "Still running the old version. " + broken
            self.op_block_log({"op": "", "text": text})
            return self.notice(text)
        decl = plugins.declarations(found).get(self.name)
        file = os.path.basename(self.config)
        if not decl:
            self.part({"op": "parked", "text": "%s is no longer declared in %s." % (self.name, file)})
        if not decl.get("enabled", True):
            self.part({"op": "parked", "text": "%s is disabled in %s." % (self.name, file)})
        self.part({"op": "reload"})

    # ---- panes

    def on_accept(self):
        while True:
            try:
                sock, _ = self.server.accept()
            except OSError:
                return
            self.last_pane += 1
            pane = self.panes[self.last_pane] = Pane(self.last_pane, sock)
            pane.pipe = Pipe(self.sel, sock.fileno(), lambda pane=pane: self.lost(pane), lambda pane=pane: self.on_pane(pane))

    def on_pane(self, pane):
        try:
            data = os.read(pane.pipe.fd, 65536)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if not data:
            return self.lost(pane)
        pane.buf += data
        while b"\n" in pane.buf:
            line, pane.buf = pane.buf.split(b"\n", 1)
            if pane.opened is None:
                first = json.loads(line)
                pane.opened, pane.env, pane.cwd = first["open"], first["env"], first["cwd"]
                pane.space, pane.pending = str(pane.opened["session_id"]).partition(":")[2], first["pending"]
                self._sid = self._sid or pane.space
                if self.loaded:
                    self.admit(pane)
            else:
                # an answer has the number of its request. anything else is about the block
                line = line if line.startswith(b'{"rq"') else b'{"to":%d,%s' % (pane.number, line[1:])
                if pane.admitted:
                    self.write(line)
                else:
                    pane.early.append(line)

    def admit(self, pane):
        pane.pipe.send(json.dumps({
            "op": "hello", "decl": self.decl, "settings": self.loaded["settings"], "files": self.watch.files,
            "instance": self.instance, "pid": os.getpid()}).encode() + b"\n")
        here = {k: pane.env[k] for k in TERMINAL if k in pane.env}
        self.tell({"open": dict(pane.opened, number=pane.number, here=here)})
        pane.admitted = True
        for line in pane.early:
            self.write(line)
        pane.early = []

    def lost(self, pane):
        if pane.gone_at is not None or pane.number not in self.panes:
            return
        pane.gone_at = time.monotonic()
        pane.pipe.close()
        if pane.opened is None or not self.loaded:
            return self.drop(pane, 0)
        self.tell({"to": pane.number, "end": True})

    def drop(self, pane, code):
        """the block is closed: end its commands, and the plugin with the last block"""
        if self.panes.pop(pane.number, None) is None:
            return
        if pane.gone_at is None:
            pane.pipe.send(b'{"op": "closed", "code": %d}\n' % code)
            pane.pipe.flush(1)
        pane.pipe.close()
        pane.sock.close()
        mine = [i for i, p in self.procs.items() if getattr(p, "block", None) == pane.number]
        sandbox.stop_commands([self.procs[i] for i in mine])
        for rq in [rq for rq, w in self.waits.items() if w["proc"] and w["proc"] in [self.procs[i] for i in mine]]:
            del self.waits[rq]
        if not self.panes:
            self.leave()

    def op_closed(self, req):
        if self.pane:
            self.drop(self.pane, int(req.get("code") or 0))

    def op_refused(self, req):
        if self.pane:
            self.pane.pipe.send(json.dumps({"op": "failed", "text": req.get("text")}).encode() + b"\n")
            self.drop(self.pane, 1)

    # ---- lua

    def write(self, line):
        if self.busy_since is None:
            self.busy_since = self.heard_at = time.monotonic()
        self.to_lua.send(line + b"\n")

    def tell(self, message):
        self.write(json.dumps(message).encode())

    def on_lua_bytes(self):
        data = os.read(self.lua_r, 262144)
        if not data:
            code = self.lua.wait()
            self.box.ended(self, code)
            self.why = self.why or ("killed by signal %d" % -code if code < 0 else "exited with status %d" % code)
            self.fall()
        self.heard_at = time.monotonic()
        self.cpu_at = None
        if self.silent:
            self.silent = False
            self.notice(None)
        self.lua_buf += data
        if len(self.lua_buf) > sandbox.MAX_REQUEST:
            self.box.end(self, "it sent the host more than %d MB in one call" % (sandbox.MAX_REQUEST >> 20))
        *lines, self.lua_buf = self.lua_buf.split(b"\n")
        for line in lines:
            self.take_line(line)

    def take_line(self, line):
        kind = line[:1]
        if kind == b".":
            self.busy_since = self.running = None
            self.idles += 1
        elif kind in b"+!":
            self.running = int(line[1:])
            self.busy_since = self.busy_since or time.monotonic()
            if kind == b"+":
                self.began[self.running] = self.seq
        elif kind == b">":
            self.box.count(self, {})
            number, _, rest = line[1:].partition(b" ")
            pane = self.panes.get(int(number))
            if pane and pane.gone_at is None:
                pane.pipe.send(rest + b"\n")
            else:
                # nobody is there to answer, and the callback goes on
                rq = json.loads(rest.decode("utf-8", "replace")).get("rq")
                if rq:
                    self.tell({"rq": rq, "ok": True})
        else:
            request = json.loads(line.decode("utf-8", "replace"))
            self.box.count(self, request)
            self.answer(request)

    def answer(self, req):
        rq = req.get("rq")
        self.pane = self.panes.get(req.get("block"))
        try:
            value = getattr(self, "op_" + req["op"])(req)
            # asked before the lua side has numbers
            if req["op"] == "init":
                self.tell({"ok": True, "v": value})
        except lua.Failure as e:
            if rq:
                self.tell({"rq": rq, "ok": False, "err": lua.coded(str(e)), "raise": e.raise_in_lua})
            return
        if rq:
            self.tell({"rq": rq, "later": True} if value is LATER else {"rq": rq, "ok": True, "v": value})

    def op_loaded(self, req):
        self.loaded = {k: req.get(k) for k in ("settings", "files", "issues")}
        for k in self.loaded:
            self.loaded[k] = self.loaded[k] or []
        self.decl = req["declared"]
        st = plugins.state_of(self.decl)
        if st["state"] in ("gave_up", "crashed"):
            self.watch = plugins.Watch(plugins.watched(self.config, self.loaded))
            for pane in self.panes.values():
                if pane.opened:
                    self.admit(pane)
            self.part({"op": "crashed"})
        if st["crashes"]:
            plugins.change_state(self.decl, lambda st: st.update(state="ready"))
        self.asked = st.get("asked", 0)
        self.watch = plugins.Watch(plugins.watched(self.config, self.loaded),
                                   plugins.setting(self.loaded, "dactyl.watch", True) is not False)
        self.digests = [plugins.digest(f) for f in self.watch.files]
        self.hear(None, req.get("listening") or [])
        for pane in list(self.panes.values()):
            if pane.opened:
                self.admit(pane)

    def op_load_failed(self, req):
        self.part({"op": "failed", "text": req.get("text")})

    def op_refresh(self, req):
        self.refresh_at = self.refresh_at or max(time.monotonic(), self.refreshed + REFRESH)

    # ---- requests that are answered at once

    def surroundings(self):
        return (dict(self.pane.env, **{MARK: self.instance}), self.pane.cwd) if self.pane else (os.environ, None)

    def fs_path(self, req):
        path = super().fs_path(req)
        return os.path.join(self.pane.cwd, path) if self.pane else path

    def start_proc(self, argv, opts, streaming):
        number, proc = super().start_proc(argv, opts, streaming)
        proc.block = self.pane.number if self.pane and self.own else None
        return number, proc

    def give(self, p, text):
        self.feeds[p] = {"left": bytearray(text.encode()), "asked": [], "close": True}
        self.push(p)

    def push(self, p):
        """write to a command what it takes now. false when it stopped reading"""
        feed, fd = self.feeds[p], p.popen.stdin.fileno()
        os.set_blocking(fd, False)
        lost = False
        try:
            while feed["left"]:
                del feed["left"][:os.write(fd, feed["left"])]
        except BlockingIOError:
            if fd not in self.sel.get_map():
                self.sel.register(fd, selectors.EVENT_WRITE, lambda: self.push(p))
            return True
        except OSError:
            lost = True
        if fd in self.sel.get_map():
            self.sel.unregister(fd)
        del self.feeds[p]
        for rq in feed["asked"]:
            self.tell({"rq": rq, "ok": False, "err": "standard input is closed"} if lost else {"rq": rq, "ok": True, "v": True})
        if feed["close"]:
            p.popen.stdin.close()
        return not lost

    def op_proc_write(self, req):
        p = self.procs[req["id"]]
        if not p.popen.stdin or p.popen.stdin.closed or p in self.feeds and self.feeds[p]["close"]:
            raise lua.Failure("standard input is closed")
        waiting = p in self.feeds
        feed = self.feeds.setdefault(p, {"left": bytearray(), "asked": [], "close": False})
        feed["left"] += str(req.get("data") or "").encode()
        if not waiting:
            if not self.push(p):
                raise lua.Failure("standard input is closed")
            if p not in self.feeds:
                return True
        feed["asked"].append(req["rq"])
        return LATER

    def op_proc_close_stdin(self, req):
        p = self.procs[req["id"]]
        if p in self.feeds:
            self.feeds[p]["close"] = True
        else:
            super().op_proc_close_stdin(req)

    def op_timer(self, req):
        if sum(1 for t in self.timers.values() if t["active"]) >= lua.MAX_TIMERS:
            self.why = "it had more than %d timers at once" % lua.MAX_TIMERS
            self.fall()
        super().op_timer(req)

    def op_block_emit(self, req):
        schema, payload = req.get("schema"), req.get("payload") or {}
        bad = schema is not None and blockapi.mismatch(payload, schema, empty=True)
        if bad:
            raise lua.Failure('the fields of "%s" do not match: %s' % (req.get("event"), bad.replace("argument", "field")))
        if self.pane and self.pane.gone_at is None:
            self.pane.pipe.send(json.dumps({"op": "block_emit", "event": req.get("event"), "payload": payload}).encode() + b"\n")

    # ---- requests that wait

    @property
    def own(self):
        return self.request_own

    request_own = False

    def wait_for(self, rq, proc=None, once=False, seconds=None):
        self.waits[rq] = {"proc": proc, "once": once, "nap": 0.001,
                          "end": None if seconds is None else time.monotonic() + float(seconds)}
        return LATER

    def op_exec(self, req):
        self.request_own = bool(req.get("own"))
        number, proc = self.start_proc(req.get("argv"), req.get("opts") or {}, False)
        return self.wait_for(req["rq"], proc, not proc.detach and number)

    def op_exec_start(self, req):
        self.request_own = bool(req.get("own"))
        return super().op_exec_start(req)

    def op_sleep(self, req):
        return self.wait_for(req["rq"], seconds=req.get("seconds") or 0)

    def op_proc_wait(self, req):
        return self.wait_for(req["rq"], self.procs[req["id"]], seconds=req.get("seconds"))

    def offload(self, req, work):
        """a call that may take long, or that ends in another block of this plugin, on a thread"""
        host = self.spare.pop() if self.spare else lua.Host({})
        host._sid, host.pending = (self.pane.space, self.pane.pending) if self.pane else (self._sid, False)
        opened = self.pane.opened if self.pane else {}
        host.boot = {"config": self.config, "client_id": opened.get("client_id"), "block_id": opened.get("block_id")}
        host.opts = {"block": opened.get("block_id")}
        around = self.surroundings()
        host.surroundings = lambda: around
        host.blobs, host.copies, host.script, host.ports_of = self.blobs, self.copies, self.script, self.ports_of

        def run():
            try:
                reply = {"ok": True, "v": work(host)}
                self.spare.append(host)
            except lua.Failure as e:
                reply = {"ok": False, "err": lua.coded(str(e)), "raise": e.raise_in_lua}
                self.spare.append(host)
            except (Exception, SystemExit) as e:
                reply = {"ok": False, "err": "the call failed: %s" % e}
            self.done.append((req["rq"], reply))
            self.rouse()

        threading.Thread(target=run, daemon=True).start()
        return LATER

    def rouse(self):
        try:
            os.write(self.wake_end, b"x")
        except BlockingIOError:
            pass

    def on_wake(self):
        os.read(self.wake, 4096)
        while self.done:
            item = self.done.popleft()
            if isinstance(item, dict):
                self.on_report(item)
            else:
                self.tell(dict(item[1], rq=item[0]))

    def op_call(self, req):
        method, args = req.get("method"), req.get("args") or {}
        # what other scripts ask comes to this process, and a thread's host hears none of it
        if method in ("client.set_label", "client.reply"):
            return super().op_call(req)
        if method == "client.keymap" and args.get("actions") is not None:
            self.declare(args["actions"])
            req = dict(req, args={})
        return self.offload(req, lambda host: host.op_call(req))

    def op_exec_session(self, req):
        return self.offload(req, lambda host: host.op_exec_session(req))

    def op_servers(self, req):
        return self.offload(req, lambda host: host.op_servers(req))

    def op_login_path(self, req):
        def work(host):
            host.box = self.box
            return host.op_login_path(req)
        return self.offload(req, work)

    # ---- events of the core

    def hear(self, pane, names):
        names = [n for n in names if n not in LOCAL]
        if names:
            self.subscribe(names)
        self.handlers.update(names)
        if pane:
            pane.events.update(names)

    def op_listen(self, req):
        self.hear(self.pane, req.get("events") or [])

    def emit(self, name, payload, block_id=None, space=None, server=False, **more):
        super().emit(name, payload, block_id, space, server, **more)
        self.events[-1]["space"] = None if server else space

    def hand_out_events(self):
        events, self.events = self.events, []
        for e in events:
            space = e.get("space")
            to = [n for n, p in self.panes.items() if p.gone_at is None and (not space or p.pending or p.space == space)]
            if not to:
                continue
            for rq, w in self.event_waits.items():
                if (w["space"] is None or not space or w["space"] == space) and self.match(e, w["event"], w["fields"]):
                    self.give_event(rq, w, e)
                    break
            if not e.get("consumed"):
                self.recent.append(e)
                names = [n for n in e["names"] if n in self.handlers]
                if names:
                    self.tell({"names": names, "ev": e["ev"], "ctx": e["ctx"], "to": to})

    def give_event(self, rq, w, e):
        self.event_waits.pop(rq, None)
        if not w["peek"]:
            e["consumed"] = True
        left = max(0.0, w["end"] - time.monotonic()) if w["end"] is not None else None
        self.tell({"rq": rq, "ok": True, "v": {"ev": e["ev"], "ctx": e["ctx"], "seq": e["seq"], "left": left}})

    def op_wait(self, req):
        self.subscribe([req["event"]])
        timeout = req.get("timeout")
        w = {"event": req["event"], "fields": req.get("fields"), "peek": req.get("peek"),
             "space": self.pane.space if self.pane and not self.pane.pending else None,
             "end": time.monotonic() + float(timeout) if timeout is not None else None}
        # one that came since the callback began counts
        after = max(req.get("after") or 0, self.began.get(self.pane.number if self.pane and req.get("own") else 0, 0))
        self.event_waits[req["rq"]] = w
        for e in self.recent:
            if e["seq"] > after and not e.get("consumed") and self.match(e, w["event"], w["fields"]):
                self.later_event(req["rq"], w, e)
                break
        return LATER

    def later_event(self, rq, w, e):
        """after the line that says the answer comes later"""
        self.event_waits.pop(rq)
        if not w["peek"]:
            e["consumed"] = True
        left = max(0.0, w["end"] - time.monotonic()) if w["end"] is not None else None
        self.done.append((rq, {"ok": True, "v": {"ev": e["ev"], "ctx": e["ctx"], "seq": e["seq"], "left": left}}))
        self.rouse()

    def op_consume(self, req):
        for e in self.recent:
            if e["seq"] == req.get("seq"):
                e["consumed"] = True


def main(fd, config, name, key):
    try:
        Plugin(socket.socket(fileno=int(fd)), config, name, key).run()
    except Exception:
        traceback.print_exc()
    os._exit(1)


if __name__ == "__main__":
    main(*sys.argv[1:])
