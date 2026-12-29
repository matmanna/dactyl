#!/usr/bin/env python3
"""The agent hooks and the resume service: add, remove and report them.

agents.py status | on ID | off ID
"""
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from xml.parsers.expat import ExpatError

SERVICE = "dactyl-agent-resume.service"
LABEL = "dev.dactyl.agent-resume"
MAC = sys.platform == "darwin"
AGENTS = {
    "claude": ("claude code", ".claude/settings.json", "claude-resume-hook.sh",
               (("SessionStart", "start"), ("SessionEnd", "end"))),
    "bob": ("bob", ".bob/settings/settings.json", "dactyl-bob-hook.sh",
            (("SessionStart", "start"), ("UserPromptSubmit", "prompt"), ("PreToolUse", "pre"),
             ("PostToolUse", "post"), ("Stop", "stop"), ("SessionEnd", "end"))),
}


def share_dir():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "dactyl"


def unit_file():
    if MAC:
        return Path.home() / "Library" / "LaunchAgents" / (LABEL + ".plist")
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user" / SERVICE


def unit_text(share):
    run = ["/usr/bin/env", "python3", f"{share}/dactyl-agent-resume.py"]
    if MAC:
        # launchd gives a program only the system's folders, and python3 can be elsewhere
        found = os.path.dirname(shutil.which("python3") or "")
        path = list(dict.fromkeys(filter(None, [found, "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"])))
        return plistlib.dumps({"Label": LABEL, "ProgramArguments": run, "EnvironmentVariables": {"PATH": ":".join(path)},
                               "RunAtLoad": True, "KeepAlive": {"SuccessfulExit": False}, "ThrottleInterval": 10,
                               "ProcessType": "Background"}).decode()
    return ("[Unit]\nDescription=Dactyl: report resume commands for coding agents\n\n"
            f"[Service]\nExecStart={' '.join(run)}\nRestart=on-failure\nRestartSec=10\n\n"
            "[Install]\nWantedBy=default.target\n")


def turned_off(share):
    """what the person switched off, which a later install leaves off"""
    try:
        return set(json.loads((share / "agents-off.json").read_text()))
    except (OSError, ValueError, TypeError):
        return set()


def remember(share, key, off):
    keys = turned_off(share) - {key} | ({key} if off else set())
    share.mkdir(parents=True, exist_ok=True)
    (share / "agents-off.json").write_text(json.dumps(sorted(keys)) + "\n")


def back_up(path, backup):
    fd, new = tempfile.mkstemp(dir=backup.parent, prefix=".dactyl-")
    try:
        with os.fdopen(fd, "wb") as to, open(path, "rb") as f:
            shutil.copyfileobj(f, to)
            os.fchmod(to.fileno(), os.fstat(f.fileno()).st_mode & 0o7777)
        os.replace(new, backup)
    finally:
        if os.path.exists(new):
            os.unlink(new)


def add_hooks(name, settings, script, events):
    if not settings.parent.exists():
        print(f"{name} not found, hook not added")
        return
    data = json.loads(settings.read_text()) if settings.exists() else {}
    hooks = data.setdefault("hooks", {})
    changed = False
    for event, arg in events:
        command = f"{script} {arg}"
        entries = hooks.setdefault(event, [])
        if not any(h.get("command") == command for e in entries for h in e.get("hooks", [])):
            entries.append({"hooks": [{"type": "command", "command": command}]})
            changed = True
    if changed:
        if settings.exists():
            back_up(settings, settings.with_suffix(".json.bak-dactyl"))
        settings.write_text(json.dumps(data, indent=2) + "\n")
        print(f"added hooks to {settings}")
    else:
        print(f"hooks already in {settings}")


def strip(data, share, script, events):
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return 0
    removed = 0
    for event, arg in events:
        ours = {"type": "command", "command": f"{share}/{script} {arg}"}
        entries = hooks.get(event)
        if not isinstance(entries, list):
            continue
        kept, before = [], removed
        for entry in entries:
            # an entry or hook with anything added to it was changed by hand, and stays
            if isinstance(entry, dict) and set(entry) == {"hooks"} and isinstance(entry["hooks"], list) and ours in entry["hooks"]:
                rest = [h for h in entry["hooks"] if h != ours]
                removed += len(entry["hooks"]) - len(rest)
                if rest:
                    kept.append({"hooks": rest})
            else:
                kept.append(entry)
        if removed > before:
            if kept:
                hooks[event] = kept
            else:
                del hooks[event]
    if removed and not hooks:
        del data["hooks"]
    return removed


