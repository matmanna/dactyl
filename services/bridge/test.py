#!/usr/bin/env python3
"""runs every dactyl-mcp tool against a throwaway dactyl-core: its own home, runtime folder and session name

  test.py        DCORE=path picks the core
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DCORE = os.environ.get("DCORE") or shutil.which("dactyl-core") or shutil.which("dcore")
if not DCORE:
    sys.exit("needs dactyl-core on PATH, or DCORE=path")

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
