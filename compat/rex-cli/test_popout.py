#!/usr/bin/env python3
"""popout on a throwaway dactyl-core, with a stand-in for the terminal program that opens windows.
needs dcore on PATH. test_popout.py"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(HERE, "..", "rex-lua"))
sys.path.insert(0, HERE)
import popout  # noqa: E402

CLI = os.path.join(HERE, "dactyl")
D = tempfile.mkdtemp(prefix="po-")
CORE = D + "/bin/dcore"
WINDOWS = D + "/windows"
ENV = {
    "HOME": D + "/home", "PATH": D + "/bin:/usr/bin:/bin", "TERM": "xterm-256color", "SHELL": "/bin/sh", "LANG": "C.UTF-8",
    "XDG_CONFIG_HOME": D + "/config", "XDG_STATE_HOME": D + "/state", "XDG_DATA_HOME": D + "/data", "XDG_CACHE_HOME": D + "/cache",
    "XDG_RUNTIME_DIR": D + "/r", "TMPDIR": D + "/tmp", "DC_SESSION": "po", "HERDR_APP_HOME": D + "/app", "REX_HERDR_APP": "false",
    "WAYLAND_DISPLAY": "none", "TERMINAL": "foot",
}
passed = failed = 0

# a window: runs its command on a pty of its own, and writes down its arguments, what it was given and what was drawn
WINDOW = """#!%s
import json, os, pty, sys, threading
words = sys.argv[1:]
at = next(i for i, w in enumerate(words) if w == sys.argv[0] or w.endswith("python3") or "/python" in w)
out = "%s/%%d" %% os.getpid()
with open(out + ".json.new", "w") as f:
    json.dump({"pid": os.getpid(), "flags": words[:at], "env": dict(os.environ)}, f)
os.rename(out + ".json.new", out + ".json")
pid, fd = pty.fork()
if not pid:
    os.execvp(words[at], words[at:])
with open(out + ".drawn", "ab", 0) as f:
    while True:
        try:
            data = os.read(fd, 65536)
        except OSError:
            break
        if not data:
            break
        f.write(data)
        # what a terminal answers when it is asked what it is
        if b"\\x1b[c" in data:
            os.write(fd, b"\\x1b[?62c")
