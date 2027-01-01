"""block files: reads a NAME.block.json, says what is wrong with it, and gets it ready for the window to draw"""

import contextlib
import difflib
import fcntl
import hashlib
import json
import mmap
import os
import re
import stat
import struct
import sys
import time
from xml.parsers import expat

ENDING = ".block.json"
FLAVOR = "dactyl.file."
MOD = "dactyl-block-file"
MAX_BYTES = 1 << 20
MAX_PARTS, MAX_DEPTH, MAX_ITEMS, MAX_PROBLEMS = 200, 4, 2000, 50
# the window ends a draw that takes 50 ms. a list or numbers with more rows than LONG scrolls in a box that shows IN_VIEW of them
LONG, IN_VIEW, MAX_DRAWN = 60, 15, 200
# a picture takes 4 bytes a pixel, for each frame, in the window while it is drawn
MAX_PIXELS, GRID_PIXELS, MAX_PICTURE, MAX_SHAPES = 50_000_000, 9_000_000, 64 << 20, 20_000
LINK, LINK_DAYS = re.compile(r"[0-9a-f]{32}\.\w+"), 30
PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg")
CONTROLS = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")
ID = re.compile(r"[A-Za-z][\w-]{0,40}", re.ASCII)
SAVED = re.compile(r"[A-Za-z0-9][\w.-]{0,80}", re.ASCII)
NAMED = re.compile(r"\{([^\W\d][\w-]*)(?::([\w-]+))?\}")
ABOUT = {"grid": ("name", "file", "size", "state", "note"), "list": ("text", "note")}
TONES = ("good", "bad", "warn", "accent", "dim")
BETTER = ("lower", "higher")

# a rule is: a number, the longest text; a number in a set, the longest text of one line; "id", "key", "number", "count", "value", "flag"; a tuple of words; [rule, most]; a dict of
# fields, where * marks one that has to be there; "parts"
ITEMS = {
    "list": {"text*": 2000, "id": 200, "note": {400}, "done": "flag", "ticked": "flag", "plus": "count", "minus": "count"},
    "grid": {"name*": {200}, "file*": 1000, "id": 200, "note": {400}, "state": "id"},
    "bars": {"label*": {80}, "value*": "count", "tone": TONES},
    "numbers": {"label*": {200}, "value*": "value", "note": {200}, "points": ["number", 400], "change": "number", "better": BETTER},
}
PARTS = {
    "text": {"text*": 8000, "of": "id", "size": ("title", "body", "small"), "tone": TONES},
    "picture": {"file": 1000, "of": "id", "height": "count"},
    "button": {"label*": {60}, "key": "key", "strong": "flag",
               "mark": {"in*": "id", "as*": "id"}, "send": {"text*": 8000, "to": 60}},
    "check": {"id*": "id", "label*": {200}, "on": "flag"},
    "field": {"id*": "id", "label": {100}, "hint": 200, "text": 2000},
    "list": {"id*": "id", "label": {100}, "items*": [ITEMS["list"], 500], "ticks": "flag", "add": 100, "empty": 200},
    "grid": {"id*": "id", "label": {100}, "items*": [ITEMS["grid"], 1000], "filter": "flag", "size": "count", "empty": 200,
             "states": [{"id*": "id", "label": {40}, "tone": TONES}, 8]},
    "bars": {"label": {100}, "items*": [ITEMS["bars"], 60], "unit": 12, "height": "count",
             "limit": {"value*": "count", "label": {60}}},
    "numbers": {"label": {100}, "items*": [ITEMS["numbers"], 200], "unit": 12, "better": BETTER},
    "row": {"parts*": "parts"},
    "column": {"parts*": "parts"},
    "line": {},
}
FILE = {"title*": {80}, "about": {300}, "parts*": "parts", "foot": "parts"}


def plain(text):
    # half of a surrogate pair is text that json can hold and no file, terminal or window can
    return CONTROLS.sub("", text.replace("\r\n", "\n").encode("utf-16", "surrogatepass").decode("utf-16", "replace"))


