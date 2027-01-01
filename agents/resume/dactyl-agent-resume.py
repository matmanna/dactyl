#!/usr/bin/env python3
"""Reports a resume command for coding agents that do not report one themselves.

Every few seconds: find codex, opencode, crush and the agents in RESUME running in a terminal
that speaks OSC 7577, work out the command that reopens the same session, and write the report
to that terminal.
claude code reports through its own hook (agents/claude-code), pi and omp by themselves.
"""
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

MAC = sys.platform == "darwin"
if MAC:
    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    import macproc
else:
    TICK = os.sysconf("SC_CLK_TCK")
    BOOT = time.time() - float(open("/proc/uptime").read().split()[0])


def mac_processes():
    for p in macproc.processes():
        if p.uid != os.getuid() or p.group != p.front:
            continue
        try:
            tty = macproc.tty(p.device)
            argv, env = macproc.arguments(p.pid)
            token = env.get("OSC7577_TOKEN", "")
            if tty and argv and token:
                yield {"pid": p.pid, "argv": argv, "token": token, "cwd": macproc.folder(p.pid), "started": p.started, "tty": tty,
                       "path": env.get("PATH", "")}
        except OSError:
            continue


def processes():
    if MAC:
        yield from mac_processes()
        return
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            base = Path("/proc") / entry
            if base.stat().st_uid != os.getuid():
                continue
            stat = (base / "stat").read_text().rsplit(")", 1)[1].split()
            tty_nr, pgrp, tpgid, start = int(stat[4]), int(stat[2]), int(stat[5]), int(stat[19])
            if tty_nr == 0 or pgrp != tpgid:
                continue
            argv = (base / "cmdline").read_bytes().split(b"\0")[:-1]
            argv = [a.decode("utf-8", "replace") for a in argv]
            if not argv:
                continue
            env = dict(x.split(b"=", 1) for x in (base / "environ").read_bytes().split(b"\0") if b"=" in x)
            token = env.get(b"OSC7577_TOKEN", b"").decode()
            if not token:
                continue
            yield {
                "pid": int(entry), "argv": argv, "token": token, "cwd": os.readlink(base / "cwd"),
                "started": BOOT + start / TICK, "tty": f"/dev/pts/{tty_nr & 0xff | (tty_nr >> 12 & 0xfff00)}",
                "path": env.get(b"PATH", b"").decode("utf-8", "replace"),
            }
        except (OSError, ValueError, IndexError):
            continue


def open_files(pid):
    if MAC:
        try:
            yield from ((fd, path) for fd, path, _ in macproc.files(pid))
        except OSError:
            pass
        return
    try:
        for fd in os.listdir(f"/proc/{pid}/fd"):
            try:
                yield fd, os.readlink(f"/proc/{pid}/fd/{fd}")
            except OSError:
                pass
    except OSError:
        pass


def children(pid):
    if MAC:
        yield from (p.pid for p in macproc.processes() if p.ppid == pid)
        return
    for f in Path(f"/proc/{pid}/task").glob("*/children"):
        try:
            yield from map(int, f.read_text().split())
        except OSError:
            pass


def job(pid):
    """the process and its children in the same process group, so not the tools an agent runs"""
    yield pid
    for child in children(pid):
        try:
            if os.getpgid(child) == os.getpgid(pid):
                yield from job(child)
        except OSError:
            pass


def positions(pid, name):
    """(path, position) of the files with this end to their name that a process holds open"""
    if MAC:
        try:
            yield from ((path, at) for _, path, at in macproc.files(pid) if path.endswith(name))
        except OSError:
            pass
        return
    for fd, link in open_files(pid):
        if not link.endswith(name):
            continue
        try:
            yield link, int(Path(f"/proc/{pid}/fdinfo/{fd}").read_text().split()[1])
        except (OSError, ValueError, IndexError):
            continue


