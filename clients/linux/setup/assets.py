#!/usr/bin/env python3
"""Copy Dactyl's themes, mods, icons and scripts into an app home, and merge its layouts, keys and programs.

usage: assets.py HOME [--own-home] [--if-changed]

--own-home    the home is Dactyl's own, not herdr-app's real one
--if-changed  leave the copies alone when they and their sources are the same files as after the last install.
              layouts, keys and programs are merged every time: they also hold what the person or herdr-app wrote
"""
import contextlib
import fcntl
import importlib.util
import os
import shutil
import sys
import time

sys.dont_write_bytecode = True

SETUP = os.path.dirname(os.path.realpath(__file__))
CLIENT = os.path.dirname(SETUP)
COMPAT = os.path.join(os.path.dirname(os.path.dirname(CLIENT)), "compat")
LUA = ("dactyl-lua", "dactyl-block", "luahost.py", "luablock.py", "rex.lua", "ext.lua", "helpers.lua", "sandbox.lua",
       "rexlayout.py", "sandbox.py", "plugins.py", "pluginstore.py", "blockapi.py", "rexplugin.py", "pluginhost.py",
       "pluginpane.py", "sharedpictures.py", "openclaims.py", "coreconn.py", "clientactions.py", "keyevent.py", "pastes.py", "remoteserver.py", "serverinfo.py",
       "termstate.py", "termlists.py", "scriptclient.py", "viewstate.py", "plugincheck.py", "API.md", "rexkeys.py",
       "rexasks.py", "rexhosts.py", "rexlayers.py", "resumerules.py",
       "sharedhost.py", "sharedpane.py", "shared.lua", "hostos.py", "macproc.py")
REX = ("dactyl-rex", "rexhost.py", "rexlink.py", "rexmove.py", "rexpane.py")
RUNNABLE = {"dactyl-lua", "dactyl-block", "dactyl-rex", "hc"}
ICONS = "dactyl/icons"
STAMP = "dactyl/installed-files"
# a second change this soon after the first can carry the same time on a filesystem that keeps whole seconds
SETTLED_NS = 2_000_000_000


def script(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(SETUP, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def tree(folder):
    """every file below a folder, relative to it"""
    found, todo = [], [""]
    while todo:
        below = todo.pop()
        with os.scandir(os.path.join(folder, below)) as entries:
            for entry in entries:
                (todo if entry.is_dir() else found).append(below + entry.name + ("/" if entry.is_dir() else ""))
    return sorted(found)


def names(folder, end):
    return sorted(n for n in os.listdir(folder) if n.endswith(end))


def copies():
    """(source, place in the home) of every file that is copied as it is"""
    out = [(f"{CLIENT}/theme/{n}", f"themes/{n}") for n in names(f"{CLIENT}/theme", ".json")]
    shared = names(f"{CLIENT}/shared", ".js")
    for mod in sorted(e.name for e in os.scandir(f"{CLIENT}/mods") if e.is_dir()):
        out += [(f"{CLIENT}/mods/{mod}/{n}", f"mods/{mod}/{n}") for n in tree(f"{CLIENT}/mods/{mod}")]
        out += [(f"{CLIENT}/shared/{n}", f"mods/{mod}/{n}") for n in shared]
    out.append((f"{COMPAT}/herdr-app/hc", "mods/dactyl-core-switch/hc"))
    out += [(f"{CLIENT}/icons/{n}", f"dactyl/icons/{n}") for n in tree(f"{CLIENT}/icons")]
    out += [(f"{CLIENT}/assets/dactyl.png", "dactyl/icons/app.png"), (f"{CLIENT}/assets/sleep.svg", "dactyl/icons/sleep.svg"),
            (f"{SETUP}/agents.py", "dactyl/agents.py")]
    out += [(f"{COMPAT}/rex-lua/{n}", f"dactyl/lua/{n}") for n in LUA]
    out += [(f"{COMPAT}/rex-bridge/{n}", f"dactyl/rex/{n}") for n in REX]
    return out


def state(paths):
    """(one line per file that differs after any write, rename or chmod, the newest change)"""
    lines, newest = [], 0
    for path in paths:
        s = os.stat(path)
        lines.append(f"{s.st_size} {s.st_mtime_ns} {s.st_ctime_ns} {path}")
        newest = max(newest, s.st_ctime_ns)
    return lines, newest


def sources(plan):
    lines, newest = state(sorted({src for src, _ in plan} | {os.path.join(SETUP, n) for n in ("assets.py", "small-icons.py")}))
    return [CLIENT, os.environ.get("DACTYL_CORE_KIND") or "dactyl", *lines], newest


def unchanged(now):
    """whether the sources and the copies are the files the stamp was written for"""
    try:
        with open(STAMP) as f:
            source, _, installed = f.read().partition("\n\n")
        then = installed.splitlines()
        return bool(then) and source.splitlines() == now and state([line.split(" ", 3)[3] for line in then])[0] == then
    except (OSError, ValueError, IndexError):
        return False


def copy(src, dst):
    with open(src, "rb") as f:
        data = f.read()
        mode = 0o755 if os.path.basename(src) in RUNNABLE else os.fstat(f.fileno()).st_mode & 0o777 | 0o200
    with open(dst, "wb", opener=lambda path, flags: os.open(path, flags, mode)) as f:
        f.write(data)
    if os.path.basename(src) in RUNNABLE:
        os.chmod(dst, 0o755)


def install(plan):
    if os.path.lexists(ICONS):
        shutil.rmtree(ICONS)
    for folder in sorted({os.path.dirname(dst) for _, dst in plan}):
        os.makedirs(folder, exist_ok=True)
    for src, dst in plan:
        copy(src, dst)
    script("small-icons").main(ICONS)


def merge(home, own):
    merger = script("merge")
    os.makedirs(os.path.join(home, "layouts"), exist_ok=True)
    merger.layouts(os.path.join(CLIENT, "layout"), os.path.join(home, "layouts"))
    merger.main(CLIENT, home, own)
    sequences = os.path.join(home, "dactyl", "sequences.json")
    if not os.path.exists(sequences):
        copy(os.path.join(CLIENT, "assets", "sequences.json"), sequences)
    if own:
        with open(os.path.join(home, "dactyl", "updater"), "w") as f:
            f.write(os.path.join(SETUP, "update.py") + "\n")


def main(home, own, if_changed):
    os.makedirs(os.path.join(home, "dactyl"), exist_ok=True)
    os.chdir(home)
    with open(STAMP + ".lock", "w") as lock:
        with contextlib.suppress(OSError):
            fcntl.flock(lock, fcntl.LOCK_EX)
        plan, started = copies(), time.time_ns()
        # read before copying: a file edited while it is copied then no longer matches
        source, newest = sources(plan)
        fresh = not (if_changed and unchanged(source))
        if fresh:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(STAMP)
            install(plan)
        merge(os.getcwd(), own)
        if fresh and own and not 0 <= started - newest < SETTLED_NS:
            copied = {dst for _, dst in plan} | {f"{ICONS}/{n}" for n in tree(ICONS)}
            with open(STAMP + ".tmp", "w") as f:
                f.write("\n".join(source) + "\n\n" + "\n".join(state(sorted(copied))[0]) + "\n")
            os.replace(STAMP + ".tmp", STAMP)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = set(sys.argv[1:]) - set(args)
    if len(args) != 1 or flags - {"--own-home", "--if-changed"}:
        sys.exit(__doc__)
    main(args[0], "--own-home" in flags, "--if-changed" in flags)