class Reader:
    def __init__(self):
        self.problems = []
        self.count = self.items = 0
        self.more = 0
        self.named = {}

    def say(self, at, text):
        if len(self.problems) < MAX_PROBLEMS:
            self.problems.append(f"{at}: {text}" if at else text)
        else:
            self.more += 1

    def fields(self, value, rule, at, skip=()):
        if not isinstance(value, dict):
            return self.say(at, "has to be an object")
        known = {name.rstrip("*"): (name.endswith("*"), want) for name, want in rule.items()}
        out = {}
        for name in value:
            if name not in known and name not in skip:
                near = difflib.get_close_matches(name, known, 1)
                self.say(at, f"{plain(name)[:40]!r} is not one of its fields" + (f", did you mean {near[0]!r}?" if near else f" ({', '.join(known)})"))
        for name, (needed, want) in known.items():
            if name in value:
                got = self.read(value[name], want, f"{at}.{name}".lstrip("."))
                if needed and isinstance(got, str) and not got.strip():
                    self.say(f"{at}.{name}".lstrip("."), "is empty")
                elif got is not None:
                    out[name] = got
            elif needed:
                self.say(at, f"{name!r} is missing")
        return out

    def read(self, value, rule, at):
        if isinstance(rule, dict):
            return self.fields(value, rule, at)
        if isinstance(rule, list):
            if not isinstance(value, list):
                return self.say(at, "has to be a list")
            if len(value) > rule[1]:
                return self.say(at, f"has {len(value)} entries, {rule[1]} are the most")
            return [got for got in (self.read(v, rule[0], f"{at}[{i}]") for i, v in enumerate(value)) if got is not None]
        if isinstance(rule, tuple):
            return value if value in rule else self.say(at, "has to be one of " + ", ".join(rule))
        if rule == "parts":
            return self.parts(value, at)
        if rule == "flag":
            return value if isinstance(value, bool) else self.say(at, "has to be true or false")
        number = isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) < 1e15
        if rule == "number":
            return value if number else self.say(at, "has to be a number")
        if rule == "count":
            return value if number and value >= 0 else self.say(at, "has to be a number, 0 or more")
        if rule == "value" and number:
            return value
        if not isinstance(value, str):
            return self.say(at, "has to be text")
        if rule == "id":
            return value if ID.fullmatch(value) else self.say(at, "has to be a name of letters, digits, - and _, such as 'ideas'")
        if rule == "key":
            return value if re.fullmatch(r"[a-z0-9]", value) else self.say(at, "has to be one small letter or digit")
        line = isinstance(rule, set)
        longest = 200 if rule == "value" else min(rule) if line else rule
        if len(value) > longest:
            return self.say(at, f"is longer than {longest} characters")
        return " ".join(plain(value).split()) if line else plain(value)

    def parts(self, value, at, depth=None):
        if not isinstance(value, list):
            return self.say(at, "has to be a list of parts")
        depth = at.count("[")
        if depth > MAX_DEPTH:
            return self.say(at, "is too deep")
        out = []
        for i, part in enumerate(value):
            where = f"{at}[{i}]"
            self.count += 1
            if self.count > MAX_PARTS:
                self.say(where, f"there are more than {MAX_PARTS} parts")
                break
            kind = part.get("part") if isinstance(part, dict) else None
            if not isinstance(kind, str) or kind not in PARTS:
                near = difflib.get_close_matches(str(kind), PARTS, 1)
                self.say(where, "'part' has to be one of " + ", ".join(PARTS) + (f". did you mean {near[0]!r}?" if near else ""))
                continue
            got = self.fields(part, PARTS[kind], where, ("part",))
            if kind == "grid" and (depth or not at.startswith("parts")):
                self.say(where, "a grid can only be in the file's own list of parts")
            if "id" in got:
                if got["id"] in self.named:
                    self.say(where, f"the id {got['id']!r} is taken")
                self.named[got["id"]] = {**got, "part": kind}
            self.ids(got, ITEMS.get(kind), where)
            out.append({**got, "part": kind})
        return out

    def ids(self, part, item, at):
        if item and "id" in item:
            seen = set()
            self.items += len(part.get("items") or [])
            for i, entry in enumerate(part.get("items") or []):
                entry.setdefault("id", entry.get("text") or entry.get("name") or "")
                if entry["id"] in seen:
                    self.say(f"{at}.items[{i}]", f"another item has the id {entry['id'][:60]!r}")
                seen.add(entry["id"])

    def links(self, part, at):
        """what a part says about another one"""
        def states(name):
            return [s["id"] for s in self.named[name].get("states") or [] if "id" in s]

        def other(name, kinds, where):
            if self.named.get(name, {}).get("part") in kinds:
                return True
            return self.say(where, f"there is no {' or '.join(kinds)} with the id {name!r}")

        if "of" in part and other(part["of"], ("list", "grid"), at + ".of") and part["part"] == "text":
            known = ABOUT[self.named[part["of"]]["part"]]
            for name, _ in NAMED.findall(part.get("text") or ""):
                if name not in known:
                    self.say(at + ".text", f"{{{name}}} is not one of " + ", ".join(f"{{{k}}}" for k in known))
        if part["part"] == "picture" and ("of" in part) == ("file" in part):
            self.say(at, "needs 'file', or 'of' with the id of a grid")
        if part["part"] == "picture" and "of" in part and self.named.get(part["of"], {}).get("part") == "list":
            self.say(at + ".of", "a list has no pictures, name a grid")
        if part["part"] == "grid":
            for i, entry in enumerate(part.get("items") or []):
                if "state" in entry and entry["state"] not in states(part.get("id")):
                    self.say(f"{at}.items[{i}].state", f"{entry['state']!r} is not one of the grid's states")
        if part["part"] == "button":
            if ("mark" in part) == ("send" in part):
                self.say(at, "needs 'mark' or 'send', and not both")
            mark = part.get("mark") or {}
            if "in" in mark and other(mark["in"], ("grid",), at + ".mark.in") and mark.get("as") not in states(mark["in"]):
                self.say(at + ".mark.as", f"{mark.get('as')!r} is not one of the states of {mark['in']!r}")
            for name, state in NAMED.findall((part.get("send") or {}).get("text") or ""):
                where = f"{at}.send.text"
                if name not in self.named:
                    self.say(where, f"{{{name}}} is not the id of a part")
                elif state and (self.named[name]["part"] != "grid" or state not in states(name)):
                    self.say(where, f"{{{name}:{state}}}: {name!r} has no state {state!r}")


