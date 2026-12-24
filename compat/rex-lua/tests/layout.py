#!/usr/bin/env python3
"""rexlayout on documents alone, with no dactyl-core"""
import os, sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import rexlayout  # noqa: E402

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL: %s %s" % (name, str(detail)[:600]))


leaf = {"id": "b1", "type": "block", "content": {"terminal": "t1"}}
doc = {"spaces": [{"id": "s1", "name": "work", "tabs": [{"id": "tb", "name": "one", "root": dict(leaf)}]}]}
block = lambda addr: {"addr": addr, "rec": {}}
session = {"raw": "s1", "label": "work", "blocks": [block("t1"), block("t2")],
           "windows": [{"raw": "tb", "label": "one", "blocks": [block("t1"), block("t2")]}]}
rexlayout.materialize(doc, session)
root = doc["spaces"][0]["tabs"][0]["root"]
check("a lone terminal keeps no children", all("children" not in c for c in root.get("children", []) if "content" in c)
      and "content" not in root, root)
check("both are listed", list(rexlayout.leaves(root)) == ["t1", "t2"], root)
rexlayout.remove(doc, "t2")
tabs = doc["spaces"][0]["tabs"] if doc["spaces"] else []
check("removing the new one keeps the tab", len(tabs) == 1 and list(rexlayout.leaves(tabs[0]["root"])) == ["t1"], doc)
print("passed: %d, failed: %d" % (passed, failed))
sys.exit(1 if failed else 0)