os.waitpid(pid, 0)
os.remove(out + ".json")
""" % (sys.executable, WINDOWS)


def script(name, body):
    path = f"{D}/bin/{name}"
    with open(path, "w") as f:
        f.write(body)
    os.chmod(path, 0o755)


def check(name, got, want=True):
    global passed, failed
    if got == want:
        passed += 1
    else:
        failed += 1
        print(f"FAIL: {name}\n  got  {got!r:.900}\n  want {want!r:.900}")


def cli(*argv, env=None):
    full = {k: v for k, v in {**ENV, **(env or {})}.items() if v is not None}
    done = subprocess.run([CLI, *argv], env=full, stdin=subprocess.DEVNULL, capture_output=True, text=True, cwd=D + "/work", timeout=60)
    return done.returncode, done.stdout.strip(), done.stderr.strip()


def ok(*argv, **more):
    code, out, err = cli(*argv, **more)
    if code:
        raise SystemExit(f"{argv}: {code} {err}")
    return out


def until(test, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        got = test()
        if got:
            return got
        time.sleep(0.05)
    return test()


def says(follower, seconds=20):
    """the next thing a --follow --json prints, or {} when it ends or prints nothing in time, which stops it"""
    late = threading.Timer(seconds, follower.kill)
    late.start()
    try:
        return json.loads(follower.stdout.readline() or "{}")
    finally:
        late.cancel()


def windows():
    found = []
    for name in sorted(os.listdir(WINDOWS)):
        if name.endswith(".json"):
            try:
                with open(f"{WINDOWS}/{name}") as f:
                    found.append(json.load(f))
            except FileNotFoundError:
                pass
    return found


def drawn(window):
    try:
        with open(f"{WINDOWS}/{window['pid']}.drawn", "rb") as f:
            return f.read().decode(errors="replace")
    except FileNotFoundError:
        return ""


def close(window):
    os.kill(window["pid"], signal.SIGKILL)
    os.remove(f"{WINDOWS}/{window['pid']}.json")


def new(*argv):
    return json.loads(ok(*argv, "--json", "--shell", "none", "--", "sh", "-c", "echo made; exec cat"))["block_ids"][0]


def names():
    check("an app id names the session", popout.app_id("Shop API"), "dev.dactyl.pane.shop_api")
    check("and does not start a part with a digit", popout.app_id("3d-viewer"), "dev.dactyl.pane._3d_viewer")
    check("or have an empty part", popout.app_id("\u5e97"), "dev.dactyl.pane.session")


def one():
    first = new("new", "Shop API")
    check("popout prints the block", ok("popout", first, env={"DC_TERMINAL_ID": "t99", "REX_BLOCK": "t99"}), first)
    window = windows()[0]
    check("the window has the session's app id", window["flags"], ["--app-id=dev.dactyl.pane.shop_api"])
    check("and does not think it is in the terminal that asked", [k for k in popout.INHERITED if k in window["env"]], [])
    check("it shows the pane", until(lambda: "made" in drawn(window)))
    check("and is titled after the session before the program says more", "\x1b]2;Shop API\x07" in drawn(window))
    code, out, err = cli("popout", first)
    check("a pane gets one window", (code, out, err, len(windows())), (0, "", f"{first} is already in its own window", 1))
    close(window)
    check("closing the window lets go of the pane", until(lambda: json.loads(ok("popout", first, "--json"))["opened"]), [first])
    ok("send", "-b", first, "--submit", "still here")
    check("whose program kept running", until(lambda: "still here" in ok("capture", "-b", first)))
    ok("block", "close", first)
    check("closing the pane closes the window", until(lambda: not windows()))


def many():
    a = new("new", "shop")
    b = new("split", "-b", a, "--split", "below")
    c = new("window", "new", "-s", "shop", "logs")
    elsewhere = new("new", "docs")
    check("a tab's panes open in their order", ok("popout", "-s", "shop", "-w", "1").split(), [a, b])
    check("a session's other panes are added", json.loads(ok("popout", "-s", "shop", "--json")), {"opened": [c], "already_open": [a, b]})
    check("one window each", len(windows()), 3)

    follower = subprocess.Popen([CLI, "popout", "-s", "shop", "--follow", "--json"], env=ENV, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=D + "/work")
    said = [says(follower) for _ in range(3)]
    check("--follow starts with the panes there are", [(x.get("block_id"), x.get("opened")) for x in said], [(a, False), (b, False), (c, False)])
    later = new("split", "-b", a)
    check("and opens one started later", says(follower), {"block_id": later, "opened": True})
    new("split", "-b", elsewhere)
    before = {w["pid"] for w in windows()}
    close(max(windows(), key=lambda w: os.stat(f"{WINDOWS}/{w['pid']}.json").st_mtime))
    last = new("split", "-b", a)
    check("a closed window stays closed, and other sessions stay out", says(follower), {"block_id": last, "opened": True})
    check("so there is one window more and one less", len(windows()), len(before))
    ok("kill", "shop")
    try:
        check("it ends with the session", follower.wait(10), 0)
    except subprocess.TimeoutExpired:
        follower.kill()
        check("it ends with the session", "still running", "ended")
    check("and the windows close", until(lambda: not windows()))
    ok("kill", "docs")


def together():
    block = new("new", "twice")
    asked = [subprocess.Popen([CLI, "popout", block, "--json", "--terminal", "slow"], env=ENV, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, text=True, cwd=D + "/work") for _ in range(3)]
    said = [json.loads(p.communicate(timeout=60)[0]) for p in asked]
    check("of popouts at the same time one opens the window", sorted(len(x["opened"]) for x in said), [0, 0, 1])
    check("and the others say it is open", sorted(len(x["already_open"]) for x in said), [0, 1, 1])
    check("the terminal was started once", len(os.listdir(D + "/slow")), 1)
    ok("kill", "twice")
    until(lambda: not windows())


def quiet():
    ok("new", "brief", "--keep-open", "--json", "--shell", "none", "--", "true")
    until(lambda: json.loads(ok("popout", "-s", "brief", "--json")) == {"opened": [], "already_open": []})
    for window in windows():
        close(window)
    follower = subprocess.Popen([CLI, "popout", "-s", "brief", "--follow", "--json"], env=ENV, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, text=True, cwd=D + "/work")
    try:
        follower.wait(2)
    except subprocess.TimeoutExpired:
        pass
    check("--follow waits in a session whose panes have all ended", follower.poll(), None)
    later = new("window", "new", "-s", "brief")
    check("and opens the next one", says(follower), {"block_id": later, "opened": True})
    ok("kill", "brief")
    try:
        check("until the session is gone", follower.wait(10), 0)
    except subprocess.TimeoutExpired:
        follower.kill()
        check("until the session is gone", "still running", "ended")
    until(lambda: not windows())


def programs():
    block = new("new", "tools")
    for name, flags in (("kitty", ["--class=dev.dactyl.pane.tools", "-o", "confirm_os_window_close=0"]),
                        ("alacritty", ["--class=dev.dactyl.pane.tools", "-e"]),
                        ("ghostty", ["--class=dev.dactyl.pane.tools", "--gtk-single-instance=false", "--confirm-close-surface=false", "-e"])):
        ok("popout", block, "--terminal", name)
        check(f"{name}'s flags", windows()[0]["flags"], flags)
        close(windows()[0])
        until(lambda: cli("popout", block, "--json", "--terminal", "false")[0] == 1)
    ok("popout", block, env={"DACTYL_POPOUT_TERMINAL": "myterm --name '{id} x'"})
    check("another program gets its own words", windows()[0]["flags"], ["--name", "dev.dactyl.pane.tools x"])
    close(windows()[0])
    check("a program that fails is reported", cli("popout", block, "--terminal", "false")[::2], (1, "rex: false ended with status 1 and showed no window"))
    check("so is one that is not there", cli("popout", block, "--terminal", "nosuch -e")[::2], (3, "Error: there is no program 'nosuch'"))
    code, _, err = cli("popout", block, env={"WAYLAND_DISPLAY": None})
    check("and a login without a desktop", (code, "needs a desktop" in err), (1, True))
    check("--follow takes no block", cli("popout", block, "--follow")[0], 2)
    check("an unknown block is not found", cli("popout", "nosuch")[0], 3)
    check("nothing was opened by those", windows(), [])


def main():
    for folder in ("bin", "home", "work", "config", "state", "data", "cache", "r", "tmp", "app", "windows", "slow"):
        os.mkdir(f"{D}/{folder}", 0o700)
    os.symlink(shutil.which("dcore") or shutil.which("dactyl-core"), CORE)
    for name in ("foot", "kitty", "alacritty", "ghostty", "myterm"):
        script(name, WINDOW)
    script("slow", f'#!/bin/sh\n: > "{D}/slow/$$"\nsleep 1\nexec "{D}/bin/foot" "$@"\n')
    said = subprocess.run([CORE, "server", "start", "--json"], env=ENV, capture_output=True, text=True, timeout=30).stdout
    core = json.loads(said)["pid"]
    try:
        names()
        one()
        many()
        together()
        quiet()
        programs()
    finally:
        for session in ok("ls", "-q").splitlines():
            cli("kill", session)
        for window in windows():
            close(window)
        subprocess.run([CORE, "server", "stop"], env=ENV, capture_output=True, timeout=30)
        time.sleep(0.5)
        try:
            os.kill(core, signal.SIGTERM)
        except OSError:
            pass
        shutil.rmtree(D, ignore_errors=True)
    print(f"passed {passed}, failed {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
