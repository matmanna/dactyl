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
import agents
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
# what it reads processes with on macos
shutil.copyfile(repo / "compat" / "rex-lua" / "macproc.py", share / "macproc.py")
unit = agents.unit_file()
if shutil.which("launchctl" if agents.MAC else "systemctl"):
    unit.parent.mkdir(parents=True, exist_ok=True)
    text = agents.unit_text(share)
    unit.write_text(text)
    if agents.MAC:
        # uninstall.sh removes the one in LaunchAgents only while it is the same as this
        (share / unit.name).write_text(text)
    else:
        agents.systemctl("daemon-reload")
    if "reporter" in off:
        print(f"{unit.name} is switched off, not started")
    elif agents.MAC:
        print(f"started {unit.name}" if agents.switch_service(True) else f"{unit.name} starts at your next login")
    else:
        subprocess.run(["systemctl", "--user", "enable", "--now", unit.name], check=False)
        subprocess.run(["systemctl", "--user", "restart", unit.name], check=False)
        print(f"started {unit.name}")
else:
    print(f"{'launchctl' if agents.MAC else 'systemctl'} not found, agent reporter not started")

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
