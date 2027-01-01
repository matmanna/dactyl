#!/usr/bin/env python3
"""runs every dactyl-mcp tool, `dactyl apps` and `dactyl prompts` against a throwaway dactyl-core: its own home,
runtime folder and session name

screens.json holds what real agents drew while they waited: claude code 2.1.358, codex 0.147.0, opencode 1.18.35, crush 0.87.0

  test.py        DCORE=path picks the core
"""
import json
import os
import pty
import re
import select
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DCORE = os.environ.get("DCORE") or shutil.which("dactyl-core") or shutil.which("dcore")
if not DCORE:
    sys.exit("needs dactyl-core on PATH, or DCORE=path")

sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE.parents[1] / "compat/rex-cli"), str(HERE.parents[1] / "compat/rex-lua")]
import agentprompts

SCREENS = {x["label"]: x for x in json.loads((HERE / "screens.json").read_text())}
CLI = str(HERE.parents[1] / "compat/rex-cli/dactyl")
passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL: %s %s" % (name, str(detail)[:600]))


class Server:
    def __init__(self, env):
        self.proc = subprocess.Popen([sys.executable, "-B", str(HERE / "dactyl-mcp.py")], env=env, text=True,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.n = 0

    def ask(self, method, params=None):
        self.n += 1
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}}) + "\n")
        self.proc.stdin.flush()
        return json.loads(self.proc.stdout.readline())["result"]

    def call(self, tool, **args):
        """(worked, the result: parsed when it is json)"""
        r = self.ask("tools/call", {"name": "dactyl_" + tool, "arguments": args})
        said = r["content"][0]["text"]
        try:
            said = json.loads(said)
        except ValueError:
            pass
        return not r["isError"], said

    def stop(self):
        self.proc.stdin.close()
        self.proc.wait(5)


