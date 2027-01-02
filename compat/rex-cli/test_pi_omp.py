#!/usr/bin/env python3
"""pi and omp on a throwaway dactyl-core, with stand-ins that report, draw and take text as pi 1.12.0 and omp 19.3.0 do:
their state, the session they come back in, and what dactyl sends them. needs dcore on PATH. test_pi_omp.py
agents/resume/real-test.py does the same with the real ones"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.realpath(__file__))
D = tempfile.mkdtemp(prefix="po-")
CORE = D + "/bin/dcore"
ENV = {
    "HOME": D + "/home", "PATH": D + "/bin:/usr/bin:/bin", "TERM": "xterm-256color", "SHELL": "/bin/sh", "LANG": "C.UTF-8",
    "XDG_CONFIG_HOME": D + "/config", "XDG_STATE_HOME": D + "/state", "XDG_DATA_HOME": D + "/data", "XDG_CACHE_HOME": D + "/cache",
    "XDG_RUNTIME_DIR": D + "/r", "TMPDIR": D + "/tmp", "DC_SESSION": "po", "HERDR_APP_HOME": D + "/app", "REX_HERDR_APP": "/bin/false",
}
PACKAGES = {"pi": "@earendil-works/pi-coding-agent", "omp": "@oh-my-pi/pi-coding-agent"}
passed = failed = 0

STANDIN = r'''#!%s
import base64, hashlib, json, os, re, sys, time, tty
KIND, LOG = %r, %r
file = os.path.realpath(__file__)
# a reporter of agents this computer runs would find the token in /proc and write a resume command of its own
if "OSC7577_TOKEN" in os.environ:
    fd = os.memfd_create("token") if hasattr(os, "memfd_create") else os.open(LOG + ".token-%%d" %% os.getpid(), os.O_RDWR | os.O_CREAT, 0o600)
    os.write(fd, os.environ.pop("OSC7577_TOKEN").encode())
    os.dup2(fd, 9)
    os.execv(sys.executable, [sys.executable, *sys.argv])
token = os.pread(9, 4096, 0).decode()
tty.setraw(0)
held, talk, shown = "", [], ""

def out(text):
    os.write(1, text.encode())

def status(state, kind="", msg=""):
    out("\x1b]7501;state=%%s%%s%%s:app=%%s\x1b\\" %% (state, kind and ":kind=" + kind, msg and ":msg=" + base64.b64encode(msg.encode()).decode(), KIND))

def resume(argv):
    body = "pid=%%d:time=%%d:argv=%%s" %% (os.getpid(), time.time(), ",".join(base64.b64encode(a.encode()).decode() for a in argv))
    out("\x1b]7577;%%s:mac=%%s\x1b\\" %% (body, hashlib.sha256((body + ":" + token).encode()).hexdigest()))

def draw(offer=""):
    wide = os.get_terminal_size(0).columns
    rows = ["\x1b[2J\x1b[H" + line for line in talk[:1]] + talk[1:] if talk else ["\x1b[2J\x1b[H"]
    if KIND == "pi":
        rule = "\x1b[38;2;117;117;117m" + "\u2500" * wide + "\x1b[0m"
        rows += [rule] + (shown + "\x1b[7m \x1b[0m").split("\n") + [rule, "~/work", "0.0%%/100k (auto)"]
    else:
        dim, edge = "\x1b[38;2;141;148;163m", "\x1b[38;2;0;180;255m"
        first, *more = shown.split("\n")
        rows += [" %%s\u03c0\x1b[0m \x1b[38;2;42;48;56m> ~/work \u2500\u2500\u2500\x1b[0m" %% dim,
                 edge + "\u2570\u2500 \x1b[0m" + ("\x1b[38;2;229;229;231m" + first if shown else dim + offer) + "\x1b[0m"]
        rows += [edge + "   \x1b[0m\x1b[38;2;229;229;231m" + line + "\x1b[0m" for line in more]
    out("\r\n".join(rows))

def put(text):
    """a long paste shows as pi writes it, or as omp's card"""
    global held, shown
    held += text
    lines = held.count("\n") + 1
    if lines <= 10:
        shown = held
    elif KIND == "pi":
        shown = "[paste #1 +%%d lines]" %% lines
    else:
        talk.append("\u256d\u2500 #1 \u2500\u256e\r\n\u2570 +%%d lines \u2500\u256f" %% lines)
        shown = "\u229e #1"

name = sys.argv[-1] if len(sys.argv) > 1 else ""
if name:
    talk.append("back in " + name)
out("\x1b[?2004h")
status("idle")
draw()
while True:
    got = os.read(0, 65536).decode()
    if got.startswith("\x1b[200~"):
        for part in re.findall("\x1b\\[200~(.*?)\x1b\\[201~", got, re.S):
            put(part)
        draw()
    elif got == "\x03":
        held = shown = ""
        draw()
    elif got == "\r" and held:
        said, held, shown = held, "", ""
        open(LOG, "a").write(json.dumps(said) + "\n")
        talk.append(said.split("\n")[0])
        name = name or "%%s-%%d" %% (KIND, os.getpid())
        resume(["pi", "--session", name] if KIND == "pi" else [sys.executable, file, "--restore", name])
        status("working")
        time.sleep(.3)
        if said == "wait":
            os.read(0, 1)
        if said == "ask":
            status("blocked", "permission", "Allow tool: bash")
            draw()
            os.read(0, 1)
        if said in ("sudo apt upgrade", "omp --goal x"):
            status("blocked", "question", "Console: " + said)
            os.read(0, 1)
        status("error", msg="no such model") if said == "fail" else status("done")
        draw("now the next one")
