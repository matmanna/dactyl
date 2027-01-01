"""block files: reads a NAME.block.json, says what is wrong with it, and gets it ready for the window to draw"""

import difflib
import hashlib
import json
import os
import re
import stat
import struct
import sys

ENDING = ".block.json"
FLAVOR = "dactyl.file."
MOD = "dactyl-block-file"
MAX_BYTES = 1 << 20
MAX_PARTS, MAX_DEPTH, MAX_LINKS = 200, 4, 2000
# a picture takes 4 bytes a pixel in the window while it is drawn
MAX_PIXELS, GRID_PIXELS, MAX_PICTURE = 50_000_000, 9_000_000, 64 << 20
PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg")
CONTROLS = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")
ID = re.compile(r"[A-Za-z][\w-]{0,40}")
NAMED = re.compile(r"\{([A-Za-z][\w-]*)(?::([\w-]+))?\}")
TONES = ("good", "bad", "warn", "accent", "dim")
BETTER = ("lower", "higher")

# a rule is: str, a longest length; "id", "key", "number", "count", "value", "flag"; a tuple of words; [rule, most]; a dict of
# fields, where * marks one that has to be there; "parts"
ITEMS = {
    "list": {"text*": 2000, "id": 200, "note": 400, "done": "flag", "ticked": "flag", "plus": "count", "minus": "count"},
    "grid": {"name*": 200, "file*": 1000, "id": 200, "note": 400, "state": "id"},
    "bars": {"label*": 80, "value*": "count", "tone": TONES},
    "numbers": {"label*": 200, "value*": "value", "note": 200, "points": ["number", 400], "change": "number", "better": BETTER},
}
PARTS = {
    "text": {"text*": 8000, "of": "id", "size": ("title", "body", "small"), "tone": TONES},
    "picture": {"file": 1000, "of": "id", "height": "count"},
    "button": {"label*": 60, "key": "key", "strong": "flag",
               "mark": {"in*": "id", "as*": "id"}, "send": {"text*": 8000, "to": 60}},
    "check": {"id*": "id", "label*": 200, "on": "flag"},
    "field": {"id*": "id", "label": 100, "hint": 200, "text": 2000},
    "list": {"id*": "id", "label": 100, "items*": [ITEMS["list"], 500], "ticks": "flag", "add": 100, "empty": 200},
    "grid": {"id*": "id", "label": 100, "items*": [ITEMS["grid"], 1000], "filter": "flag", "size": "count", "empty": 200,
             "states": [{"id*": "id", "label": 40, "tone": TONES}, 8]},
    "bars": {"label": 100, "items*": [ITEMS["bars"], 60], "unit": 12, "height": "count",
             "limit": {"value*": "count", "label": 60}},
    "numbers": {"label": 100, "items*": [ITEMS["numbers"], 200], "unit": 12, "better": BETTER},
    "row": {"parts*": "parts"},
    "column": {"parts*": "parts"},
    "line": {},
}
FILE = {"title*": 80, "about": 300, "parts*": "parts", "foot": "parts"}


def plain(text):
    return CONTROLS.sub("", text.replace("\r\n", "\n"))


class Reader:
    def __init__(self):
        self.problems = []
        self.count = 0
        self.named = {}

    def say(self, at, text):
        self.problems.append(f"{at}: {text}" if at else text)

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
                if got is not None:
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
        longest = 200 if rule == "value" else rule
        return plain(value) if len(value) <= longest else self.say(at, f"is longer than {longest} characters")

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

        if "of" in part:
            other(part["of"], ("list", "grid"), at + ".of")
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
    try:
        value = json.loads(data.decode("utf-8-sig"))
    except UnicodeDecodeError:
        return None, ["the file is not UTF-8 text"]
    except json.JSONDecodeError as e:
        return None, [f"line {e.lineno}, column {e.colno}: {e.msg[:1].lower() + e.msg[1:]}"]
    except (ValueError, RecursionError):
        return None, ["the file is not JSON that can be read"]
    return check(value)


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
    return (None, reader.problems) if reader.problems else (block, [])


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


def svg_size(data):
    tag = re.search(rb"<svg\b[^>]*>", data)
    if not tag:
        return None
    sides = [re.search(rb"""\s%s\s*=\s*["']\s*([\d.]+)(?:px)?\s*["']""" % side, tag[0]) for side in (b"width", b"height")]
    box = re.search(rb"""\sviewBox\s*=\s*["']\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)""", tag[0])
    try:
        wide, high = [float(s[1]) for s in sides] if all(sides) else [float(box[1]), float(box[2])] if box else [1, 1]
    except ValueError:
        return None
    return (round(wide, 2), round(high, 2)) if 0 < wide < 1e5 and 0 < high < 1e5 else None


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
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as f:
            found = os.fstat(fd)
            if not stat.S_ISREG(found.st_mode):
                return {"missing": "Not a picture"}
            head = f.read(1 << 18)
    except FileNotFoundError:
        return {"missing": "No such file"}
    except OSError:
        return {"missing": "Could not be read"}
    size = svg_size(head) if ending == ".svg" else size_of(head)
    if found.st_size > MAX_PICTURE or ending == ".svg" and found.st_size > MAX_BYTES or ending != ".svg" and size and size[0] * size[1] > MAX_PIXELS:
        return {"missing": "Too large to show"}
    if not size:
        return {"missing": "Not a picture"}
    out = {"size": list(size)}
    if ending != ".svg" and size[0] * size[1] > GRID_PIXELS:
        out["heavy"] = True
    if into:
        name = hashlib.sha256(f"{path}\0{found.st_mtime_ns}\0{found.st_size}".encode("utf-8", "surrogateescape")).hexdigest()[:32] + ending
        try:
            os.symlink(path, os.path.join(into, name))
        except FileExistsError:
            pass
        out["src"] = name
    return out


