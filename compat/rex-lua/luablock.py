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
import base64
import codecs
import fcntl
import hashlib
import json
import os
import re
import select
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

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import blockapi
import coreconn
import luahost as lua
import plugins

SAVE_AFTER = 2.0
MAX_LINE = 1 << 20
STUCK_AFTER = 1.0
ENTER = "\x1b[?1049h\x1b[?25l\x1b[?7l"
# bracketed paste, colour scheme reports, and a question about the background colour
ASK = "\x1b[?2004h\x1b[?2031h\x1b]11;?\x1b\\"
MOUSE_ON, FOCUS_ON = "\x1b[?1000h\x1b[?1002h\x1b[?1006h", "\x1b[?1004h"
LEAVE = ("\x1b[?1006l\x1b[?1002l\x1b[?1000l\x1b[?1004l\x1b[?2004l\x1b[?2031l"
         "\x1b[0m\x1b[?7h\x1b[?25h\x1b[?1049l")
PASTE_START, PASTE_END = "\x1b[200~", "\x1b[201~"
PART_OF_START = re.compile(r"\x1b\[20{0,2}\Z")
# the rest of a paste that is too large ends after this long without input, if its end never comes
PASTE_SILENCE = 1.0
REPORT = re.compile(r"\x1b(?:\[200~|\]11;([^\x07\x1b]{0,80})(?:\x07|\x1b\\)|\[([IO])|\[<(\d{1,5});(\d{1,5});(\d{1,5})([Mm])"
                    r"|\[\?997;[12]n)")
MODIFIED = re.compile(r"\[(1|[0-9]{1,2});([2-9]|1[0-6])([A-DHFPQS~])")
NUMBERED = {1: "home", 3: "delete", 4: "end", 5: "pageup", 6: "pagedown", 11: "f1", 12: "f2", 13: "f3", 14: "f4",
            15: "f5", 17: "f6", 18: "f7", 19: "f8", 20: "f9", 21: "f10", 23: "f11", 24: "f12"}
LETTERED = {"A": "up", "B": "down", "C": "right", "D": "left", "H": "home", "F": "end", "P": "f1", "Q": "f2",
            "S": "f4"}
STYLES = {"bold": "1", "dim": "2", "reverse": "7", "accent": "36"}
SEQUENCES = {
    "[A": "up", "[B": "down", "[C": "right", "[D": "left", "OA": "up", "OB": "down", "OC": "right", "OD": "left",
    "[H": "home", "[F": "end", "OH": "home", "OF": "end", "[Z": "shift+tab",
    "OP": "f1", "OQ": "f2", "OR": "f3", "OS": "f4",
}
SEQUENCES.update(("[%d~" % number, name) for number, name in NUMBERED.items())
ESCAPE = re.compile(r"\x1b(\[[0-9;?<]*[ -/]*[@-~]|O[@-~])")
SGR = re.compile(r"[0-9:;~{}]{0,120}")
LINK = re.compile(r"[A-Za-z][A-Za-z0-9+.-]{0,30}:[!-~]{1,2048}")
JOINER, EMOJI = "\u200d", "\ufe0f"
JOINED = re.compile("[\u200d\ufe0f\U0001f1e6-\U0001f1ff\U0001f3fb-\U0001f3ff]")
PAIR = re.compile(r"\{([0-9;]*)~([0-9;]*)\}")
# set once the terminal says its background is light
light_terminal = False


def modified_key(sequence):
    """alt+left and the like, from the form a terminal sends for a key with modifiers"""
    m = MODIFIED.fullmatch(sequence)
    if not m:
        return None
    number, bits, last = m.groups()
    name = NUMBERED.get(int(number)) if last == "~" else LETTERED.get(last) if number == "1" else None
    if not name:
        return None
    held = int(bits) - 1
    return "".join(word for bit, word in ((2, "alt+"), (8, "cmd+"), (4, "ctrl+"), (1, "shift+")) if held & bit) + name


def is_light(colour):
    """whether an answer to OSC 11, rgb:rrrr/gggg/bbbb, is a light colour"""
    parts = colour.partition("rgb:")[2].split("/")
    try:
        r, g, b = (int(p, 16) / (16 ** len(p) - 1) for p in parts)
    except (ValueError, ZeroDivisionError):
        return None
    return 0.299 * r + 0.587 * g + 0.114 * b > 0.5


