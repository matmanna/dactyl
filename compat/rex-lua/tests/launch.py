#!/usr/bin/env python3
"""the installed files alone, run from a folder that can and cannot be written, and through links"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
TOP = os.path.dirname(HERE)
with open(os.path.join(TOP, "..", "..", "clients", "linux", "setup", "install.sh")) as f:
    NAMES = re.search(r'compat/rex-lua/\{([^}]*)\}', f.read()).group(1).split(",")

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL: %s %s" % (name, str(detail)[-700:]))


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
    cached = os.path.join(writable, "__pycache__")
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

print("launch: %d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
