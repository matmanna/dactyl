#!/usr/bin/env python3
"""Turn on screen restore and program relaunch for dactyl-core, and install the agent resume reporters.

Leaves an existing dactyl-core config alone. Adds the hooks to claude code's and bob's settings once.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

here = Path(__file__).resolve().parent
repo = here.parents[2]
home = Path.home()
config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "dactyl-core" / "config.toml"
share = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share") / "dactyl"
hook = share / "claude-resume-hook.sh"
settings = home / ".claude" / "settings.json"

if config.exists():
    print(f"kept {config}")
else:
    config.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(here / "resume-defaults.toml", config)
    print(f"wrote {config}")

share.mkdir(parents=True, exist_ok=True)
shutil.copyfile(repo / "integrations" / "claude-code" / "osc7577-hook.sh", hook)
hook.chmod(0o755)
print(f"wrote {hook}")

reporter = share / "dactyl-agent-resume.py"
shutil.copyfile(repo / "integrations" / "agents" / "dactyl-agent-resume.py", reporter)
reporter.chmod(0o755)
unit = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "systemd" / "user" / "dactyl-agent-resume.service"
if shutil.which("systemctl"):
    unit.parent.mkdir(parents=True, exist_ok=True)
    unit.write_text(
        "[Unit]\nDescription=Dactyl: report resume commands for coding agents\n\n"
        f"[Service]\nExecStart=/usr/bin/env python3 {reporter}\nRestart=on-failure\nRestartSec=10\n\n"
        "[Install]\nWantedBy=default.target\n"
    )
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
    subprocess.run(["systemctl", "--user", "enable", "--now", "dactyl-agent-resume.service"], check=False)
    subprocess.run(["systemctl", "--user", "restart", "dactyl-agent-resume.service"], check=False)
    print(f"started {unit.name}")
else:
    print("systemctl not found, agent reporter not started")

bob_hook = share / "dactyl-bob-hook.sh"
shutil.copyfile(repo / "integrations" / "bob" / "dactyl-bob-hook.sh", bob_hook)
bob_hook.chmod(0o755)
print(f"wrote {bob_hook}")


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
            shutil.copyfile(settings, settings.with_suffix(".json.bak-dactyl"))
        settings.write_text(json.dumps(data, indent=2) + "\n")
        print(f"added hooks to {settings}")
    else:
        print(f"hooks already in {settings}")


add_hooks("claude code", settings, hook, (("SessionStart", "start"), ("SessionEnd", "end")))
add_hooks("bob", home / ".bob" / "settings" / "settings.json", bob_hook, (
    ("SessionStart", "start"), ("UserPromptSubmit", "prompt"), ("PreToolUse", "pre"),
    ("PostToolUse", "post"), ("Stop", "stop"), ("SessionEnd", "end")))