def mouse_event(code, x, y, last):
    held = "+".join(word for bit, word in ((8, "alt"), (16, "ctrl"), (4, "shift")) if code & bit)
    ev = {"x": x, "y": y, "mods": held}
    if code & 64:
        ev["kind"] = "wheel"
        ev.update({"dx": -1 if code & 1 == 0 else 1} if code & 2 else {"dy": -1 if code & 1 == 0 else 1})
        return ev
    ev["kind"] = "move" if code & 32 else "release" if last == "m" else "press"
    if code & 3 < 3:
        ev["button"] = ("left", "middle", "right")[code & 3]
    return ev


def split_input(text, dropping=False):
    """terminal input as ("keys", text), ("paste", text), ("focus", bool), ("mouse", ev), ("background", colour)
    and ("scheme", None) parts, what is left of a paste or an answer that has not all arrived, and whether a paste
    larger than MAX_LINE is being dropped. one that starts to be is a ("dropped", None) part"""
    parts, at = [], 0
    if dropping:
        end = text.find(PASTE_END)
        if end < 0:
            return parts, text[1 - len(PASTE_END):], True
        at = end + len(PASTE_END)
    while True:
        m = REPORT.search(text, at)
        if not m:
            tail = text.find("\x1b]11;", at)
            if tail < 0:
                begun = PART_OF_START.search(text, at)
                tail = begun.start() if begun else -1
            end = len(text) if tail < 0 else tail
            if text[at:end]:
                parts.append(("keys", text[at:end]))
            return parts, text[end:], False
        if text[at:m.start()]:
            parts.append(("keys", text[at:m.start()]))
        at = m.end()
        if m.group(0) == PASTE_START:
            end = text.find(PASTE_END, at)
            if (len(text) if end < 0 else end) - at > MAX_LINE:
                parts.append(("dropped", None))
                if end < 0:
                    return parts, text[1 - len(PASTE_END):], True
            elif end < 0:
                return parts, text[m.start():], False
            else:
                parts.append(("paste", text[at:end]))
            at = end + len(PASTE_END)
        elif m.group(1) is not None:
            parts.append(("background", m.group(1)))
        elif m.group(2):
            parts.append(("focus", m.group(2) == "I"))
        elif m.group(3):
            parts.append(("mouse", mouse_event(int(m.group(3)), int(m.group(4)), int(m.group(5)), m.group(6))))
        else:
            parts.append(("scheme", None))


def keys_of(text):
    """Terminal input as key names in rex's binding syntax. A typed character is its own name."""
    out, i = [], 0
    while i < len(text):
        ch = text[i]
        if ch == "\x1b":
            m = ESCAPE.match(text, i)
            if m:
                name = SEQUENCES.get(m.group(1)) or modified_key(m.group(1))
                if name:
                    out.append(name)
                i = m.end()
                continue
            if i + 1 < len(text) and text[i + 1] in "\x7f\x08":
                out.append("alt+backspace")
                i += 2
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
    if unicodedata.category(ch) in ("Mn", "Me") or ch in "\u200b\u200c\u200d\u2060":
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


def sgr_of(style):
    if isinstance(style, dict):
        sgr = style.get("sgr")
        if not isinstance(sgr, str):
            return ""
        sgr, _, link = sgr.partition("|")
        if not SGR.fullmatch(sgr):
            sgr = ""
        if "{" in sgr:
            sgr = PAIR.sub(lambda m: m.group(1 if light_terminal else 2), sgr)
            sgr = "" if "{" in sgr or "~" in sgr else sgr
        return sgr + "|" + link if LINK.fullmatch(link) else sgr
    return STYLES.get(style, "") if isinstance(style, str) else ""


def paint(text, style):
    sgr, _, link = sgr_of(style).partition("|")
    if sgr:
        text = "\x1b[%sm%s\x1b[0m" % (sgr, text)
    return "\x1b]8;;%s\x07%s\x1b]8;;\x07" % (link, text) if link else text


def both(under, over):
    """two styles in one, the second on top"""
    (a, _, old), (b, _, new) = under.partition("|"), over.partition("|")
    link = new or old
    return ";".join(s for s in (a, b) if s) + ("|" + link if link else "")


def clusters(text):
    """(characters that share cells, how many cells) as helpers.lua counts them"""
    out, joins, flags = [], False, 0
    for ch in text:
        flag, wide = "\U0001f1e6" <= ch <= "\U0001f1ff", cells(ch)
        tone = "\U0001f3fb" <= ch <= "\U0001f3ff"
        if out and (wide == 0 or joins or (tone and out[-1][1] == 2) or (flag and flags == 1)):
            out[-1][0] += ch
            if ch == EMOJI or flag:
                out[-1][1] = 2
            flags = 0
        else:
            out.append([ch, wide])
            flags = 1 if flag else 0
        joins = ch == JOINER
    return out


