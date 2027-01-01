#!/usr/bin/env python3
"""Merge Dactyl's keys, programs and first-run settings into an app home. merge.ps1 is this for windows: change both."""
import json
import os
import shutil
import subprocess
import sys

DEFAULTS = {"telemetry": False}

# values Dactyl shipped before the current one, as {(scope, key): [value]}: homes set up before there was a
# record of what was written are compared with these, so add the old value here when a default changes
EARLIER = {(f"layout:{name}", "ctrl-shift-w"): ["dactyl-topbar.close_tab"] for name in ("dactyl", "dactyl-glass", "dactyl-frost")}

# shortcuts herdr-app has that Dactyl does not: these lead to the window's own layouts, and back only with another press
DROPPED = {("global", "ctrl-shift-l"): "layout.switch", ("global", "cmd-shift-l"): "layout.switch"}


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


def app_version_seen(home):
    """herdr-app announces its own version when it differs from last_run. Dactyl's what's new is the one notice after an update"""
    path = os.path.join(home, "update-notes.json")
    try:
        version = subprocess.run(["herdr-app", "--version"], capture_output=True, text=True, timeout=10).stdout.split()[-1]
        notes = load(path)
    except (OSError, IndexError, ValueError, subprocess.SubprocessError):
        return
    if isinstance(notes, dict) and notes.get("last_run") != version:
        save(path, {"presented": [], **notes, "last_run": version})


def herdr_defaults():
    # the macos file opens Dactyl's settings, palette, switcher and shortcuts where herdr-app's own opens its
    name = "herdr-keys.macos.json" if sys.platform == "darwin" else "herdr-keys.json"
    return load(os.path.join(os.path.dirname(os.path.abspath(__file__)), name))


def kept(herdr):
    return {scope: {k: v for k, v in binds.items() if DROPPED.get((scope, k)) != v} for scope, binds in herdr.items()}


def drop(keys, record):
    """once for each home, as what the person binds after that is theirs: null in the record says it was done"""
    if record is None:
        return
    for (scope, key), value in DROPPED.items():
        done = record.setdefault(scope, {})
        if key in done and done[key] is None:
            continue
        if keys.get(scope, {}).get(key) == value:
            del keys[scope][key]
        done[key] = None


def seeds(keys, herdr):
    """herdr-app writes its own shortcuts only when a home has no keys.json, and ours is made first."""
    own = {"tab.new", "space.new"} & {v for v in keys.get("global", {}).values() if isinstance(v, str)}
    # zoom keys are added to every home: without them ctrl with + or - does nothing. a layout's keys are Dactyl's own
    return {scope: {k: v for k, v in binds.items() if not own or v.startswith("app.zoom_") or scope.startswith("layout:")}
            for scope, binds in herdr.items()}


def shipped_record(path):
    """what earlier installs wrote: {} when there is no record yet, None when it cannot be read"""
    try:
        record = load(path)
    except (OSError, ValueError):
        return None
    if isinstance(record, dict) and all(isinstance(binds, dict) for binds in record.values()):
        return record
    return None


ALIASES = {"control": "ctrl", "super": "cmd", "win": "cmd", "secondary": "cmd" if sys.platform == "darwin" else "ctrl"}


def presses(key):
    """a key's presses, each the same however it is written: ctrl-R, control-shift-r and shift-ctrl-r are one"""
    found = []
    for press in key.split():
        parts = press.split("-")
        shifted = len(parts[-1]) == 1 and "A" <= parts[-1] <= "Z"
        parts = [ALIASES.get(p, p) for p in map(str.lower, parts)]
        found.append(sorted(parts + ["shift"] if shifted and "shift" not in parts else parts))
    return found


def held(keys, record, ours, herdr, scope, key):
    """whether the person has changed what a key does, or a sequence that starts with it, where a new one would hide that"""
    if key in (record or {}).get("global", {}) and key not in keys.get("global", {}):
        return True
    # with a terminal focused its keys win over a layout's
    under = [name for name in keys if scope == "terminal" and name.startswith("layout:") and isinstance(keys[name], dict)]
    for name in {scope, "global", *under}:
        for have, value in keys.get(name, {}).items():
            if presses(have)[:1] != presses(key):
                continue
            shipped = [source[name][have] for source in (record or {}, ours, herdr) if have in source.get(name, {})] + EARLIER.get((name, have), [])
            if value not in shipped:
                return True
    return False


def merge_keys(keys, ours, herdr, record):
    """Write a key, or a program's entry, only where it is new, or still holds what was shipped. Returns the new record."""
    wanted = seeds(keys, herdr)
    for scope, binds in ours.items():
        wanted.setdefault(scope, {}).update(binds)
    new = {scope: dict(binds) for scope, binds in (record or {}).items()}
    for scope, binds in wanted.items():
        for key, value in binds.items():
            have = keys.setdefault(scope, {})
            was = (record or {}).get(scope, {})
            if key not in have:
                # a key that was written once and is gone was removed by the person
                if key not in was and not (herdr and held(keys, record, ours, herdr, scope, key)):
                    have[key] = value
            elif record is not None:
                if key in was:
                    untouched = have[key] == was[key]
                else:
                    before = EARLIER.get((scope, key), []) + [herdr.get(scope, {}).get(key)]
                    untouched = have[key] is not None and have[key] in before
                if untouched:
                    have[key] = value
            new.setdefault(scope, {})[key] = value
    return new


def layouts(src, dst):
    """copy the shipped layouts, keeping the theme picked in each: herdr-app stores it in the layout file or beside it"""
    for name in sorted(n for n in os.listdir(src) if n.endswith(".json")):
        shipped = load(os.path.join(src, name))
        if sys.platform == "darwin":
            # macos draws its window buttons there, so a hidden tab bar keeps the height they need
            shipped["options"]["bar_hidden"]["set"]["on"]["tabs"]["size"]["px"] = 40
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
        elif sys.platform == "darwin":
            save(os.path.join(dst, name), shipped)
        else:
            shutil.copyfile(os.path.join(src, name), os.path.join(dst, name))


def main(src, home, own):
    if own:
        first_run(home)
        app_version_seen(home)
    keys = load(os.path.join(home, "keys.json"))
    shipped = os.path.join(home, "dactyl", "keys-shipped.json")
    record = shipped_record(shipped)
    if record is None:
        print("could not read " + shipped + ", so only missing shortcuts were added")
    ours = load(os.path.join(src, "keys.json"))
    herdr = kept(herdr_defaults())
    drop(keys, record)
    written = merge_keys(keys, ours, herdr, record)
    save(os.path.join(home, "keys.json"), keys)
    os.makedirs(os.path.dirname(shipped), exist_ok=True)
    save(shipped, written)
    # what the keyboard settings compare with and reset to
    save(os.path.join(home, "dactyl", "keys-default.json"),
         {scope: {**herdr.get(scope, {}), **ours.get(scope, {})} for scope in {**herdr, **ours}})

    programs = load(os.path.join(home, "programs.json"))
    shipped = os.path.join(home, "dactyl", "programs-shipped.json")
    record = shipped_record(shipped)
    if record is None:
        print("could not read " + shipped + ", so only missing programs were added")
    entries = {"programs": load(os.path.join(src, "programs.json")).get("programs", {})}
    written = merge_keys(programs, entries, {}, record)
    save(os.path.join(home, "programs.json"), programs)
    save(shipped, written)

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
