"""what a terminal's machine has: the folders under a path, and the tcp ports its programs listen on"""
import ipaddress
import os
import re
import socket
import subprocess
import time

import hostos
import termstate
from clientactions import stamp
from sandbox import parents, which

ENTRIES, BYTES = 2000, 900000


# ---- folders

def home_of(uid):
    if uid == os.getuid():
        return os.path.expanduser("~")
    import pwd
    try:
        return pwd.getpwuid(uid).pw_dir
    except KeyError:
        return ""


def list_dir(t, args):
    """terminal.list_dir, or a string that says what is wrong"""
    path, prefix, limit, files = args.get("path") or "", args.get("prefix") or "", args.get("limit") or 0, bool(args.get("files"))
    if not isinstance(path, str) or not isinstance(prefix, str) or "\0" in path:
        return "bad_request: path and prefix are strings"
    if isinstance(limit, bool) or not isinstance(limit, (int, float)):
        return "bad_request: limit is a number"
    limit = min(max(int(limit), 1), ENTRIES) if limit > 0 else ENTRIES
    fg = t.get("foreground") or {}
    found = termstate.proc(fg.get("pid") or t.get("pid") or 0)
    home = home_of(found[0]["user_id"] if found else os.getuid())
    if path == "~" or path.startswith("~/"):
        path = home + path[1:]
    path = os.path.normpath(os.path.join(fg.get("cwd") or t.get("cwd") or home or "/", path))
    out = {"path": path, "home": home, "status": "ok", "entries": [], "truncated": False}
    size = 0
    try:
        with os.scandir(path) as listed:
            for entry in listed:
                if not entry.name.lower().startswith(prefix.lower()):
                    continue
                link = entry.is_symlink()
                try:
                    folder = entry.is_dir()
                except OSError:
                    folder = False
                if not folder and (not files or link and not os.path.exists(entry.path)):
                    continue
                name = os.fsencode(entry.name).decode("utf-8", "replace")
                size += len(name.encode()) + 40
                if len(out["entries"]) >= limit or size > BYTES:
                    out["truncated"] = True
                    break
                out["entries"].append({"name": name, **({"symlink": True} if link else {}), **({} if folder else {"file": True})})
    except FileNotFoundError:
        out["status"] = "missing"
    except NotADirectoryError:
        out["status"] = "not_dir"
    except OSError:
        out["status"] = "denied"
    return out


# ---- ports

def plain_address(text):
    """an address as rex writes it: no brackets, a mapped ipv4 one as ipv4, a zone by its number"""
    text, _, zone = text.partition("%")
    text = text.strip("[]")
    if text in ("*", ""):
        return "::"
    try:
        found = ipaddress.ip_address(text)
    except ValueError:
        return text
    if found.version == 6 and found.ipv4_mapped:
        return str(found.ipv4_mapped)
    if zone and found.version == 6:
        try:
            zone = str(socket.if_nametoindex(zone))
        except OSError:
            pass
        return "%s%%%s" % (found, zone)
    return str(found)


def linux_sockets():
    if not which("ss"):
        raise OSError("finding ports needs the ss program")
    out = subprocess.run(["ss", "-Hltnp"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10).stdout
    for line in out.splitlines():
        fields = line.split()
        if len(fields) < 4:
            continue
        address, _, port = fields[3].rpartition(":")
        pids = {int(p) for p in re.findall(r"\bpid=(\d+)", line)}
        if port.isdigit():
            yield plain_address(address), int(port), pids


def mac_sockets(family):
    if not family:
        return
    out = subprocess.run(["/usr/sbin/lsof", "-nP", "-a", "-p", ",".join(map(str, sorted(family))), "-iTCP", "-sTCP:LISTEN", "-Fptn"],
                         stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10).stdout
    pid, kind = 0, ""
    for line in out.splitlines():
        if line[:1] == "p":
            pid = int(line[1:])
        elif line[:1] == "t":
            kind = line[1:]
        elif line[:1] == "n":
            address, _, port = line[1:].rpartition(":")
            if port.isdigit():
                yield "0.0.0.0" if address == "*" and kind == "IPv4" else plain_address(address), int(port), {pid}


class Ports:
    """the ports of terminals on this machine. remembers when it first saw each"""

    def __init__(self):
        self.first = {}

    def scan(self, terminals):
        """a terminal.ports result for each address"""
        tops = {t["pid"]: t["address"] for t in terminals if termstate.local(t) and t.get("pid") and t.get("state") != "finished"}
        out = {t["address"]: {"status": "ok" if termstate.local(t) else "unsupported", "ports": [], "processes": []} for t in terminals}
        if not tops:
            return out
        up = dict(parents())

        def home(pid):
            for _ in range(64):
                if pid in tops or pid not in up:
                    return tops.get(pid)
                pid = up[pid]

        of = {}
        for pid in {*up, *tops}:
            addr = home(pid)
            if addr:
                of[pid] = addr
                try:
                    # another user's sockets are not ours to read
                    if not hostos.MAC and os.stat("/proc/%d" % pid).st_uid != os.getuid() and os.getuid():
                        out[addr]["status"] = "partial"
                except OSError:
                    pass
        found = {}
        for address, port, pids in mac_sockets(of) if hostos.MAC else linux_sockets():
            for addr in {of[p] for p in pids if p in of}:
                held = found.setdefault(addr, {}).setdefault((port, address), set())
                held.update(p for p in pids if of.get(p) == addr)
        now, still = stamp(time.time() * 1000), {}
        for addr, sockets in found.items():
            described = {}
            for (port, address), pids in sorted(sockets.items()):
                pid = min(pids)
                key = (addr, port, address, pid)
                still[key] = self.first.get(key, now)
                out[addr]["ports"].append({"port": port, "address": address, "protocol": "tcp", "first_seen_at": still[key], "pid": pid})
                process = termstate.proc(pid)
                if process:
                    described[pid] = process[0]
            out[addr]["processes"] = [described[p] for p in sorted(described)]
        self.first = {**{k: v for k, v in self.first.items() if k[0] not in out}, **still}
        return out
