#!/usr/bin/env python3
"""dactyl-block - run a rex lua block in this terminal

usage:
  dactyl-block run TYPE|FILE [--config FILE] [--type NAME] [--id ID] [--options JSON]
  dactyl-block types [--json] [--config FILE]    block types the file declares
  dactyl-block list                              blocks running now
  dactyl-block call [--id ID] METHOD [JSON]      call a method on a running block
  dactyl-block send [--id ID] EVENT [JSON]       deliver an event to a running block
  dactyl-block events [--id ID]                  print what a running block emits

a block runs with your full permissions. only run files you trust.
"""
import codecs
import fcntl
import importlib.machinery
import importlib.util
import json
import os
import re
import selectors
import signal
import socket
import struct
import sys
import termios
import time
import traceback
import tty
import unicodedata

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.realpath(__file__))
_loader = importlib.machinery.SourceFileLoader("dactyl_lua", os.path.join(HERE, "dactyl-lua"))
lua = importlib.util.module_from_spec(importlib.util.spec_from_loader("dactyl_lua", _loader))
_loader.exec_module(lua)
import plugins

SAVE_AFTER = 2.0
MAX_LINE = 1 << 20
STUCK_AFTER = 1.0
ENTER = "\x1b[?1049h\x1b[?25l\x1b[?7l"
LEAVE = "\x1b[0m\x1b[?7h\x1b[?25h\x1b[?1049l"
STYLES = {"bold": "1", "dim": "2", "reverse": "7", "accent": "36"}
SEQUENCES = {
    "[A": "up", "[B": "down", "[C": "right", "[D": "left", "OA": "up", "OB": "down", "OC": "right", "OD": "left",
    "[H": "home", "[F": "end", "OH": "home", "OF": "end", "[1~": "home", "[4~": "end", "[3~": "delete",
    "[5~": "pageup", "[6~": "pagedown", "[Z": "shift+tab",
}
ESCAPE = re.compile(r"\x1b(\[[0-9;?<]*[ -/]*[@-~]|O[@-~])")


def keys_of(text):
    """Terminal input as key names in rex's binding syntax. A typed character is its own name."""
    out, i = [], 0
    while i < len(text):
        ch = text[i]
        if ch == "\x1b":
            m = ESCAPE.match(text, i)
            if m:
                if m.group(1) in SEQUENCES:
                    out.append(SEQUENCES[m.group(1)])
                i = m.end()
                continue
            if i + 1 < len(text) and text[i + 1].isprintable():
                out.append("alt+" + text[i + 1])
                i += 2
                continue
            out.append("esc")
        elif ch in "\r\n":
            out.append("enter")
        elif ch == "\t":
            out.append("tab")
        elif ch in "\x7f\x08":
            out.append("backspace")
        elif ch == " ":
            out.append("space")
        elif "\x01" <= ch <= "\x1a":
            out.append("ctrl+" + chr(ord(ch) + 96))
        elif ch.isprintable():
            out.append(ch)
        i += 1
    return out


def cells(ch):
    if unicodedata.combining(ch):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in "WF" else 1


def clean(text):
    return "".join("?" if unicodedata.category(ch)[0] == "C" and ch not in "\n\t" else ch for ch in str(text))


def strict_json(text):
    def refuse(name):
        raise ValueError(name + " is not json")

    try:
        return json.loads(text, parse_constant=refuse)
    except RecursionError:
        raise ValueError("nested too deeply")


def fit(text, width):
    """The start of text that fits in width cells, with anything that could drive the terminal replaced."""
    text = str(text)
    if text.isascii() and text.isprintable():
        return text[:max(0, width)]
    out, used = [], 0
    for ch in text.replace("\t", "  "):
        if unicodedata.category(ch)[0] == "C":
            ch = "?"
        used += cells(ch)
        if used > width:
            break
        out.append(ch)
    return "".join(out)


