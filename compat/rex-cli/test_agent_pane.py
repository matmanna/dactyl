#!/usr/bin/env python3
"""send-to-agent and pane-api on a throwaway dactyl-core, with stand-ins that write down what is typed into them.
needs dcore on PATH. test_agent_pane.py"""
import json
import os
import shlex
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "rex-lua", "tests"))
from harness import MAC, program as running_program  # noqa: E402

CLI = os.path.join(HERE, "dactyl")
D = tempfile.mkdtemp(prefix="da-")
CORE = D + "/bin/dcore"
APP_CALLS = D + "/app-calls"
ENV = {
    "HOME": D + "/home", "PATH": D + "/bin:/usr/bin:/bin", "TERM": "xterm-256color", "SHELL": "/bin/sh", "LANG": "C.UTF-8",
    "XDG_CONFIG_HOME": D + "/config", "XDG_STATE_HOME": D + "/state", "XDG_DATA_HOME": D + "/data", "XDG_CACHE_HOME": D + "/cache",
    "XDG_RUNTIME_DIR": D + "/r", "TMPDIR": D + "/tmp", "DC_SESSION": "da", "HERDR_APP_HOME": D + "/app", "REX_HERDR_APP": D + "/bin/window",
}
VARIABLE = "TERMINAL_BROWSER_TERMINAL_SOCKET"
passed = failed = 0

# writes down the bytes it reads. PASTES turns bracketed paste on, SAYS is printed first
TYPED = """#!%s
import os, sys, tty
tty.setraw(0)
os.write(1, (("\\x1b[?2004h" if os.environ.get("PASTES") else "") + os.environ.get("SAYS", "") + "ready").encode())
out = open(os.environ["TYPED"], "ab", 0)
while True:
    data = os.read(0, 65536)
    if not data:
        break
    out.write(data)
""" % sys.executable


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


def has(name, text, part):
    check(f"{name} ({part!r} in {text[-300:]!r})", part in text)


def cli(*argv, env=None, stdin=""):
    full = {k: v for k, v in {**ENV, **(env or {})}.items() if v is not None}
    done = subprocess.run([CLI, *argv], env=full, input=stdin, capture_output=True, text=True, cwd=D + "/work", timeout=60)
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


class Pane:
    """a terminal that runs a stand-in"""

    def __init__(self, program, *place, pastes=True, says="", env=None):
        self.file = f"{D}/typed-{time.monotonic_ns()}"
        with open(self.file, "w"):
            pass
        flags = ["--env", "TYPED=" + self.file, "--env", "SAYS=" + says] + (["--env", "PASTES=1"] if pastes else [])
        self.id = json.loads(ok(*(place or ("run",)), "--json", "--shell", "none", *flags, "--", program, env=env))["block_ids"][0]
        until(lambda: "ready" in ok("capture", "-b", self.id))

    def as_caller(self):
        return {"REX_BLOCK": self.id}

    def typed(self, wait=5):
        until(lambda: os.path.getsize(self.file), wait)
        time.sleep(0.2)
        with open(self.file, "rb") as f:
            data = f.read()
        with open(self.file, "wb"):
            pass
        return data

    def close(self):
        ok("block", "close", self.id)


def split(program, anchor, side="right", **more):
    return Pane(program, "split", "-b", anchor.id, "--split", side, **more)


def pasted(*parts):
    return b"".join(b"\x1b[200~" + p.encode() + b"\x1b[201~" for p in parts)


def window_calls():
    with open(APP_CALLS) as f:
        calls = f.read().splitlines()
    with open(APP_CALLS, "w"):
        pass
    return [c for c in calls if c.startswith("do ")]