def each(parts, at):
    for i, part in enumerate(parts or []):
        yield part, f"{at}[{i}]"
        yield from each(part.get("parts"), f"{at}[{i}].parts")


def read(path):
    """(the block or None, what is wrong with the file)"""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as f:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                return None, ["this is not a file"]
            data = f.read(MAX_BYTES + 1)
    except FileNotFoundError:
        return None, ["there is no such file"]
    except OSError as e:
        return None, [f"the file could not be read: {e.strerror}"]
    if len(data) > MAX_BYTES:
        return None, ["the file is larger than 1 MB"]
    twice = []

    def once(pairs):
        out = {}
        for name, value in pairs:
            if name in out:
                twice.append(name)
            out[name] = value
        return out

    try:
        value = json.loads(data.decode("utf-8-sig"), object_pairs_hook=once)
    except UnicodeDecodeError:
        return None, ["the file is not UTF-8 text"]
    except json.JSONDecodeError as e:
        return None, [f"line {e.lineno}, column {e.colno}: {e.msg[:1].lower() + e.msg[1:]}"]
    except (ValueError, RecursionError):
        return None, ["the file is not JSON that can be read"]
    block, problems = check(value)
    problems = [f"{plain(name)[:40]!r} is there twice in one object" for name in dict.fromkeys(twice[:5])] + problems
    return (None, problems) if problems else (block, [])