def wrapped(text, width):
    out = []
    for line in str(text).replace("\t", "  ").split("\n"):
        while True:
            head = fit(line, width)
            if len(head) >= len(line) or not head:
                out.append(head)
                break
            cut = head.rfind(" ")
            cut = cut if cut > 0 else len(head)
            out.append(head[:cut])
            line = line[cut:].lstrip(" ")
    return out


def paint(text, style):
    return "\x1b[%sm%s\x1b[0m" % (STYLES[style], text) if isinstance(style, str) and style in STYLES else text


def render(tree, width, height, offsets, want=None):
    """A widget tree as at most height lines. A list takes the rows the other widgets leave.

    A list with a total holds only some of its rows, from first; rows in view that it lacks are added to want."""
    nodes = tree if isinstance(tree, list) else [tree] if tree else []
    parts, fixed, lists = [], 0, 0
    for node in nodes:
        if not isinstance(node, dict):
            node = {"kind": "text", "text": node}
        kind = node.get("kind")
        if kind == "list":
            lists += 1
            parts.append(node)
            continue
        if kind == "input":
            lines = [fit("%s%s_" % (node.get("label") or "", node.get("value") or ""), width)]
        elif kind == "hints":
            hints = node.get("hints")
            hints = hints if isinstance(hints, list) else []
            text = "  ".join("%s %s" % (h.get("key"), h.get("label")) for h in hints if isinstance(h, dict))
            lines = [paint(line, "dim") for line in wrapped(text, width)]
        else:
            text = node.get("text", "")
            found = wrapped(text, width) if node.get("wrap") else [fit(line, width) for line in str(text).split("\n")]
            lines = [paint(line, node.get("style")) for line in found]
        fixed += len(lines)
        parts.append(lines)
    out, room = [], max(0, height - fixed)
    for i, part in enumerate(parts):
        if isinstance(part, list):
            out += part
            continue
        rows = room // lists
        lists, room = lists - 1, room - rows
        items = part.get("items") or []
        items = items if isinstance(items, list) else []
        chosen = part.get("selected")
        chosen = int(chosen) - 1 if isinstance(chosen, (int, float)) else -1
        total, first = part.get("total"), 0
        if isinstance(total, int):
            first = part.get("first", 1) - 1
        else:
            total = len(items)
        top = offsets.get(i, 0)
        if chosen >= 0:
            top = min(top, chosen)
            top = max(top, chosen - rows + 1)
        top = offsets[i] = max(0, min(top, total - rows))
        end = min(total, top + rows)
        if want is not None and top < end and not (first <= top and end <= first + len(items)):
            want.append({"at": i + 1, "from": top + 1, "to": end})
        for n in range(top, top + rows):
            if n >= total or not 0 <= n - first < len(items):
                out.append("")
                continue
            item = items[n - first]
            text = item.get("text", "") if isinstance(item, dict) else item
            style = item.get("style") if isinstance(item, dict) else None
            line = fit(("> " if n == chosen else "  ") + str(text), width)
            out.append(paint(line, "reverse" if n == chosen else style))
    return out[:height]


def socket_dir():
    runtime = os.environ.get("XDG_RUNTIME_DIR") or "/run/user/%d" % os.getuid()
    return os.path.join(runtime, "dactyl-block")


def state_dir():
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return os.path.join(base, "dactyl", "blocks")


def private_dir(path):
    os.makedirs(path, mode=0o700, exist_ok=True)
    st = os.lstat(path)
    if st.st_uid != os.getuid() or not os.path.isdir(path) or os.path.islink(path):
        lua.die(path + " is not a folder of yours")
    os.chmod(path, 0o700)
    return path


def connect(path):
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(35)
    try:
        s.connect(path)
    except OSError:
        s.close()
        return None
    return s


def running():
    folder = socket_dir()
    out = []
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if name.endswith(".sock"):
            s = connect(os.path.join(folder, name))
            if s:
                s.close()
                out.append(name[:-5])
    return out