def send_tests():
    agent = Pane("claude", "new", "one")
    other = split("claude", agent, "below")
    page = split("page", agent)
    me = page.as_caller()
    window_calls()

    out = ok("send-to-agent", env=me, stdin="<button>\n  Save\n</button>\n")
    check("text arrives as one paste, with nothing after it", agent.typed(), pasted("<button>\n  Save\n</button>"))
    check("says which pane got it", out, f"sent to {agent.id[6:]} (claude)")
    check("and gives it the focus", window_calls(), ['do pane.focus {"terminal": "%s"}' % agent.id[6:]])
    check("the agent below got nothing", other.typed(0), b"")

    ok("send-to-agent", "a\x1b[201~b\r\nc\rd\x9b1~\x07\x16", env=me)
    check("control characters are taken out", agent.typed(), pasted("a[201~b\nc\nd1~"))

    shot = D + "/work/a shot (1).png"
    with open(shot, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
    escaped = D + "/work/a\\ shot\\ \\(1\\).png"
    out = ok("send-to-agent", "--image", "a shot (1).png", "--json", "look", env=me)
    check("a picture is a paste of its own", agent.typed(), pasted("look ", escaped))
    check("as json", json.loads(out), {"block_id": agent.id, "program": "claude", "agent": True, "focused": True})
    check("which reads as one path", shlex.split(escaped), [shot])
    ok("send-to-agent", "--image", shot, env=me)
    check("a picture alone", agent.typed(), pasted(escaped))
    check("no such picture", cli("send-to-agent", "--image", "none.png", "x", env=me)[0], 3)
    with open(D + "/work/notes.txt", "w"):
        pass
    check("not a picture", cli("send-to-agent", "--image", "notes.txt", "x", env=me)[0], 2)
    check("no text", cli("send-to-agent", env=me, stdin="\n")[0], 2)
    check("nothing arrived for those", agent.typed(0), b"")

    opened = split("page", other, env=other.as_caller())
    ok("send-to-agent", "to my opener", env=opened.as_caller())
    check("the pane that opened this one comes first", other.typed(), pasted("to my opener"))
    far = Pane("page", "run", env=other.as_caller())
    ok("send-to-agent", "from another tab", env=far.as_caller())
    check("also from another tab", other.typed(), pasted("from another tab"))
    ok("send-to-agent", "-b", agent.id, "by name", env=me)
    check("a pane can be named", agent.typed(), pasted("by name"))
    window_calls()
    ok("send-to-agent", "--focus=false", "-b", agent.id, "stay", env=me)
    check("the focus can stay where it is", (agent.typed(), window_calls()), (pasted("stay"), []))

    alone = Pane("page", "new", "two")
    code, out, err = cli("send-to-agent", "x", env=alone.as_caller())
    check("no pane to send to", (code, out), (3, ""))
    check("agents only: the opener or the tab's agent still gets it", (cli("send-to-agent", "--agents-only", "y", env=me)[0], agent.typed()), (0, pasted("y")))
    has("and says so", err, "there is no agent pane")
    shell = split("page", alone, "left")
    has("no agent: the terminal beside it", ok("send-to-agent", "two\nlines", env=alone.as_caller()), "where no agent runs")
    check("gets the text", shell.typed(), pasted("two\nlines"))
    check("but not with agents only", (cli("send-to-agent", "--agents-only", "x", env=alone.as_caller())[0], shell.typed(0)), (3, b""))
    check("nor by name", cli("send-to-agent", "--agents-only", "-b", shell.id, "x", env=me)[0], 3)
    plain = split("page", shell, "left", pastes=False)
    ok("send-to-agent", "-b", plain.id, "--image", shot, "one\ntwo\tthree\n", env=alone.as_caller())
    check("a program that takes no pastes gets one line", plain.typed(), ("one two three " + escaped).encode())
    check("outside a terminal", cli("send-to-agent", "x")[0], 3)

    asks = split("claude", alone, "below", says="\x1b]7501;state=blocked:kind=permission:app=claude-code\x1b\\")
    code, _, err = cli("send-to-agent", "1", env=alone.as_caller())
    check("an agent that asks for permission gets nothing", (code, asks.typed(0)), (1, b""))
    has("and it says why", err, "waits for an answer")
    os.rename(D + "/bin/window", D + "/bin/closed")
    code, _, err = cli("send-to-agent", "x", env=me)
    check("without a window the text still arrives", (code, agent.typed()), (0, pasted("x")))
    has("and it says the focus stayed", err, "not focused")
    os.rename(D + "/bin/closed", D + "/bin/window")
    return agent, other, page


def ask(path, method, params=None, caller=None, raw=None):
    """one request of the protocol, as a client sends it"""
    request = {"id": "q1", "method": method, "params": params or {}, "caller": caller or {"pid": os.getpid(), "cwd": D + "/work"}}
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(30)
        s.connect(path)
        s.sendall((raw if raw is not None else json.dumps(request)).encode() + b"\n")
        data = b""
        while chunk := s.recv(65536):
            data += chunk
    check(f"{method}: one line, then the connection ends", data.count(b"\n") == 1 and data.endswith(b"\n"))
    reply = json.loads(data)
    if raw is None:
        check(f"{method}: the same id", reply["id"], "q1")
    return reply


def tty_of(pid):
    if MAC:
        import macproc
        return macproc.tty(macproc.process(pid).device)
    return os.readlink(f"/proc/{pid}/fd/0")


def record(pane):
    return json.loads(ok("api", "call", "terminal.get", json.dumps({"terminal": pane[6:]})))


def api_tests(agent, other, page):
    file = D + "/typed-program"
    program = json.loads(ok("split", "-b", agent.id, "--split", "left", "--json", "--shell", "none", "--env", "TYPED=" + file,
                            "--", CLI, "pane-api", "--", "page"))["block_ids"][0]
    until(lambda: "ready" in ok("capture", "-b", program))
    pid = record(program)["pid"]
    argv, env = running_program(pid)
    path = env.get(VARIABLE, "")
    check("the program gets a socket", stat.S_ISSOCK(os.stat(path).st_mode))
    check("which only its user can open", (oct(os.stat(path).st_mode & 0o777), oct(os.stat(os.path.dirname(path)).st_mode & 0o777)), ("0o600", "0o700"))
    check("and not herdr's variables", [k for k in env if k.startswith("HC_TERMINAL")], [])
    check("the program is the pane's own process", os.path.basename(argv[-1]), "page")

    reply = ask(path, "hello", {"protocol": 1})["result"]
    check("hello", reply, {"name": "dactyl", "methods": ["getCurrentPane", "split", "listPanes", "neighbor", "sendText", "pasteKey", "focusPane"]})
    panes = {p["id"]: p for p in ask(path, "listPanes", {"tty": None})["result"]["panes"]}
    check("listPanes has the panes", {program, agent.id, other.id, page.id} <= set(panes))
    check("with a tab each", panes[program]["tab"] == panes[agent.id]["tab"] and panes[program]["tab"].startswith("window:"))
    check("a tty", panes[program]["tty"], tty_of(pid))
    has("and a command", panes[agent.id]["command"], "claude")

    here = {"id": program, "tab": panes[program]["tab"]}
    check("getCurrentPane by tty", ask(path, "getCurrentPane", {"tty": panes[program]["tty"], "cwd": "/"})["result"], {"pane": here})
    check("getCurrentPane by the caller's parents", ask(path, "getCurrentPane", {"tty": None, "cwd": "/"}, {"pid": pid, "cwd": "/"})["result"], {"pane": here})
    check("getCurrentPane elsewhere", ask(path, "getCurrentPane", {"tty": "/dev/none", "cwd": "/"}, {"pid": 1, "cwd": "/"})["result"], {"pane": None})
    check("neighbor", ask(path, "neighbor", {"from": here, "direction": "right"})["result"]["pane"]["id"], agent.id)
    check("neighbor at the edge", ask(path, "neighbor", {"from": here, "direction": "up"})["result"], {"pane": None})
    has("neighbor in no direction", ask(path, "neighbor", {"from": here, "direction": "in"})["error"]["message"], "direction is")

    check("sendText", ask(path, "sendText", {"pane": agent.id, "text": "a line\r\x1b[201~\n\n", "submit": True})["result"], {})
    check("is one paste, and no enter", agent.typed(), pasted("a line\n[201~\n\n"))
    check("pasteKey", ask(path, "pasteKey", {"pane": agent.id})["result"], {})
    check("is ctrl+v", agent.typed(), b"\x16")
    window_calls()
    check("focusPane", ask(path, "focusPane", {"pane": agent.id})["result"], {})
    check("asks the window", window_calls(), ['do pane.focus {"terminal": "%s"}' % agent.id[6:]])
    for method in ("sendText", "pasteKey", "focusPane"):
        has(method + " to a pane that is not there", ask(path, method, {"pane": "block:peer/t1", "text": "x"})["error"]["message"], "no such pane")
    for method in ("sendKey", "submit", "__init__", "close", None):
        has("no other method", ask(path, method)["error"]["message"], "no such method")
    has("not json", ask(path, "raw", raw="{")["error"]["message"], "not a json object")

    before = set(panes)
    marker = D + "/work/split ran"
    words = ["sh", "-c", 'printf "%s\\n" "$PWD" "$TERMINAL_BROWSER_TERMINAL_SOCKET" "$1" >"$0"; exec sleep 600', marker, "it's; $HOME"]
    check("split", ask(path, "split", {"from": here, "direction": "down", "command": words, "size": 0.25, "tty": None})["result"], {})
    until(lambda: os.path.exists(marker) and open(marker).read().count("\n") == 3)
    with open(marker) as f:
        cwd, own, word = f.read().splitlines()
    check("runs the command in the caller's folder, word for word", (cwd, word), (D + "/work", "it's; $HOME"))
    check("with a socket of its own", own != path and stat.S_ISSOCK(os.stat(own).st_mode))
    made = [p["id"] for p in ask(own, "listPanes", {})["result"]["panes"] if p["id"] not in before]
    check("in one new pane", len(made), 1)
    check("below", ask(path, "neighbor", {"from": here, "direction": "down"})["result"]["pane"]["id"], made[0])
    layer = json.loads(ok("window", "inspect", here["tab"], "--json"))["layers"][0]

    def rects(node):
        if node.get("block_id"):
            return {node["block_id"]: node["rect"]}
        return {**rects(node["split"]["before"]), **rects(node["split"]["after"])}

    shape = rects(layer["layout"])
    check("a quarter of the height, which window inspect shows", (layer["kind"], round(shape[made[0]][3] / (shape[made[0]][3] + shape[program][3]), 3)), ("tiled", 0.25))
    has("split without a command", ask(path, "split", {"from": here, "direction": "down", "command": []})["error"]["message"], "command is")
    has("split with an empty program", ask(path, "split", {"from": here, "direction": "down", "command": ["", "x"]})["error"]["message"], "command is")
    has("split with a wrong size", ask(path, "split", {"from": here, "direction": "down", "command": ["true"], "size": 7})["error"]["message"], "size is")

    os.kill(pid, signal.SIGKILL)
    check("the socket goes with the program", until(lambda: not os.path.exists(path)))
    ok("block", "close", made[0])
    check("each its own", until(lambda: not os.path.exists(own)))
    check("pane-api outside a terminal", cli("pane-api", "--", "true")[0], 3)
    check("pane-api without a command", cli("pane-api", env=agent.as_caller())[0], 2)
    check("a program that is not there", cli("pane-api", "--", "no-such-program", env=agent.as_caller())[0], 1)
    check("the program's status comes back", cli("pane-api", "--", "sh", "-c", "exit 7", env=agent.as_caller())[0], 7)


def main():
    for folder in ("bin", "home", "work", "config", "state", "data", "cache", "r", "tmp", "app"):
        os.mkdir(f"{D}/{folder}", 0o700)
    os.symlink(shutil.which("dcore") or shutil.which("dactyl-core"), CORE)
    script("claude", TYPED)
    script("page", TYPED)
    script("window", f'#!/bin/sh\nprintf "%s\\n" "$*" >>{APP_CALLS}\ncase "$1" in do) echo "{{}}" ;; *) exit 1 ;; esac\n')
    with open(APP_CALLS, "w"):
        pass
    said = subprocess.run([CORE, "server", "start", "--json"], env=ENV, capture_output=True, text=True, timeout=30).stdout
    core = json.loads(said)["pid"]
    try:
        api_tests(*send_tests())
    finally:
        for session in ok("ls", "-q").splitlines():
            cli("kill", session)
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
