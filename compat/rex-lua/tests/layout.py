#!/usr/bin/env python3
"""rexlayout on documents alone, with no dactyl-core"""
import os, sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import rexlayout  # noqa: E402
from harness import check, finish  # noqa: E402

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
for shell in ("bash", "fish"):
    argv, ok = rexlayout.shell_argv(["ls", "a b"], shell)
    check(shell + " starts a command as a login shell", ok and argv[:2] == [shell, "-l"] and argv[-2:] == ["ls", "a b"], argv)
    check(shell + " is left out again", rexlayout.unwrapped(argv) == ["ls", "a b"], rexlayout.unwrapped(argv))
    check(shell + " is left out of a named one too", rexlayout.unwrapped(rexlayout.named(argv)) == ["ls", "a b"], rexlayout.unwrapped(rexlayout.named(argv)))
check("shell none is the command itself", rexlayout.shell_argv(["ls"], "none") == (["ls"], True))
check("other commands are left alone", rexlayout.unwrapped(["bash", "-l"]) == ["bash", "-l"])
finish("layout")
