"""unmodified clients on both cores: the dcore command, `dcore attach` in a pty, and the python client of compat/rex-lua"""
import fcntl
import importlib.util
import json
import os
import pty
import re
import select
import struct
import subprocess
import sys
import termios
import time

from rig import HERE, Core

DCORE = os.environ.get("DCORE_BIN", os.path.expanduser("~/.local/bin/dcore"))
bad = 0


def clean(text, core):
    text = text.replace(core.root, "/root")
    text = re.sub(r'"foreground":\{.*?\},', "", text)
    return re.sub(r'"(pid|created_ms|finished_ms|uptime_ms)":\d+', r'"\1":0', text)


def dcore(core, *args, feed=None):
    p = subprocess.run([DCORE, *args], env=core.env, cwd=core.cwd, input=feed, capture_output=True, timeout=60)
    return [p.returncode, clean(p.stdout.decode("utf-8", "replace"), core), clean(p.stderr.decode("utf-8", "replace"), core)]


def commands(core):
    out = []
    for args in [
        ["ls"], ["run", "--bg", "--name", "w", "cat"], 1.0, ["ls"], ["ls", "--table"], ["get", "w"], ["send", "w", "hello from dcore"], 0.3, ["read", "w"],
        ["keys", "w", "a", "up", "enter"], 0.2, ["read", "w", "--json"], ["run", "sh", "-c", "echo waited; exit 4"], ["run", "--json", "sh", "-c", "echo waited; exit 4"],
        ["get", "nope"], ["rm", "w"], ["kill", "w"], ["ls", "--all"], ["send", "w", "late"], ["rm", "w"], ["wait", "t99"],
    ]:
        if isinstance(args, float):
            time.sleep(args)
        else:
            out.append([args, *dcore(core, *args)])
    return out


def attached(core):
    """what `dcore attach` puts on a 90x20 screen, typing included, until ctrl+\\ detaches"""
    dcore(core, "run", "--bg", "--name", "a", "sh", "-c", "stty size; exec cat")
    time.sleep(0.4)
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(core.cwd)
        os.execve(DCORE, [DCORE, "attach", "a"], {**core.env, "TERM": "xterm-256color"})
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 20, 90, 0, 0))
    got = b""

    def until(what, limit=5):
        nonlocal got
        end = time.time() + limit
        while time.time() < end and (what is None or what not in got):
            if select.select([fd], [], [], 0.1)[0]:
                try:
                    got += os.read(fd, 65536)
                except OSError:
                    return

    until(None, 1)
    os.write(fd, b"typed here\r")
    until(b"typed here\r\ntyped here")
    os.write(fd, b"\x1c")
    until(None, 1)
    code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
    os.close(fd)
    text = dcore(core, "read", "a")
    dcore(core, "kill", "a")
    return [code, b"typed here\r\ntyped here" in got, clean(got.decode("utf-8", "replace"), core), text]


def python_client(core):
    path = os.path.join(HERE, "../../../../compat/rex-lua/luahost.py")
    spec = importlib.util.spec_from_file_location("luahost", path)
    luahost = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(luahost)
    os.environ["DC_SOCKET"] = core.path
    c = luahost.Conn(DCORE)
    out = []
    t = c.call("terminal.run", {"argv": ["cat"], "labels": {"made": "by python"}})["address"]
    time.sleep(1)
    out.append(c.call("terminal.send", {"terminal": t, "text": "hi"}))
    time.sleep(0.2)
    out.append(c.call("terminal.read", {"terminal": t}))
    out.append(c.call("terminal.list", {"labels": {"made": "by python"}}))
    out.append(c.call("terminal.kill", {"terminal": t}))
    c.close()
    return json.loads(clean(json.dumps(out, separators=(",", ":")), core))


if __name__ == "__main__":
    cores = [Core("rust"), Core("blood")]
    try:
        for name, run in [("dcore commands", commands), ("dcore attach", attached), ("python client", python_client)]:
            a, b = run(cores[0]), run(cores[1])
            bad += a != b
            print("same" if a == b else "DIFF", name, flush=True)
            if a != b:
                for x, y in zip(a, b):
                    if x != y:
                        print("  rust ", repr(x)[:900], "\n  blood", repr(y)[:900])
            elif "-v" in sys.argv:
                print(repr(a)[:3000])
    finally:
        for core in cores:
            core.close()
    sys.exit(bad > 0)
