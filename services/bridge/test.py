#!/usr/bin/env python3
"""runs every dactyl-mcp tool and `dactyl apps` against a throwaway dactyl-core: its own home,
runtime folder and session name

  test.py        DCORE=path picks the core
"""
import json
import os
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

(tmp / "bin/dcore").symlink_to(os.path.realpath(DCORE))


def dactyl(*args):
    """(exit status, what it printed)"""
    r = subprocess.run([sys.executable, "-B", CLI, *args], env=env, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr


def rpc(method, **params):
    p = subprocess.Popen([DCORE, "connect"], env=env, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
    p.stdin.flush()
    got = json.loads(p.stdout.readline())
    p.kill()
    p.communicate()
    return got.get("result")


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
    for tool, args in (("read_output", {}), ("get_terminal", {}), ("send_text", {"text": "x"}), ("send_keys", {"keys": ["x"]}), ("wait_terminal", {"timeout": 1})):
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
    for tool, args in (("list_terminals", {}), ("read_output", {"terminal": "desk"}), ("send_text", {"terminal": "desk", "text": "x"}), ("read_audit", {})):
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
    check("DACTYL_CORE picks another", (tmp / "hc.log").exists() and "ls" in (tmp / "hc.log").read_text())
    check("every tool is listed", len(names) == 20, sorted(names))
finally:
    mcp.stop()
    subprocess.run([DCORE, "server", "stop"], env=env, capture_output=True, timeout=20)
    shutil.rmtree(tmp, ignore_errors=True)

print(f"passed: {passed}, failed: {failed}")
sys.exit(bool(failed))
