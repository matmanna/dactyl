"""dactyl rex-apps: whether the linked `rex` answers rex's apps with this machine's dactyl terminals"""

import json
import os
import shutil
import signal
import socket
import struct
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
CLI = os.path.join(HERE, "dactyl")
STANDIN = os.path.join(HERE, "..", "rex-serve", "rex")
# what a client that arrives over ssh runs, beside `version`
CALLS = (["server", "status"], ["server", "start"], ["__internal", "dial-stdio"], ["__internal", "autostart-status"])


def state_home():
    return os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")


def flag_file():
    return os.path.join(state_home(), "dactyl", "rex-apps.json")


def started_file():
    return os.path.join(state_home(), "dactyl-rexd", "started")


def link_path():
    return os.path.expanduser("~/.local/bin/rex")


def short(path):
    home = os.path.expanduser("~").rstrip("/")
    if path and home and (path == home or path.startswith(home + "/")):
        return "~" + path[len(home):]
    return path


def saved():
    try:
        with open(flag_file()) as f:
            got = json.load(f)
        return got if isinstance(got, dict) else None
    except (OSError, ValueError):
        return None


def same(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def made_by_us(path):
    made = (saved() or {}).get("made")
    # by folder: an update can point the link at another file in it
    return bool(made) and os.path.islink(path) and os.path.dirname(os.readlink(path)) == os.path.dirname(made)


def runs_cli(path):
    # links made before `dactyl` was a file here lead to `rex`
    return same(path, CLI) or same(path, os.path.join(HERE, "rex"))


def ours(path):
    return runs_cli(path) or same(path, STANDIN)


def problem():
    """why `rex` here cannot be Dactyl's, or None"""
    link = link_path()
    if os.path.lexists(link) and not (os.path.islink(link) and (ours(link) or made_by_us(link))):
        return f"{short(link)} is not Dactyl's, so it was left alone. Rex's apps run it; move it away, then try again"
    found = shutil.which("rex")
    if found and not ours(found):
        return f"Another rex is installed at {short(found)}, so Rex's apps would reach it and not Dactyl. Nothing was changed"


def delegates(argv0, argv):
    """whether this call belongs to the bridge: only the linked `rex`, only when turned on"""
    if os.path.basename(argv0) != "rex" or not os.path.islink(argv0) or saved() is None or not os.path.isfile(STANDIN):
        return False
    rest, named, i = [], None, 0
    while i < len(argv):
        a = argv[i]
        if a == "--":
            break
        if a in ("-S", "--server") and i + 1 < len(argv):
            named, i = argv[i + 1], i + 2
            continue
        if a.startswith("--server="):
            named = a.partition("=")[2]
        else:
            rest.append(a)
        i += 1
    if "-h" in rest or "--help" in rest:
        return False
    if named:
        # a named server is the bridge's own socket, or it is meant for the cli
        path = named.removeprefix("unix://")
        if path != os.environ.get("DACTYL_REXD_SOCKET") and os.path.basename(os.path.dirname(path)) != "dactyl-rexd":
            return False
    words = [a for a in rest if not a.startswith("-")]
    return words[:2] in CALLS or words == ["version"]


def default_socket():
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    base = os.path.join(runtime, "dactyl-rexd") if runtime else os.path.expanduser("~/.cache/dactyl-rexd")
    return os.environ.get("DACTYL_REXD_SOCKET") or os.path.join(base, "server.sock")


def started():
    """(pid, socket) of each bridge the stand-in started"""
    try:
        with open(started_file()) as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        pid, _, path = line.partition(" ")
        if pid.isdigit() and path:
            out.append((int(pid), path))
    return out


def listener(path):
    """the pid and uid listening on a unix socket, or None"""
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(2)
        try:
            s.connect(path)
            return struct.unpack("3i", s.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[:2]
        except OSError:
            return None


def stop_bridges():
    for pid, path in started():
        # the socket says who listens, so a reused pid is never signalled
        if listener(path) != (pid, os.getuid()):
            continue
        os.kill(pid, signal.SIGTERM)
        end = time.monotonic() + 10
        while os.path.exists(path) and time.monotonic() < end:
            time.sleep(0.05)
        # a bridge that did not leave in time is ended, once the socket confirms it is still that one
        if os.path.exists(path) and listener(path) == (pid, os.getuid()):
            os.kill(pid, signal.SIGKILL)
            try:
                os.unlink(path)
            except OSError:
                pass
    try:
        os.unlink(started_file())
    except OSError:
        pass


def installed_path():
    """the path to link to: through the `dactyl` on PATH if it leads here, as that one survives a nix upgrade"""
    found = shutil.which("dactyl")
    if found:
        path = os.path.join(os.path.dirname(os.path.dirname(found)), "share", "dactyl", "client", "compat", "rex-cli", "dactyl")
        if same(path, CLI):
            return path
    return CLI


def turn_on():
    """returns why not, or None once on"""
    if not sys.platform.startswith("linux"):
        return "Rex's apps can only connect to Dactyl on linux"
    if not os.path.isfile(STANDIN):
        return "This copy of Dactyl has no bridge for Rex's apps"
    why = problem()
    if why:
        return why
    link, made = link_path(), (saved() or {}).get("made")
    if not runs_cli(link):
        # missing, a link to the stand-in made by hand, or one of ours gone stale
        if not os.path.lexists(link) or made_by_us(link):
            made = installed_path()
        os.makedirs(os.path.dirname(link), exist_ok=True)
        temp = f"{link}.{os.getpid()}"
        os.symlink(installed_path(), temp)
        os.replace(temp, link)
    os.makedirs(os.path.dirname(flag_file()), mode=0o700, exist_ok=True)
    with open(flag_file(), "w") as f:
        json.dump({"made": made}, f)


def turn_off():
    link = link_path()
    remove = made_by_us(link)
    # the setting goes first, so no new call can start a bridge behind the stop
    try:
        os.unlink(flag_file())
    except FileNotFoundError:
        pass
    stop_bridges()
    if remove:
        os.unlink(link)


def status():
    on = saved() is not None
    why = problem()
    if on and not why and not runs_cli(link_path()):
        why = f"{short(link_path())} is missing. Turn this off and on again"
    running = any(listener(p) for p in [default_socket()] + [p for _, p in started()])
    return {"on": on, "problem": why, "link": link_path(), "running": running}