def check(value):
    if not isinstance(value, dict):
        return None, ["the file has to be one object with 'title' and 'parts'"]
    reader = Reader()
    block = reader.fields(value, FILE, "")
    keys = {}
    for part, at in [*each(block.get("parts"), "parts"), *each(block.get("foot"), "foot")]:
        reader.links(part, at)
        if "key" in part and keys.setdefault(part["key"], at) != at:
            reader.say(at + ".key", f"{part['key']!r} is taken by {keys[part['key']]}")
    if not reader.problems:
        # what a person answered, next to the words that were answered
        for part, _ in [*each(block["parts"], "parts"), *each(block.get("foot"), "foot")]:
            if "id" in part:
                part["asks"] = part.get("label") or block["title"]
        drawn = sum(weight(part) for part, _ in [*each(block["parts"], "parts"), *each(block.get("foot"), "foot")])
        if drawn > MAX_DRAWN:
            reader.say("", f"there is too much to draw at once: {drawn} rows, bars and parts, and {MAX_DRAWN} are the most. a list or numbers with more than {LONG} rows counts as {IN_VIEW}")
        if reader.items > MAX_ITEMS:
            reader.say("", f"there are {reader.items} items in its lists and grids, {MAX_ITEMS} are the most")
    if reader.more:
        reader.problems.append(f"and {reader.more} more")
    return (None, reader.problems) if reader.problems else (block, [])


def weight(part):
    rows = part.get("items") or []
    if part["part"] in ("list", "numbers"):
        shown = rows if len(rows) <= LONG else sorted(rows, key=lambda r: -len(r.get("points") or []))[:IN_VIEW]
        return 1 + len(shown) + sum(len(r.get("points") or []) for r in shown) // 8
    return 1 + (len(rows) if part["part"] == "bars" else 0) + len(part.get("text") or "") // 1000


def jpeg_size(data):
    at = 2
    while at + 9 < len(data):
        if data[at] != 0xFF:
            return None
        kind = data[at + 1]
        if kind == 0xFF:
            at += 1
            continue
        if 0xC0 <= kind <= 0xCF and kind not in (0xC4, 0xC8, 0xCC):
            high, wide = struct.unpack(">HH", data[at + 5:at + 9])
            return wide, high
        at += 2 + struct.unpack(">H", data[at + 2:at + 4])[0]
    return None


UNITS = {"": 1, "px": 1, "pt": 4 / 3, "pc": 16, "in": 96, "cm": 96 / 2.54, "mm": 96 / 25.4}


def svg(data):
    """((width, height), None) of an svg, or (None, why it is not drawn)"""
    root, stack, known = {}, [], {}

    def start(name, attrs):
        kind = name.rpartition("}")[2]
        if not stack and not root:
            if kind != "svg":
                raise ValueError("Not a picture")
            root.update(attrs)
        if kind in ("image", "feImage"):
            raise ValueError("Holds another picture")
        if len(stack) > 200:
            raise ValueError("Too much to draw")
        refs = [v[1:] for k, v in attrs.items() if k.rpartition("}")[2] == "href" and v.startswith("#")]
        for value in attrs.values():
            refs += re.findall(r"url\(\s*[\"']?#([^\"')\s]+)", value) if "url(" in value else []
        stack.append([attrs.get("id"), 1, refs])

    def end(_name):
        ident, count, refs = stack.pop()
        if ident:
            known[ident] = (count, refs)
        if stack:
            stack[-1][1] += count
            stack[-1][2] += refs
        else:
            known[None] = (count, refs)

    def entity(*_):
        raise ValueError("Holds XML entities")

    parser = expat.ParserCreate(namespace_separator="}")
    parser.StartElementHandler, parser.EndElementHandler, parser.EntityDeclHandler = start, end, entity
    try:
        parser.Parse(data, True)
        if shapes(known) > MAX_SHAPES:
            return None, "Too much to draw"
    except ValueError as e:
        return None, str(e)
    except expat.ExpatError:
        return None, "Not a picture"
    except RecursionError:
        return None, "Too much to draw"
    box = re.fullmatch(r"[-+\d.e]+[\s,]+[-+\d.e]+[\s,]+([\d.]+)[\s,]+([\d.]+)", root.get("viewBox", "").strip()[:200])

    def side(name, i):
        at = re.fullmatch(r"([\d.]+)\s*([a-z]*|%)", root.get(name, "100%").strip()[:40])
        if at and at[2] == "%":
            return float(at[1]) / 100 * float(box[i])
        return float(at[1]) * UNITS[at[2]]

    try:
        size = round(side("width", 1), 2), round(side("height", 2), 2)
    except (TypeError, ValueError, KeyError):
        return None, "Has no width and height"
    return (size, None) if min(size) > 0 else (None, "Has no width and height")


