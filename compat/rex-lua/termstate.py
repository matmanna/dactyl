"""a terminal's processes and reported status, in rex's shapes"""
import itertools
import os
import re
import time

import hostos
from clientactions import stamp, user_name

INTERPRETERS = re.compile(r"(node|bun|deno|python|ruby|perl|php|lua|luajit|sh|bash|zsh|dash|ksh|fish)[0-9.]*$")
FIELDS = ("state", "kind", "progress", "app", "title", "msg")
MAX_ANCESTORS = 16


def link(path):
    try:
        return os.readlink(path)
    except OSError:
        return None


def script_of(name, argv, cwd):
    """the script an interpreter runs, when its first argument is one"""
    if not INTERPRETERS.match(os.path.basename(name or "")) or len(argv) < 2 or argv[1].startswith("-"):
        return None
    path = os.path.join(cwd or "/", argv[1])
    return path if os.path.isfile(path) else None


def about(pid, uid, name, path, argv, cwd):
    out = {"pid": pid, "user_id": uid, "user": user_name(uid), "name": name}
    for key, value in (("path", path), ("argv0", argv[0][:256]), ("script", script_of(name, argv, cwd)), ("cwd", cwd)):
        if value:
            out[key] = value
    return out


def mac_proc(pid):
    import macproc
    try:
        p, path, argv = macproc.process(pid), macproc.program(pid), macproc.arguments(pid)[0]
    except OSError:
        return None
    try:
        cwd = macproc.folder(pid)
    except OSError:
        cwd = None
    return about(pid, p.uid, os.path.basename(path) or p.name, path, argv or [""], cwd), p.ppid


def proc(pid):
    """a process of this machine and its parent's pid, or None. never its arguments, since they can hold secrets"""
    if hostos.MAC:
        return mac_proc(pid)
    base = "/proc/%d" % pid
    try:
        with open(base + "/stat") as f:
            stat = f.read()
        uid = os.stat(base).st_uid
        with open(base + "/cmdline", "rb") as f:
            argv = f.read().decode("utf-8", "replace").rstrip("\0").split("\0")
    except (OSError, ValueError):
        return None
    comm, rest = stat[stat.index("(") + 1:stat.rindex(")")], stat[stat.rindex(")") + 2:].split()
    path = (link(base + "/exe") or "").removesuffix(" (deleted)") or None
    return about(pid, uid, os.path.basename(path) if path else comm, path, argv, link(base + "/cwd")), int(rest[1])


def described(pid, known, here=True):
    """a process as rex gives it. known is what dactyl-core said, for one that cannot be read here"""
    found = proc(pid) if here and pid else None
    if found:
        return found[0]
    argv = known.get("argv") or []
    out = {"pid": pid or 0, "user_id": os.getuid(), "name": known.get("name") or os.path.basename(argv[0] if argv else "")}
    if argv:
        out["argv0"] = argv[0][:256]
    if known.get("cwd"):
        out["cwd"] = known["cwd"]
    return out


def local(t):
    return not t.get("remote") and "/" not in str(t.get("address"))


def foreground(t):
    fg = t.get("foreground")
    if not fg:
        return None
    out = described(fg.get("pid"), fg, local(t))
    # dactyl-core names the program a wrapper runs
    if fg.get("name"):
        out["name"] = fg["name"]
    return out


def ancestors(pid, top):
    """the processes between two, nearest first and ending with top, or None when they are not one line"""
    out = []
    while pid != top:
        found = proc(pid)
        up = proc(found[1]) if found and found[1] > 1 else None
        if not up or len(out) == MAX_ANCESTORS:
            return None
        out.append(up[0])
        pid = found[1]
    return out or None


def line_of(t):
    fg = t.get("foreground") or {}
    return ancestors(fg["pid"], t["pid"]) if local(t) and fg.get("pid") and t.get("pid") else None


def process(t):
    """the result of terminal.process"""
    out = {}
    if t.get("state") == "finished":
        code = t.get("exit_code")
        out["last_exit"] = {"exit_code": -1 if code is None else code}
        if code != 0:
            out["last_exit"]["error"] = "exit status %s" % code if code is not None else "signal %s" % t.get("signal")
        return out
    if t.get("pid"):
        out["child"] = described(t["pid"], {"argv": t.get("argv"), "cwd": t.get("cwd")}, local(t))
    fg = foreground(t)
    if fg:
        out["foreground"] = fg
        line = line_of(t)
        if line:
            out["ancestors"] = line
    return out