class Block(lua.Host):
    def __init__(self, ident):
        super().__init__({})
        self.ident = ident
        self.sock_path = os.path.join(private_dir(socket_dir()), ident + ".sock")
        self.state_path = os.path.join(private_dir(state_dir()), ident + ".json")
        self.log_path = os.path.join(state_dir(), ident + ".log")
        self.server = None
        self.conns = {}
        self.subscribers = set()
        self.incoming = []
        self.next_conn = 0
        self.saved = None
        self.dirty = None
        self.save_at = None
        self.saved_tree = None
        self.old_tty = None
        self.screen = False
        self.offsets = {}
        self.watch = None
        self.notice = None
        self.notice_until = None
        self.shown = None
        self.shown_size = None
        self.give_up_at = None
        self.decode = codecs.getincrementaldecoder("utf-8")("replace")

    def load_state(self):
        try:
            with open(self.state_path) as f:
                state = strict_json(f.read())
        except (OSError, ValueError):
            return {}
        if not isinstance(state, dict):
            return {}
        self.saved = json.dumps(state, sort_keys=True)
        return state

    def save(self):
        if self.dirty is None:
            return
        tmp = "%s.%d" % (self.state_path, os.getpid())
        try:
            with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
                f.write(self.dirty)
            os.replace(tmp, self.state_path)
        except OSError as e:
            self.op_block_log({"text": "state not saved: " + str(e)})
        self.saved, self.dirty, self.save_at = self.dirty, None, None

    def size(self):
        try:
            rows, cols = struct.unpack("HHHH", fcntl.ioctl(1, termios.TIOCGWINSZ, b"\0" * 8))[:2]
        except OSError:
            rows, cols = 0, 0
        return cols or 80, rows or 24

    def listen(self):
        live = connect(self.sock_path)
        if live:
            live.close()
            lua.die("a block with the id %s is already running; pass --id" % self.ident)
        if os.path.exists(self.sock_path):
            os.unlink(self.sock_path)
        server = socket.socket(socket.AF_UNIX)
        old = os.umask(0o177)
        try:
            server.bind(self.sock_path)
        except OSError as e:
            lua.die("cannot listen on %s: %s" % (self.sock_path, e))
        finally:
            os.umask(old)
        self.server = server
        self.server.listen(16)
        self.server.setblocking(False)
        self.sel.register(self.server, selectors.EVENT_READ, self.on_accept)

    def on_accept(self):
        conn, _ = self.server.accept()
        conn.settimeout(1)
        self.next_conn += 1
        number = self.next_conn
        self.conns[number] = [conn, b""]
        self.sel.register(conn, selectors.EVENT_READ, lambda: self.on_client(number))

    def drop(self, number):
        entry = self.conns.pop(number, None)
        self.subscribers.discard(number)
        if entry:
            self.sel.unregister(entry[0])
            entry[0].close()

    def answer(self, number, message, close=True):
        entry = self.conns.get(number)
        if not entry:
            return
        try:
            entry[0].sendall(json.dumps(message).encode() + b"\n")
        except OSError:
            close = True
        if close:
            self.drop(number)

    def on_client(self, number):
        entry = self.conns.get(number)
        if not entry:
            return
        try:
            data = entry[0].recv(65536)
        except OSError:
            data = b""
        if not data or len(entry[1]) + len(data) > MAX_LINE:
            return self.drop(number)
        entry[1] += data
        while b"\n" in entry[1]:
            line, entry[1] = entry[1].split(b"\n", 1)
            try:
                msg = strict_json(line)
                args = msg.get("args") or msg.get("payload") or {}
                if msg.get("subscribe"):
                    self.subscribers.add(number)
                    self.answer(number, {"ok": True}, False)
                elif isinstance(msg.get("method"), str):
                    self.incoming.append({"kind": "call", "conn": number, "method": msg["method"], "args": args})
                elif isinstance(msg.get("event"), str):
                    self.incoming.append({"kind": "event", "names": [msg["event"]], "ev": args})
                    self.answer(number, {"ok": True})
                else:
                    raise ValueError
            except (ValueError, AttributeError):
                self.answer(number, {"ok": False, "error": "expected a method, an event or subscribe"})
                return

    def on_keys(self):
        try:
            data = os.read(0, 4096)
        except OSError:
            data = b""
        if not data:
            self.sel.unregister(0)
            self.incoming.append({"kind": "end"})
            return
        keys = keys_of(self.decode.decode(data))
        if "ctrl+c" in keys:
            self.ask_to_stop()
        if keys:
            self.incoming.append({"kind": "key", "keys": keys})

    def ask_to_stop(self):
        self.give_up_at = self.give_up_at or time.monotonic() + STUCK_AFTER

    # lua that never comes back for the next event cannot be asked to stop
    def pump(self, timeout):
        if self.give_up_at:
            left = max(0.0, self.give_up_at - time.monotonic())
            timeout = left if timeout is None else min(timeout, left)
        super().pump(timeout)
        if self.give_up_at and time.monotonic() >= self.give_up_at:
            self.lua.kill()
            self.shutdown(1)

    def on_signal(self):
        for number in os.read(self.wake, 64):
            if number == signal.SIGWINCH:
                self.shown = None
                width, height = self.size()
                self.incoming.append({"kind": "size", "width": width, "height": height})
            elif number in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
                self.ask_to_stop()
                self.incoming.append({"kind": "end"})

    def watch_files(self, req):
        files = plugins.watched(self.boot["config"], {"files": req.get("files") or []})
        self.watch = plugins.Watch(files, req.get("watch") is not False)
        self.loaded = [plugins.digest(f) for f in files]
        self.flavor = req["flavor"]
        if os.environ.pop("DACTYL_BLOCK_RELOADED", None):
            self.notice, self.notice_until = "Reloaded.", time.monotonic() + 3

    def check_files(self):
        """start this block again when its files changed and still load. returns true to redraw"""
        if not self.watch.poll():
            return False
        if [plugins.digest(f) for f in self.watch.files] == self.loaded:
            changed, self.notice = self.notice, None
            return bool(changed)
        found = plugins.report(self.boot["config"])
        broken = plugins.error_of(found)
        if not broken and self.flavor not in [t["flavor"] for t in found["block_types"]]:
            broken = self.flavor + " is no longer declared"
        if broken:
            self.notice, self.notice_until = "Still running the old version. " + broken, None
            self.op_block_log({"text": self.notice})
            return True
        self.reload()

    def reload(self):
        self.save()
        self.lua.kill()
        self.lua.wait()
        for p in self.procs.values():
            if not p.detach and p.popen.poll() is None:
                self.signal_proc(p, signal.SIGTERM)
        if self.server:
            self.server.close()
            os.unlink(self.sock_path)
        self.restore()
        os.environ["DACTYL_BLOCK_RELOADED"] = "1"
        os.execv(sys.executable, [sys.executable, "-B"] + sys.argv)

    def op_block_start(self, req):
        if not os.isatty(0) or not os.isatty(1):
            raise lua.Failure("dactyl-block run needs a terminal", True)
        self.listen()
        if req.get("events"):
            self.subscribe(req["events"])
            self.handlers.update(req["events"])
        self.wake, write = os.pipe()
        os.set_blocking(write, False)
        signal.set_wakeup_fd(write)
        for number in (signal.SIGWINCH, signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            signal.signal(number, lambda *_: None)
        self.sel.register(self.wake, selectors.EVENT_READ, self.on_signal)
        self.old_tty = termios.tcgetattr(0)
        tty.setraw(0)
        self.sel.register(0, selectors.EVENT_READ, self.on_keys)
        os.write(1, (ENTER + "\x1b]2;%s\x07" % fit(req.get("title") or req["flavor"], 80)).encode())
        self.screen = True
        self.watch_files(req)

    def op_block_draw(self, req):
        if "state" in req:
            state = req["state"]
            text = json.dumps(state if isinstance(state, dict) else {}, sort_keys=True)
            if text != (self.dirty or self.saved or "{}"):
                self.dirty = text
                self.save_at = self.save_at or time.monotonic() + SAVE_AFTER
        if "tree" not in req:
            return
        width, height = self.size()
        want = None if req.get("final") else []
        problem = req.get("problem") or self.notice
        lines = render(req["tree"], width, height - 1 if problem else height, self.offsets, want)
        if want:
            return {"want": want}
        lines += [""] * (height - len(lines))
        if problem:
            lines[height - 1] = paint(fit(problem, width), "reverse")
        self.show(lines[:height], (width, height))

    def show(self, lines, size):
        """write the rows that changed, or all of them on a new screen or size"""
        if self.shown is None or size != self.shown_size:
            body = "\x1b[H" + "\r\n".join(line + "\x1b[K" for line in lines)
        else:
            body = "".join("\x1b[%d;1H%s\x1b[K" % (n + 1, line)
                           for n, (line, old) in enumerate(zip(lines, self.shown)) if line != old)
        self.shown, self.shown_size = lines, size
        if body:
            # synchronized output, so a terminal that has it never shows half a redraw
            data = ("\x1b[?2026h" + body + "\x1b[?2026l").encode("utf-8", "replace")
            while data:
                data = data[os.write(1, data):]

    def op_block_next(self, req):
        self.give_up_at = None
        while True:
            self.pump(0)
            now = time.monotonic()
            if self.save_at and now >= self.save_at:
                self.save()
            expired = self.notice_until and now >= self.notice_until
            if expired:
                self.notice = self.notice_until = None
            if self.check_files() or expired:
                width, height = self.size()
                return {"kind": "size", "width": width, "height": height}
            if self.incoming:
                return self.incoming.pop(0)
            for i, t in self.timers.items():
                if t["active"] and t["due"] <= now:
                    if t["interval"]:
                        t["due"] = now + t["interval"]
                    else:
                        t["active"] = False
                    return {"kind": "timer", "id": i}
            for e in self.events:
                if not e.get("consumed"):
                    e["consumed"] = True
                    names = [n for n in e["names"] if n in self.handlers]
                    if names:
                        return {"kind": "event", "names": names, "ev": e["ev"]}
            self.events = []
            due = [t["due"] for t in self.timers.values() if t["active"]] + ([self.save_at] if self.save_at else [])
            due += [self.watch.due] + ([self.notice_until] if self.notice_until else [])
            self.pump(max(0.0, min(due) - now) if due else None)
            self.flush_cbs()

    def op_block_reply(self, req):
        message = {"ok": True, "result": req.get("result")} if req.get("ok") else {"ok": False, "error": req.get("error")}
        self.answer(req.get("conn"), message)

    def op_block_emit(self, req):
        for number in list(self.subscribers):
            self.answer(number, {"event": req.get("event"), "payload": req.get("payload")}, False)

    def op_block_log(self, req):
        with os.fdopen(os.open(self.log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a") as f:
            f.write(time.strftime("%H:%M:%S ") + clean(req.get("text")) + "\n")

    def restore(self):
        try:
            if self.screen:
                self.screen = False
                os.write(1, LEAVE.encode())
            if self.old_tty:
                termios.tcsetattr(0, termios.TCSADRAIN, self.old_tty)
                self.old_tty = None
        except (OSError, termios.error):
            pass

    def run(self, boot):
        try:
            super().run(boot)
        except Exception:
            self.restore()
            traceback.print_exc()
            self.shutdown(1)
        except SystemExit as e:
            self.shutdown(e.code if isinstance(e.code, int) else 1)

    def shutdown(self, code):
        try:
            self.save()
            if self.server:
                self.server.close()
                os.unlink(self.sock_path)
        finally:
            self.restore()
            super().shutdown(code)


def option(argv, name, default=None):
    if name not in argv:
        return default
    i = argv.index(name)
    if i + 1 >= len(argv):
        lua.die(name + " needs a value")
    value = argv[i + 1]
    del argv[i:i + 2]
    return value


def json_arg(text, what):
    try:
        value = strict_json(text) if text else {}
    except ValueError as e:
        lua.die(what + " is not valid json: " + str(e))
    if not isinstance(value, dict):
        lua.die(what + " takes a json object")
    return value


def run(argv):
    config = option(argv, "--config")
    flavor = option(argv, "--type")
    ident = option(argv, "--id")
    options = json_arg(option(argv, "--options"), "--options")
    if len(argv) != 1:
        lua.die("run takes one type or file", 2)
    target = argv[0]
    if "://" in target or "://" in (config or ""):
        lua.die("a block is only loaded from a local file")
    # a bare name is a type, so a file of that name in the current folder is never run in its place
    if not config and (os.sep in target or target.endswith(".lua")):
        config = target
    else:
        flavor, config = target, config or lua.config_file()
    if not config or not os.path.isfile(config):
        lua.die("no such file: " + str(config or "configuration file"))
    ident = ident or flavor or os.path.splitext(os.path.basename(config))[0]
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", ident) or ident.startswith("."):
        lua.die("--id takes letters, digits, dots, dashes and underscores")
    if not os.isatty(0) or not os.isatty(1):
        lua.die("dactyl-block run needs a terminal")
    host = Block(ident)
    width, height = host.size()
    host.run({
        "mode": "block", "kind": "block", "config": os.path.abspath(config), "flavor": flavor, "id": ident,
        "options": options, "state": host.load_state(), "width": width, "height": height,
        "session_id": host.session_id, "block_id": lua.current_block(), "origin": "block",
    })


def types(argv):
    config = option(argv, "--config") or lua.config_file()

    def show(found):
        if "--json" in argv:
            print(json.dumps({"block_types": found}))
        else:
            for t in found:
                print("%-28s %s" % (t["flavor"], clean(t["title"])))

    if not config or not os.path.isfile(config):
        return show([])

    def report(summary):
        show(summary.get("block_types") or [])
        for issue in summary.get("issues") or []:
            sys.stderr.write("%s %s: %s\n" % (issue["level"], issue["at"], issue["text"]))

    signal.signal(signal.SIGALRM, lambda *_: lua.die(config + " did not finish loading"))
    signal.alarm(int(os.environ.get("DACTYL_BLOCK_LOAD_LIMIT") or 20))
    lua.run_report(config, report)


def client(cmd, argv):
    ident = option(argv, "--id") or option(argv, "-b")
    if not ident:
        found = running()
        if len(found) != 1:
            lua.die("%d blocks are running, name one with --id" % len(found))
        ident = found[0]
    if cmd == "events":
        message = {"subscribe": True}
    else:
        if not argv:
            lua.die("%s takes a name" % cmd, 2)
        args = json_arg(argv[1] if len(argv) > 1 else None, "the arguments")
        message = {"method": argv[0], "args": args} if cmd == "call" else {"event": argv[0], "payload": args}
    s = connect(os.path.join(socket_dir(), os.path.basename(ident) + ".sock"))
    if not s:
        lua.die("no running block with the id " + ident)
    s.sendall(json.dumps(message).encode() + b"\n")
    stream = s.makefile("r")
    try:
        reply = json.loads(stream.readline())
        if not reply.get("ok"):
            lua.die(clean(reply.get("error") or "the call failed"))
        if cmd == "call" and reply.get("result") is not None:
            print(json.dumps(reply["result"]))
        if cmd == "events":
            s.settimeout(None)
            for line in stream:
                sys.stdout.write(line)
                sys.stdout.flush()
    except (OSError, ValueError):
        lua.die("the block closed the connection")
    except KeyboardInterrupt:
        return 130


def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help", "help"):
        sys.stdout.write(__doc__)
        return
    cmd, rest = argv[0], argv[1:]
    if cmd == "run":
        return run(rest)
    if cmd == "types":
        return types(rest)
    if cmd == "list":
        for name in running():
            print(name)
        return
    if cmd in ("call", "send", "events"):
        return client(cmd, rest)
    lua.die("unknown command " + cmd + "; see dactyl-block --help", 2)


if __name__ == "__main__":
    sys.exit(main())
