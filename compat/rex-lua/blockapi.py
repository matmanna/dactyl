"""what a running block shares with the programs that call it: its socket, and the checks on what goes in"""
import copy
import json
import os
import re
import selectors
import socket
import time

import coreconn


def socket_dir():
    runtime = os.environ.get("XDG_RUNTIME_DIR") or "/run/user/%d" % os.getuid()
    return os.path.join(runtime, "dactyl-block")


def core_path():
    ours = os.environ.get("DC_SOCKET") or coreconn.config_socket(os.environ)
    if not ours:
        runtime = os.environ.get("XDG_RUNTIME_DIR") or "/run/user/%d" % os.getuid()
        ours = os.path.join(runtime, "dactyl-core", (os.environ.get("DC_SESSION") or "default") + ".sock")
    return os.path.realpath(ours)


def connect(path, timeout=35):
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(timeout)
    try:
        s.connect(path)
    except OSError:
        s.close()
        return None
    return s


def ask(path, message, timeout):
    """one request to a block and its one answer, or None when nothing listens there. raises OSError or ValueError"""
    s = connect(path, timeout)
    if not s:
        return None
    with s, s.makefile("r") as stream:
        s.sendall(json.dumps(message).encode() + b"\n")
        return json.loads(stream.readline())


def find(address):
    """(socket path, what the block says it is) for the lua block in the terminal at address, else (None, None)"""
    folder = socket_dir()
    core = core_path()
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if not name.endswith(".sock"):
            continue
        path = os.path.join(folder, name)
        try:
            found = ask(path, {"info": True}, 1)
        except (OSError, ValueError):
            continue
        if found and found.get("block_id") == "block:" + address and found.get("core") == core:
            return path, found
    return None, None


class Listener:
    """hears what the running blocks of this core emit. ask again within RESCAN seconds for the blocks opened since"""
    RESCAN = 0.25
    LONGEST = 8 << 20

    def __init__(self):
        self.sel = selectors.DefaultSelector()
        self.folder, self.core = socket_dir(), core_path()
        # by socket path: [inode, connection or None for a block of another core, bytes read, what it says it is]
        self.blocks = {}
        self.look_at = 0.0

    def fileno(self):
        return self.sel.fileno()

    def look(self):
        self.look_at = time.monotonic() + self.RESCAN
        here = {}
        try:
            with os.scandir(self.folder) as entries:
                here = {e.path: e.inode() for e in entries if e.name.endswith(".sock")}
        except OSError:
            pass
        for path in [p for p, b in self.blocks.items() if b[1] is None and here.get(p) != b[0]]:
            del self.blocks[path]
        for path, inode in here.items():
            if path not in self.blocks:
                s = socket.socket(socket.AF_UNIX)
                s.setblocking(False)
                try:
                    s.connect(path)
                    s.sendall(b'{"subscribe": true}\n')
                except OSError:
                    s.close()
                    continue
                self.blocks[path] = [inode, s, b"", None]
                self.sel.register(s, selectors.EVENT_READ, path)

    def drop(self, path, forget=True):
        block = self.blocks[path]
        self.sel.unregister(block[1])
        block[1].close()
        block[1:3] = None, b""
        if forget:
            del self.blocks[path]

    def read(self, path):
        block = self.blocks[path]
        try:
            data = block[1].recv(262144)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        block[2] += data
        if not data or len(block[2]) > self.LONGEST:
            return self.drop(path)
        *lines, block[2] = block[2].split(b"\n")
        for line in lines:
            try:
                message = json.loads(line)
            except ValueError:
                return self.drop(path, False)
            if block[3] is None:
                block[3] = message
                if message.get("core") != self.core or not message.get("block_id") or not message.get("flavor"):
                    return self.drop(path, False)
            elif isinstance(message.get("event"), str):
                yield block[3], message["event"], message.get("payload")

    def heard(self, timeout=0):
        """(what the block says it is, event name, payload) of each event that came"""
        if time.monotonic() >= self.look_at:
            self.look()
        for key, _ in self.sel.select(timeout):
            yield from self.read(key.data)


# ---- json schemas

def type_name(value):
    if value is None:
        return "null"
    for kind, name in ((bool, "boolean"), (int, "integer"), (float, "number"), (str, "string"), (list, "array")):
        if isinstance(value, kind):
            return name
    return "object"


