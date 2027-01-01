"""what runs in the terminal of a rex plugin's block: it copies bytes between the pane and the plugin's terminal
stream, and answers the calls made to the block. pluginhost.py runs the program itself"""
import contextlib
import errno
import fcntl
import json
import os
import re
import select
import signal
import socket
import struct
import sys
import termios
import time

import blockapi
import pluginhost
import plugins
import sharedpictures
from rexplugin import MAX_LINE

INPUT, RESIZE = 1, 2
CONNECT, CELL_WAIT, NO_REASON = 20.0, 0.3, 2.0
SHOWN_WAIT, SHOWN_POLL, SETTLE = 2.0, 0.1, 0.2
SHRUNK = 0.1
AT_ONCE = 0.03
MAX_WAITING = 1 << 20
CELL = re.compile(rb"\x1b\[6;(\d+);(\d+)t")
CELL_PART = re.compile(rb"\x1b(\[(6(;\d*){0,2})?)?$")
FOCUS_MODE = re.compile(rb"\x1b\[\?(?:\d+;)*1004(?:;\d+)*([hl])")
PICTURE = re.compile(rb"\x1b_G(?![^;\x1b]*a=[qd])[^;\x1b]*[;\x1b]")
PICTURES = "\x1b_Ga=d,d=A,q=2;\x1b\\"
LEAVE = (PICTURES + "\x1b[?1049l\x1b[<99u\x1b[>4;0m\x1b[?1004l\x1b[?1015l\x1b[?1016l\x1b[?2026l\x1b[?1l\x1b>\x1b[r\x1b[0 q"
         + plugins.RESET)


class Stream:
    def __init__(self, number, fd):
        self.number, self.fd = number, fd
        self.count, self.over = 0, False
        # when something was last read, drawn or said about its end
        self.last = time.monotonic()
        self.end = None
        self.pictures = sharedpictures.Pictures()
        os.set_blocking(fd, False)