def shapes(known):
    """how many elements are drawn once each one that is used again has been copied in"""
    done = {}

    def cost(ident):
        if ident not in done:
            done[ident] = 0
            count, refs = known.get(ident, (0, []))
            done[ident] = min(count + sum(cost(r) for r in refs), 1 << 40)
        return done[ident]

    return cost(None)


def frames(data, pixels):
    """how many pictures an animation holds. the window keeps each of them. stops when they are too many"""
    most = MAX_PIXELS // max(1, pixels) + 1
    count, size = 0, len(data)
    if data[:3] == b"GIF":
        def blocks(at):
            while at < size and data[at]:
                at += data[at] + 1
            return at + 1

        def table(flags):
            return 3 << (flags & 7) + 1 if flags & 0x80 else 0

        at = 13 + table(data[10])
        while at + 10 < size and count <= most:
            if data[at] == 0x2C:
                count += 1
                at = blocks(at + 11 + table(data[at + 9]))
            elif data[at] == 0x21:
                at = blocks(at + 2)
            else:
                break
    elif data[:4] == b"RIFF":
        at = 12
        while at + 8 <= size and count <= most:
            count += data[at:at + 4] == b"ANMF"
            long = struct.unpack("<I", data[at + 4:at + 8])[0]
            at += 8 + long + (long & 1)
    return max(1, count)


def size_of(data):
    """(width, height) from the first bytes of a picture, or None"""
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return struct.unpack(">II", data[16:24])
    if data[:6] in (b"GIF87a", b"GIF89a") and len(data) >= 10:
        return struct.unpack("<HH", data[6:10])
    if data[:2] == b"\xff\xd8":
        return jpeg_size(data)
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) >= 30:
        if data[12:16] == b"VP8 ":
            wide, high = struct.unpack("<HH", data[26:30])
            return wide & 0x3FFF, high & 0x3FFF
        if data[12:16] == b"VP8L":
            bits = struct.unpack("<I", data[21:25])[0]
            return (bits & 0x3FFF) + 1, (bits >> 14 & 0x3FFF) + 1
        if data[12:16] == b"VP8X":
            return int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1
    return None


def picture(path, into):
    """{"src", "size"} of a picture the window can draw, or {"missing": why}. the window only draws files of its own folder,
    and keeps the first one it read under a name, so each version of a picture gets a link of its own there"""
    ending = os.path.splitext(path)[1].lower()
    if ending not in PICTURES:
        return {"missing": "Not a picture"}
    many = 1
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as f:
            found = os.fstat(fd)
            if not stat.S_ISREG(found.st_mode):
                return {"missing": "Not a picture"}
            if found.st_size > (MAX_BYTES if ending == ".svg" else MAX_PICTURE):
                return {"missing": "Too large to show"}
            if ending == ".svg":
                size, why = svg(f.read(MAX_BYTES))
                if why:
                    return {"missing": why}
            else:
                head = f.read(1 << 18)
                size = size_of(head)
                if not size or not min(size):
                    return {"missing": "Not a picture"}
                if head[:3] == b"GIF" or head[:4] == b"RIFF":
                    with mmap.mmap(fd, 0, prot=mmap.PROT_READ) as data:
                        many = frames(data, size[0] * size[1])
    except FileNotFoundError:
        return {"missing": "No such file"}
    except (OSError, ValueError):
        return {"missing": "Could not be read"}
    pixels = size[0] * size[1] * many
    if pixels > MAX_PIXELS:
        return {"missing": "Too large to show"}
    out = {"size": list(size), "src": version(path, found, ending)}
    if pixels > GRID_PIXELS:
        out["heavy"] = True
    if into:
        link = os.path.join(into, out["src"])
        try:
            os.symlink(path, link)
        except FileExistsError:
            os.utime(link, follow_symlinks=False)
    return out


