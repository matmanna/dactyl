"""what the terminal sends, as events, and the bytes that put a picture in it"""
import re
import unicodedata

ALT, CTRL, META, SHIFT = 1, 2, 4, 8

ESC = b"\x1b"
PASTE_START, PASTE_END = b"\x1b[200~", b"\x1b[201~"
CSI = re.compile(rb"\x1b\[([<?]?)([0-9;:]*)([ -/]*)([@-~])")
LETTERS = {b"A": "up", b"B": "down", b"C": "right", b"D": "left", b"H": "home", b"F": "end", b"Z": "tab",
           b"P": "f1", b"Q": "f2", b"R": "f3", b"S": "f4"}
TILDES = {1: "home", 2: "insert", 3: "delete", 4: "end", 5: "pageup", 6: "pagedown", 7: "home", 8: "end",
          11: "f1", 12: "f2", 13: "f3", 14: "f4", 15: "f5", 17: "f6", 18: "f7", 19: "f8", 20: "f9", 21: "f10",
          23: "f11", 24: "f12"}
OTHERS = {8: "backspace", 9: "tab", 13: "enter", 27: "escape", 127: "backspace"}
BUTTONS = {0: "left", 1: "middle", 2: "right"}
COLOR = re.compile(rb"(1[01]);rgb:([0-9a-fA-F]{1,4})/([0-9a-fA-F]{1,4})/([0-9a-fA-F]{1,4})$")
COLORS = b"\x1b]10;?\x1b\\\x1b]11;?\x1b\\"
WHEEL = {64: (0, -1), 65: (0, 1), 66: (-1, 0), 67: (1, 0)}


def mods_of(param):
    """xterm's modifier parameter, 1 + shift 1, alt 2, ctrl 4, meta 8, as our bits"""
    m = max(param, 1) - 1
    return (SHIFT if m & 1 else 0) | (ALT if m & 2 else 0) | (CTRL if m & 4 else 0) | (META if m & 8 else 0)


def numbers(text):
    return [int(p.split(b":")[0] or 0) for p in text.split(b";")] if text else []