def owner(t):
    fg = foreground(t)
    return {"pid": fg["pid"], "name": fg["name"]} if fg and fg["pid"] else None


def parent_app(t, ident):
    """the app of the nearest record above, whose ids are paths such as build/test"""
    kept = t.get("records") or {}
    while "/" in ident:
        ident = ident.rpartition("/")[0]
        if (kept.get(ident) or {}).get("app"):
            return kept[ident]["app"]
    return (t.get("status") or {}).get("app")


def record(t, ident, status, holder):
    out = {"id": ident} if ident else {}
    out.update({k: status[k] for k in FIELDS if status.get(k) is not None})
    out.setdefault("state", "idle")
    app = status.get("app") or parent_app(t, ident)
    if app:
        out["effective_app"] = app
    out["updated_at"] = stamp(t.get("status_ms") or time.time() * 1000)
    if holder:
        out["owner"] = holder
    return out


def statuses(t):
    """what a terminal's programs reported, by record id. the terminal's own has the id ''"""
    out = {"": t["status"]} if t.get("status") else {}
    out.update({k: v for k, v in sorted((t.get("records") or {}).items()) if isinstance(v, dict)})
    return out


def records(t):
    holder = owner(t)
    return [record(t, ident, status, holder) for ident, status in statuses(t).items()]


def changed(before, now):
    """the records that a status event set, in rex's order"""
    old, holder = statuses(before), owner(now)
    return [(ident, record(now, ident, status, holder)) for ident, status in statuses(now).items() if old.get(ident) != status]


def terminal_path(pid):
    """the pseudo-terminal a process runs in, or None"""
    if hostos.MAC:
        import macproc
        return macproc.tty(macproc.process(pid).device)
    with open("/proc/%d/stat" % pid) as f:
        tty = int(f.read().rpartition(")")[2].split()[4])
    major, minor = tty >> 8 & 0xfff, tty & 0xff | tty >> 12 & 0xfff00
    return "/dev/pts/%d" % ((major - 136) * 256 + minor) if 136 <= major <= 143 else None


def input_mode(t):
    """how the terminal takes input, read from the tty of the program it started. None when that cannot be read"""
    import termios
    if not local(t) or not t.get("pid"):
        return None
    try:
        path = terminal_path(t["pid"])
        if not path:
            return None
        fd = os.open(path, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            flags = termios.tcgetattr(fd)[3]
        finally:
            os.close(fd)
    except (OSError, ValueError, IndexError, termios.error):
        return None
    return {"echo": bool(flags & termios.ECHO), "canonical": bool(flags & termios.ICANON), "signals": bool(flags & termios.ISIG)}


class Blobs:
    """texts too long for one reply, read in parts"""
    KEEP, LEAST, MOST = 32, 49152, 983040

    def __init__(self):
        self.held, self.numbers = {}, itertools.count(1)

    def keep(self, addr, text):
        ident = next(self.numbers)
        self.held[ident] = (addr, text.encode())
        while len(self.held) > self.KEEP:
            self.held.pop(min(self.held), None)
        return ident

    @classmethod
    def cut(cls, data, most):
        """as much of data as fits in most bytes once it is a json string, whole characters only"""
        import json
        text = data[:most].decode("utf-8", "ignore")
        while text and len(json.dumps(text, ensure_ascii=False).encode()) - 2 > most:
            over = len(json.dumps(text, ensure_ascii=False).encode()) - 2 - most
            text = text[:-max(1, over // 6)]
        return text

    def read(self, addr, args):
        """a part of a held text, or a string that says what is wrong"""
        ident, offset, most = args.get("id") or 0, args.get("offset") or 0, args.get("max_bytes") or self.LEAST
        if not all(isinstance(v, (int, float)) and v >= 0 for v in (ident, offset, most)):
            return "bad_request: id, offset and max_bytes are numbers of 0 or more"
        ident, offset, most = int(ident), int(offset), min(int(most), self.MOST)
        # a plugin's calls run on threads that share this
        mine = [i for i, (a, _) in list(self.held.items()) if a == addr]
        ident = ident or max(mine, default=0)
        if ident not in mine:
            return "not_found: that result is gone"
        data = self.held[ident][1]
        text = self.cut(data[offset:], most)
        # room for less than one character
        if not text and offset < len(data):
            text = data[offset:offset + 4].decode("utf-8", "ignore")[:1]
        return {"id": ident, "data": text, "total": len(data), "eof": offset + len(text.encode()) >= len(data)}