def last_write(pid, name):
    """an appended file the process holds open, and where its own last write to it ended"""
    path, end = None, 0
    for link, pos in positions(pid, name):
        if pos >= end:
            path, end = link, pos
    return path, end


def before(path, end, size):
    with open(path, "rb") as f:
        f.seek(max(0, end - size))
        return f.read(min(end, size))


RESUME = {
    "gemini": ("gemini --resume", {"--resume": "gemini --resume {}", "-r": "gemini --resume {}",
                                   "--session-id": "gemini --resume {}"}),
    "amp": ("amp", {"continue": "amp threads continue {}"}),
    "pi": ("pi --continue", {"--session": "pi --session {}", "--session-id": "pi --session-id {}"}),
    "omp": ("omp --continue", {"--session": "omp --resume {}", "--resume": "omp --resume {}", "-r": "omp --resume {}"}),
    "aider": ("aider --restore-chat-history", {}),
    "droid": ("droid --resume", {"--resume": "droid --resume {}"}),
    "goose": ("goose session --resume", {"--session-id": "goose session --resume --session-id {}",
                                         "--name": "goose session --resume --name {}",
                                         "-n": "goose session --resume --name {}"}),
    "qwen": ("qwen --continue", {"--resume": "qwen --resume {}"}),
    "copilot": ("copilot --continue", {"--resume": "copilot --resume={}", "-r": "copilot --resume={}",
                                       "--session-id": "copilot --session-id {}"}),
    "kimi": ("kimi --continue", {"--session": "kimi --session {}", "-S": "kimi --session {}",
                                 "--resume": "kimi --session {}", "-r": "kimi --session {}"}),
    "bob": ("bob chat --resume latest", {"--resume": "bob chat --resume {}"}),
}
# from these versions on they report it themselves, and know the session better than their command line does
OWN = {"pi": (1, 7, 0), "omp": (19, 3, 0)}
RUNTIMES = ("node", "bun", "deno", "python")


def agent(argv):
    at = 0
    # the python of a mac is a program called Python
    if Path(argv[0]).name.lower().startswith(RUNTIMES):
        words = (i for i, a in enumerate(argv) if i and not a.startswith("-") and a not in ("run", "x"))
        at = next(words, 0)
    name = Path(argv[at]).name
    return (name, argv[at + 1:]) if name in FIND or name in RESUME else (None, [])


def resume(name, rest):
    fallback, flags = RESUME[name]
    for i, word in enumerate(rest):
        flag, eq, value = word.partition("=")
        if flag not in flags:
            continue
        if not eq:
            value = rest[i + 1] if i + 1 < len(rest) else ""
        if value and not value.startswith("-") and value != "latest" and not value.isdigit():
            return [w.replace("{}", value) for w in flags[flag].split()]
    return fallback.split()


def version(p, name):
    """of the npm package this agent runs from, or None, as for one that is a single compiled file"""
    named = next((a for a in p["argv"][:3] if os.path.isabs(a) and Path(a).name == name), None)
    found = named or shutil.which(name, path=p["path"])
    for folder in Path(os.path.realpath(found)).parents if found else ():
        try:
            package = json.loads((folder / "package.json").read_text())
            if package["name"].endswith("/pi-coding-agent"):
                return tuple(int(n) for n in re.findall(r"\d+", package["version"])[:3])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return None


def reports_itself(p, name):
    return name in OWN and (version(p, name) or OWN[name]) >= OWN[name]


def codex(p, rest):
    rollouts = []
    for pid in job(p["pid"]):
        rollouts += [link for _, link in open_files(pid) if re.search(r"/rollout-[^/]*\.jsonl$", link)]
    try:
        # codex keeps the sessions left behind by /new open: the one written to last is current
        for f in sorted(set(rollouts), key=os.path.getmtime, reverse=True):
            with open(f) as lines:
                meta = json.loads(lines.readline()).get("payload", {})
            sub = meta.get("thread_source") == "subagent" or isinstance(meta.get("source"), dict)
            if meta.get("id") and not sub:
                return ["codex", "resume", meta["id"]]
    except (OSError, ValueError):
        pass
    if "resume" in rest:
        tail = [a for a in rest[rest.index("resume") + 1:] if not a.startswith("-")]
        if tail:
            return ["codex", "resume", tail[0]]
    return ["codex"]