class Input:
    """feed() takes bytes as they arrive and returns events:
    ("key", name, mods, text)   name is "char" for text, else enter, tab, backspace, escape, up, f5 ...
    ("mouse", kind, button, x, y, mods)   kind is press, release, move or wheel; wheel's button is (dx, dy)
    ("paste", text)
    ("cell", height, width)   ("area", height, width)   ("mode", number, state)
    ("picture", id, ok)   ("focus", bool)   ("theme",)   ("color", 10 for text or 11 for background, (r, g, b))
    """

    def __init__(self):
        self.buf = b""
        self.paste = None

    def pending(self):
        """true when an escape byte is waiting to see whether more follows"""
        return self.buf == ESC

    def flush(self):
        if self.buf != ESC:
            return []
        self.buf = b""
        return [("key", "escape", 0, "")]

    def feed(self, data):
        self.buf += data
        events = []
        while self.buf:
            if self.paste is not None:
                end = self.buf.find(PASTE_END)
                if end < 0:
                    keep = next((n for n in range(len(PASTE_END) - 1, 0, -1) if self.buf.endswith(PASTE_END[:n])), 0)
                    self.paste += self.buf[:len(self.buf) - keep]
                    self.buf = self.buf[len(self.buf) - keep:]
                    break
                events.append(("paste", (self.paste + self.buf[:end]).decode("utf-8", "replace")))
                self.buf = self.buf[end + len(PASTE_END):]
                self.paste = None
                continue
            used = self.one(events)
            if not used:
                break
            self.buf = self.buf[used:]
        return events

    def one(self, events):
        """bytes used by the first thing in the buffer, 0 when it is not all here yet"""
        b = self.buf
        first = b[0]
        if first != 0x1b:
            if first in (0x0d, 0x0a):
                events.append(("key", "enter", 0, ""))
            elif first == 0x09:
                events.append(("key", "tab", 0, ""))
            elif first == 0x7f:
                events.append(("key", "backspace", 0, ""))
            elif first == 0x08:
                events.append(("key", "backspace", CTRL, ""))
            elif first == 0:
                events.append(("key", "char", CTRL, " "))
            elif first < 0x20:
                events.append(("key", "char", CTRL, chr(first + 0x60)))
            else:
                size = 1 if first < 0x80 else 2 if first < 0xe0 else 3 if first < 0xf0 else 4
                if len(b) < size:
                    return 0
                events.append(("key", "char", 0, b[:size].decode("utf-8", "replace")))
                return size
            return 1
        if len(b) == 1:
            return 0
        second = b[1:2]
        if second == b"[":
            if b.startswith(PASTE_START):
                self.paste = b""
                return len(PASTE_START)
            found = CSI.match(b)
            if not found:
                # still arriving, unless it has grown past anything a terminal sends
                return 0 if len(b) < 64 else 1
            self.csi(found, events)
            return found.end()
        if second == b"O":
            if len(b) < 3:
                return 0
            name = LETTERS.get(b[2:3])
            if name:
                events.append(("key", name, 0, ""))
            return 3
        if second in (b"_", b"P", b"]"):
            end, size = b.find(b"\x1b\\", 2), 2
            bell = b.find(b"\x07", 2) if second == b"]" else -1
            if bell >= 0 and (end < 0 or bell < end):
                end, size = bell, 1
            if end < 0:
                return 0 if len(b) < 4096 else 1
            if second == b"_" and b[2:3] == b"G":
                head, _, said = b[3:end].partition(b";")
                ident = re.search(rb"(?:^|,)i=(\d+)", head)
                events.append(("picture", int(ident.group(1)) if ident else 0, said == b"OK"))
            elif second == b"]":
                found = COLOR.match(b[2:end])
                if found:
                    events.append(("color", int(found.group(1)), tuple(int(v[:2].ljust(2, b"0"), 16) for v in found.groups()[1:])))
            return end + size
        if second == ESC:
            events.append(("key", "escape", 0, ""))
            return 1
        before = len(events)
        self.buf = b[1:]
        used = self.one(events)
        self.buf = b
        if not used:
            return 0
        for i in range(before, len(events)):
            if events[i][0] == "key":
                events[i] = ("key", events[i][1], events[i][2] | ALT, events[i][3])
        return 1 + used

    def csi(self, found, events):
        lead, params, _, final = found.groups()
        n = numbers(params)
        if lead == b"<" and final in (b"M", b"m") and len(n) >= 3:
            code, x, y = n[:3]
            mods = (SHIFT if code & 4 else 0) | (ALT if code & 8 else 0) | (CTRL if code & 16 else 0)
            base = code & ~(4 | 8 | 16 | 32)
            if base in WHEEL:
                events.append(("mouse", "wheel", WHEEL[base], x, y, mods))
            elif code & 32:
                events.append(("mouse", "move", BUTTONS.get(base & 3), x, y, mods))
            elif base in BUTTONS:
                events.append(("mouse", "press" if final == b"M" else "release", BUTTONS[base], x, y, mods))
        elif lead == b"?" and final == b"y" and len(n) >= 2:
            events.append(("mode", n[0], n[1]))
        elif lead == b"?" and final == b"n" and n[:1] == [997]:
            events.append(("theme",))
        elif lead:
            return
        elif final == b"t" and len(n) >= 3 and n[0] in (4, 6):
            events.append(("area" if n[0] == 4 else "cell", n[1], n[2]))
        elif final in (b"I", b"O") and not n:
            events.append(("focus", final == b"I"))
        elif final == b"~" and len(n) >= 3 and n[0] == 27:
            # xterm's modifyOtherKeys: enter and friends with a modifier, which have no byte of their own
            name = OTHERS.get(n[2])
            if name:
                events.append(("key", name, mods_of(n[1]), ""))
            elif 0x20 <= n[2] < 0x110000 and not 0x7f <= n[2] < 0xa0 and not 0xd800 <= n[2] < 0xe000:
                events.append(("key", "char", mods_of(n[1]), chr(n[2])))
        elif final == b"~" and n:
            name = TILDES.get(n[0])
            if name:
                events.append(("key", name, mods_of(n[1]) if len(n) > 1 else 0, ""))
        elif final in LETTERS:
            mods = mods_of(n[1]) if len(n) > 1 else 0
            events.append(("key", LETTERS[final], mods | (SHIFT if final == b"Z" else 0), ""))


CHUNK = 4096


def picture(data, ident, cols, rows, down=0):
    """a png, already base64, drawn at the cursor over that many cells, less the pixels it starts down. the cursor stays"""
    out = []
    head = b"a=T,f=100,q=2,C=1,i=%d,p=1,c=%d,r=%d," % (ident, cols, rows) + (b"Y=%d," % down if down else b"")
    for at in range(0, len(data), CHUNK):
        more = 1 if at + CHUNK < len(data) else 0
        out.append(b"\x1b_G" + head + b"m=%d;" % more + data[at:at + CHUNK] + b"\x1b\\")
        head = b""
    return b"".join(out)