def is_type(value, want, empty):
    got = type_name(value)
    if want == got or want == "number" and got == "integer":
        return True
    if want == "integer":
        return got == "number" and value.is_integer()
    # an empty lua table does not say which of the two it is
    return empty and want in ("array", "object") and value in ([], {})


def mismatch(value, schema, at="", extras=True, empty=False):
    """why value does not fit the schema, or None. extras=False lets unnamed properties of the value through"""
    if schema is True or not isinstance(schema, (dict, bool)):
        return None
    where = 'argument "%s"' % at if at else "the arguments"
    if schema is False:
        return where + " is not allowed"
    want = schema.get("type")
    if want:
        wanted = want if isinstance(want, list) else [want]
        if not any(is_type(value, w, empty) for w in wanted):
            return "%s must be a %s, got %s" % (where, " or ".join(map(str, wanted)), type_name(value))
    if "enum" in schema and value not in schema["enum"]:
        return "%s must be one of %s" % (where, ", ".join(json.dumps(v) for v in schema["enum"]))
    if "const" in schema and value != schema["const"]:
        return "%s must be %s" % (where, json.dumps(schema["const"]))
    number = type_name(value) in ("integer", "number")
    sized = len(value) if isinstance(value, (str, list)) else None
    for key, applies, holds, text in (
        ("minimum", number, lambda n: value >= n, "at least"),
        ("maximum", number, lambda n: value <= n, "at most"),
        ("exclusiveMinimum", number, lambda n: value > n, "more than"),
        ("exclusiveMaximum", number, lambda n: value < n, "less than"),
        ("minLength", isinstance(value, str), lambda n: sized >= n, "at least characters:"),
        ("maxLength", isinstance(value, str), lambda n: sized <= n, "at most characters:"),
        ("minItems", isinstance(value, list), lambda n: sized >= n, "at least items:"),
        ("maxItems", isinstance(value, list), lambda n: sized <= n, "at most items:"),
    ):
        limit = schema.get(key)
        if applies and isinstance(limit, (int, float)) and not holds(limit):
            return "%s must be %s %s" % (where, text, limit)
    if isinstance(value, str) and isinstance(schema.get("pattern"), str):
        try:
            if not re.search(schema["pattern"], value):
                return "%s does not match %s" % (where, schema["pattern"])
        except re.error:
            pass
    for part in schema.get("allOf") or []:
        bad = mismatch(value, part, at, True, empty)
        if bad:
            return bad
    for key in ("anyOf", "oneOf"):
        parts = schema.get(key)
        if parts:
            fits = sum(mismatch(value, part, at, True, empty) is None for part in parts)
            if not fits or key == "oneOf" and fits > 1:
                return where + " does not match its schema"
    if isinstance(value, dict):
        return object_mismatch(value, schema, at, extras, empty)
    if isinstance(value, list) and "items" in schema:
        for n, item in enumerate(value):
            bad = mismatch(item, schema["items"], "%s[%d]" % (at, n + 1), True, empty)
            if bad:
                return bad
    return None


def object_mismatch(value, schema, at, extras, empty):
    props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    under = at + "." if at else ""
    for name in schema.get("required") or []:
        if name not in value:
            return 'argument "%s%s" is required' % (under, name)
    rest = schema.get("additionalProperties", True) if extras else True
    for name, item in value.items():
        if name in props:
            bad = mismatch(item, props[name], under + name, True, empty)
        elif rest is False:
            names = ", ".join(sorted(props)) or "none"
            return 'no argument named "%s%s"; it takes %s' % (under, name, names)
        else:
            bad = mismatch(item, rest, under + name, True, empty)
        if bad:
            return bad
    return None


def with_defaults(value, schema):
    """value, with the schema's defaults where it says nothing"""
    props = schema.get("properties") if isinstance(schema, dict) else None
    if not isinstance(value, dict) or not isinstance(props, dict):
        return value
    out = dict(value)
    for name, prop in props.items():
        if name in out:
            out[name] = with_defaults(out[name], prop)
        elif isinstance(prop, dict) and "default" in prop:
            out[name] = copy.deepcopy(prop["default"])
    return out