def opencode(p, rest):
    log, end = last_write(p["pid"], "/opencode/log/opencode.log")
    try:
        # one log for all opencode processes: this one's last line names its run
        run = re.findall(rb" run=(\w+) ", before(log, end, 1 << 16))[-1] if log else None
        text = before(log, os.path.getsize(log), 1 << 22) if run else b""
    except (OSError, IndexError):
        run = None
    if run:
        children = set(re.findall(rb"message=created id=(ses_\w+) [^\n]*parentID=ses_", text))
        used = re.findall(rb" run=" + run + rb" [^\n]*session\.id=(ses_\w+)", text)
        used = [i for i in used if i not in children]
        if used:
            return ["opencode", "-s", used[-1].decode()]
    for flag in ("-s", "--session"):
        if flag in rest and rest.index(flag) + 1 < len(rest):
            return ["opencode", "-s", rest[rest.index(flag) + 1]]
    if run:
        return ["opencode"]
    try:
        out = subprocess.run(["opencode", "session", "list", "--format", "json", "-n", "30"], cwd=p["cwd"],
                             capture_output=True, text=True, timeout=20).stdout
        rows = json.loads(out)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        rows = []
    rows = [r for r in rows if r.get("directory") == p["cwd"] and int(r.get("updated", 0)) / 1000 >= p["started"]]
    rows.sort(key=lambda r: int(r["updated"]), reverse=True)
    return ["opencode", "-s", rows[0]["id"]] if rows else ["opencode"]


CRUSH_SEEN = {}


def crush(p, rest):
    key = (p["pid"], p["started"])
    log, end = last_write(p["pid"], "/logs/crush.log")
    try:
        # processes share the folder's log, so only the line this one wrote last is surely its own
        line = before(log, end, 1 << 16).rstrip(b"\n").rsplit(b"\n", 1)[-1] if log else b""
    except OSError:
        line = b""
    found = re.search(rb'"session_id":"([0-9a-f-]{36})"', line)
    if found:
        CRUSH_SEEN[key] = found[1].decode()
    if key in CRUSH_SEEN:
        return ["crush", "--session", CRUSH_SEEN[key]]
    for flag in ("--session", "-s"):
        if flag in rest and rest.index(flag) + 1 < len(rest):
            return ["crush", "--session", rest[rest.index(flag) + 1]]
    return ["crush", "--continue"]


FIND = {"codex": codex, "opencode": opencode, "crush": crush}


def report(p, argv):
    words = ",".join(base64.b64encode(a.encode()).decode() for a in argv)
    body = f"pid={p['pid']}:time={int(time.time())}:argv={words}"
    mac = hashlib.sha256(f"{body}:{p['token']}".encode()).hexdigest()
    with open(p["tty"], "w") as tty:
        tty.write(f"\033]7577;{body}:mac={mac}\033\\")


def main():
    once = "--once" in sys.argv
    said, silent = {}, set()
    while True:
        seen = set()
        for p in processes():
            name, rest = agent(p["argv"])
            if not name:
                continue
            key = (p["pid"], p["started"])
            seen.add(key)
            if key not in said and (key in silent or reports_itself(p, name)):
                silent.add(key)
                continue
            argv = FIND[name](p, rest) if name in FIND else resume(name, rest)
            if said.get(key) != argv:
                try:
                    report(p, argv)
                    said[key] = argv
                    if once:
                        print(p["pid"], p["tty"], " ".join(argv))
                except OSError:
                    pass
        for key in [k for k in said if k not in seen]:
            del said[key]
        silent &= seen
        if once:
            return
        time.sleep(5)


if __name__ == "__main__":
    main()