'''


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print(f"FAIL: {name} {str(detail)[:900]}")


def core(*argv):
    return subprocess.run([CORE, *argv], env=ENV, cwd=D + "/work", capture_output=True, text=True, timeout=60).stdout


def dactyl(*argv):
    got = subprocess.run([sys.executable, "-B", HERE + "/dactyl", *argv], env=ENV, cwd=D + "/work", capture_output=True, text=True,
                         timeout=60, stdin=subprocess.DEVNULL)
    return got.returncode, got.stdout + got.stderr


def until(test, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if test():
            return True
        time.sleep(0.1)
    return False


def install(kind):
    """as npm does: the package, and a link to its program on PATH"""
    package = f"{D}/lib/node_modules/{PACKAGES[kind]}"
    os.makedirs(package + "/dist")
    with open(package + "/dist/cli.js", "w") as f:
        f.write(STANDIN % (sys.executable, kind, D + "/said"))
    os.chmod(package + "/dist/cli.js", 0o755)
    os.symlink(package + "/dist/cli.js", f"{D}/bin/{kind}")


def said():
    with open(D + "/said") as f:
        return [json.loads(line) for line in f]


def try_agent(kind):
    first, second = kind + "-1", kind + "-2"
    status = lambda name: json.loads(core("get", name)).get("status") or {}
    state = lambda name, want: until(lambda: status(name).get("state") == want)
    for name in (first, second):
        core("run", "--bg", "--keep", "--no-parent", "--name", name, "--", kind)
        check(f"{name} is idle", state(name, "idle"), core("read", name))

    long = "\n".join(f"line {i}" for i in range(12))
    for text in ("add a field", "two\nlines", long):
        code, answer = dactyl("prompts", "reply", first, text)
        check(f"{kind} gets {text[:9]!r}", code == 0 and said()[-1] == text, answer)
        check(f"{kind} is done", state(first, "done"), status(first))
    dactyl("prompts", "reply", second, "the other session")

    core("send", first, "wait", "--force")
    check(f"{kind} works", state(first, "working") and status(first)["app"] == kind, status(first))
    code, answer = dactyl("prompts", "reply", first, "now")
    check(f"{kind} gets no reply while it works", code == 1 and "is working" in answer, answer)
    core("keys", first, "x")
    state(first, "done")

    picture = D + "/work/a shot.png"
    with open(picture, "wb") as f:
        f.write(b"\x89PNG")
    code, answer = dactyl("send-to-agent", "see", "--image", picture, "-b", first)
    written = f'see "{picture}"' if kind == "pi" else "see " + picture.replace(" ", "\\ ")
    check(f"{kind} has the text and the picture in its input", code == 0 and f"sent to {json.loads(core('get', first))['address']} ({kind})" in answer
          and until(lambda: written in core("read", first)), answer + core("read", first))
    code, answer = dactyl("prompts", "reply", first, "more")
    check(f"{kind} keeps a draft", code == 1 and "unsent text" in answer, answer)
    core("keys", first, "ctrl+c")

    core("send", first, "ask", "--force")
    check(f"{kind} asks", state(first, "blocked") and status(first)["kind"] == "permission", status(first))
    pending = json.loads(dactyl("prompts", "ls", "--json")[1])["prompts"]
    check(f"{kind} is listed as waiting", [(p["name"], p["agent"], p["says"], p["can_answer"]) for p in pending] == [(first, kind, "Allow tool: bash", False)], pending)
    code, answer = dactyl("send-to-agent", "y", "-b", first)
    check(f"{kind} gets no text while it asks", code != 0 and "waits for an answer" in answer, answer)
    core("keys", first, "y")
    state(first, "done")
    core("send", first, "fail", "--force")
    check(f"{kind} fails and says why", state(first, "error") and status(first)["msg"] == "no such model", status(first))

    if kind == "omp":
        listed = lambda: [(p["says"], p["can_answer"], p["can_reply"]) for p in json.loads(dactyl("prompts", "ls", "--json")[1])["prompts"]]
        for command, want in (("sudo apt upgrade", [("Command waits for input: sudo apt upgrade", False, False)]), ("omp --goal x", [])):
            core("send", first, command, "--force")
            check(f"{command} shows its wait", state(first, "blocked") and status(first)["msg"] == "Console: " + command, status(first))
            check(f"{command} in a console is listed as {want}", listed() == want, listed())
            core("keys", first, "y")
            state(first, "done")

    sessions = {name: f"{kind}-{json.loads(core('get', name))['pid']}" for name in (first, second)}
    core("server", "stop")
    core("server", "start")
    for name, session in sessions.items():
        check(f"{name} is back in its own session", until(lambda: f"back in {session}" in core("read", name)), core("read", name))
        check(f"{name} is idle again", state(name, "idle"), status(name))
        code, answer = dactyl("prompts", "reply", name, "go on")
        check(f"{name} gets text after it came back", code == 0 and said()[-1] == "go on", answer)
        core("kill", name)


def main():
    for folder in ("bin", "home", "work", "config", "state", "data", "cache", "r", "tmp", "app"):
        os.mkdir(f"{D}/{folder}", 0o700)
    open(D + "/said", "w").close()
    os.symlink(shutil.which("dcore") or shutil.which("dactyl-core"), CORE)
    for kind in PACKAGES:
        install(kind)
    pid = json.loads(core("server", "start", "--json"))["pid"]
    try:
        for kind in PACKAGES:
            try_agent(kind)
        pid = json.loads(core("server", "status", "--json"))["pid"]
    finally:
        core("server", "stop")
        time.sleep(0.5)
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
        shutil.rmtree(D, ignore_errors=True)
    print(f"passed {passed}, failed {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