def write(path, text):
    real = Path(os.path.realpath(path))
    fd, new = tempfile.mkstemp(dir=real.parent, prefix=".dactyl-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.chmod(new, real.stat().st_mode & 0o7777)
        os.replace(new, real)
    finally:
        if os.path.exists(new):
            os.unlink(new)


def remove_hooks(share, path, script, events, why):
    if not path.is_file():
        return
    try:
        text = path.read_bytes().decode("utf-8")
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError
    except (OSError, ValueError):
        print(f"left {path} alone: it cannot be read as json. remove any hook that runs {share}/{script} by hand")
        return
    # add_hooks copies the file here before adding its hooks
    backup = path.with_suffix(".json.bak-dactyl")
    try:
        before = backup.read_bytes().decode("utf-8")
        was = json.loads(before)
    except (OSError, ValueError):
        before = None
    removed = strip(data, share, script, events)
    same = before is not None and json.dumps(was, sort_keys=True) == json.dumps(data, sort_keys=True)
    if removed:
        if same:
            out = before
        else:
            indent = re.search(r'\n([ \t]+)"', text)
            out = json.dumps(data, indent=indent[1] if indent else 2, ensure_ascii=False)
            out += "\n" if text.endswith("\n") else ""
        write(path, out)
        print(f"removed Dactyl's hooks from {path}")
    if f"{share}/{script}" in json.dumps(data, ensure_ascii=False):
        print(f"left a changed hook in {path}: it runs {share}/{script}, {why}")
    if same:
        backup.unlink()
        print(f"removed {backup}")
    elif before is not None:
        print(f"left {backup}: a copy from before the install that differs from your settings now")


def systemctl(*args):
    return subprocess.run(["systemctl", "--user", *args], capture_output=True).returncode


def launchctl(*args):
    return subprocess.run(["launchctl", *args], capture_output=True).returncode


def service_on():
    if MAC:
        return launchctl("print", f"gui/{os.getuid()}/{LABEL}") == 0
    return systemctl("is-enabled", SERVICE) == 0


def switch_service(on):
    if not MAC:
        return systemctl("enable" if on else "disable", "--now", SERVICE) == 0
    domain = f"gui/{os.getuid()}"
    launchctl("bootout", f"{domain}/{LABEL}")
    launchctl("enable" if on else "disable", f"{domain}/{LABEL}")
    if not on:
        return not service_on()
    # a job that was just taken out is refused until it has ended
    for _ in range(20):
        if launchctl("bootstrap", domain, str(unit_file())) == 0:
            return True
        time.sleep(0.25)
    return False


def reporter_ready(share):
    script = f"{share}/dactyl-agent-resume.py"
    try:
        # a plist writes some characters of a path in another way
        ours = script in (plistlib.loads(unit_file().read_bytes())["ProgramArguments"] if MAC else unit_file().read_text())
    except (OSError, ValueError, KeyError, TypeError, ExpatError):
        return False
    return ours and shutil.which("launchctl" if MAC else "systemctl") is not None


def status(share):
    home = Path.home()
    out = {}
    for key, (_, rel, script, events) in AGENTS.items():
        path = home / rel
        try:
            hooks = json.loads(path.read_text()).get("hooks", {})
            found = [any(h.get("command") == f"{share}/{script} {arg}" for e in hooks.get(event, []) for h in e.get("hooks", []))
                     for event, arg in events]
            readable = True
        except FileNotFoundError:
            found, readable = [], True
        except (OSError, ValueError, AttributeError, TypeError):
            found, readable = [], False
        out[key] = {"present": path.parent.is_dir(), "ready": (share / script).is_file(), "readable": readable,
                    "on": any(found), "file": f"~/{rel}", "events": [e for e, _ in events], "script": script}
    ready = reporter_ready(share)
    short = str(share).replace(str(home), "~", 1)
    return {"share": short, "agents": out, "reporter": {"ready": ready, "on": ready and service_on()}}


def switch(share, key, on):
    if key == "reporter":
        if not reporter_ready(share):
            sys.exit("the background reporter is not installed")
        if not switch_service(on):
            sys.exit(f"launchctl could not change {LABEL}" if MAC else f"systemctl could not change {SERVICE}")
    else:
        name, rel, script, events = AGENTS[key]
        path = Path.home() / rel
        if on:
            if not (share / script).is_file() or not path.parent.is_dir():
                sys.exit(f"{name} or Dactyl's hook was not found")
            try:
                add_hooks(name, path, share / script, events)
            except (OSError, ValueError, AttributeError, TypeError):
                sys.exit(f"{path} cannot be read as json, so it was not changed")
        else:
            remove_hooks(share, path, script, events, "change it by hand")
            if status(share)["agents"][key]["on"] or not status(share)["agents"][key]["readable"]:
                sys.exit(f"{path} still has a hook. remove it by hand")
    remember(share, key, not on)


def main(argv):
    if argv == ["status"]:
        print(json.dumps(status(share_dir())))
    elif len(argv) == 2 and argv[0] in ("on", "off") and argv[1] in (*AGENTS, "reporter"):
        switch(share_dir(), argv[1], argv[0] == "on")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
