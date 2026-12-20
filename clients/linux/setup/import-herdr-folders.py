#!/usr/bin/env python3
"""Copy Herdr's space folders into a Dactyl app home as sidebar groups.

Herdr keeps this computer's folders in ~/.config/herdr-space-folders.json:
{ list: [{ id, name, color, icon, path, match, folded }], of: { spaceId: folderId }, at }.
Both apps show the same herdr-core spaces under the same ids, so each space keeps its folder.
Writes <home>/dactyl/groups.json once; pass --force to copy again over it.
"""
import json
import os
import sys
import time

SOURCE = os.path.expanduser("~/.config/herdr-space-folders.json")


def main(home, force):
    target = os.path.join(home, "dactyl", "groups.json")
    if os.path.exists(target) and not force:
        return
    if not os.path.exists(SOURCE):
        return
    with open(SOURCE) as f:
        src = json.load(f)
    groups = [
        {"id": g["id"], "name": g["name"], "color": g.get("color"), "folded": bool(g.get("folded"))}
        for g in src.get("list", [])
        if g.get("id") and g.get("name")
    ]
    ids = {g["id"] for g in groups}
    of = {space: group for space, group in src.get("of", {}).items() if group in ids}
    out = {"list": groups, "of": of, "from": SOURCE, "at": int(time.time() * 1000)}
    os.makedirs(os.path.dirname(target), exist_ok=True)
    tmp = target + ".tmp"
    with open(tmp, "w") as f:
        json.dump(out, f, indent=2)
        f.write("\n")
    os.replace(tmp, target)
    print(f"imported {len(groups)} groups, {len(of)} spaces into {target}")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--force"]
    if len(args) != 1:
        sys.exit("usage: import-herdr-folders.py <dactyl app home> [--force]")
    main(args[0], "--force" in sys.argv[1:])
