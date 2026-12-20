#!/usr/bin/env python3
"""Merge Dactyl's keys, programs and first-run settings into an app home."""
import json
import os
import sys

DEFAULTS = {"telemetry": False}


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


def main(src, home):
    keys = load(os.path.join(home, "keys.json"))
    for scope, binds in load(os.path.join(src, "keys.json")).items():
        keys.setdefault(scope, {}).update(binds)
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
    main(sys.argv[1], sys.argv[2])