def place(row, x, text, sgr, low=0, high=None):
    """write text into a row of [character, style] cells from column x. what is before low or past high is cut"""
    high = len(row) if high is None else min(high, len(row))
    text = str(text).replace("\t", "  ")
    text = "".join("?" if unicodedata.category(ch)[0] == "C" and cells(ch) else ch for ch in text)
    for ch, wide in clusters(text) if not text.isascii() else ((ch, 1) for ch in text):
        if wide == 0:
            if low < x <= high:
                base = x - 1 if row[x - 1][0] or x < 2 else x - 2
                row[base][0] += ch
            continue
        if x >= low and x + wide <= high:
            # a wide character that is partly written over leaves a blank behind
            if not row[x][0] and x:
                row[x - 1][0] = " "
            if x + wide < len(row) and not row[x + wide][0]:
                row[x + wide][0] = " "
            row[x] = [ch, sgr]
            if wide == 2:
                row[x + 1] = ["", sgr]
        x += wide
        if x >= high:
            break


def mark(row, x, sgr):
    if not 0 <= x < len(row):
        return
    if not row[x][0] and x:
        x -= 1
    wide = x + 1 < len(row) and not row[x + 1][0]
    for cell in row[x:x + 1 + wide]:
        cell[1] = both(cell[1], sgr)


def joined(row):
    end = len(row)
    while end and row[end - 1] == [" ", ""]:
        end -= 1
    out, i = [], 0
    while i < end:
        j = i
        while j < end and row[j][1] == row[i][1]:
            j += 1
        # terminals differ on how wide a joined emoji is, so what follows one says its column
        text = "".join(ch + "\x1b[%dG\x1b[K" % (n + 3) if n + 2 < len(row) and JOINED.search(ch) else ch
                       for n, (ch, _) in enumerate(row[i:j], i))
        out.append(paint(text, {"sgr": row[i][1]}))
        i = j
    return "".join(out)


def render_frame(ops, width, height):
    """what a draw printed into its frame: [x, row, text, style] writes, [0, row, rows, style] fills, and with True
    at the end adds a style to those rows. [x, row, False, style] adds one to the cell that is there, as a cursor does.
    a part of the frame that is narrower gives its first and last column after the style"""
    rows = {}
    for op in ops if isinstance(ops, list) else []:
        try:
            x, y, what, style = op[:4]
            low, high = max(0, op[4] - 1) if len(op) > 4 else 0, min(width, op[5]) if len(op) > 5 else width
            sgr = sgr_of({"sgr": style})
            if x == 0 and type(what) is int:
                for n in range(max(0, y - 1), min(height, y - 1 + what)):
                    if len(op) > 6 and op[6] is True:
                        row = rows.setdefault(n, [[" ", ""] for _ in range(width)])
                        for cell in row[low:high]:
                            cell[1] = both(cell[1], sgr)
                    elif low or high < width:
                        row = rows.setdefault(n, [[" ", ""] for _ in range(width)])
                        place(row, low, " " * (high - low), sgr, low, high)
                    else:
                        rows[n] = [[" ", sgr] for _ in range(width)]
            elif 1 <= y <= height:
                if y - 1 not in rows:
                    rows[y - 1] = [[" ", ""] for _ in range(width)]
                if what is False:
                    mark(rows[y - 1], x - 1, sgr)
                else:
                    place(rows[y - 1], x - 1, what, sgr, low, high)
        except (TypeError, ValueError, OverflowError):
            continue
    return [joined(rows[n]) if n in rows else "" for n in range(height)]


