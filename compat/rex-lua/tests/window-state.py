#!/usr/bin/env python3
# stands in for a window that keeps view.json: selecting, focusing and zooming change it as the real one does
import json
import os
import subprocess
import sys

home = os.environ["HERDR_APP_HOME"]
view_file = os.path.join(home, "view.json")


def terminals():
    rex = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "rex-cli", "rex")
    out = subprocess.run([rex, "api", "call", "terminal.list"], capture_output=True, text=True, check=True).stdout
    return [t for t in json.loads(out)["terminals"] if (t.get("labels") or {}).get("herdr.tab")]


def read():
    try:
        with open(view_file) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"active": None, "spaces": {}, "tabs": {}}


def pane(t):
    return "p:" + t["address"]


with open(os.path.join(home, "calls.log"), "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")
view, found = read(), terminals()
if sys.argv[1] == "ls":
    spaces = {}
    for t in found:
        spaces.setdefault(t["labels"]["herdr.space"], {}).setdefault(t["labels"]["herdr.tab"], []).append(
            {"terminal": t["address"], "pane": pane(t)})
    print(json.dumps({"spaces": [{"id": s, "tabs": [{"id": i, "terminals": v} for i, v in tabs.items()]} for s, tabs in spaces.items()]}))
elif sys.argv[1] == "status":
    space = view["active"]
    tab = view["spaces"].get(space)
    print(json.dumps({"space": space, "tab": tab, "focused_pane": (view["tabs"].get(tab) or {}).get("focused")}))
else:
    command, args = sys.argv[2], json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
    if command.startswith("dactyl-topbar.") and os.path.exists(os.path.join(home, "no-topbar")):
        sys.exit("unknown command " + command)
    if command == "space.select":
        view["active"] = args["id"]
        view["spaces"].setdefault(args["id"], next(t["labels"]["herdr.tab"] for t in found if t["labels"]["herdr.space"] == args["id"]))
    elif command == "tab.select":
        view["spaces"][view["active"]] = args["id"]
    elif command in ("pane.focus", "pane.zoom"):
        t = next(t for t in found if args.get("terminal") == t["address"] or args.get("pane") == pane(t))
        space, tab = t["labels"]["herdr.space"], t["labels"]["herdr.tab"]
        state = view["tabs"].setdefault(tab, {"focused": None, "zoomed": None})
        if command == "pane.zoom":
            state["zoomed"] = None if state["zoomed"] == pane(t) else pane(t)
        else:
            view["active"], view["spaces"][space], state["focused"] = space, tab, pane(t)
    with open(view_file + ".new", "w") as f:
        json.dump(view, f)
    os.replace(view_file + ".new", view_file)
    print('{"ok":true}')