def forget(ident):
    return b"\x1b_Ga=d,d=I,q=2,i=%d\x1b\\" % ident


def keep(data, ident):
    """a small png, already base64, kept under a number and shown nowhere yet"""
    return b"\x1b_Ga=t,f=100,q=2,i=%d;" % ident + data + b"\x1b\\"


def put(ident, where, cols, rows, over=0, wide=0):
    """a kept picture drawn at the cursor. the same number and place moves it. over 0 is above the page, under 0 below the text.
    wide takes only that many pixels from its left"""
    return b"\x1b_Ga=p,q=2,C=1,i=%d,p=%d,c=%d,r=%d%s\x1b\\" % (ident, where, cols, rows, (b",z=%d" % over if over else b"") + (b",w=%d" % wide if wide else b""))


def lift(ident, where):
    """takes a drawn picture off the screen and keeps its data"""
    return b"\x1b_Ga=d,d=i,q=2,i=%d,p=%d\x1b\\" % (ident, where)


def probe(ident):
    """asks whether pictures can be shown. a terminal that shows them answers ("picture", ident, True)"""
    return b"\x1b_Gi=%d,s=1,v=1,a=q,t=d,f=24;AAAA\x1b\\" % ident


ADDRESS = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I)
LOCAL = re.compile(r"^(localhost|\[[0-9a-f:]+\]|\d{1,3}(\.\d{1,3}){3}|[^/:.]+\.localhost)(:\d+)?(/|$)", re.I)
PORT = re.compile(r"^[^/:\s]+:\d+(/|$)")


def address(text, typed=True):
    """what was typed or handed over, as a url to load. None when it is not one this opens.
    typed is False for a url another program sent, which may only be a web page or a file"""
    text = text.strip()
    if not text or any(c.isspace() or ord(c) < 0x20 for c in text):
        return None
    if LOCAL.match(text):
        return "http://" + text
    if ADDRESS.match(text) and not PORT.match(text):
        scheme = text.split(":", 1)[0].lower()
        allowed = ("http", "https", "file", "about", "view-source", "data", "chrome") if typed else ("http", "https", "file")
        return text if scheme in allowed else None
    if text.startswith("/"):
        return "file://" + text
    return "https://" + text


def cells(text):
    """how many cells the text takes: 2 for wide characters, 0 for combining ones"""
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def fits(text, width):
    """the start of the text that takes no more than that many cells"""
    for n, c in enumerate(text):
        width -= cells(c)
        if width < 0:
            return text[:n]
    return text


def clip(text, width):
    """the text cut to that many cells, with dots when something was cut"""
    if cells(text) <= width:
        return text
    out, used = "", 0
    for c in text:
        w = cells(c)
        if used + w > max(width - 3, 0):
            break
        out += c
        used += w
    return out + "..."[:max(width - used, 0)]


def shown(url, width):
    """an address as the toolbar has it: the host, then the rest, cut to that many cells. the host's end is never cut"""
    scheme, _, rest = url.partition("://")
    if scheme not in ("http", "https") or not rest:
        host, rest = "", url[7:] if url.startswith("file:///") else url
        return host, clip(rest, width) if not url.startswith("file:") else tail(rest, width)
    at = min((rest.find(c) for c in "/?#" if c in rest), default=len(rest))
    host, rest = rest[:at].rpartition("@")[2], rest[at:]
    host = tail(host, width)
    return host, "" if rest == "/" else clip(rest, width - cells(host)) if width - cells(host) > 3 else ""


def under(url, width, cell):
    """which character of the address is at a cell of what shown() gives"""
    host, rest = shown(url, width)
    if host:
        whole = url.partition("://")[2]
        ends = len(url) - len(whole) + min((whole.find(c) for c in "/?#" if c in whole), default=len(whole))
        at = ends - len(host) + cell
    else:
        at = len(url) - len(rest) + cell if url.startswith("file:") else cell
    return min(max(at, 0), len(url))


def tail(text, width):
    """the end of the text, with dots when the start was cut"""
    if cells(text) <= width:
        return text
    while text and cells(text) > max(width - 3, 0):
        text = text[1:]
    return "..."[:width] + text


def plain(text):
    """one line with nothing a terminal would act on"""
    return "".join(" " if c in "\r\n\t" else c for c in text if c in "\r\n\t" or (ord(c) >= 0x20 and not 0x7f <= ord(c) < 0xa0)).strip()
