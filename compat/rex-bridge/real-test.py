#!/usr/bin/env -S python3 -I
"""the window bridge against a real Rex server over real ssh, both thrown away

  real-test.py [port]     REX=path for the rex program, skipped when it is absent

the server runs in the phone-test sandbox and the core lives in a scratch HOME
"""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
KIT = HERE.parents[1] / "tools/phone-test/phone-test"
CLIENT = HERE / "dactyl-rex"
REX = os.environ.get("REX") or os.path.expanduser("~/.local/opt/rex/1.0.1/rex")
CORE = shutil.which("dactyl-core") or shutil.which("dcore")
PORT = sys.argv[1] if len(sys.argv) > 1 else "22874"
SERVER = f"ssh://guest@127.0.0.1:{PORT}"

passed, failed = 0, []


def check(name, ok, detail=""):
    global passed
    if ok:
        passed += 1
    else:
        failed.append(name)
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok or not detail else f": {str(detail)[-600:]}"), flush=True)


def until(test, seconds=20):
    end = time.monotonic() + seconds
    while True:
        try:
            got = test()
        except (OSError, KeyError, IndexError, StopIteration, ValueError):
            got = None
        if got or time.monotonic() > end:
            return got
        time.sleep(0.25)


def kit(*argv, env=None):
    return subprocess.run([str(KIT), *argv], capture_output=True, text=True, timeout=180, env=env)


if not os.access(REX, os.X_OK) or not CORE:
    print("skipped: needs the rex program (REX=path) and dactyl-core")
    sys.exit(77)
if kit("status").stdout.strip() != "down":
    print("skipped: phone-test is already up; run phone-test down first")
    sys.exit(77)

(Path.home() / ".cache").mkdir(exist_ok=True)
scratch = Path(tempfile.mkdtemp(prefix="rl", dir=Path.home() / ".cache"))
key = scratch / "key"
subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "check", "-f", str(key)], check=True)
options = f"-F /dev/null -i {key} -o IdentitiesOnly=yes -o IdentityAgent=none -o BatchMode=yes " \
          f"-o UserKnownHostsFile={scratch}/kh -o StrictHostKeyChecking=accept-new"
for folder in ("bin", "slot/bin", "home", "run"):
    (scratch / folder).mkdir(parents=True)
(scratch / "run").chmod(0o700)
(scratch / "bin/ssh").write_text(f'#!/bin/sh\nexec /usr/bin/ssh {options} "$@"\n')
(scratch / "bin/ssh").chmod(0o755)
shutil.copy(REX, scratch / "slot/bin/rex")
(scratch / "slot/start").write_text(
    "#!/bin/sh\ncd \"$HOME/lantern-api\"\nrex server start\n"
    "rex new work --shell=none --keep-open -- /usr/bin/bash\n")
(scratch / "slot/start").chmod(0o755)

# nothing of the caller's core, window or rex reaches the programs started here
env = {k: v for k, v in os.environ.items()
       if not k.startswith(("DC_", "HC_", "DACTYL_", "HERDR_", "REX_", "XDG_"))}
env.update(HOME=str(scratch / "home"), XDG_RUNTIME_DIR=str(scratch / "run"), DC_SESSION="rexreal",
           XDG_STATE_HOME=str(scratch / "home/state"), XDG_CONFIG_HOME=str(scratch / "home/config"),
           XDG_DATA_HOME=str(scratch / "home/data"), SHELL="/bin/bash", DACTYL_CORE=CORE,
           PATH=f"{scratch}/bin:{os.environ['PATH']}", PYTHONDONTWRITEBYTECODE="1")
os.environ["PATH"] = env["PATH"]
state = str(scratch / "state")


def core(*argv):
    return subprocess.run([CORE, *argv], env=env, capture_output=True, text=True, timeout=60)


def call(method, params=None):
    line = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}) + "\n"
    got = subprocess.run([CORE, "connect"], env=env, input=line, capture_output=True, text=True, timeout=30)
    return json.loads(got.stdout.split("\n")[0])["result"]


def rex(*argv):
    return subprocess.run([sys.executable, "-B", str(CLIENT), *argv, "--state", state], env=env,
                          capture_output=True, text=True, timeout=60)


def servers():
    return json.loads(rex("status", "--json").stdout)


def spaces():
    return (call("doc.get", {"name": "herdr-app"}).get("value") or {}).get("spaces") or []


def terminals():
    return {t["address"]: t for t in call("terminal.list", {"all": True}).get("terminals") or []}


def live():
    return {a: t for a, t in terminals().items() if t.get("state") == "live"}