def version(path, found, ending):
    return hashlib.sha256(f"{path}\0{found.st_mtime_ns}\0{found.st_size}".encode("utf-8", "surrogateescape")).hexdigest()[:32] + ending


def pictures(block, folder, into):
    if into:
        os.makedirs(into, mode=0o700, exist_ok=True)
        trim(into)
    room = MAX_PIXELS
    for part, _ in each(block["parts"], "parts"):
        if part["part"] == "picture" and "file" in part:
            found = picture(os.path.join(folder, os.path.expanduser(part["file"])), into)
            room -= found["size"][0] * found["size"][1] if "size" in found else 0
            part["picture"] = found if room >= 0 else {"missing": "Too large to show with the others"}
        for entry in part["items"] if part["part"] == "grid" else []:
            entry["picture"] = picture(os.path.join(folder, os.path.expanduser(entry["file"])), into)


def trim(into):
    """takes away links to old versions of pictures. one that is still right may be on screen"""
    before = time.time() - LINK_DAYS * 86400
    for e in os.scandir(into):
        if not e.is_symlink() or not LINK.fullmatch(e.name) or e.stat(follow_symlinks=False).st_mtime > before:
            continue
        path = os.readlink(e.path)
        try:
            if version(path, os.stat(path), os.path.splitext(e.name)[1]) == e.name:
                continue
        except OSError:
            pass
        os.unlink(e.path)


def answers_file(path):
    """where the window keeps what the person ticked, typed and marked in a block file"""
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    name = hashlib.sha256(os.path.realpath(path).encode("utf-8", "surrogateescape")).hexdigest()[:24]
    return os.path.join(base, "dactyl", "block-answers", name + ".json")


def kept_in(path):
    """what the window saved for a block file, by the id of the part. ValueError when it is damaged"""
    try:
        with open(answers_file(path), encoding="utf-8") as f:
            kept = json.load(f)["kept"]
    except FileNotFoundError:
        return {}
    except (KeyError, TypeError, RecursionError) as e:
        raise ValueError(e)
    if not isinstance(kept, dict):
        raise ValueError("not an object")
    return kept


def answers(block, kept):
    """what a person ticked, typed and marked, with the file's own values for the rest. model.js says the same"""
    def sub(part, name, kind):
        entry = kept.get(part["id"])
        if not isinstance(entry, dict) or entry.get("kind") != part["part"] or entry.get("asks") != part["asks"]:
            return None
        return entry.get(name) if isinstance(entry.get(name), kind) else None

    def same(entry, **words):
        return isinstance(entry, dict) and all(entry.get(k) == v for k, v in words.items())

    out = {}
    for part, _ in [*each(block["parts"], "parts"), *each(block.get("foot"), "foot")]:
        kind, items = part["part"], part.get("items") or []
        if kind == "check":
            on = sub(part, "on", bool)
            out[part["id"]] = bool(part.get("on")) if on is None else on
        elif kind == "field":
            text = sub(part, "text", str)
            out[part["id"]] = part.get("text", "") if text is None else text
        elif kind == "list":
            added = [t for t in sub(part, "added", list) or [] if isinstance(t, str)]
            ticks = sub(part, "ticks", dict) or {}
            ticked = []
            for item in items:
                tick = ticks.get(item["id"])
                on = bool(tick.get("on")) if same(tick, text=item["text"]) else item["text"] in added or bool(item.get("ticked"))
                if on and not item.get("done"):
                    ticked.append(item["id"])
            own = {item["text"] for item in items} | {item["id"] for item in items}
            added = [t for t in added if t not in own]
            out[part["id"]] = {"ticked": ticked + added, "added": added}
        elif kind == "grid":
            marks, labels = sub(part, "marks", dict) or {}, {s["id"]: s.get("label") or s["id"] for s in part.get("states") or []}
            found = {state: [] for state in labels}
            for item in items:
                mark, state = marks.get(item["id"]), item.get("state")
                if same(mark, name=item["name"], of=item["picture"].get("src") or item["file"]) and mark.get("label") == labels.get(mark.get("as")):
                    state = mark.get("as")
                if state in found:
                    found[state].append(item["id"])
            out[part["id"]] = found
    return out


