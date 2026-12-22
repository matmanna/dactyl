#!/usr/bin/env python3
"""Reports a resume command for coding agents that do not report one themselves.

Every few seconds: find codex, opencode, crush and the agents in RESUME running in a terminal
that speaks OSC 7577, work out the command that reopens the same session, and write the report
to that terminal.
claude code reports through its own hook (integrations/claude-code).
"""
import base64
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HOME = Path.home()
TICK = os.sysconf("SC_CLK_TCK")
BOOT = time.time() - float(open("/proc/uptime").read().split()[0])


def processes():
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            base = Path("/proc") / entry
            if base.stat().st_uid != os.getuid():
                continue
            argv = (base / "cmdline").read_bytes().split(b"\0")[:-1]
            argv = [a.decode("utf-8", "replace") for a in argv]
            if not argv:
                continue
            env = dict(x.split(b"=", 1) for x in (base / "environ").read_bytes().split(b"\0") if b"=" in x)
            token = env.get(b"OSC7577_TOKEN", b"").decode()
            if not token:
                continue
            stat = (base / "stat").read_text().rsplit(")", 1)[1].split()
            tty_nr, pgrp, tpgid, start = int(stat[4]), int(stat[2]), int(stat[5]), int(stat[19])
            if tty_nr == 0 or pgrp != tpgid:
                continue
            yield {
                "pid": int(entry), "argv": argv, "token": token, "cwd": os.readlink(base / "cwd"),
                "started": BOOT + start / TICK, "tty": f"/dev/pts/{tty_nr & 0xff | (tty_nr >> 12 & 0xfff00)}",
            }
        except (OSError, ValueError, IndexError):
            continue


RESUME = {
    "gemini": ("gemini --resume", {"--resume": "gemini --resume {}", "-r": "gemini --resume {}",
                                   "--session-id": "gemini --resume {}"}),
    "amp": ("amp", {"continue": "amp threads continue {}"}),
    "pi": ("pi --continue", {"--session": "pi --session {}", "--session-id": "pi --session-id {}"}),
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
RUNTIMES = ("node", "bun", "deno", "python")


def agent(argv):
    names = [Path(a).name for a in argv[:3]]
    for name in ("codex", "opencode", "crush"):
        if name in names:
            return name, argv[names.index(name) + 1:]
    at = 1 if names[0].startswith(RUNTIMES) and len(names) > 1 else 0
    if names[at] in RESUME:
        return names[at], argv[at + 1:]
    return None, []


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


def codex(p, rest):
    if "resume" in rest:
        tail = [a for a in rest[rest.index("resume") + 1:] if not a.startswith("-")]
        if tail:
            return ["codex", "resume", tail[0]]
    best = None
    root = HOME / ".codex" / "sessions"
    for f in sorted(root.glob("*/*/*/rollout-*.jsonl"), reverse=True)[:60]:
        try:
            if f.stat().st_mtime < p["started"] - 5:
                continue
            meta = json.loads(f.open().readline()).get("payload", {})
        except (OSError, ValueError):
            continue
        if meta.get("cwd") != p["cwd"] or not meta.get("id"):
            continue
        birth = time.mktime(time.strptime(f.name[8:27], "%Y-%m-%dT%H-%M-%S"))
        if birth >= p["started"] - 5 and (best is None or birth < best[0]):
            best = (birth, meta["id"])
    return ["codex", "resume", best[1]] if best else ["codex"]


def opencode(p, rest):
    for flag in ("-s", "--session"):
        if flag in rest and rest.index(flag) + 1 < len(rest):
            return ["opencode", "-s", rest[rest.index(flag) + 1]]
    try:
        out = subprocess.run(["opencode", "session", "list", "--format", "json", "-n", "30"], cwd=p["cwd"],
                             capture_output=True, text=True, timeout=20).stdout
        rows = json.loads(out)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        rows = []
    rows = [r for r in rows if r.get("directory") == p["cwd"] and int(r.get("updated", 0)) / 1000 >= p["started"]]
    rows.sort(key=lambda r: int(r["updated"]), reverse=True)
    return ["opencode", "-s", rows[0]["id"]] if rows else ["opencode"]


def crush(p, rest):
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
    said = {}
    while True:
        seen = set()
        for p in processes():
            name, rest = agent(p["argv"])
            if not name:
                continue
            key = (p["pid"], p["started"])
            seen.add(key)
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
        if once:
            return
        time.sleep(5)


if __name__ == "__main__":
    main()