def panes_of(node):
    if node.get("content"):
        return [node["content"].get("terminal")]
    return [a for child in node.get("children") or [] for a in panes_of(child)]


def screen(address):
    return core("read", address, "--lines", "5000").stdout


def ssh_pids():
    found = []
    for proc in Path("/proc").iterdir():
        try:
            argv = (proc / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if proc.name.isdigit() and argv[0].endswith(b"ssh") and f"UserKnownHostsFile={scratch}/kh".encode() in argv:
            found.append(int(proc.name))
    return found


def remote(command):
    return subprocess.run([str(scratch / "bin/ssh"), "-p", PORT, "guest@127.0.0.1", command], env=env,
                          capture_output=True, text=True, timeout=30)


try:
    got = kit("up", f"{key}.pub", "--port", PORT, "--minutes", "15", "--bridge", str(scratch / "slot"))
    if got.returncode:
        sys.exit(f"real-test: up failed: {got.stderr}")
    core("server", "start")

    loader = importlib.machinery.SourceFileLoader("dactyl_rex", str(CLIENT))
    client = importlib.util.module_from_spec(importlib.util.spec_from_loader("dactyl_rex", loader))
    loader.exec_module(client)

    print("# failures that a person has to fix")
    for name, argv, words in (
            ("no such host", ["connect", "nohost.invalid"], "No host named nohost.invalid"),
            ("nothing listening", ["connect", "ssh://guest@127.0.0.1:9"], "Cannot reach 127.0.0.1"),
            ("login refused", ["connect", f"ssh://nobody@127.0.0.1:{PORT}"], "Cannot log in"),
            ("no rex", ["connect", SERVER, "--rex", "/nonexistent/rex"], "rex was not found")):
        ident = rex(*argv).stdout.strip()
        got = until(lambda: next(s for s in servers() if s["id"] == ident and s["state"] == "failed"), 30)
        check(name, got and words in got["reason"], got or servers())
        rex("forget", ident)
    got = subprocess.run([sys.executable, "-B", str(CLIENT), "connect", "--state", state, "--", "-oProxyCommand=id"], env=env,
                         capture_output=True, text=True, timeout=60)
    check("an option is not a host", got.returncode != 0 and "not an ssh host" in got.stderr, got)
    check("nothing is remembered of them", servers() == [], servers())

    print("# connect")
    ident = rex("connect", SERVER).stdout.strip()
    check("connected", until(lambda: servers()[0]["state"] == "connected", 30), servers())
    work = until(lambda: next(s for s in spaces() if s["name"] == "work"))
    check("the session is a space", work and len(work["tabs"]) == 1, spaces())
    first = panes_of(work["tabs"][0]["root"])[0]
    got = until(lambda: (live()[first].get("foreground") or {}).get("name") == "bash" and live()[first])
    check("the pane is named after the remote program", got, live().get(first))
    check("and is in the remote folder", until(lambda: live()[first]["foreground"]["cwd"] == "/home/guest/lantern-api"),
          live()[first].get("foreground"))
    rex("connect", SERVER)
    time.sleep(3)
    check("connecting twice adds nothing", len(live()) == 1 and len(spaces()) == 1, (live(), spaces()))

    print("# changes on the server")
    ctl = client.Control(SERVER, "rex")
    view = client.survey(ctl)[0]
    sid, window = view["session_id"], view["windows"][0]
    block = window["layers"][0]["blocks"][0]["block_id"]
    spec = {"block": {"flavor": client.SHELL_FLAVOR, "options": {"cwd": "/home/guest/teapot-web"}}}
    second = ctl.call("session.new_split", {"session_id": sid, "anchor_id": block, "direction": "horizontal",
                                            "side": "after", "ratio": 0.7, "layout": spec, "focus": True})["block_ids"][0]
    ctl.call("session.set_window_label", {"session_id": sid, "window_id": window["window_id"], "label": "api"})
    ctl.call("session.new_window", {"session_id": sid, "window_label": "logs", "layout": spec})
    tabs = until(lambda: (lambda t: len(t) == 2 and t[0]["name"] == "api" and len(panes_of(t[0]["root"])) == 2 and t)(spaces()[0]["tabs"]))
    check("splits and windows appear", tabs, spaces())
    weights = [c["size"]["weight"] for c in tabs[0]["root"]["children"]]
    check("with the same ratio", abs(weights[0] - 0.7) < 0.02, weights)
    check("tabs carry the window labels", [t["name"] for t in tabs] == ["api", "logs"], tabs)
    other = panes_of(tabs[0]["root"])[1]

    print("# tabs moved here")
    cli = [sys.executable, "-B", str(HERE.parent / "rex-cli/rex")]
    got = subprocess.run([*cli, "window", "move", "-s", "work", "2", "--index", "1"], env=env, capture_output=True, text=True, timeout=60)
    check("the server moves the window too", until(lambda: [w.get("label") for w in client.survey(ctl)[0]["windows"]] == ["logs", "api"], 10),
          (got, client.survey(ctl)[0]["windows"]))
    time.sleep(2)
    check("and the tabs stay where they were put", [t["name"] for t in spaces()[0]["tabs"]] == ["logs", "api"], spaces())

    print("# agent status")
    ctl.call("com.superlogical.terminal.write", {"session_id": sid, "block_id": second,
                                                 "args": {"data": "bash /opt/kit/agents/permission.sh\r"}})
    got = until(lambda: (terminals()[other].get("status") or {}).get("state") == "blocked" and terminals()[other], 40)
    check("a permission request reaches the pane", got, terminals().get(other))
    check("with its words", got and "rm -rf build" in json.dumps(got), got)
    check("and the other pane has none", not terminals()[first].get("status"), terminals()[first].get("status"))

    print("# dropped connection")
    ctl.ws.close()
    before = sorted(live())
    core("send", first, "echo before-$((40+2))")
    until(lambda: "before-42" in screen(first))
    for pid in ssh_pids():
        os.kill(pid, signal.SIGKILL)
    got = until(lambda: "Lost the connection" in screen(first) and screen(first), 10)
    check("the pane keeps its screen and says so", got and "before-42" in got, screen(first))
    check("connected again", until(lambda: servers()[0]["state"] == "connected" and "Lost the connection" not in screen(first), 30),
          (servers(), screen(first)))
    time.sleep(2)
    check("same panes, none added", sorted(live()) == before, (before, sorted(live())))
    lines = [line for line in screen(first).split("\n") if line.strip() == "before-42"]
    check("output is not doubled", len(lines) == 1, screen(first))

    print("# the core restarts")
    core("server", "restart")
    check("the core is back", until(lambda: core("server", "status").returncode == 0))
    time.sleep(8)
    check("panes come back without duplicates", until(lambda: len(live()) == 3, 20) and len(spaces()) == 1,
          (live(), spaces()))
    check("still connected", until(lambda: servers()[0]["state"] == "connected", 30), servers())

    print("# disconnect")
    rex("disconnect", ident)
    check("the window is clear", until(lambda: not spaces() and not live()), (spaces(), live()))
    ctl = client.Control(SERVER, "rex")
    check("the server keeps everything", len(list(client.blocks_of(client.survey(ctl)[0]))) == 3, client.survey(ctl))
    rex("reconnect", ident)
    check("reconnect brings it back once", until(lambda: len(spaces()) == 1 and len(live()) == 3, 30), (spaces(), live()))

    print("# more panes than one ssh connection holds sessions for")
    for n in range(3):
        ctl.call("session.new_window", {"session_id": sid, "layout": spec})
    check("all of them attach", until(lambda: len(live()) == 6, 60), len(live()))
    check("and each shows a prompt", until(lambda: all("$" in screen(a) or "(y/n)" in screen(a) for a in live()), 60),
          [(a, screen(a).strip()[-200:]) for a in live() if "$" not in screen(a) and "(y/n)" not in screen(a)][:3])

    print("# the server stops")
    ctl.ws.close()
    remote("rex server stop")
    got = until(lambda: servers()[0]["state"] == "reconnecting" and "not running" in servers()[0]["reason"] and servers(), 30)
    check("says the server is not running", got, servers())
    check("panes stay", len(live()) == 6, len(live()))
    got = remote("rex server status")
    check("and nothing started it", "no Rex server is running" in got.stderr, (got.returncode, got.stdout, got.stderr))
    rex("disconnect", ident)
    check("disconnect while it is down clears the window", until(lambda: not spaces() and not live()), (spaces(), live()))
finally:
    for entry in json.loads(rex("status", "--json").stdout or "[]"):
        rex("forget", entry["id"])
    kit("down")
    core("server", "stop")
    for pid in ssh_pids():
        os.kill(pid, signal.SIGTERM)
    log = scratch / "state"
    if failed:
        for path in log.glob("*.log"):
            print(path.read_text()[-2000:])
        print(f"left for inspection: {scratch}")
    else:
        shutil.rmtree(scratch, ignore_errors=True)

print(f"passed: {passed}, failed: {len(failed)}")
sys.exit(1 if failed else 0)