def until(test, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if test():
            return True
        time.sleep(0.1)
    return False


# draws a saved screen, says it is blocked, and writes down each key it gets. the file it is given names the next screen
AGENT = r'''#!/usr/bin/env python3
import json, os, select, signal, subprocess, sys, time, tty
screens = {x["label"]: x for x in json.load(open(sys.argv[2]))}
box, seen, typed = sys.argv[1], None, None
tty.setraw(0)
signal.signal(signal.SIGTTOU, signal.SIG_IGN)
children = []

def child(kind):
    """an editor or pager that has the terminal, or a helper that does not"""
    more = {"less": {"stdin": subprocess.PIPE, "pass_fds": [os.open("/dev/tty", os.O_RDWR)]}, "helper": {"stdin": subprocess.DEVNULL}, "job": {"preexec_fn": os.setpgrp}}.get(kind, {})
    children.append(subprocess.Popen(["sleep", "60"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **more))
    if kind == "job":
        os.tcsetpgrp(0, children[-1].pid)

def size():
    return tuple(os.get_terminal_size(0))

def draw(held, hint=""):
    """an input between two rules, as claude code draws it"""
    rule = "\x1b[38;2;136;136;136m" + "\u2500" * size()[0] + "\x1b[0m"
    inside = "\x1b[7m%s\x1b[0m\x1b[2m%s\x1b[0m" % (hint[0], hint[1:]) if hint else held.replace("\n", "\r\n  ") + "\x1b[7m \x1b[0m"
    os.write(1, ("\x1b[2J\x1b[Hat work\r\n%s\r\n\u276f\u00a0%s\r\n%s\r\n  ready" % (rule, inside, rule)).encode())

while True:
    want = open(box).read().strip()
    if want != seen:
        seen = want
        label, _, how = want.partition("#")
        if label == "leave":
            os.execvp("cat", ["cat"])
        os.write(1, b"\x1b[?2004l" if how == "plain" else b"\x1b[?2004h")
        for c in children:
            c.kill()
            c.wait()
        if children:
            os.tcsetpgrp(0, os.getpgrp())
        children, held = [], None
        s = screens.get(label) or {"screen": "at work", "status": {"state": label}}
        said = s["status"]
        if said:
            fields = "".join(":%s=%s" % (k, said[k]) for k in ("kind", "app") if k in said)
            os.write(1, ("\x1b]7501;state=%s%s\x1b\\" % (said["state"], fields)).encode())
        os.write(1, ("\x1b[2J\x1b[H" + s["screen"].strip("\n").replace("\n", "\r\n")).encode())
        if label in ("done", "idle", "error") and not how.startswith("bare"):
            held, wide = "half a thought" if how == "draft" else "", size()
            draw(held, "Try something" if how == "hint" else "")
        if how in ("vi", "less", "job", "helper", "bare-vi"):
            child(how.split("-")[-1])
    if held is not None and size() != wide:
        wide = size()
        draw(held)
    if children and how.endswith("job"):
        time.sleep(0.05)
    elif select.select([0], [], [], 0.05)[0]:
        got = os.read(0, 100)
        open(box + ".keys", "a").write("%s:%s\n" % (seen, got.decode()))
        if held is not None:
            if got.startswith(b"\x1b[200~"):
                held += got[6:-6].decode()
                if how == "late-draft":
                    held = "and mine " + held
                draw("[Pasted text #1 +%d lines]" % held.count("\n") if held.count("\n") > 2 else held)
                if how in ("late-vi", "late-less", "late-job"):
                    child(how[5:])
                if how == "late-exit":
                    os.execvp("sh", ["sh"])
                if how == "late-turn":
                    os.write(1, b"\x1b]7501;state=working\x1b\\")
            elif got == b"\r":
                held = held + " more" if how == "complete" else ""
                draw(held)
            elif got not in (b"\x1b[I", b"\x1b[O"):
                held += got.decode()
                draw(held)
            continue
        if label == "claude queue":
            if got == b"3":
                typed = "Type something else"
            elif typed and got.startswith(b"\x1b[200~") and how != "deaf":
                typed = got[6:-6].decode().replace("\n", "\r\n       ")
            else:
                typed = None
                open(box, "w").write("working")
                continue
            text = screens["claude queue typed"]["screen"].strip("\n").replace("\n", "\r\n").replace("use both queues, 1 first", typed)
            os.write(1, ("\x1b[2J\x1b[H" + text).encode())
        elif how.startswith("bare"):
            if got == b"\r" and how == "bare-starts":
                os.write(1, b"\x1b]7501;state=working\x1b\\")
            if got.startswith(b"\x1b[200~") and how == "bare-late-vi":
                child("vi")
            if got.startswith(b"\x1b[200~") and how == "bare-late-turn":
                os.write(1, b"\x1b]7501;state=working\x1b\\")
            if got.startswith(b"\x1b[200~") and how == "bare-late-exit":
                os.execvp("sh", ["sh"])
        elif got in (b"1", b"3", b"4", b"\r"):
            open(box, "w").write("idle")
'''

# dactyl-core, but a prompt opens in the stand-in agent just before a key is pressed
LATE = r'''#!%s
import subprocess, sys, time
def prompt():
    open(%r, "w").write("claude bash#late")
    time.sleep(0.6)
if sys.argv[1] == "interrupt":
    prompt()
p = subprocess.Popen([%r, *sys.argv[1:]], stdin=subprocess.PIPE)
for line in sys.stdin.buffer:
    if b'"terminal.write"' in line or b'"terminal.interrupt"' in line:
        prompt()
    p.stdin.write(line)
    p.stdin.flush()
p.stdin.close()
sys.exit(p.wait())
'''


tmp = Path(tempfile.mkdtemp(prefix="mcp"))
env = {k: v for k, v in os.environ.items() if not k.startswith(("DC_", "HC_", "DACTYL_", "HERDR_", "XDG_"))}
env.update(HOME=str(tmp / "home"), XDG_RUNTIME_DIR=str(tmp / "run"), DC_SESSION="mcptest", SHELL="/bin/sh",
           PATH=f"{tmp}/bin:/usr/bin:/bin")
for folder in ("home/.local/bin", "run", "bin"):
    (tmp / folder).mkdir(parents=True)
(tmp / "run").chmod(0o700)
(tmp / "home/.local/bin/dactyl-core").symlink_to(os.path.realpath(DCORE))
# herdr-core's command, which must stay unused
(tmp / "bin/hc").write_text(f'#!/bin/sh\necho "$@" >> {tmp}/hc.log\nexit 1\n')
(tmp / "bin/hc").chmod(0o755)

for agent in ("claude", "codex", "opencode", "crush"):
    (tmp / "home/.local/bin" / agent).write_text(AGENT)
    (tmp / "home/.local/bin" / agent).chmod(0o755)
(tmp / "bin/dcore").symlink_to(os.path.realpath(DCORE))


def dactyl(*args):
    """(exit status, what it printed)"""
    r = subprocess.run([sys.executable, "-B", CLI, *args], env=env, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr


def person(*args, answer=lambda number: number):
    """dactyl in a terminal of its own, with someone who types what `answer` makes of the number on the screen"""
    pid, fd = pty.fork()
    if not pid:
        os.execve(sys.executable, [sys.executable, "-B", CLI, *args], env)
    said, typed, end = "", False, time.monotonic() + 30
    while time.monotonic() < end:
        if not select.select([fd], [], [], 0.2)[0]:
            continue
        try:
            said += os.read(fd, 65536).decode(errors="replace")
        except OSError:
            break
        number = re.search(r"Type (\d+) to", said)
        if number and not typed:
            typed = True
            os.write(fd, (answer(number[1]) + "\r").encode())
    os.close(fd)
    return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), said


def rpc(method, **params):
    p = subprocess.Popen([DCORE, "connect"], env=env, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
    p.stdin.flush()
    got = json.loads(p.stdout.readline())
    p.kill()
    p.communicate()
    return got.get("result")


def agent(name, program, shows):
    """a stand-in agent in a terminal the size the screens were saved at; returns show(label) and keys()"""
    box = tmp / name
    box.write_text(shows)
    Path(f"{box}.keys").touch()
    made = rpc("terminal.run", argv=[str(tmp / "home/.local/bin" / program), str(box), str(HERE / "screens.json")],
               name=name, cwd=str(tmp), size={"cols": 90, "rows": 34}, no_parent=True)

    def show(label):
        box.write_text(label)
        time.sleep(0.4)
    time.sleep(0.6)
    return made["address"], show, lambda: Path(f"{box}.keys").read_bytes().decode()


# used before there were tokens, so a server without one keeps working
(tmp / "home/.local/state/dactyl").mkdir(parents=True)
(tmp / "home/.local/state/dactyl/bridge-audit.jsonl").write_text('{"ts": 1, "tool": "dactyl_list_terminals", "args": {}, "status": "ok", "error": null}\n')

mcp = Server(env)
try:
    names = {t["name"] for t in mcp.ask("tools/list")["tools"]}
    ok, st = mcp.call("bridge_status")
    check("finds dactyl-core outside PATH", ok and st["command"].endswith("/.local/bin/dactyl-core"), st)
    ok, r = mcp.call("list_machines")
    check("machines", ok, r)
    ok, r = mcp.call("list_templates")
    check("templates", ok, r)

    ok, t = mcp.call("start_terminal", argv=["cat"], name="echoer", cwd=str(tmp))
    check("start", ok, t)
    ok, r = mcp.call("get_terminal", terminal="echoer")
    check("get", ok and "echoer" in json.dumps(r), r)
    ok, r = mcp.call("list_terminals")
    check("list", ok and "echoer" in json.dumps(r), r)
    ok, r = mcp.call("list_terminals", labels={"no": "such"})
    check("list by label", ok and "echoer" not in json.dumps(r), r)
    ok, r = mcp.call("send_text", terminal="echoer", text="--hello there")
    check("send text that starts with dashes", ok, r)
    check("read", until(lambda: "--hello there" in str(mcp.call("read_output", terminal="echoer")[1])))
    ok, r = mcp.call("send_keys", terminal="echoer", keys=["x", "enter"])
    until(lambda: "x" in str(mcp.call("read_output", terminal="echoer")[1]).split())
    screen = str(mcp.call("read_output", terminal="echoer")[1])
    check("keys are pressed once", ok and screen.split().count("x") == 2, screen)
    ok, r = mcp.call("keep_terminal", terminal="echoer", keep=True)
    check("keep on", ok, r)
    ok, r = mcp.call("keep_terminal", terminal="echoer", keep=False)
    check("keep off", ok, r)
    ok, r = mcp.call("interrupt", terminal="echoer")
    check("interrupt", ok, r)

    ok, r = mcp.call("start_terminal", line="echo $((40+2)); exec sleep 60", name="lined")
    check("start a shell line", ok and until(lambda: "42" in str(mcp.call("read_output", terminal="lined")[1])), r)
    ok, r = mcp.call("wait_terminal", terminal="lined", output="never", timeout=1)
    check("wait checks in", ok, r)
    ok, r = mcp.call("kill_terminal", terminal="lined")
    check("kill", ok, r)
    check("remove", until(lambda: mcp.call("remove_terminal", terminal="lined")[0]))

    ok, r = mcp.call("machine_exec", line="echo ran >> count; echo why >&2; exit 3", cwd=str(tmp))
    check("a failing command runs once", (tmp / "count").read_text() == "ran\n", r)
    check("and gives its exit code and output", ok and r["code"] == 3 and r["stderr"] == "why\n", r)
    ok, r = mcp.call("machine_exec", argv=["printf", "%s", "-n"])
    check("exec", ok and r["stdout"] == "-n" and r["code"] == 0, r)
    check("exec on an unknown machine is an error", not mcp.call("machine_exec", argv=["true"], on="nowhere")[0])
    check("exec without a command", not mcp.call("machine_exec")[0])

    path = str(tmp / "new/notes.txt")
    ok, r = mcp.call("write_file", path=path, content="one\ntwo\nthree\n")
    check("write a file", ok and Path(path).read_text() == "one\ntwo\nthree\n", r)
    ok, r = mcp.call("read_file", path=path, offset=2, limit=1)
    check("read part of a file", ok and "two" in json.dumps(r) and "three" not in json.dumps(r), r)
    check("a missing file is an error", not mcp.call("read_file", path=str(tmp / "nope"))[0])
    check("a missing terminal is an error", not mcp.call("get_terminal", terminal="nope")[0])
    ok, r = mcp.call("read_audit", limit=5)
    check("audit", ok and len(r["entries"]) == 5, r)
    log = (tmp / "home/.local/state/dactyl/bridge-audit.jsonl").read_text()
    check("the audit log holds no sent text or file contents", "hello there" not in log and "two" not in log, log)
    check("prompts", mcp.call("prompt_list")[0] and not mcp.call("approve_prompt", prompt_id="1", approve=True)[0])
    check("hc is never run", not (tmp / "hc.log").exists())

    off = tmp / "home/.config/dactyl/bridge.OFF"
    off.parent.mkdir(parents=True, exist_ok=True)
    off.touch()
    check("kill switch", not mcp.call("list_terminals")[0] and mcp.call("bridge_status")[1]["kill_switch"])
    off.unlink()

    apps = tmp / "home/.config/dactyl/apps.json"
    check("a used server without a token keeps full access", json.loads(apps.read_text())["without_token"] == "full", apps.read_text())

    # ---- what each app may do
    def add(name, *flags):
        code, said = dactyl("apps", "add", name, "--json", *flags)
        check(f"add {name}", code == 0, said)
        return Server(dict(env, DACTYL_APP_TOKEN=json.loads(said)["token"])), json.loads(said)["token"]

    ok, base = mcp.call("start_terminal", argv=["cat"], name="desk", cwd=str(tmp / "home"))
    (tmp / "work/sub").mkdir(parents=True)
    ok, base = mcp.call("start_terminal", argv=["cat"], name="job", cwd=str(tmp / "work/sub"))
    reader, token = add("reader")
    check("the token is not on disk", token not in apps.read_text() and stat.S_IMODE(apps.stat().st_mode) == 0o600)
    (tmp / "bin/tells").write_text(f"#!/bin/sh\nenv > {tmp}/told\n")
    (tmp / "bin/tells").chmod(0o755)
    told = Server(dict(env, DACTYL_APP_TOKEN=token, DACTYL_CORE=str(tmp / "bin/tells")))
    told.call("list_terminals")
    told.stop()
    check("the token is not passed on", "PATH=" in (tmp / "told").read_text() and token not in (tmp / "told").read_text())
    check("an app is read only unless told otherwise", reader.call("bridge_status")[1]["access"] == "read")
    check("read: sees terminals", "desk" in json.dumps(reader.call("list_terminals")[1]))
    check("read: reads output", reader.call("read_output", terminal="desk")[0])
    for tool, args in (("send_text", {"terminal": "desk", "text": "typed-by-reader"}), ("send_keys", {"terminal": "desk", "keys": ["z"]}),
                       ("interrupt", {"terminal": "desk"}), ("kill_terminal", {"terminal": "desk"}), ("remove_terminal", {"terminal": "desk"}),
                       ("keep_terminal", {"terminal": "desk"}), ("start_terminal", {"argv": ["true"]}), ("list_templates", {}),
                       ("machine_exec", {"argv": ["touch", str(tmp / "ran")]}), ("read_file", {"path": "/etc/hostname"}),
                       ("write_file", {"path": str(tmp / "ran"), "content": "x"})):
        ok, r = reader.call(tool, **args)
        check(f"read: {tool} is refused", not ok and "needs more" in r["error"], r)
    check("read: nothing happened", not (tmp / "ran").exists() and "typed-by-reader" not in str(mcp.call("read_output", terminal="desk")[1]))
    listed = {t["name"] for t in reader.ask("tools/list")["tools"]}
    check("read: only its tools are listed", "dactyl_read_output" in listed and "dactyl_send_text" not in listed, listed)
    mine = reader.call("read_audit", limit=500)[1]["entries"]
    check("read: sees only its own calls in the log", mine and all(r["app"] == "reader" for r in mine), mine[:2])

    typer, _ = add("typer", "--allow", "type")
    check("type: types", typer.call("send_text", terminal="desk", text="from-typer")[0]
          and until(lambda: "from-typer" in str(reader.call("read_output", terminal="desk")[1])))
    check("type: presses keys", typer.call("send_keys", terminal="desk", keys=["q", "enter"])[0])
    check("type: cannot run or write", not typer.call("machine_exec", argv=["true"])[0] and not typer.call("write_file", path=str(tmp / "ran"), content="x")[0]
          and not typer.call("start_terminal", argv=["true"])[0] and not typer.call("kill_terminal", terminal="desk")[0])

    full, _ = add("Full app", "--allow=full")
    check("full: runs", full.call("machine_exec", argv=["true"])[0] and full.call("read_file", path=str(tmp / "count"))[0])

    near, _ = add("near", "--allow", "type", "--folder", str(tmp / "work"))
    ok, r = near.call("list_terminals")
    check("folder: sees only what is in it", ok and "job" in json.dumps(r) and "desk" not in json.dumps(r), r)
    check("folder: types there", near.call("send_text", terminal="job", text="hi")[0])
    for tool, args in (("read_output", {}), ("get_terminal", {}), ("send_text", {"text": "x"}), ("send_keys", {"keys": ["x"]}), ("wait_terminal", {"timeout": 1}), ("prompt_list", {})):
        ok, r = near.call(tool, terminal="desk", **args)
        check(f"folder: {tool} elsewhere is refused", not ok and "may not use" in r["error"], r)
    check("folder: a longer name is not inside", not near.call("list_machines")[0] and not dactyl("apps", "change", "near", "--folder", str(tmp / "wor"))[0] == 0)
    moved = mcp.call("start_terminal", line=f"cd {tmp}/home && exec cat", name="mover", cwd=str(tmp / "work"))
    time.sleep(0.5)
    check("folder: a program that left it is out of reach", not near.call("read_output", terminal="mover")[0], moved)

    code, said = dactyl("new", "alpha", "--json", "--", "cat")
    alpha = next((t["address"] for t in rpc("terminal.list")["terminals"] if "alpha" in (t.get("labels") or {}).values()), said)
    inside, _ = add("inside", "--session", "alpha")
    ok, r = inside.call("list_terminals")
    check("session: sees only its terminals", ok and [t["address"] for t in r["terminals"]] == [alpha], r)
    check("session: elsewhere is refused", inside.call("read_output", terminal=alpha)[0] and not inside.call("read_output", terminal="desk")[0])
    check("session: a missing one is an error", dactyl("apps", "add", "x", "--session", "nope")[0] == 3)
    check("everything cannot be kept to a folder", dactyl("apps", "add", "x", "--allow", "full", "--folder", str(tmp))[0] == 1)
    check("a wrong level is an error", dactyl("apps", "add", "x", "--allow", "admin")[0] == 1 and '"x"' not in apps.read_text())
    check("a name is used once", dactyl("apps", "add", "READER")[0] == 1)
    check("a name has no control characters", dactyl("apps", "add", "a\x1b[2J")[0] == 1)
    code, said = dactyl("apps", "ls")
    check("the list shows each app", code == 0 and "read and type" in said and "session alpha" in said and str(tmp / "work") in said and token not in said, said)

    code, said = person("apps", "add", "seen")
    path = re.search(r"its token is in (\S+)", said)
    kept = Path(path[1]) if path else tmp / "none"
    line = kept.read_text() if kept.exists() else ""
    check("in a terminal the token goes to a file", code == 0 and re.fullmatch(r"DACTYL_APP_TOKEN=dactyl_\S+\n", line), said)
    check("and is not shown", "dactyl_" not in said and "delete the file" in said, said)
    check("the file and its folder are private", line and stat.S_IMODE(kept.stat().st_mode) == 0o600 and stat.S_IMODE(kept.parent.stat().st_mode) == 0o700)
    seen = Server(dict(env, DACTYL_APP_TOKEN=line.strip().partition("=")[2]))
    check("and the token works", seen.call("list_terminals")[0])
    seen.stop()
    code, said = person("apps", "add", "seen too", "--json")
    check("--json in a terminal names the file", code == 0 and "dactyl_" not in said and "token_file" in said, said)
    code, said = dactyl("apps", "add", "piped")
    check("in a pipe it is printed", code == 0 and re.search(r"^DACTYL_APP_TOKEN=dactyl_\S+$", said, re.M), said)
    check("a refused add leaves no file", person("apps", "add", "seen")[0] == 1 and len(list(kept.parent.iterdir())) == 2)

    for tool, args in (("read_output", {}), ("get_terminal", {}), ("send_text", {"text": "x"}), ("wait_terminal", {"timeout": 1}), ("prompt_list", {})):
        for value in ("", " ", None, 7, ["desk"]):
            for server in (mcp, near):
                ok, r = server.call(tool, terminal=value, **args)
                check(f"{tool} refuses {value!r} as a terminal", not ok and r["error"].startswith("terminal must be"), r)

    # ---- changes reach a server that runs
    check("change", dactyl("apps", "change", "reader", "--allow", "type")[0] == 0 and reader.call("send_keys", terminal="desk", keys=["a"])[0])
    check("change back", dactyl("apps", "change", "reader", "--allow", "read")[0] == 0 and not reader.call("send_keys", terminal="desk", keys=["a"])[0])
    result = []
    held = threading.Thread(target=lambda: result.append((time.monotonic(), typer.call("wait_terminal", terminal="desk", output="never", timeout=20))))
    held.start()
    time.sleep(1)
    gone = time.monotonic()
    check("revoke", dactyl("apps", "revoke", "typer")[0] == 0)
    held.join(15)
    took = time.monotonic() - gone
    check("a call in progress ends when access is revoked", result and not result[0][1][0] and "changed" in result[0][1][1]["error"] or
          result and "took its access away" in str(result[0][1][1]), result)
    check("within two seconds", took < 2, took)
    for tool, args in (("list_terminals", {}), ("read_output", {"terminal": "desk"}), ("send_text", {"terminal": "desk", "text": "x"}), ("read_audit", {}), ("prompt_list", {})):
        ok, r = typer.call(tool, **args)
        check(f"revoked: {tool} is refused", not ok and "took its access away" in r["error"], r)
    check("a revoked app says so in its status", typer.call("bridge_status")[1]["access"] == "none")
    wrong = Server(dict(env, DACTYL_APP_TOKEN="dactyl_wrong"))
    check("a wrong token gets nothing, though no token gets in", not wrong.call("list_terminals")[0] and mcp.call("list_terminals")[0])
    empty = Server(dict(env, DACTYL_APP_TOKEN=""))
    check("an empty token gets nothing", not empty.call("list_terminals")[0])
    rows = [json.loads(x) for x in (tmp / "home/.local/state/dactyl/bridge-audit.jsonl").read_text().splitlines()[1:]]
    check("the log names the app", {"reader", "typer", "Full app", "near", "apps without a token"} <= {r["app"] for r in rows}, {r["app"] for r in rows})
    check("and names a revoked one", rows[-1]["app"] is None and any(r["app"] == "typer" and r["status"] == "refused" and r["tool"] == "dactyl_read_audit" for r in rows))
    check("no token is in the log", "dactyl_wrong" not in json.dumps(rows) and token not in json.dumps(rows))

    apps.chmod(0o666)
    check("a list others can write lets no app in", not reader.call("list_terminals")[0] and not mcp.call("list_terminals")[0])
    apps.chmod(0o600)
    good = apps.read_text()
    apps.write_text(good[:-20])
    check("a damaged list lets no app in", not reader.call("list_terminals")[0] and not mcp.call("list_terminals")[0] and dactyl("apps", "ls")[0] == 1)
    apps.write_text(good)
    check("a good one does again", reader.call("list_terminals")[0])

    # ---- prompts
    for label, want in (("claude bash", "4"), ("claude lines", "4"), ("claude write", "3"), ("claude edit", "3"), ("claude rule in command", "4"),
                        ("claude too tall", None), ("claude question", None), ("claude amending", None), ("codex", None), ("opencode", None), ("crush", None)):
        found = agentprompts.parse(SCREENS[label]["screen"])
        check(f"reads the {label} screen", (found and found[1:3]) == (want and ("1", want)), found)
        check(f"sees that {label} waits", agentprompts.shows_prompt(SCREENS[label]["screen"]))
    bash = SCREENS["claude bash"]["screen"]
    check("shows the whole command", "rm -rf /tmp/x; echo" in agentprompts.parse(SCREENS["claude rule in command"]["screen"])[0])
    for what, screen in (("a value cut short", bash.replace(" touch zero\n\u254c", " (value cannot be shown in full)\n\u254c")),
                         ("options in another order", bash.replace("4. No", "4. Yes").replace("1. Yes", "1. No")),
                         ("another first option", bash.replace("1. Yes", "1. Yes, always")),
                         ("a hidden direction mark", bash.replace("touch zero\n\u254c", "touch \u202ezero\n\u254c")),
                         ("a title it does not know", bash.replace("Bash command", "Web command")),
                         ("text under the prompt", bash + "\nmore")):
        check(f"does not answer {what}", screen != bash and agentprompts.parse(screen) is None)

    for label, options, own in (("claude queue", ["webhooks", "mail", "Type something else"], "3"), ("claude two questions", ["webhooks", "mail", "Type something else"], "3"),
                                ("claude submit answers", ["Submit answers", "Cancel"], None),
                                ("claude plan", ["Yes, and use auto mode", "Yes, manually approve edits", "Tell Claude what to change"], "3")):
        found = agentprompts.parse_question(SCREENS[label]["screen"])
        check(f"reads the {label} screen", found and [o[0] for o in found[1]] == options and found[2:] == (own, False), found)
    for label in ("claude checkboxes", "claude bash", "claude too tall", "claude amending", "codex", "opencode", "crush"):
        check(f"{label} is not a question it answers", agentprompts.parse_question(SCREENS[label]["screen"]) is None)
    check("names a question as the window does", agentprompts.tag(1700000000000, "Which queue?", "caf\u00e9", "mail") == "1700000000000-cd1a2ca3",
          agentprompts.tag(1700000000000, "Which queue?", "caf\u00e9", "mail"))

    for x in json.loads((HERE / "inputs.json").read_text()):
        check(f"what an input holds: {x['label']}", agentprompts.input_of(x["styled"], x.get("app")) == x["holds"], agentprompts.input_of(x["styled"], x.get("app")))
    for short, text, same in (("[Pasted Text: 12 lines]", "a\n" * 11 + "a", True), ("[Pasted Text: 12 lines]", "a\nb", False), ("[Pasted Text: 700 chars]", "y" * 700, True), ("[Pasted Text: 700 chars]", "y" * 699, False)):
        check(f"a long paste as gemini shows it: {short} {same}", agentprompts.holds(short, text) == same)
    cut = agentprompts.CUT
    for short, text, same in (("[paste #1 +12 lines]", "a\n" * 11 + "a", True), ("[paste #1 +12 lines]", "a\nb", False), ("[paste #2 1004 chars]", "\U0001f600" * 502, True),
                              ("[paste #2 1004 chars]", "\t" + "y" * 1000, True), ("[paste #2 1004 chars]", "y" * 1003, False),
                              (cut + "the end", "a long text up to the end", True), (cut + "the end", "a long text", False), (cut, "a long text", False)):
        check(f"a long paste as pi and omp show it: {short!r} {same}", agentprompts.holds(short, text) == same)
    for path, name in (("/x/lib/node_modules/@oh-my-pi/pi-coding-agent/dist/cli.js", "omp"), ("/x/lib/node_modules/@earendil-works/pi-coding-agent/dist/bundle/cli.js", "pi"),
                       ("/x/@oh-my-pi/pi-coding-agent/src/cli.ts", "omp"), ("/x/pi-coding-agent/build.sh", "build.sh"), ("/x/pi-coding-agent/node_modules/vitest/dist/cli.js", "cli.js"), ("/usr/bin/codex", "codex")):
        check(f"{path} is {name}", agentprompts.named(path) == name, agentprompts.named(path))
    tall = SCREENS["claude tall plan"]["screen"]
    check("a plan cut to fit the screen is not one it reads", agentprompts.parse_question(tall) is None)
    plan = SCREENS["claude plan"]["screen"]
    rule = "  " + "\u254c" * 86
    for what, screen in (("without its last rule", rule.join(plan.split(rule)[:2]) + plan.split(rule)[2]), ("with an arrow", plan.replace("cover both with tests", "cover both with tests  \u2193"))):
        check(f"nor one {what}", screen != plan and agentprompts.parse_question(screen) is None)

    who, show, keys = agent("ada", "claude", "claude bash")
    ok, r = reader.call("prompt_list")
    one = (r.get("pending") or [{}])[0]
    check("an app lists and reads a prompt", ok and len(r["pending"]) == 1 and one["can_answer"] and "touch zero" in one["text"], r)
    check("and not how it is answered", "yes" not in one and "no" not in one, one)
    check("an app kept elsewhere does not see it", inside.call("prompt_list")[1]["pending"] == [])
    for server in (mcp, full, reader):
        for yes in (True, False):
            ok, r = server.call("approve_prompt", prompt_id=one.get("id"), approve=yes)
            check("no app can answer", not ok and "only the user" in r["error"], r)
    for tool, args in (("send_keys", {"keys": ["1"]}), ("send_keys", {"keys": ["enter"]}), ("send_text", {"text": "1"}), ("send_text", {"text": "1", "force": True}), ("interrupt", {})):
        for server in (mcp, full):
            ok, r = server.call(tool, terminal="ada", **args)
            check(f"{tool} cannot answer it", not ok and "waits for a person" in r["error"], r)
    check("nothing reached the agent", keys() == "", keys())

    code, said = dactyl("prompts", "ls")
    check("prompts ls", code == 0 and "ada" in said and "yes" in said, said)
    code, said = dactyl("prompts", "show", "ada")
    check("prompts show", code == 0 and "touch zero" in said, said)
    code, said = dactyl("prompts", "approve", "ada")
    check("approving needs a person at a terminal", code == 1 and "only a person" in said and keys() == "", said)
    code, said = person("prompts", "approve", "ada", answer=lambda n: "")
    check("just enter approves nothing", code == 1 and "nothing was sent" in said and keys() == "", said)
    code, said = person("prompts", "approve", "ada", answer=lambda n: "y")
    check("nor does y", code == 1 and keys() == "", said)

    def swap(label):
        def change(number):
            show(label)
            return number
        return change
    code, said = person("prompts", "approve", "ada", answer=swap("claude rule in command"))
    check("a prompt that changed is not approved", code == 1 and "the prompt changed" in said and keys() == "", said)
    code, said = person("prompts", "approve", "ada", answer=swap("claude rule in command#again"))
    check("the same words asked again without a pause are the same prompt", code == 0, said)
    show("claude bash")
    before = keys()

    def twice(number):
        show("working")
        show("claude bash#2")
        return number
    code, said = person("prompts", "approve", "ada", answer=twice)
    check("nor is the same question asked a second time", code == 1 and "the prompt changed" in said and keys() == before, said)
    code, said = person("prompts", "approve", "ada", answer=swap("idle"))
    check("nor one that is gone", code == 1 and keys() == before, said)
    show("claude bash#3")
    code, said = person("prompts", "approve", "ada")
    check("a person approves", code == 0 and "approved" in said and keys()[len(before):] == "claude bash#3:1\n", (said, keys()))
    for label, key in (("claude bash#4", "4"), ("claude edit", "3")):
        show(label)
        before = keys()
        code, said = person("prompts", "deny", "ada")
        check("a person denies", code == 0 and keys()[len(before):] == f"{label}:{key}\n", (said, keys()))
    check("a program that does not wait has no prompt", person("prompts", "approve", "ada")[0] == 3)
    for label in ("claude too tall", "claude checkboxes", "claude amending"):
        show(label)
        before = keys()
        code, said = person("prompts", "approve", "ada")
        check(f"{label}: only its pane", code == 1 and "in its pane" in said and keys() == before, said)
        check(f"{label}: no option to pick", dactyl("prompts", "pick", "ada", "1")[0] == 1 and keys() == before)

    # ---- picking an option, and text
    def prompt(name="ada"):
        found = [p for p in json.loads(dactyl("prompts", "list", "--all", "--json")[1])["prompts"] if p["name"] == name]
        return found[0] if found else {}

    def sent(code_said, before, want, name):
        check(name, code_said[0] == 0 and until(lambda: keys()[len(before):] == want), (code_said, keys()[len(before):]))

    def refused(code_said, before, why, name):
        time.sleep(0.2)
        check(name, code_said[0] != 0 and why in code_said[1] and keys() == before, (code_said, keys()[len(before):]))

    show("claude queue#1")
    one = prompt()
    check("a question lists its options", one["can_answer"] and one["can_reply"] and one["options"] == ["webhooks: Shares the existing workers", "mail: Slower, but isolated", "Type something else"], one)
    check("and not how it is answered", not {"yes", "no", "own"} & set(one), one)
    before = keys()
    sent(dactyl("prompts", "pick", "ada", "2", "--id", one["id"]), before, "claude queue#1:2\n", "a script picks an answer to a question")
    show("claude queue#2")
    before = keys()
    refused(dactyl("prompts", "pick", "ada", "1", "--id", one["id"]), before, "the prompt changed", "the same question asked again is not the one it read")
    refused(dactyl("prompts", "pick", "ada", "3"), before, "takes text", "the option that takes text is not picked")
    for number in ("0", "4", "x"):
        refused(dactyl("prompts", "pick", "ada", number), before, "from 1 to 3", f"there is no option {number}")
    refused(person("prompts", "approve", "ada"), before, "no plain yes or no", "a question is not approved")
    sent(dactyl("prompts", "reply", "ada", "both, 1 first\nmail second"), before,
         "claude queue#2:3\nclaude queue#2:\x1b[200~both, 1 first\nmail second\x1b[201~\nclaude queue#2:\r\n", "text answers a question")
    show("claude queue#deaf")
    before = keys()
    code, said = dactyl("prompts", "reply", "ada", "both")
    check("no enter when the text does not show up", code == 1 and "does not show that text alone" in said and "\r" not in keys()[len(before):], (said, keys()[len(before):]))
    show("claude queue#3")
    before = keys()
    refused(dactyl("prompts", "reply", "ada", "both", "--id", one["id"]), before, "moved on", "text for an earlier question is not sent")

    for label in ("claude bash#5", "claude submit answers", "claude checkboxes", "claude too tall"):
        show(label)
        before = keys()
        refused(dactyl("prompts", "reply", "ada", "yes"), before, "could answer the prompt", f"{label}: no text")
    show("claude bash#6")
    before = keys()
    refused(dactyl("prompts", "pick", "ada", "1"), before, "only a person", "a script does not pick for a permission prompt")
    refused(person("prompts", "pick", "ada", "1", answer=swap("claude rule in command")), before, "the prompt changed", "a pick does not reach another prompt")
    show("claude bash#7")
    before = keys()
    sent(person("prompts", "pick", "ada", "3"), before, "claude bash#7:3\n", "a person picks any of its options")
    show("claude plan")
    before = keys()
    refused(dactyl("prompts", "pick", "ada", "1"), before, "only a person", "nor for a plan")

    show("working#5")
    before = keys()
    refused(dactyl("prompts", "reply", "ada", "next"), before, "the agent is working", "an agent at work gets no text")
    for state in ("done", "idle", "error"):
        show(f"{state}#1")
        before = keys()
        one = prompt()
        check(f"{state}: listed with --all", one.get("can_reply") and one["state"] == state, one)
        got = dactyl("prompts", "reply", "ada", "--id", one["id"], "--", "-n next")
        sent(got, before, f"{state}#1:\x1b[200~-n next\x1b[201~\n{state}#1:\r\n", f"{state}: text and enter")
        show("working")
    check("one at work is not listed", prompt() == {})
    show("done#2")
    old = prompt()["id"]
    show("working")
    show("done#3")
    before = keys()
    refused(dactyl("prompts", "reply", "ada", "next", "--id", old), before, "moved on", "text for an earlier turn is not sent")
    for text, why in (("", "no text"), (" \n", "no text"), ("a\x1b[201~b", "control characters"), ("a\rb", "control characters"), ("a\x9bb", "control characters")):
        refused(dactyl("prompts", "reply", "ada", text), before, why, f"{text!r} is not sent")
    show("done#plain")
    before = keys()
    refused(dactyl("prompts", "reply", "ada", "one\ntwo"), before, "does not take pasted text", "lines are not sent where each would be entered")

    show("done#hint")
    before = keys()
    sent(dactyl("prompts", "reply", "ada", "next"), before, "done#hint:\x1b[200~next\x1b[201~\ndone#hint:\r\n", "a hint in an empty input is not a draft")
    show("done#helper")
    before = keys()
    sent(dactyl("prompts", "reply", "ada", "next"), before, "done#helper:\x1b[200~next\x1b[201~\ndone#helper:\r\n", "nor is a helper of the agent another program")
    show("done#long")
    before = keys()
    sent(dactyl("prompts", "reply", "ada", "a\nb\nc\nd"), before, "done#long:\x1b[200~a\nb\nc\nd\x1b[201~\ndone#long:\r\n", "a long text that shows as a number of lines is sent")
    show("done#draft")
    before = keys()
    refused(dactyl("prompts", "reply", "ada", "next"), before, "unsent text in its input", "nothing is typed after someone's draft")
    # someone types in the pane and leaves it there
    show("done#4")
    pid, fd = pty.fork()
    if not pid:
        os.execve(DCORE, [DCORE, "attach", "ada"], env)
    time.sleep(1)
    os.write(fd, b"half a line")
    time.sleep(1)
    code, said = dactyl("prompts", "reply", "ada", "next")
    check("text someone typed in the pane is a draft", code == 1 and "unsent text in its input" in said and "next" not in keys()[len(before):], (said, keys()[len(before):]))
    os.close(fd)
    os.kill(pid, 15)
    os.waitpid(pid, 0)
    show("done#complete")
    before = keys()
    code, said = dactyl("prompts", "reply", "ada", "next")
    check("enter that leaves text in the input is not called sent", code == 1 and "still has text" in said, (said, keys()[len(before):]))
    show("done#bare")
    before = keys()
    refused(dactyl("prompts", "reply", "ada", "next"), before, "could not be read", "nor where no input is found")
    anyway = ("prompts", "reply", "ada", "next", "--unread-input")
    show("done#bare-starts")
    before = keys()
    refused(dactyl("prompts", "reply", "ada", "next"), before, "could not be read", "it is refused until someone says so")
    sent(dactyl(*anyway), before, "done#bare-starts:\x1b[200~next\x1b[201~\ndone#bare-starts:\r\n", "--unread-input sends where no input is found")
    show("done#bare")
    before = keys()
    code, said = dactyl(*anyway)
    check("without a change of state it is not called sent", code == 1 and "could not be confirmed" in said and keys()[len(before):] == "done#bare:\x1b[200~next\x1b[201~\ndone#bare:\r\n", (said, keys()[len(before):]))
    show("done#bare-vi")
    before = keys()
    refused(dactyl(*anyway), before, "another program runs", "--unread-input does not send to another program")
    show("working#bare")
    before = keys()
    refused(dactyl(*anyway), before, "is working", "nor to an agent at work")
    show("done#bare-2")
    before = keys()
    refused(dactyl(*anyway, "--id", "1-00000000"), before, "moved on", "nor to another turn")
    show("done#draft")
    before = keys()
    refused(dactyl(*anyway), before, "unsent text in its input", "nor after a draft that is seen")
    for how, why in (("late-vi", "another program runs"), ("late-turn", "moved on")):
        show(f"done#bare-{how}")
        before = keys()
        code, said = dactyl(*anyway)
        time.sleep(0.2)
        check(f"--unread-input, {how} after the text: no enter", code == 1 and "typed in its pane but was not sent" in said and why in said and keys()[len(before):] == f"done#bare-{how}:\x1b[200~next\x1b[201~\n", (said, keys()[len(before):]))
    for how in ("vi", "less", "job"):
        show(f"done#{how}")
        before = keys()
        refused(dactyl("prompts", "reply", "ada", "next"), before, "another program runs", f"nor while the agent runs one like {how}")
    for how, why in (("late-draft", "does not show that text alone"), ("late-vi", "another program runs"), ("late-less", "another program runs"), ("late-job", "another program runs"),
                     ("late-turn", "moved on"), ("late-exit", "another program runs")):
        show(f"done#{how}")
        before = keys()
        code, said = dactyl("prompts", "reply", "ada", "next")
        time.sleep(0.2)
        check(f"{how} after the text: no enter", code == 1 and "typed in its pane but was not sent" in said and why in said
              and keys()[len(before):] == f"done#{how}:\x1b[200~next\x1b[201~\n", (said, keys()[len(before):]))

    _, show2, _ = agent("eve", "claude", "done")
    show2("leave")
    code, said = dactyl("prompts", "reply", "eve", "next")
    check("another program in the pane gets no text", code == 1 and "nothing was sent" in said
          and "next" not in rpc("terminal.read", terminal="eve", lines=0, unwrap=False)["text"], said)
    _, _, keys = agent("gus", "claude", "done#bare-late-exit")
    code, said = dactyl("prompts", "reply", "gus", "next", "--unread-input")
    time.sleep(0.2)
    check("--unread-input, an exit after the text: no enter", code == 1 and "typed in its pane but was not sent" in said and "another program runs" in said and "\r" not in keys(), (said, keys()))

    # the text goes in on standard input, and no command that a send starts has it as an argument
    who, show, keys = agent("fay", "claude", "done")
    (tmp / "bin/args").write_text(f'#!/bin/sh\necho "$0 $@" >> {tmp}/args.log\nexec {tmp}/home/.local/bin/dactyl-core "$@"\n')
    (tmp / "bin/args").chmod(0o755)
    (tmp / "bin/ps").write_text(f'#!/bin/sh\necho "$0 $@" >> {tmp}/args.log\nexec /usr/bin/ps "$@"\n')
    (tmp / "bin/ps").chmod(0o755)
    for given in (["-"], []):
        show("done#stdin")
        before = keys()
        r = subprocess.run([sys.executable, "-B", CLI, "prompts", "reply", "fay", *given], env=dict(env, REX_DCORE=str(tmp / "bin/args")),
                           input="hush now\n", capture_output=True, text=True, timeout=30)
        sent((r.returncode, r.stdout + r.stderr), before, "done#stdin:\x1b[200~hush now\x1b[201~\ndone#stdin:\r\n", f"text on standard input is sent {given}")
        show("working")
    log = (tmp / "args.log").read_text()
    check("the text is no command's argument", "args connect" in log and "ps -A" in log and "hush" not in log, log)
    (tmp / "bin/ps").unlink()

    rpc("terminal.kill", terminal="eve")
    code, said = dactyl("prompts", "reply", "eve", "next")
    check("nor does a pane that is gone", code != 0, said)
    code, said = dactyl("prompts", "reply", "desk", "next")
    check("nor a program that says nothing of its state", code == 1 and "does not report" in said, said)

    # agents that do not say they wait
    for program in ("codex", "opencode", "crush"):
        _, show, keys = agent(program + "-a", program, program)
        ok, r = reader.call("prompt_list", terminal=program + "-a")
        check(f"{program}: seen from its screen", ok and len(r["pending"]) == 1 and not r["pending"][0]["can_answer"], r)
        check(f"{program}: no app can answer", not mcp.call("send_text", terminal=program + "-a", text="x")[0]
              and not mcp.call("send_keys", terminal=program + "-a", keys=["enter"])[0] and keys() == "", keys())
        check(f"{program}: only its pane", "in its pane" in person("prompts", "approve", program + "-a")[1])

    # a prompt that opens while an app types
    _, show, keys = agent("bea", "claude", "working")
    threading.Timer(0.1, show, ["claude bash"]).start()
    ok, r = mcp.call("send_keys", terminal="bea", keys=["z"] * 20 + ["1"])
    check("keys stop when a prompt opens", not ok and "claude bash:" not in keys(), (r, keys()))
    show("working#2")
    ok, r = mcp.call("send_text", terminal="bea", text="next")
    check("text goes to a working agent", ok and until(lambda: keys().count("working#2:") == 2 and "next" in keys()), (r, keys()))

    # a wrapper that writes down each command the server runs
    (tmp / "bin/notes").write_text(f'#!/bin/sh\necho "$@" >> {tmp}/ran-with\nexec {tmp}/home/.local/bin/dactyl-core "$@"\n')
    (tmp / "bin/notes").chmod(0o755)
    noted = Server(dict(env, DACTYL_CORE=str(tmp / "bin/notes")))
    ok, r = noted.call("send_text", terminal="desk", text="--sent $HOME")
    check("text goes to a program that is not working", ok and "turn" in r
          and until(lambda: "--sent $HOME" in str(mcp.call("read_output", terminal="desk")[1])), r)
    show("idle")
    ok, r = noted.call("send_text", terminal="bea", text="and-wait", wait=True, timeout=1)
    check("a send can wait", ok and "wait" in r and until(lambda: "and-wait" in keys()), (r, keys()[-200:]))
    ran = (tmp / "ran-with").read_text()
    check("sent text is not a command's argument", "connect" in ran and "--sent" not in ran and "and-wait" not in ran, ran)

    def private(tool, **args):
        """calls a tool; its text must not be an argument of any command the server ran"""
        (tmp / "ran-with").write_text("")
        got = noted.call(tool, **args)
        ran = (tmp / "ran-with").read_text()
        check(f"{tool}: the caller's text is not a command's argument", ran and "hush" not in ran, ran)
        return got

    ok, r = private("machine_exec", line="echo hush-line; cat; pwd; exit 4", cwd=str(tmp / "work"))
    check("exec runs a line", ok and r["code"] == 4 and r["stdout"] == f"hush-line\n{tmp}/work\n", r)
    ok, r = private("machine_exec", argv=["printf", "%s|", "--hush", "a b"])
    check("exec runs a program", ok and r["code"] == 0 and r["stdout"] == "--hush|a b|", r)
    ok, r = private("machine_exec", argv=["echo hush | tr h H"])
    check("one string with spaces is a line", ok and r["stdout"] == "HusH\n", r)
    ok, r = private("machine_exec", argv=["sleep", "9", "hush"], timeout=1)
    check("exec stops at its timeout", ok and r["code"] != 0, r)
    ok, r = private("machine_exec", argv=["hush-no-such-program"])
    check("exec of a missing program is an error", not ok and r["error"], r)
    ok, r = private("start_terminal", line="echo hush-$((40+3)); exec cat", name="hush-one", cwd=str(tmp / "work"))
    check("start runs a line", ok and r["state"] == "live" and r["name"] == "hush-one" and r["cwd"] == str(tmp / "work")
          and until(lambda: "hush-43" in str(mcp.call("read_output", terminal="hush-one")[1])), r)
    listed = json.loads(subprocess.run([DCORE, "ls", "--json"], env=env, capture_output=True, text=True).stdout)
    ok, r = noted.call("list_terminals")
    check("the list is what dactyl-core's own command prints", ok and r == listed, (r, listed))
    ok, r = private("start_terminal", argv=["sh", "-c", "echo hush-out; exit 5"], bg=False)
    check("start can wait", ok and r["wait"]["exit_code"] == 5 and "hush-out" in r["output"], r)
    check("a name in use is an error", not private("start_terminal", argv=["cat"], name="hush-one")[0])
    made = rpc("terminal.run", argv=["cat"], labels={"hush": "k=v"}, no_parent=True)["address"]
    ok, r = private("list_terminals", labels={"hush": "k=v"})
    check("list by label finds it", ok and [t["address"] for t in r["terminals"]] == [made], r)

    result = []
    waiter = threading.Thread(target=lambda: result.append(private("wait_terminal", terminal="hush-one", output="hush-now", timeout=20)))
    waiter.start()
    time.sleep(1)
    mcp.call("send_text", terminal="hush-one", text="hush-now")
    waiter.join(25)
    check("wait ends at the text", result and result[0][0] and result[0][1]["reason"] == "output", result)
    ok, r = private("wait_terminal", terminal="hush-one", output="hush-never", timeout=1)
    check("wait checks in without it", ok and r["reason"] == "timeout" and not r["ended"], r)
    ok, r = private("write_file", path=str(tmp / "hush/file"), content="one\nhush\u00e9\n")
    check("write", ok and (tmp / "hush/file").read_text() == "one\nhush\u00e9\n", r)
    ok, r = private("read_file", path=str(tmp / "hush/file"), offset=2)
    check("read", ok and r["text"] == "hush\u00e9\n", r)

    result = []
    running = threading.Thread(target=lambda: result.append(noted.call("machine_exec", line=f"touch {tmp}/early; sleep 3; touch {tmp}/late")))
    running.start()
    check("a program runs", until(lambda: (tmp / "early").exists()))
    off.touch()
    running.join(10)
    off.unlink()
    time.sleep(3)
    check("the kill switch ends a program in progress", result and not result[0][0] and not (tmp / "late").exists(), result)

    # interrupt
    ok, r = noted.call("interrupt", terminal="bea")
    check("interrupt presses esc on a program that reports", ok and r == {"outcome": "stopped", "key": "esc"} and keys().endswith("\x1b\n"), (r, keys()[-200:]))
    show("working#3")
    before = keys()
    ok, r = noted.call("interrupt", terminal="bea")
    check("a program that goes on is still working", ok and r == {"outcome": "still_working", "key": "esc"} and keys()[len(before):] == "working#3:\x1b\n", (r, keys()[len(before):]))
    mcp.call("start_terminal", name="noisy", line="printf '\\033]7501;state=working\\033\\\\'; stty raw -echo; (while :; do echo x; sleep 0.1; done) & "
             "dd bs=1 count=1 >/dev/null 2>&1")
    ok, r = mcp.call("interrupt", terminal="noisy")
    check("interrupt reaches a program that just started and draws", ok and r == {"outcome": "exited", "key": "esc"}, r)
    (tmp / "bin/late").write_text(LATE % (sys.executable, str(tmp / "bea"), os.path.realpath(DCORE)))
    (tmp / "bin/late").chmod(0o755)
    late = Server(dict(env, DACTYL_CORE=str(tmp / "bin/late")))
    before = keys()
    ok, r = late.call("interrupt", terminal="bea")
    late.stop()
    check("interrupt presses nothing on a prompt that opens after it looked", not ok and "waits for a person" in r["error"] and keys() == before, (r, keys()[len(before):]))
    show("idle")

    ok, r = noted.call("send_text", terminal="desk", text="\ud800")
    check("text that cannot be sent is an error", not ok, r)
    check("and the server goes on", noted.call("list_terminals")[0])
    noted.stop()

    # the question `dactyl` asks is closed to apps as well
    show("claude bash#5")
    before = keys()
    mcp.call("start_terminal", argv=[sys.executable, "-B", CLI, "prompts", "approve", "bea"], name="asker")
    check("asks inside a terminal too", until(lambda: "Type " in str(mcp.call("read_output", terminal="asker")[1])))
    number = re.search(r"Type (\d+)", str(mcp.call("read_output", terminal="asker")[1]))
    ok, r = mcp.call("send_text", terminal="asker", text=number[1] if number else "")
    check("an app cannot type the number", not ok and "waits for a person" in r["error"] and keys() == before, r)

    # ---- without a token
    check("read only without a token", dactyl("apps", "change", "--without-token", "--allow", "read")[0] == 0 and mcp.call("list_terminals")[0] and not mcp.call("machine_exec", argv=["true"])[0])
    check("nothing without a token", dactyl("apps", "revoke", "--without-token")[0] == 0 and not mcp.call("list_terminals")[0] and reader.call("list_terminals")[0])
    check("and back", dactyl("apps", "change", "--without-token", "--allow", "full")[0] == 0 and mcp.call("machine_exec", argv=["true"])[0])
    fresh = Server(dict(env, HOME=str(tmp / "new-home"), DACTYL_CORE=DCORE))
    ok, r = fresh.call("list_terminals")
    check("a new server without a token gets nothing", not ok and "dactyl apps add" in r["error"], r)
    fresh.stop()
    fresh = Server(dict(env, HOME=str(tmp / "new-home"), DACTYL_CORE=DCORE))
    check("also after it wrote its log", not fresh.call("list_terminals")[0] and (tmp / "new-home/.local/state/dactyl/bridge-audit.jsonl").exists())
    fresh.stop()
    (tmp / "new-home/.config/dactyl/apps.json").unlink()
    fresh = Server(dict(env, HOME=str(tmp / "new-home"), DACTYL_CORE=DCORE))
    check("nor when the list is deleted", not fresh.call("list_terminals")[0])
    for server in (reader, typer, full, near, inside, wrong, empty, fresh):
        server.stop()

    other = Server(dict(env, DACTYL_CORE="hc"))
    other.call("list_terminals")
    other.stop()
    check("DACTYL_CORE picks another", (tmp / "hc.log").exists() and "connect" in (tmp / "hc.log").read_text())
    check("every tool is listed", len(names) == 20, sorted(names))
finally:
    mcp.stop()
    subprocess.run([DCORE, "server", "stop"], env=env, capture_output=True, timeout=20)
    shutil.rmtree(tmp, ignore_errors=True)

print(f"passed: {passed}, failed: {failed}")
sys.exit(bool(failed))
