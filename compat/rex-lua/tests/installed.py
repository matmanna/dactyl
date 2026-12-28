"""every module the lua host loads is on the list of files the window's setup copies"""
import ast
import os
import sys

from harness import check, finish

LUA = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..")
sys.path.insert(0, os.path.join(LUA, "..", "..", "clients", "linux", "setup"))
import assets

for name in assets.LUA:
    path = os.path.join(LUA, name)
    check(name + " exists", os.path.isfile(path))
    if not name.endswith(".py"):
        continue
    with open(path) as f:
        tree = ast.parse(f.read())
    for node in ast.walk(tree):
        used = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module] if isinstance(node, ast.ImportFrom) else []
        for module in used:
            if os.path.isfile(os.path.join(LUA, module + ".py")):
                check(name + " loads " + module, module + ".py" in assets.LUA)
finish("installed files")
