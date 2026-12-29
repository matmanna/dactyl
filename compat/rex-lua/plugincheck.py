#!/usr/bin/env python3
"""reads a rex plugin's lua without running it, and says which of the calls it makes dactyl answers

  plugincheck.py [--json] FOLDER...

what dactyl has is read from rex.lua and luahost.py beside this file, what is partial from API.md"""
import ast
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
SKIP = {"node_modules", "tests", "test", "spec", "specs", "meta", "types", "typings", "fixtures", "target", "dist", "vendor"}
LARGEST = 2 << 20
API_GROUPS = ("session.", "client.", "server.", "hosts.", "block.", "block_creator.", "target.")
ACTION = re.compile(r"(?:client|pane|session)\.[a-z_]+(?:\.[a-z_]+)*$")
STRING = r"""(?:"((?:[^"\\\n]|\\.)*)"|'((?:[^'\\\n]|\\.)*)')"""
CALL = r"\s*\(?\s*"
# what dactyl-core's events and extra notifications have as their type, heard as dactyl.TYPE
CORE_EVENTS = {"created", "finished", "lost", "removed", "restarted", "title", "labels", "keep", "size", "foreground", "turn", "doc",
               "bell", "notification", "progress", "clipboard", "status_removed", "resume", "pwd", "client"}
MAC = {
    "osascript": (r"\bosascript\b", ("notify-send", "zenity", "kdialog", "xdg-open")),
    "pbcopy": (r"\bpbcopy\b", ("wl-copy", "xclip", "xsel")),
    "pbpaste": (r"\bpbpaste\b", ("wl-paste", "xclip", "xsel")),
    "open": (r"(?:^|[;&|]\s*)(?:/usr/bin/)?open(?:\s+-\w|\s+[\"'$]|$)", ("xdg-open",)),
    "defaults": (r"(?:^|[;&|]\s*)(?:/usr/bin/)?defaults(?:\s+(?:read|write)\b|$)", ()),
}


def source(name, root):
    try:
        with open(os.path.join(root, name), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def constants(text, wanted):
    """top level names of a python file whose values are plain, without importing it"""
    out = {}
    for node in ast.parse(text or "").body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and getattr(node.targets[0], "id", None) in wanted:
            value = node.value
            if isinstance(value, ast.Dict):
                out[node.targets[0].id] = {k.value for k in value.keys if isinstance(k, ast.Constant)}
            elif isinstance(value, (ast.List, ast.Set)):
                out[node.targets[0].id] = {v.value for v in value.elts if isinstance(v, ast.Constant)}
    return out


class Known:
    """what this copy of dactyl answers"""

    def __init__(self, root=HERE):
        lua, host = source("rex.lua", root) + "\n" + source("helpers.lua", root), source("luahost.py", root)
        names = constants(host, {"SESSION_METHODS", "NOT_YET", "API", "CLIENT_ACTIONS"})
        own = constants(source("clientactions.py", root), {"OWN"})
        self.session = names.get("SESSION_METHODS", set()) - names.get("NOT_YET", set())
        self.api = names.get("API", set()) | {"target.resolve"} | {"session." + n for n in self.session}
        self.actions = names.get("CLIENT_ACTIONS", set()) | own.get("OWN", set())
        code = strip(lua)
        self.rex = {"rex", "rex.session", "rex.session_id", "rex.block_id", "rex.client_id", "rex.args", "rex.json"}
        self.rex |= {"rex." + a for a in re.findall(r"\bfunction rex\.([\w.]+)", code)}
        for m in re.finditer(r"\brex\.([\w.]+)\s*=(?!=)\s*([\w.]*)", code):
            if m[2] != "no_prompt":
                self.rex.add("rex." + m[1])
        for m in re.finditer(r"\brex\.(\w+)\s*=\s*(?:setmetatable\()?\{", code):
            for name in fields(code, m.end() - 1):
                self.rex.add("rex.%s.%s" % (m[1], name))
        self.rex |= {"rex.json." + n for n in ("encode", "decode", "null", "array")}
        if "rex.ui.pick" not in self.rex:
            self.rex.discard("rex.ui")
        # any client method is passed on as client.NAME
        self.client = {n[7:] for n in self.api if n.startswith("client.")}
        self.events = set()
        for name in ("luahost.py", "viewstate.py", "rexplugin.py", "blockapi.py"):
            self.events |= {bare(n) for n in re.findall(r'\bemit\(\s*"([\w.]+)"', source(name, root))}
        if "client_disconnected" in host:
            self.events |= {"client_disconnected"}
        extra = re.search(r"^EXTRA_EVENTS = \{(.*?)^\}", source("rexlayout.py", root), re.M | re.S)
        self.events |= set(re.findall(r':\s*\("(\w+)"', extra[1] if extra else "")) | {"block_event"}
        if "block_creators_changed" in host:
            self.events.add("block_creators_changed")
        self.partial, self.notes = rows(source("API.md", root))

    def has(self, call):
        kind, _, name = call.partition(" ")
        if kind == "call":
            return name in self.api
        if kind == "action":
            return name in self.actions
        if kind == "event":
            # a name that still has a dot is an event of some plugin's block
            return name[7:] in CORE_EVENTS if name.startswith("dactyl.") else bare(name) in self.events or "." in bare(name)
        parts = call.split(".")
        if parts[1] == "session" and len(parts) > 2:
            return parts[2] in self.session
        if parts[1] == "client" and len(parts) > 2:
            return parts[2] == "queue" or parts[2] in self.client
        return call in self.rex


def bare(name):
    return name.removeprefix("com.superlogical.").removeprefix("terminal.")


def rows(text):
    """the api page's rows whose state is partial: names, and the note of each"""
    found, section = {}, ""
    for line in text.splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line)[1:-1]] if line.startswith("|") else []
        if len(cells) < 3 or not cells[2].startswith("partial"):
            continue
        for name in re.findall(r"`([^`]+)`", cells[0]):
            inner = re.match(r'rex\.call\("([\w.]+)"', name)
            name = re.match(r"[\w.]*", name)[0]
            if inner:
                name = inner[1]
                name = ("rex." if name.startswith("session.") else "call ") + name
            elif section == "session methods":
                name = "rex.session." + name
            elif section == "events":
                name = "event " + bare(name)
            elif not name.startswith("rex."):
                continue
            found.setdefault(name, cells[2].partition(":")[2].strip())
    found.pop("event rex.on", None)
    return set(found), found