def folder():
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "dactyl", "blocks")


def saved():
    """(flavor, path) of the block files in the configuration folder"""
    try:
        names = sorted(os.listdir(folder()))
    except OSError:
        return []
    return [(FLAVOR + n[:-len(ENDING)], os.path.realpath(os.path.join(folder(), n))) for n in names if n.endswith(ENDING) and SAVED.fullmatch(n[:-len(ENDING)])]


def types():
    out = []
    for flavor, path in saved():
        try:
            block, problems = read(path)
        except Exception as e:
            block, problems = None, [f"the file could not be read: {type(e).__name__}"]
        name = flavor[len(FLAVOR):]
        out.append({"flavor": flavor, "title": block["title"] if block else name, "file": path,
                    "description": block.get("about", "a block file") if block else "a block file with a mistake",
                    "state": "available" if block else f"unavailable: {name}{ENDING}: {problems[0]}"})
    return out


def file_of(target):
    """the block file that FLAVOR names, or None. a path has a / or the ending"""
    if target.startswith(FLAVOR) and "/" not in target:
        return dict(saved()).get(target)
    return os.path.realpath(target) if "/" in target or target.endswith(ENDING) else None


def misnamed(target):
    """what to say about a name that is no block type and looks like a block file, or None"""
    if target.startswith(FLAVOR):
        return f"there is no {target[len(FLAVOR):]}{ENDING} in {folder()}"
    if target.endswith(".json"):
        return f"to show the block file {target}, write ./{target} or end its name in {ENDING}"
    return None


def on_screen(ctx):
    """the panes that show a block file, from the window's own document"""
    def walk(node, tab):
        content = node.get("content") or {}
        path = (content.get("props") or {}).get("file")
        if content.get("mod") == MOD and isinstance(path, str):
            name = os.path.basename(path)
            yield {"pane": node.get("id"), "tab": tab, "file": path, "label": name[:-len(ENDING)] if name.endswith(ENDING) else name}
        for child in node.get("children") or []:
            yield from walk(child, tab)
    return [hit for tab, t in ctx.world.doc_tabs.items() for hit in walk(t.get("root") or {}, tab)]


def named_pane(ctx, text):
    """the open block file that a name, a path or a pane's id means, or None"""
    path = file_of(text)
    hits = [f for f in on_screen(ctx) if text == f["pane"] or os.path.realpath(f["file"]) == path] or [f for f in on_screen(ctx) if text == f["label"]]
    return hits[0]["pane"] if hits else None


