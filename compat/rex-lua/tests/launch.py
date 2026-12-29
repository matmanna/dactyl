#!/usr/bin/env python3
"""the installed files alone, run from a folder that can and cannot be written, and through links"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

from harness import check, finish

HERE = os.path.dirname(os.path.realpath(__file__))
TOP = os.path.dirname(HERE)
with open(os.path.join(TOP, "..", "..", "clients", "linux", "setup", "assets.py")) as f:
    NAMES = re.findall(r'"([^"]+)"', re.search(r'^LUA = \(([^)]*)\)', f.read(), re.M).group(1))


with tempfile.TemporaryDirectory() as base:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX")}
    env.update(XDG_CONFIG_HOME=os.path.join(base, "config"), XDG_RUNTIME_DIR=base)
    config = os.path.join(base, "one.lua")
    with open(config, "w") as f:
        f.write('rex.action{ name = "a", title = "A", run = function() end }\n')

    def install(name):
        folder = os.path.join(base, name)
        os.mkdir(folder)
        for n in NAMES:
            shutil.copy(os.path.join(TOP, n), folder)
        return folder

    def runs(what, folder):
        for argv, part in ((["dactyl-lua", "config", "check", config], "actions: 1"),
                           (["dactyl-block", "types", "--config", config], ""),
                           (["dactyl-block", "--help"], "dactyl-block run")):
            r = subprocess.run([os.path.join(folder, argv[0])] + argv[1:], env=env, capture_output=True, text=True,
                               timeout=30)
            check("%s: %s %s" % (what, argv[0], argv[1]), r.returncode == 0 and part in r.stdout and not r.stderr,
                  r.stdout + r.stderr)

    writable = install("writable")
    runs("writable", writable)
    # apple's python keeps what it compiled in a folder of its own
    prefix = subprocess.run([sys.executable, "-c", "import sys; print(sys.pycache_prefix or '')"], env=env, capture_output=True, text=True).stdout.strip()
    cached = prefix + os.path.realpath(writable) if prefix else os.path.join(writable, "__pycache__")
    found = os.listdir(cached) if os.path.isdir(cached) else []
    for module in ("luahost", "luablock"):
        check(module + " is cached", any(n.startswith(module + ".") for n in found), found)

    links = os.path.join(base, "links")
    os.mkdir(links)
    for n in ("dactyl-lua", "dactyl-block"):
        os.symlink(os.path.join("..", "writable", n), os.path.join(links, n))
    runs("linked", links)

    frozen = install("frozen")
    os.chmod(frozen, 0o500)
    try:
        runs("read-only", frozen)
        check("read-only: nothing is written", sorted(os.listdir(frozen)) == sorted(NAMES), os.listdir(frozen))
    finally:
        os.chmod(frozen, 0o700)

finish("launch")