class Block(plugins.Block):
    def __init__(self, *args):
        super().__init__(*args)
        terminal = os.environ.get("DC_TERMINAL_SOCKET")
        self.core = os.path.realpath(terminal) if terminal else blockapi.core_path()
        self.host, self.buffer, self.fds = None, b"", []
        self.stream, self.out = None, bytearray()
        self.joined, self.draws, self.paused, self.opening = None, False, False, False
        self.server, self.callers, self.subscribers, self.calls = None, {}, set(), {}
        self.call_number = 0
        self.size, self.cell, self.asked_cell, self.held = None, (0, 0), 0.0, b""
        self.want_open = False
        self.may_open, self.next_look, self.first_look = not os.environ.get("DC_TERMINAL_ID"), 0.0, None
        self.program_focus, self.tail = False, b""
        self.viewers, self.heard, self.shrink_at, self.grow_at = None, b"", None, None
        self.intro = self.closing = False

    # ---- the pane

    def line(self, text):
        self.say("".join(c if c.isprintable() or c == "\t" else "?" for c in text) + "\x1b[K\r\n")

    def clean(self):
        """an empty screen with every mode the program set turned off"""
        self.say(LEAVE + "\x1bc\x1b]2;%s\x07" % self.title + plugins.resume_report(self.command_line))
        self.shown = None

    def write(self, data):
        while data:
            data = data[os.write(1, data):]

    def look_at_size(self):
        """tell the program when the pane changes size. the cell size is asked of the terminal, whose pty says 0"""
        try:
            rows, cols, wide, high = struct.unpack("HHHH", fcntl.ioctl(0, termios.TIOCGWINSZ, b"\0" * 8))
        except OSError:
            return
        now = (cols or 80, rows or 24)
        if now == self.size:
            return
        self.size = now
        if wide and high:
            self.cell = (wide // now[0], high // now[1])
        else:
            self.asked_cell = time.monotonic()
            self.say("\x1b[16t")
        self.resized()

    def resized(self):
        if self.stream:
            self.frame(RESIZE, struct.pack(">IIII", *self.size, *self.cell))

    def watch_viewers(self):
        """ask dactyl-core to say when a window comes to this pane. it keeps no pictures, so each has to be drawn again"""
        self.viewers = blockapi.connect(self.core, 1)
        if self.viewers:
            wanted = {"extras": ["client"], "terminal": os.environ["DC_TERMINAL_ID"]}
            with contextlib.suppress(OSError):
                self.viewers.sendall(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "events.subscribe", "params": wanted}).encode() + b"\n")

    def from_viewers(self):
        try:
            data = self.viewers.recv(65536)
        except OSError:
            data = b""
        if not data:
            self.viewers.close()
            self.viewers = None
            return
        *lines, self.heard = (self.heard + data).split(b"\n")
        for line in lines:
            said = json.loads(line).get("params") or {}
            if said.get("type") == "client" and said["data"].get("change") == "attached":
                self.shrink_at = time.monotonic() + SETTLE

    def redraw(self):
        """one row less and back: programs skip a resize to the size they have"""
        now = time.monotonic()
        if self.shrink_at and now >= self.shrink_at:
            self.shrink_at = None
            if self.stream and self.size[1] > 1:
                self.frame(RESIZE, struct.pack(">IIII", self.size[0], self.size[1] - 1, *self.cell))
                self.grow_at = now + SHRUNK
        elif self.grow_at and now >= self.grow_at:
            self.grow_at = None
            self.resized()

    def frame(self, kind, payload):
        self.out += struct.pack(">BI", kind, len(payload)) + payload

    def take_cell(self, data):
        """data without the terminal's answer about its cells"""
        if not self.asked_cell:
            return data
        data, self.held = self.held + data, b""
        found = CELL.search(data)
        if found:
            self.asked_cell = 0.0
            cell = (int(found[2]), int(found[1]))
            if cell != self.cell:
                self.cell = cell
                self.resized()
            return data[:found.start()] + data[found.end():]
        part = CELL_PART.search(data)
        if part and len(data) > 1:
            self.held = data[part.start():]
            return data[:part.start()]
        return data

    def typed(self, data):
        data = self.take_cell(data)
        for mark, action in ((b"\x1b[I", "in"), (b"\x1b[O", "out")):
            if mark in data:
                self.ask({"do": "event", "type": "focus", "payload": {"action": action}})
                if not self.program_focus:
                    data = data.replace(mark, b"")
        if not data:
            return
        if self.stream or self.opening or self.want_open:
            self.frame(INPUT, data)
        elif self.paused:
            self.paused = False
            self.clean()
            self.want_open = True
        elif b"q" in data or b"\x03" in data:
            self.close()
        elif b"r" in data and plugins.state_of(self.decl)["state"] in ("gave_up", "crashed"):
            with contextlib.suppress(plugins.Error):
                plugins.restart(self.config, self.decl["name"])

    # ---- the stream

    def on_show(self):
        """whether to open the first stream. dactyl-core drops pictures nobody is there to see, so a window that is
        about to show this pane gets a moment to do it"""
        now = time.monotonic()
        if self.may_open:
            return now >= self.next_look
        if now < self.next_look:
            return False
        self.first_look, self.next_look = self.first_look or now, now + SHOWN_POLL
        try:
            clients = pluginhost.ask_core(self.core, "viewer.list", {})["result"]["clients"]
        except (OSError, ValueError, KeyError):
            clients = []
        shown = any(t.get("terminal") == os.environ["DC_TERMINAL_ID"] for c in clients for t in c.get("terminals") or [])
        if shown or not clients or now - self.first_look > SHOWN_WAIT:
            self.may_open = True
            self.next_look = now + (SETTLE if shown else 0)
        return self.may_open and not shown

    def open(self):
        self.want_open, self.opening = False, True
        self.program_focus = False
        self.say("\x1b[?1004h")
        self.ask({"do": "open", "size": {"columns": self.size[0], "rows": self.size[1],
                                         "cell_width": self.cell[0], "cell_height": self.cell[1]}})
        self.opened_with = (self.size, self.cell)

    def hang_up(self):
        if self.stream:
            self.stream.pictures.drop()
            os.close(self.stream.fd)
        self.stream, self.opening, self.want_open = None, False, False
        self.out.clear()

    def pause(self, text):
        self.hang_up()
        self.clean()
        self.paused = True
        self.message(text)

    def from_stream(self):
        s = self.stream
        try:
            data = os.read(s.fd, 65536)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        s.last = time.monotonic()
        if not data:
            s.over = True
            return
        s.count += len(data)
        s.pictures.feed(data)

    def draw_stream(self):
        pictures, end = self.stream.pictures, time.monotonic() + AT_ONCE
        data = pictures.take()
        # a page that replaces another arrives whole, or the pane is empty for a moment
        while pictures.ready and time.monotonic() < end:
            data += pictures.take()
        self.write(data)
        self.stream.last = time.monotonic()
        if not self.viewers and os.environ.get("DC_TERMINAL_ID") and PICTURE.search(self.tail + data):
            self.watch_viewers()
        found = FOCUS_MODE.findall(self.tail + data)
        self.tail = data[-24:]
        if found:
            self.program_focus = found[-1] == b"h"
            if not self.program_focus:
                self.say("\x1b[?1004h")

    def to_stream(self):
        try:
            del self.out[:os.write(self.stream.fd, self.out)]
        except BlockingIOError:
            pass
        except OSError:
            self.out.clear()

    def check_stream(self):
        s = self.stream
        if not s or s.pictures.ready:
            return
        late = time.monotonic() > s.last + NO_REASON
        if s.end:
            whole = isinstance(s.end["count"], int) and s.count >= s.end["count"]
            if whole or s.over or late:
                self.finished(s.end)
        elif s.over and late:
            self.pause("The terminal of %s ended without a reason. Press a key to start it again." % self.decl["name"])

    def finished(self, end):
        name, why = self.decl["name"], str(end.get("message") or "")
        if end["result"] == "done":
            self.close()
        elif end["result"] == "stopped":
            self.pause("%s stopped%s. Press a key to start it again." % (name, ": " + why if why else ""))
        else:
            self.pause("The terminal of %s failed%s. Press a key to start it again." % (name, ": " + why if why else ""))

    # ---- the host

    def ask(self, message):
        if self.host:
            with contextlib.suppress(OSError):
                self.host.sendall(json.dumps(message).encode() + b"\n")

    def reach_host(self):
        """connect to the plugin's process, starting one when there is none"""
        path = pluginhost.base_path(self.decl["name"], self.config, self.core) + ".sock"
        end, spawned = time.monotonic() + CONNECT, 0.0
        while not self.leaving and time.monotonic() < end:
            self.host = blockapi.connect(path, 5)
            if self.host:
                break
            if time.monotonic() - spawned > 1:
                spawned = time.monotonic()
                pluginhost.spawn(self.decl["name"], self.config, self.core)
            time.sleep(0.05)
        else:
            if not self.leaving:
                self.message("%s could not be started, see %s." % (self.decl["name"], pluginhost.log_path(self.decl["name"])))
            return
        address = os.environ.get("DC_TERMINAL_ID")
        self.buffer = b""
        self.ask({"do": "join", "ident": self.ident, "block_id": self.block_id, "address": address, "flavor": self.flavor,
                  "options": self.options, "session_id": self.session_id, "folder": os.getcwd(),
                  "stamp": [plugins.fingerprint(self.decl), self.built]})

    def from_host(self):
        try:
            data, fds, _, _ = socket.recv_fds(self.host, 65536, 8)
        except OSError:
            data, fds = b"", []
        self.fds += fds
        if not data:
            self.host.close()
            self.host = None
            self.down()
            if not self.closing:
                found = plugins.report(self.config)
                decl = plugins.declarations(found).get(self.decl["name"])
                if decl:
                    self.found, self.decl, self.built = found, decl, plugins.program_stamp(decl, self.config)
            return
        self.buffer += data
        *lines, self.buffer = self.buffer.split(b"\n")
        for line in lines:
            self.on_host(json.loads(line))

    def down(self):
        """the program is not running"""
        if self.stream or self.opening or self.want_open:
            self.hang_up()
            self.clean()
        self.paused = False
        self.joined = None
        for n in list(self.calls):
            self.on_answer({"answer": n, "ok": False, "code": "plugin_crashed", "error": "the plugin stopped"})

    def on_host(self, m):
        if "joined" in m:
            self.joined, self.draws, self.shown = m, m["draws"], None
            self.listen()
            if self.draws:
                self.clean()
                self.want_open = True
            elif not self.intro:
                self.intro = True
                self.say("\x1b[?1004h")
                self.line("%s names no terminal ui for this block, so this shows what the program prints." % self.decl["name"])
                self.line("Its methods work with rex block call. q or ctrl+c closes the block.")
                self.line("")
        elif "stream" in m:
            fd = self.fds.pop(0)
            if not self.opening:
                return os.close(fd)
            self.opening, self.stream = False, Stream(m["stream"], fd)
            if self.opened_with != (self.size, self.cell):
                early, self.out = self.out, bytearray()
                self.resized()
                self.out += early
        elif "ended" in m:
            if self.stream and self.stream.number == m["ended"]:
                self.stream.end, self.stream.last = m, time.monotonic()
        elif "open_failed" in m:
            self.pause("The terminal of %s did not open: %s. Press a key to try again." % (self.decl["name"], m["open_failed"]))
        elif "down" in m:
            self.down()
            if m["down"]:
                self.message(m["down"])
        elif "refused" in m:
            self.down()
            self.message(m["refused"])
        elif "answer" in m:
            self.on_answer(m)
        elif "emit" in m:
            for conn in list(self.subscribers):
                self.answer(conn, {"event": m["emit"], "payload": m["payload"]}, False)
        elif "output" in m:
            self.say(m["output"].replace("\r\n", "\n").replace("\n", "\r\n"))
        elif "note" in m:
            self.note(m["note"])
        elif "close" in m or "left" in m:
            self.leaving = True

    def close(self):
        """the block is closed for good, so the plugin forgets it"""
        self.hang_up()
        self.closing = True
        self.close_by = time.monotonic() + pluginhost.CLOSE + 1
        self.ask({"do": "close"})
        if not self.host:
            self.leaving = True

    # ---- calls to the block

    def listen(self):
        if self.server:
            return
        folder = blockapi.socket_dir()
        os.makedirs(folder, mode=0o700, exist_ok=True)
        if os.path.islink(folder) or os.lstat(folder).st_uid != os.getuid():
            return self.note("Its methods cannot be called: %s is not a folder of yours" % folder)
        os.chmod(folder, 0o700)
        self.path = os.path.join(folder, self.ident + ".sock")
        try:
            self.server = pluginhost.listen(self.path)
        except OSError as e:
            self.note("Its methods cannot be called: %s" % e.strerror)

    def answer(self, conn, message, last=True):
        try:
            conn.sendall(json.dumps(message).encode() + b"\n")
        except OSError:
            last = True
        if last:
            self.drop_caller(conn)

    def drop_caller(self, conn):
        self.callers.pop(conn, None)
        self.subscribers.discard(conn)
        conn.close()

    def on_answer(self, m):
        conn = self.calls.pop(m.pop("answer"), None)
        if conn:
            self.answer(conn, m)

    def on_caller(self, conn):
        try:
            data = conn.recv(65536)
        except OSError:
            data = b""
        pending = next((n for n, c in self.calls.items() if c is conn), None)
        if not data or len(self.callers[conn]) + len(data) > MAX_LINE:
            # the caller gave up
            if pending is not None:
                del self.calls[pending]
                self.ask({"do": "cancel", "n": pending})
            return self.drop_caller(conn)
        self.callers[conn] += data
        if pending is not None or conn in self.subscribers or b"\n" not in self.callers[conn]:
            return
        try:
            message = json.loads(self.callers[conn].split(b"\n", 1)[0])
            name, args = message.get("method"), message.get("args") or {}
        except (ValueError, AttributeError):
            return self.answer(conn, {"ok": False, "error": "expected a method"})
        if message.get("info") or message.get("subscribe"):
            if message.get("subscribe"):
                self.subscribers.add(conn)
            seen = self.joined or {}
            return self.answer(conn, {"ok": True, "block_id": self.block_id, "flavor": self.flavor, "core": self.core,
                                      "plugin": self.decl["name"], "creator": seen.get("creator"),
                                      "api": {"methods": seen.get("methods") or {}, "events": seen.get("events") or {}}},
                               conn not in self.subscribers)
        if not isinstance(name, str):
            return self.answer(conn, {"ok": False, "error": "expected a method, info or subscribe"})
        if not self.joined or not self.host:
            return self.answer(conn, {"ok": False, "code": "block_unavailable", "error": "the block is not running"})
        self.call_number += 1
        self.calls[self.call_number] = conn
        self.ask({"do": "call", "n": self.call_number, "method": name, "args": args})

    # ---- the loop

    def step(self, wake):
        if not self.host and not self.closing:
            self.reach_host()
        self.look_at_size()
        self.redraw()
        if self.want_open and self.joined and time.monotonic() - self.asked_cell > CELL_WAIT and self.on_show():
            self.open()
        reads = [wake, *([0] if len(self.out) < MAX_WAITING else []), *([self.host] if self.host else []),
                 *([self.viewers] if self.viewers else []),
                 *([self.server, *self.callers] if self.server else [])]
        writes = []
        if self.stream:
            reads += [] if self.stream.over or self.stream.pictures.ready else [self.stream.fd]
            writes += [self.stream.fd] if self.out else []
        soon = self.want_open or self.shrink_at or self.grow_at or self.stream and (self.stream.over or self.stream.end)
        busy = self.stream and self.stream.pictures.ready
        ready, room, _ = select.select(reads, writes, [], 0 if busy else 0.05 if soon else plugins.POLL)
        if wake in ready:
            os.read(wake, 64)
        stream = self.stream
        if stream and stream.fd in ready:
            self.from_stream()
        if stream and stream.pictures.ready:
            self.draw_stream()
        if stream and stream.fd in room:
            self.to_stream()
        if 0 in ready:
            data = os.read(0, 65536)
            if not data:
                self.leaving = True
            self.typed(data)
        if self.viewers and self.viewers in ready:
            self.from_viewers()
        if self.host and self.host in ready:
            self.from_host()
        self.check_stream()
        if self.server and self.server in ready:
            conn = self.server.accept()[0]
            conn.settimeout(1)
            self.callers[conn] = b""
        for conn in [c for c in ready if c in self.callers]:
            self.on_caller(conn)
        if self.closing and (not self.host or time.monotonic() > self.close_by):
            self.leaving = True

    def run(self):
        self.command_line = [sys.executable, "-B", plugins.ME, *sys.argv[1:]]
        self.tty = termios.tcgetattr(0)
        wake, write_end = os.pipe()
        os.set_blocking(write_end, False)
        signal.set_wakeup_fd(write_end)

        def leave(*_):
            self.leaving = True

        for number in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(number, leave)
        signal.signal(signal.SIGWINCH, lambda *_: None)
        signal.signal(signal.SIGINT, lambda *_: None)
        self.take_terminal()
        self.say("\x1b]2;%s\x07" % self.title + plugins.resume_report(self.command_line))
        try:
            while not self.leaving:
                self.step(wake)
        except OSError as e:
            # the pane went away
            if e.errno != errno.EIO:
                raise
        finally:
            self.hang_up()
            if self.server:
                with contextlib.suppress(OSError):
                    os.unlink(self.path)
            if self.host:
                self.host.close()
            with contextlib.suppress(OSError, termios.error):
                self.say(LEAVE)
                termios.tcsetattr(0, termios.TCSADRAIN, self.tty)
        return 0