@contextlib.contextmanager
def alone(path):
    """one command at a time for a file, so that two at once do not both open it"""
    lock = answers_file(path)[:-len(".json")] + ".lock"
    os.makedirs(os.path.dirname(lock), mode=0o700, exist_ok=True)
    fd = os.open(lock, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    try:
        end = time.monotonic() + 10
        while time.monotonic() < end:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(0.05)
        yield
    finally:
        os.close(fd)


def opened(ctx, path):
    ctx._world = None
    return [f["pane"] for f in on_screen(ctx) if os.path.realpath(f["file"]) == path]


def showing(rex, ctx, path):
    """the panes that show the file, or none when the core does not answer"""
    try:
        return opened(ctx, path)
    except (rex.Fail, OSError):
        return []


def report(rex, path, problems):
    for problem in problems:
        sys.stderr.write(f"{rex.shown(path)}: {rex.shown(problem)}\n")
    raise rex.Fail(rex.FAILED, f"Error: {len(problems)} problem{'' if len(problems) == 1 else 's'} in {rex.shown(os.path.basename(path))}")


def props(path, block):
    return {"mod": MOD, "props": {"file": path}, "name": block["title"]}


def open_file(rex, ctx, opts, path):
    if ctx.machine or opts.get("host"):
        raise rex.unsupported("a block file on another machine")
    side = opts.get("split") or "right"
    if side not in ("right", "below") or opts.get("ratio") or opts.get("label"):
        raise rex.unsupported("a block file with --ratio or --label, or split left or above")
    block, problems = read(path)
    if problems:
        report(rex, path, problems)
    if opts.get("print"):
        return rex.emit_json({"mod": MOD, "props": {"file": path}, "open": showing(rex, ctx, path)})
    with alone(path):
        there = opened(ctx, path)
        pane = there[0] if there else split(rex, ctx, opts, path, block, side)
    if there and opts.get("focus"):
        ctx.app_do("pane.focus", {"pane": pane})
    if opts.get("json"):
        return rex.emit_json({"pane": pane, "file": path, "new": not there})
    rex.emit(f"{'already open' if there else 'opened'}: {rex.shown(block['title'])}")


def split(rex, ctx, opts, path, block, side):
    before = (ctx.app_status() or {}).get("focused_pane")
    anchor = ctx.app_pane(rex.pick_block(ctx, opts))
    stay = bool(before and not opts.get("focus"))
    pane = ctx.app_do("pane.split", {"direction": "down" if side == "below" else "right", "pane": anchor, "mod": MOD,
                                     "props": {"file": path, **({"quiet": True} if stay else {})}}).get("pane")
    # the person may be typing in the pane that asked, and a letter is a button here
    if stay:
        ctx.app_do("pane.focus", {"pane": before})
    ctx.app_do("pane.rename", {"pane": pane, "name": block["title"]})
    end = time.monotonic() + 3
    while pane not in opened(ctx, path) and time.monotonic() < end:
        time.sleep(0.05)
    return pane


def named_file(rex, pos, what):
    if len(pos) != 1:
        raise rex.Fail(rex.USAGE, f"rex: block {what} takes one FILE")
    return file_of(pos[0]) or os.path.realpath(pos[0])


def command(rex, verb, ctx, opts, pos):
    path = named_file(rex, pos, verb)
    block, problems = read(path)
    if verb == "answers":
        if problems:
            report(rex, path, problems)
        pictures(block, os.path.dirname(path), None)
        try:
            kept = kept_in(path)
        except (OSError, ValueError):
            raise rex.Fail(rex.FAILED, f"Error: the saved answers cannot be read: {rex.shown(answers_file(path))}")
        return rex.emit(json.dumps(answers(block, kept), indent=2, ensure_ascii=True))
    if block:
        into = opts.get("pictures")
        if into and os.path.realpath(into).split("/")[-2:] != ["dactyl", "pictures"]:
            raise rex.Fail(rex.USAGE, "rex: --pictures takes the window's own folder for pictures")
        pictures(block, os.path.dirname(path), into)
        if into:
            os.makedirs(os.path.dirname(answers_file(path)), mode=0o700, exist_ok=True)
    if opts.get("json"):
        return rex.emit_json({"block": block, "problems": problems, "answers": answers_file(path),
                              **({"panes": showing(rex, ctx, path)} if opts.get("panes") else {})})
    if problems:
        report(rex, path, problems)
    lost = [(at, p["file"], why) for at, p in shown_files(block) if (why := p["picture"].get("missing") or "items" in at and p["picture"].get("heavy") and "Too large for a small picture")]
    for at, name, why in lost:
        sys.stderr.write(f"{at}: {rex.shown(name)}: {why.lower()}\n")
    rex.emit("no problems" if not lost else f"{len(lost)} of its pictures cannot be shown")


def shown_files(block):
    for part, at in each(block["parts"], "parts"):
        if part["part"] == "picture" and "file" in part:
            yield at, part
        for i, entry in enumerate(part["items"] if part["part"] == "grid" else []):
            yield f"{at}.items[{i}]", entry
