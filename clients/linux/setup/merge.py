#!/usr/bin/env python3
"""Merge Dactyl's keys, programs and first-run settings into an app home."""
import json
import os
import shutil
import subprocess
import sys

DEFAULTS = {"telemetry": False}

# keys Dactyl takes over from herdr-app: only where the key is still bound to herdr-app's own command
TAKEOVERS = [("global", "ctrl-,", "app.settings", {"command": "mod.open", "args": {"name": "dactyl-settings"}})]


def load(path):
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return json.load(f)


def save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def first_run(home):
    """A new home opens in Dactyl's layout with its own welcome, not herdr-app's."""
    if any(os.path.exists(os.path.join(home, f)) for f in ("shared.json", "view.json")):
        return
    save(os.path.join(home, "shared.json"), {"layout": "dactyl", "frame.welcomed": "dactyl", "dactyl.first_run": True})
    try:
        version = subprocess.run(["herdr-app", "--version"], capture_output=True, text=True, timeout=10).stdout.split()[-1]
    except (OSError, IndexError, subprocess.SubprocessError):
        return
    # without this, herdr-app takes the new home for one that was just updated and says so
    save(os.path.join(home, "update-notes.json"), {"last_run": version, "presented": []})


def seed_defaults(keys):
    """herdr-app writes its own shortcuts only when a home has no keys.json, and ours is made first."""
    own = {"tab.new", "space.new"} & {v for v in keys.get("global", {}).values() if isinstance(v, str)}
    for scope, binds in load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "herdr-keys.json")).items():
        for key, command in binds.items():
            # zoom keys are added to every home: without them ctrl with + or - does nothing
            if not own or command.startswith("app.zoom_"):
                keys.setdefault(scope, {}).setdefault(key, command)


def take_over(keys):
    for scope, key, theirs, ours in TAKEOVERS:
        binds = keys.setdefault(scope, {})
        if binds.get(key, theirs) == theirs:
            binds[key] = ours


def layouts(src, dst):
    """copy the shipped layouts, keeping the theme picked in each: herdr-app stores it in the layout file or beside it"""
    for name in sorted(n for n in os.listdir(src) if n.endswith(".json")):
        shipped = load(os.path.join(src, name))
        picked = None
        for old in (os.path.join(dst, ".state", name), os.path.join(dst, name)):
            try:
                theme = load(old).get("theme")
            except (OSError, ValueError, AttributeError):
                continue
            if isinstance(theme, dict) and theme and all(isinstance(v, str) for v in theme.values()):
                picked = theme
                break
        if picked and picked != shipped.get("theme"):
            save(os.path.join(dst, name), {**shipped, "theme": picked})
        else:
            shutil.copyfile(os.path.join(src, name), os.path.join(dst, name))


def main(src, home, own):
    if own:
        first_run(home)
    keys = load(os.path.join(home, "keys.json"))
    seed_defaults(keys)
    for scope, binds in load(os.path.join(src, "keys.json")).items():
        keys.setdefault(scope, {}).update(binds)
    take_over(keys)
    save(os.path.join(home, "keys.json"), keys)

    programs = load(os.path.join(home, "programs.json"))
    programs.setdefault("programs", {}).update(load(os.path.join(src, "programs.json")).get("programs", {}))
    save(os.path.join(home, "programs.json"), programs)

    settings = load(os.path.join(home, "settings.json"))
    added = [k for k in DEFAULTS if k not in settings]
    for k in added:
        settings[k] = DEFAULTS[k]
    if added:
        save(os.path.join(home, "settings.json"), settings)
        print("first-run settings: " + ", ".join(f"{k} = {json.dumps(DEFAULTS[k])}" for k in added))


if __name__ == "__main__":
    if sys.argv[1] == "--layouts":
        sys.exit(layouts(sys.argv[2], sys.argv[3]))
    main(sys.argv[1], sys.argv[2], "--own-home" in sys.argv[3:])
