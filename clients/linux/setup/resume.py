#!/usr/bin/env python3
"""Turn on screen restore and program relaunch for dactyl-core, and install the agent resume reporters.

Leaves an existing dactyl-core config alone. Adds the hooks to claude code's and bob's settings once.
What was switched off in settings stays off (agents.py).
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from agents import AGENTS, add_hooks, turned_off

here = Path(__file__).resolve().parent
repo = here.parents[2]
home = Path.home()
config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "dactyl-core" / "config.toml"
share = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share") / "dactyl"
hook = share / "claude-resume-hook.sh"
off = turned_off(share)

if config.exists():
    print(f"kept {config}")
else:
    config.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(here / "resume-defaults.toml", config)
    print(f"wrote {config}")

share.mkdir(parents=True, exist_ok=True)
shutil.copyfile(repo / "agents" / "claude-code" / "osc7577-hook.sh", hook)
hook.chmod(0o755)
print(f"wrote {hook}")

reporter = share / "dactyl-agent-resume.py"
shutil.copyfile(repo / "agents" / "resume" / "dactyl-agent-resume.py", reporter)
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
    if "reporter" in off:
        print(f"{unit.name} is switched off, not started")
    else:
        subprocess.run(["systemctl", "--user", "enable", "--now", "dactyl-agent-resume.service"], check=False)
        subprocess.run(["systemctl", "--user", "restart", "dactyl-agent-resume.service"], check=False)
        print(f"started {unit.name}")
else:
    print("systemctl not found, agent reporter not started")

bob_hook = share / "dactyl-bob-hook.sh"
shutil.copyfile(repo / "agents" / "bob" / "dactyl-bob-hook.sh", bob_hook)
bob_hook.chmod(0o755)
print(f"wrote {bob_hook}")

for key, (name, rel, script, events) in AGENTS.items():
    if key in off:
        print(f"{name} hook is switched off, not added")
    else:
        try:
            add_hooks(name, home / rel, share / script, events)
        except (OSError, ValueError, AttributeError, TypeError):
            print(f"left {home / rel} alone: it could not be read as settings, or not written. "
                  f"fix it, then turn {name} on in Dactyl's settings")