def pictures(block, folder, into):
    if into:
        os.makedirs(into, mode=0o700, exist_ok=True)
        trim(into)
    for part, _ in each(block["parts"], "parts"):
        for entry in [part] if part["part"] == "picture" else part["items"] if part["part"] == "grid" else []:
            if "file" in entry:
                entry["picture"] = picture(os.path.join(folder, os.path.expanduser(entry["file"])), into)


def trim(into):
    links = [e for e in os.scandir(into) if e.is_symlink()]
    if len(links) <= MAX_LINKS:
        return
    for e in sorted(links, key=lambda e: e.stat(follow_symlinks=False).st_mtime)[:len(links) - MAX_LINKS // 2]:
        os.unlink(e.path)


def answers_file(path):
    """where the window keeps what the person ticked, typed and marked in a block file"""
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    name = hashlib.sha256(os.path.realpath(path).encode("utf-8", "surrogateescape")).hexdigest()[:24]
    return os.path.join(base, "dactyl", "block-answers", name + ".json")


def folder():
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "dactyl", "blocks")


def saved():
    """(flavor, path) of the block files in the configuration folder"""
    try:
        names = sorted(os.listdir(folder()))
    except OSError:
        return []
    return [(FLAVOR + n[:-len(ENDING)], os.path.join(folder(), n)) for n in names if n.endswith(ENDING) and ID.fullmatch(n[:-len(ENDING)])]


def types():
    out = []
    for flavor, path in saved():
        block, problems = read(path)
        out.append({"flavor": flavor, "title": (block or {}).get("title") or flavor[len(FLAVOR):], "file": path,
                    "description": (block or {}).get("about") or (f"{os.path.basename(path)}: {problems[0]}" if problems else "a block file"),
                    "state": "available"})
    return out


def file_of(target):
    """the block file that FLAVOR names, or None. a path has a / or the ending"""
    if target.startswith(FLAVOR):
        return dict(saved()).get(target)
    return os.path.realpath(target) if "/" in target or target.endswith(ENDING) else None


def opened(ctx, path):
    """(pane, tab) of the panes that show the file, from the window's own document"""
    def walk(node, tab):
        content = node.get("content") or {}
        if content.get("mod") == MOD and (content.get("props") or {}).get("file") == path:
            yield node.get("id"), tab
        for child in node.get("children") or []:
            yield from walk(child, tab)
    return [hit for tab, t in ctx.world.doc_tabs.items() for hit in walk(t.get("root") or {}, tab)]


def showing(rex, ctx, path):
    """the panes that show the file, or none when the core does not answer"""
    try:
        return [pane for pane, _ in opened(ctx, path)]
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
    if side not in ("right", "below") or opts.get("ratio"):
        raise rex.unsupported("a block file with --ratio, or split left or above")
    block, problems = read(path)
    if problems:
        report(rex, path, problems)
    made = props(path, block)
    if opts.get("print"):
        return rex.emit_json({**made, "open": showing(rex, ctx, path)})
    there = opened(ctx, path)
    if there:
        pane = there[0][0]
        if opts.get("focus") is not False:
            ctx.app_do("pane.focus", {"pane": pane})
    else:
        before = (ctx.app_status() or {}).get("focused_pane")
        anchor = ctx.app_pane(rex.pick_block(ctx, opts))
        pane = ctx.app_do("pane.split", {"direction": "down" if side == "below" else "right", "pane": anchor,
                                         "mod": made["mod"], "props": made["props"]}).get("pane")
        ctx.app_do("pane.rename", {"pane": pane, "name": made["name"]})
        # the person may be typing in the pane that asked, and a letter is a button here
        if before and not opts.get("focus"):
            ctx.app_do("pane.focus", {"pane": before})
    if opts.get("json"):
        return rex.emit_json({"pane": pane, "file": path, "new": not there})
    rex.emit(f"{'already open' if there else 'opened'}: {rex.shown(block['title'])}")


def named_file(rex, pos, what):
    if len(pos) != 1:
        raise rex.Fail(rex.USAGE, f"rex: block {what} takes one FILE")
    return file_of(pos[0]) or os.path.realpath(pos[0])


def command(rex, verb, ctx, opts, pos):
    path = named_file(rex, pos, verb)
    if verb == "check":
        block, problems = read(path)
        if block:
            into = opts.get("pictures")
            pictures(block, os.path.dirname(path), into)
            if into:
                os.makedirs(os.path.dirname(answers_file(path)), mode=0o700, exist_ok=True)
        if opts.get("json"):
            return rex.emit_json({"block": block, "problems": problems, "answers": answers_file(path),
                                  **({"panes": showing(rex, ctx, path)} if opts.get("panes") else {})})
        if problems:
            report(rex, path, problems)
        lost = [(at, p["file"], p["picture"]["missing"]) for at, p in shown_files(block) if "missing" in p["picture"]]
        for at, name, why in lost:
            sys.stderr.write(f"{at}: {rex.shown(name)}: {why.lower()}\n")
        return rex.emit("no problems" if not lost else f"{len(lost)} of its pictures cannot be shown")
    try:
        with open(answers_file(path), encoding="utf-8") as f:
            found = json.load(f)
    except (OSError, ValueError):
        found = {}
    rex.emit(json.dumps(found.get("answers") or {}, indent=2, ensure_ascii=True))


def shown_files(block):
    for part, at in each(block["parts"], "parts"):
        if part["part"] == "picture" and "file" in part:
            yield at, part
        for i, entry in enumerate(part["items"] if part["part"] == "grid" else []):
            yield f"{at}.items[{i}]", entry