class Prompt:
    """the line a block asks for text on"""

    def __init__(self, ident, title, text=""):
        self.ident, self.title = ident, title
        self.text, self.at = [], 0
        self.paste(text)

    def press(self, key):
        """returns "done" or "cancel" when the key ends the prompt"""
        text, at = self.text, self.at
        if key == "enter":
            return "done"
        if key in ("esc", "ctrl+c"):
            return "cancel"
        if key == "space" or len(key) == 1:
            text.insert(at, " " if key == "space" else key)
            self.at += 1
        elif key == "backspace" and at:
            del text[at - 1]
            self.at -= 1
        elif key == "delete":
            del text[at:at + 1]
        elif key == "left":
            self.at = max(0, at - 1)
        elif key == "right":
            self.at = min(len(text), at + 1)
        elif key in ("home", "ctrl+a"):
            self.at = 0
        elif key in ("end", "ctrl+e"):
            self.at = len(text)
        elif key == "ctrl+u":
            del text[:at]
            self.at = 0
        elif key == "ctrl+k":
            del text[at:]
        elif key == "ctrl+w":
            start = at
            while start and text[start - 1] == " ":
                start -= 1
            while start and text[start - 1] != " ":
                start -= 1
            del text[start:at]
            self.at = start

    def paste(self, text):
        chars = [c for c in text if unicodedata.category(c) != "Cc"]
        self.text[self.at:self.at] = chars
        self.at += len(chars)

    def line(self, width):
        label = fit(" %s " % self.title, max(0, width // 2)) if self.title else ""
        used = sum(map(cells, label))
        room = width - used - (2 if label else 0)
        start = self.at
        taken = 0
        while start and taken + cells(self.text[start - 1]) <= room:
            start -= 1
            taken += cells(self.text[start])
        row = [[" ", ""] for _ in range(width)]
        place(row, 0, label, "1;7")
        x = used + 1 if label else 0
        place(row, x, "".join(self.text[start:self.at]), "")
        x += sum(map(cells, self.text[start:self.at]))
        under = self.text[self.at] if self.at < len(self.text) else " "
        place(row, x, under, "7")
        place(row, x + max(1, cells(under)), "".join(self.text[self.at + 1:]), "")
        return joined(row)


def render(tree, width, height, offsets, want=None):
    """A widget tree as at most height lines. A list takes the rows the other widgets leave.

    A list with a total holds only some of its rows, from first; rows in view that it lacks are added to want."""
    if isinstance(tree, dict) and tree.get("kind") == "frame":
        return render_frame(tree.get("ops"), width, height)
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


def state_dir():
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return os.path.join(base, "dactyl", "blocks")


def private_dir(path):
    try:
        return coreconn.private_dir(path)
    except PermissionError:
        lua.die(path + " is not a folder of yours")


def running():
    folder = blockapi.socket_dir()
    out = []
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if name.endswith(".sock"):
            s = blockapi.connect(os.path.join(folder, name))
            if s:
                s.close()
                out.append(name[:-5])
    return out


class Block(lua.Host):
    def __init__(self, ident):
        super().__init__({})
        self.ident = ident
        self.sock_path = os.path.join(private_dir(blockapi.socket_dir()), ident + ".sock")
        self.state_path = os.path.join(private_dir(state_dir()), ident + ".json")
        self.log_path = os.path.join(state_dir(), ident + ".log")
        self.server = None
        self.conns = {}
        self.subscribers = set()
        self.incoming = []
        self.next_conn = 0
        self.saved = None
        self.state = {}
        self.save_at = None
        self.old_tty = None
        self.screen = False
        self.offsets = {}
        self.watch = None
        self.notice = None
        self.notice_until = None
        self.shown = None
        self.shown_size = None
        self.told_size = None
        self.give_up_at = None
        self.prompts = []
        self.idle = False
        self.lines = []
        self.api = None
        self.flavor = None
        self.unread, self.dropping, self.heard_at = "", False, 0.0
        self.redraw_cb = None
        self.redraw_at = None
        self.waiting = False
        self.waits = {}
        self.next_wait = 0
        self.locks = {}
        self.stale = False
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
        if self.save_at is None:
            return
        self.save_at = None
        text = json.dumps(self.state, sort_keys=True)
        if text == (self.saved or "{}"):
            return
        tmp = "%s.%d" % (self.state_path, os.getpid())
        try:
            with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
                f.write(text)
            os.replace(tmp, self.state_path)
        except OSError as e:
            self.op_block_log({"text": "state not saved: " + str(e)})
        self.saved = text

    def keep_state(self, req):
        if "state" in req:
            self.state = req["state"] if isinstance(req["state"], dict) else {}
        elif "changed" in req or "removed" in req:
            self.state.update(req.get("changed") or {})
            for key in req.get("removed") or []:
                self.state.pop(key, None)
        else:
            return
        self.save_at = self.save_at or time.monotonic() + SAVE_AFTER

    def size(self):
        try:
            rows, cols = struct.unpack("HHHH", fcntl.ioctl(1, termios.TIOCGWINSZ, b"\0" * 8))[:2]
        except OSError:
            rows, cols = 0, 0
        return cols or 80, rows or 24

    def listen(self):
        live = blockapi.connect(self.sock_path)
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
                if msg.get("info"):
                    self.answer(number, self.describe())
                elif msg.get("subscribe"):
                    self.subscribers.add(number)
                    self.answer(number, self.describe(), False)
                elif isinstance(msg.get("method"), str):
                    refused = self.refusal(msg["method"], args)
                    if refused:
                        self.answer(number, {"ok": False, "code": refused[0], "error": refused[1]})
                        continue
                    self.incoming.append({"kind": "call", "conn": number, "method": msg["method"], "args": args,
                                          "client_id": msg.get("client_id")})
                elif isinstance(msg.get("event"), str):
                    self.incoming.append({"kind": "event", "names": [msg["event"]], "ev": args})
                    self.answer(number, {"ok": True})
                else:
                    raise ValueError
            except (ValueError, AttributeError):
                self.answer(number, {"ok": False, "error": "expected a method, an event or subscribe"})
                return

    def describe(self):
        sock = os.environ.get("DC_TERMINAL_SOCKET")
        return {"ok": True, "block_id": lua.current_block(), "core": sock and os.path.realpath(sock),
                "flavor": self.flavor, "api": self.api}

    def refusal(self, name, args):
        """(code, why) when a call cannot be given to the method, checked before it runs"""
        if self.api is None:
            return None
        methods = self.api.get("methods") or {}
        if name not in methods:
            return "method_not_found", "the block has no method named %s; it has %s" % (name, ", ".join(sorted(methods)) or "none")
        if not isinstance(args, dict):
            return "bad_request", "the arguments must be an object"
        schema = methods[name].get("args")
        bad = schema is not None and blockapi.mismatch(args, schema, extras=False)
        return ("bad_request", bad) if bad else None

    def on_keys(self):
        try:
            data = os.read(0, 4096)
        except OSError:
            data = b""
        if not data:
            self.sel.unregister(0)
            self.incoming.append({"kind": "end"})
            return
        parts, self.unread, self.dropping = split_input(self.unread + self.decode.decode(data), self.dropping)
        self.heard_at = time.monotonic()
        for kind, value in parts:
            self.take(kind, value)

    def take(self, kind, value):
        global light_terminal
        if kind == "keys":
            keys = keys_of(value)
            # with a prompt up, ctrl+c closes the prompt and not the block
            if "ctrl+c" in keys and not (self.prompts and self.idle):
                self.ask_to_stop()
            if keys:
                self.incoming.append({"kind": "key", "keys": keys})
        elif kind == "paste":
            text = value.replace("\r\n", "\n").replace("\r", "\n")
            self.incoming.append({"kind": "paste", "text": text, "keys": keys_of(text)})
        elif kind == "dropped":
            self.notice, self.notice_until = "The paste was over 1 MiB and was left out.", time.monotonic() + 5
            self.redraw_soon()
            width, height = self.size()
            self.incoming.append({"kind": "size", "width": width, "height": height})
        elif kind == "focus":
            self.incoming.append({"kind": "event", "names": ["focus"], "ev": {"focused": value}})
        elif kind == "mouse":
            self.incoming.append({"kind": "event", "names": ["mouse"], "ev": value})
        elif kind == "scheme":
            os.write(1, b"\x1b]11;?\x1b\\")
        else:
            light = is_light(value)
            if light is not None and light != light_terminal:
                light_terminal = light
                width, height = self.size()
                self.incoming.append({"kind": "size", "width": width, "height": height})
                self.redraw_soon()

    def ask_to_stop(self):
        self.give_up_at = self.give_up_at or time.monotonic() + STUCK_AFTER

    # lua that never comes back for the next event cannot be asked to stop
    def pump(self, timeout):
        if self.give_up_at:
            left = max(0.0, self.give_up_at - time.monotonic())
            timeout = left if timeout is None else min(timeout, left)
        if self.redraw_at is not None:
            left = max(0.0, self.redraw_at - time.monotonic())
            timeout = left if timeout is None else min(timeout, left)
        super().pump(self.until_silence(timeout))
        self.end_dropping()
        if self.redraw_at is not None and time.monotonic() >= self.redraw_at:
            self.redraw_at = None
            width, height = self.size()
            self.cbq.append((self.redraw_cb, {"width": width, "height": height}))
        if self.give_up_at and time.monotonic() >= self.give_up_at:
            self.lua.kill()
            self.shutdown(1)

    def until_silence(self, timeout):
        if not self.dropping:
            return timeout
        left = max(0.0, self.heard_at + PASTE_SILENCE - time.monotonic())
        return left if timeout is None else min(timeout, left)

    def end_dropping(self):
        # a block that was busy has input waiting, which is no silence
        if self.dropping and time.monotonic() - self.heard_at >= PASTE_SILENCE and not select.select([0], [], [], 0)[0]:
            self.dropping, self.unread = False, ""

    def redraw_soon(self, delay=0.0):
        if self.waiting:
            self.redraw_at = time.monotonic() + delay

    def paused(self, delay, work):
        """do work that keeps a callback waiting, drawing the block once it has taken delay seconds"""
        if not self.redraw_cb or self.waiting:
            return work()
        self.waiting = True
        self.redraw_soon(delay)
        try:
            return work()
        finally:
            self.waiting, self.redraw_at = False, None
            self.cbq = [c for c in self.cbq if c[0] != self.redraw_cb]

    def flush_cbs(self):
        """a function that got a command's output may have changed what the block shows"""
        if any(cb != self.redraw_cb for cb, _ in self.cbq):
            self.stale = True
            if self.redraw_at is None:
                self.redraw_soon(0.05)
        super().flush_cbs()

    def op_timer(self, req):
        super().op_timer(req)
        self.timers[req["id"]]["own"] = bool(req.get("own"))

    def op_block_wait(self, req):
        """a wait that block_next ends, so that the block goes on meanwhile"""
        proc, once = None, False
        if "argv" in req:
            number, proc = self.start_proc(req["argv"], req.get("opts") or {}, False)
            once = not proc.detach and number
        elif "id" in req:
            proc = self.procs[req["id"]]
        seconds = req.get("seconds")
        self.next_wait += 1
        self.waits[self.next_wait] = {"proc": proc, "once": once, "nap": 0.001,
                                      "end": None if seconds is None else time.monotonic() + float(seconds)}
        return self.next_wait

    def waited(self, number):
        """the message that ends the wait, or None and when to look again"""
        wait, now = self.waits[number], time.monotonic()
        proc, end = wait["proc"], wait["end"]
        message = None
        if proc and proc.popen.poll() is not None and proc.open <= 0:
            message = {"kind": "waited", "ok": True, "v": proc.result()}
            if wait["once"]:
                del self.procs[wait["once"]]
                if proc.popen.stdin:
                    proc.popen.stdin.close()
        elif end is not None and now >= end:
            message = {"kind": "waited", "ok": False, "err": "timeout"} if proc else {"kind": "waited", "ok": True}
        if message:
            del self.waits[number]
            return message, None
        if proc and proc.open <= 0:
            wait["nap"] = min(wait["nap"] * 2, 0.2)
            end = now + wait["nap"] if end is None else min(end, now + wait["nap"])
        return None, end

    def op_block_lock(self, req):
        """a lock that every block of the plugin sees, since each block is a process here"""
        name = hashlib.sha256(("%s\0%s" % (req["plugin"], req["name"])).encode()).hexdigest()[:32]
        path = os.path.join(private_dir(blockapi.socket_dir()), name + ".lock")
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        self.locks[req["plugin"], req["name"]] = fd
        return True

    def op_block_unlock(self, req):
        fd = self.locks.pop((req["plugin"], req["name"]), None)
        if fd is not None:
            os.close(fd)

    def draw_now(self):
        """before a call that cannot be drawn during"""
        if self.redraw_cb and not self.waiting:
            width, height = self.size()
            self.cbq.append((self.redraw_cb, {"width": width, "height": height}))
            self.waiting = True
            try:
                self.flush_cbs()
            finally:
                self.waiting = False

    def op_sleep(self, req):
        return self.paused(0, lambda: super(Block, self).op_sleep(req))

    def op_exec(self, req):
        return self.paused(0.05, lambda: super(Block, self).op_exec(req))

    def op_proc_wait(self, req):
        return self.paused(0.05, lambda: super(Block, self).op_proc_wait(req))

    def op_exec_session(self, req):
        self.draw_now()
        return super().op_exec_session(req)

    def op_call(self, req):
        if req.get("method") == "block.method":
            self.draw_now()
        return super().op_call(req)

    def on_signal(self):
        for number in os.read(self.wake, 64):
            if number == signal.SIGWINCH:
                self.shown = None
                width, height = self.size()
                self.incoming.append({"kind": "size", "width": width, "height": height})
                self.redraw_soon()
            elif number in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
                self.ask_to_stop()
                self.incoming.append({"kind": "end"})

    def watch_files(self, req):
        files = plugins.watched(self.boot["config"], {"files": (req.get("files") or []) + self.user_files()})
        self.watch = plugins.Watch(files, req.get("watch") is not False)
        self.loaded = [plugins.digest(f) for f in files]
        self.flavor = req["flavor"]
        if os.environ.pop("DACTYL_BLOCK_RELOADED", None):
            self.notice, self.notice_until = "Reloaded.", time.monotonic() + 3

    def user_files(self):
        return self.boot.get("user_files") or []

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
        lua.sandbox.keep_reading(self.procs.values())
        if self.server:
            self.server.close()
            os.unlink(self.sock_path)
        self.restore()
        os.environ["DACTYL_BLOCK_RELOADED"] = "1"
        os.execv(sys.executable, [sys.executable, "-B"] + sys.argv)

    def op_block_start(self, req):
        if not os.isatty(0) or not os.isatty(1):
            raise lua.Failure("dactyl-block run needs a terminal", True)
        self.api, self.flavor, self.redraw_cb = req.get("api"), req["flavor"], req.get("redraw")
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
        # a change from before the handler was there went unheard
        width, height = self.size()
        if (width, height) != self.told_size:
            self.incoming.append({"kind": "size", "width": width, "height": height})
        self.old_tty = termios.tcgetattr(0)
        tty.setraw(0)
        self.sel.register(0, selectors.EVENT_READ, self.on_keys)
        modes = ASK + (MOUSE_ON if req.get("mouse") else "") + (FOCUS_ON if req.get("focus") else "")
        again = plugins.resume_report([sys.executable, "-B", os.path.abspath(sys.argv[0]), *sys.argv[1:]])
        os.write(1, (ENTER + modes + "\x1b]2;%s\x07" % fit(req.get("title") or req["flavor"], 80) + again).encode())
        self.screen = True
        self.watch_files(req)

    def op_block_draw(self, req):
        self.keep_state(req)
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
        self.lines = lines[:height]
        self.present((width, height))

    def present(self, size):
        """the last drawing, with the open prompt on its bottom row"""
        lines = self.lines[:size[1]]
        lines += [""] * (size[1] - len(lines))
        if self.prompts:
            lines[-1] = self.prompts[-1].line(size[0])
        self.show(lines, size)

    def type_into_prompt(self, keys):
        """give keys to the open prompt. what follows the key that ends it is handled after the answer"""
        prompt = self.prompts[-1]
        for n, key in enumerate(keys):
            ended = prompt.press(key)
            if ended:
                self.prompts.pop()
                answer = {"kind": "input", "id": prompt.ident}
                if ended == "done":
                    answer["value"] = "".join(prompt.text)
                rest = [{"kind": "key", "keys": keys[n + 1:]}] if keys[n + 1:] else []
                self.incoming[:0] = [answer] + rest
                return

    def op_block_prompt(self, req):
        if req.get("cancel"):
            self.prompts = [p for p in self.prompts if p.ident != req.get("id")]
            return
        self.prompts.append(Prompt(req.get("id"), str(req.get("title") or ""), str(req.get("text") or "")))
        typed = req.get("typed")
        if isinstance(typed, list) and typed:
            self.type_into_prompt(typed)

    def op_block_options(self, req):
        options, schema = req.get("options") or {}, req.get("schema") or {}
        bad = blockapi.mismatch(options, schema)
        if bad:
            raise lua.Failure("bad_request: options: " + bad)
        return blockapi.with_defaults(options, schema)

    def op_block_copy(self, req):
        data = base64.b64encode(str(req.get("text")).encode("utf-8", "replace"))
        data = b"\x1b]52;c;" + data + b"\x07"
        while data:
            data = data[os.write(1, data):]

    def op_block_title(self, req):
        os.write(1, ("\x1b]2;%s\x07" % fit(req.get("title") or "", 80)).encode("utf-8", "replace"))

    def show(self, lines, size):
        """write the rows that changed, or all of them on a new screen or size"""
        # erased first: after a full row the cursor is still on its last cell, and erasing would take that
        if self.shown is None or size != self.shown_size:
            body = "\x1b[H" + "\r\n".join("\x1b[K" + line for line in lines)
        else:
            body = "".join("\x1b[%d;1H\x1b[K%s" % (n + 1, line)
                           for n, (line, old) in enumerate(zip(lines, self.shown)) if line != old)
        self.shown, self.shown_size = lines, size
        if body:
            # synchronized output, so a terminal that has it never shows half a redraw
            data = ("\x1b[?2026h" + body + "\x1b[?2026l").encode("utf-8", "replace")
            while data:
                data = data[os.write(1, data):]

    def op_block_next(self, req):
        self.give_up_at = None
        self.keep_state(req)
        self.idle, self.stale = True, bool(req.get("stale"))
        try:
            return self.next_message(req.get("input"), req.get("wait"))
        finally:
            self.idle = False

    def next_block_event(self):
        for e in self.events:
            if not e.get("consumed"):
                e["consumed"] = True
                names = [n for n in e["names"] if n in self.handlers]
                if names:
                    return {"kind": "event", "names": names, "ev": e["ev"], "ctx": e.get("ctx")}
        return None

    def next_message(self, asking=False, wait=None):
        """the next thing for the block to do. while a callback waits for an answer, only what belongs to the prompt,
        the size and the end are given, and the rest stays queued in its order. with a wait the plugin's own timers
        are held back, and the message that ends it comes in its turn"""
        while True:
            self.pump(0)
            self.flush_cbs()
            now = time.monotonic()
            if self.save_at and now >= self.save_at:
                self.save()
            expired = self.notice_until and now >= self.notice_until
            if expired:
                self.notice = self.notice_until = None
            if self.check_files() or expired:
                width, height = self.size()
                return {"kind": "size", "width": width, "height": height}
            wanted = next((n for n, m in enumerate(self.incoming) if not asking or m["kind"] in ("size", "input", "end")
                           or (m["kind"] in ("key", "paste") and self.prompts)), None)
            if wanted is not None:
                message = self.incoming.pop(wanted)
                if message["kind"] in ("key", "paste") and self.prompts:
                    if message["kind"] == "key":
                        self.type_into_prompt(message["keys"])
                    else:
                        self.prompts[-1].paste(message["text"])
                    self.present(self.size())
                    continue
                return message
            ended, look_at = self.waited(wait) if wait else (None, None)
            if ended:
                return ended
            timers = {} if asking else self.timers
            if wait:
                timers = {i: t for i, t in timers.items() if t["own"]}
            # as in op_next: a timer that is always due must not keep the events out
            event = self.next_block_event() if self.timer_ran and not asking else None
            if not asking:
                self.timer_ran = False
            if event:
                return event
            for i, t in timers.items():
                if t["active"] and t["due"] <= now:
                    self.timer_ran = True
                    if t["interval"]:
                        t["due"] = now + t["interval"]
                    else:
                        t["active"] = False
                    return {"kind": "timer", "id": i}
            event = None if asking else self.next_block_event()
            if event:
                return event
            if not asking:
                self.events = []
            due = [t["due"] for t in timers.values() if t["active"]] + ([self.save_at] if self.save_at else [])
            due += [self.watch.due] + ([self.notice_until] if self.notice_until else [])
            due += [look_at] if look_at is not None else []
            if self.stale:
                return {"kind": "draw"}
            self.pump(max(0.0, min(due) - now) if due else None)

    def op_block_reply(self, req):
        message = {"ok": True, "result": req.get("result")} if req.get("ok") else {
            "ok": False, "code": "internal", "error": req.get("error")}
        self.answer(req.get("conn"), message)

    def op_block_emit(self, req):
        schema = req.get("schema")
        if schema is not None:
            bad = blockapi.mismatch(req.get("payload") or {}, schema, empty=True)
            if bad:
                raise lua.Failure('the fields of "%s" do not match: %s' % (req.get("event"), bad.replace("argument", "field")))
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
    config = os.path.abspath(config)
    keys, user_files = user_keys(config)
    plugin = flavor and plugins.owner_of(config, flavor)
    if plugin:
        import sharedpane
        return sharedpane.Pane(ident, plugin, config, flavor, options, keys, user_files).run()
    host = Block(ident)
    width, height = host.told_size = host.size()
    boot = {
        "mode": "block", "kind": "block", "config": config, "flavor": flavor, "id": ident,
        "options": options, "state": host.load_state(), "width": width, "height": height,
        "session_id": host.session_id, "block_id": lua.current_block(), "origin": "block",
        "user_files": user_files,
    }
    if keys:
        boot["keys"] = keys
    host.run(boot)


def user_keys(config):
    """rex.bind and rex.unbind from the configuration file, for a block run from a file of its own"""
    user = lua.config_file()
    if not user or not os.path.isfile(user) or os.path.abspath(user) == config:
        return None, []
    found = plugins.report(user)
    keys = {"bindings": found.get("bindings") or [], "unbinds": found.get("unbinds") or []}
    return keys, [os.path.abspath(user)] + found["files"]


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
    s = blockapi.connect(os.path.join(blockapi.socket_dir(), os.path.basename(ident) + ".sock"))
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