def strip(text):
    """lua without its comments. strings stay"""
    out, i = [], 0
    token = re.compile(r"--\[(=*)\[|--[^\n]*|\[(=*)\[|\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'", re.S)
    while True:
        m = token.search(text, i)
        if not m:
            return "".join(out) + text[i:]
        out.append(text[i:m.start()])
        level = m[1] if m[1] is not None else m[2]
        if level is not None:
            end = text.find("]" + level + "]", m.end())
            end = len(text) if end < 0 else end + len(level) + 2
            whole = text[m.start():end]
            out.append("\n" * whole.count("\n") if m[1] is not None else json.dumps(whole[len(level) + 2:-len(level) - 2], ensure_ascii=False))
            i = end
        else:
            out.append("" if m[0].startswith("--") else m[0])
            i = m.end()


def fields(code, at):
    """the names a table constructor that opens at `at` sets"""
    depth, out, i = 0, [], at
    word = re.compile(r"\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'|\b(\w+)\s*=(?!=)|\bfunction\b|\b(?:if|do)\b|\bend\b|[{}()]")
    blocks = 0
    while True:
        m = word.search(code, i)
        if not m:
            return out
        i = m.end()
        if m[0] in "{(":
            depth += 1
        elif m[0] in "})":
            depth -= 1
            if depth == 0:
                return out
        elif m[0] in ("function", "if", "do"):
            blocks += 1
        elif m[0] == "end":
            blocks -= 1
        elif m[1] and depth == 1 and blocks == 0:
            out.append(m[1])


def text_of(m, first=1):
    return m[first] if m[first] is not None else m[first + 1]


def files(folder):
    if os.path.isfile(folder):
        yield folder
        return
    for at, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
        for name in sorted(names):
            path = os.path.join(at, name)
            if name.endswith(".lua") and not name.endswith(".d.lua") and not os.path.islink(path) and os.path.getsize(path) <= LARGEST:
                yield path


def load(folder):
    out = []
    for path in files(folder):
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        if text.startswith("---@meta") or re.search(r"\bvim\.(?:api|fn|cmd|keymap|o|g|env|system|uv|loop|schedule)\b", text):
            continue
        code = strip(text)
        # another program's lua with a variable of that name
        if not re.search(r"\blocal\s+(?:function\s+rex\b|rex\s*=\s*(?!_G\b|rex\b))", code):
            out.append(code)
    return out


