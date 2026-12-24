#!/usr/bin/env python3
# stands in for the window: lists a pane for each labeled terminal and records what it is asked
import json
import os
import subprocess
import sys

home = os.environ["HERDR_APP_HOME"]
focus = os.path.join(home, "focus")


def terminals():
    rex = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "rex-cli", "rex")
    # dcore ls leaves labels out
    out = subprocess.run([rex, "api", "call", "terminal.list"], capture_output=True, text=True, check=True).stdout
    return json.loads(out)["terminals"]


with open(os.path.join(home, "calls.log"), "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")

if sys.argv[1] == "ls":
    spaces = {}
    for t in terminals():
        labels = t.get("labels") or {}
        if labels.get("herdr.tab"):
            tabs = spaces.setdefault(labels["herdr.space"], {})
            tabs.setdefault(labels["herdr.tab"], []).append({"terminal": t["address"], "pane": "p:" + t["address"]})
    print(json.dumps({"spaces": [{"id": s, "tabs": [{"id": i, "terminals": v} for i, v in tabs.items()]}
                                 for s, tabs in spaces.items()]}))
elif sys.argv[1] == "status":
    state = {}
    if os.path.exists(focus):
        with open(focus) as f:
            state = json.load(f)
    print(json.dumps(state))
else:
    args = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
    if sys.argv[2] == "pane.focus":
        for t in terminals():
            if t["address"] == args["terminal"]:
                labels = t["labels"]
                with open(focus, "w") as f:
                    json.dump({"space": labels["herdr.space"], "tab": labels["herdr.tab"],
                               "focused_pane": "p:" + t["address"]}, f)
    print('{"ok":true}')