def expand(code):
    """`local ui = rex.ui` and the like, written out"""
    for m in list(re.finditer(r"\blocal\s+(\w+)\s*=\s*(rex(?:\.\w+){1,2})[ \t]*(?=\n|;|$)", code)):
        if m[1] not in ("rex", m[2].rsplit(".", 1)[1] if m[2].count(".") > 1 else ""):
            code = re.sub(r"(?<![\w.:\"'])%s(?=\s*[.({\[])(?!\s*=)" % re.escape(m[1]), m[2], code)
    return code


def calls_in(code):
    found = set()
    for m in re.finditer(r"(?<![\w.:])rex((?:\.[a-zA-Z_]\w*)+)", re.sub(STRING, '""', code)):
        parts = m[1][1:].split(".")
        if parts[0] in ("args", "settings", "session_id", "block_id", "client_id"):
            parts = parts[:1]
        found.add("rex." + ".".join(parts[:2]))
    for m in re.finditer(r"\bcall" + CALL + STRING, code):
        name = text_of(m)
        if name.startswith(API_GROUPS):
            found.add("rex." + name if name.startswith("session.") else "call " + name)
    for m in re.finditer(r"\brex\.(?:on|wait)" + CALL + STRING, code):
        found.add("event " + bare(text_of(m)))
    acts = [text_of(m) for m in re.finditer(r"\brex\.client\.(?:queue|perform)" + CALL + STRING, code)]
    acts += [text_of(m) for m in re.finditer(r"\baction\s*=\s*" + STRING, code)]
    acts += [text_of(m, 3) for m in re.finditer(r"\brex\.bind" + CALL + STRING + r"\s*,\s*" + STRING, code)]
    found |= {"action " + a for a in acts if ACTION.match(a)}
    return found


def programs_in(code):
    """the first word of each command that is written out"""
    found = set()
    for m in re.finditer(r"(?:\brex\.exec(?:\.start|\.session)?" + CALL + r"\{\s*|\b(?:command|argv|cmd)\s*=\s*\{\s*)" + STRING, code):
        name = text_of(m).strip()
        if name and not re.search(r"[\s$]", name):
            found.add(os.path.basename(name))
    return found


def mac_only_in(code):
    strings = [text_of(m) for m in re.finditer(STRING, code)]
    linux = any(re.search(r"\blinux\b|\buname\b|\bXDG_\w+|\bWAYLAND_DISPLAY\b", s, re.I) for s in strings)
    heads = {text_of(m) for m in re.finditer(r"\{\s*" + STRING, code)}
    out = set()
    for tool, (pattern, instead) in MAC.items():
        short = tool in ("open", "defaults")
        said = [s for s in strings if re.search(pattern, s) and (not short or s in heads or " " in s.strip())]
        if said and not linux and not any(re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(i), s) for i in instead for s in strings):
            out.add(tool)
    return out


def scan(folder, known=None):
    """{"calls", "missing", "partial", "mac_only", "programs"} of the lua in a folder or a file. nothing is run"""
    known = known or Known()
    code = [expand(c) for c in load(folder)]
    whole = "\n".join(code)
    calls = set()
    for c in code:
        calls |= calls_in(c)
    # a table that only leads to another name says nothing by itself
    calls = {c for c in calls if not any(o.startswith(c + ".") for o in calls) or re.search(r"(?<![\w.:])%s\s*[({\"']" % re.escape(c), whole)}
    missing = {c for c in calls if not known.has(c)}
    return {"calls": sorted(calls), "missing": sorted(missing), "partial": sorted((calls - missing) & known.partial),
            "mac_only": sorted(mac_only_in(whole)), "programs": sorted(programs_in(whole))}


def main(argv):
    as_json = "--json" in argv
    folders = [a for a in argv if a != "--json"]
    if not folders or any(a.startswith("-") for a in folders):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    known, found = Known(), {}
    for folder in folders:
        if not os.path.exists(folder):
            print("plugincheck: no such folder: " + folder, file=sys.stderr)
            return 1
        found[folder] = scan(folder, known)
    if as_json:
        print(json.dumps(found[folders[0]] if len(folders) == 1 else found, indent=2))
        return 0
    for folder, got in found.items():
        print("%s: %d calls, %s" % (folder, len(got["calls"]), "%d missing" % len(got["missing"]) if got["missing"] else "nothing missing"))
        for name in got["missing"]:
            print("  missing   " + name)
        for name in got["partial"]:
            print("  partial   %s%s" % (name, ": " + known.notes[name] if known.notes.get(name) else ""))
        for name in got["mac_only"]:
            print("  mac only  " + name)
        if got["programs"]:
            print("  runs      " + ", ".join(got["programs"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
