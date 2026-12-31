#!/usr/bin/env python3
"""`dactyl transfers` against two throwaway cores: the second is the other machine, behind a stand-in ssh

needs dactyl-core on PATH. everything is in a scratch folder with its own sockets
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

HERE = os.path.dirname(os.path.realpath(__file__))
REX = os.path.join(HERE, "dactyl")
sys.path[:0] = [HERE, os.path.join(HERE, "..", "rex-lua")]
import machinecp
import transfers
failed = 0


def check(name, ok, got=None):
    global failed
    failed += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok or got is None else "  got %r" % (got,)), flush=True)


D = tempfile.mkdtemp(prefix="tr.")
for sub in ("bin", "far", "home", "farhome/work", "here", "got", "r", "state", "config", "tmp"):
    os.makedirs(os.path.join(D, sub))
os.chmod(D + "/r", 0o700)


def tool(path, text):
    with open(os.path.join(D, path), "w") as f:
        f.write(text)
    os.chmod(os.path.join(D, path), 0o755)


tool("bin/ssh", f"""#!{sys.executable}
import os, sys
if os.getpgrp() != os.getpid():
    os.setpgid(0, 0)
# noted before it looks, so that cut() misses none
with open("{D}/lines", "a") as f:
    f.write("%d\\n" % os.getpid())
if os.path.exists("{D}/off"):
    sys.stderr.write("no route\\n")
    sys.exit(255)
os.environ.update(HOME="{D}/farhome", DC_SESSION="peer")
# some shells stay as the parent of the last command
os.execvp("sh", ["sh", "-c", sys.argv[-1] + "\\nexit $?"])
""")
CAT = shutil.which("cat")
tool("far/cat", f"""#!/bin/sh
[ -e "{D}/slow" ] && sleep 0.3
if [ -e "{D}/hold" ] && ! mkdir "{D}/passed" 2>/dev/null; then while [ -e "{D}/hold" ]; do sleep 0.1; done; fi
[ -e "{D}/full" ] && {{ {CAT} >/dev/null; echo "cat: write error: No space left on device" >&2; exit 1; }}
exec {CAT} "$@"
""")
tool("far/dd", f"""#!/bin/sh
[ -e "{D}/slow" ] && sleep 0.3
exec {shutil.which("dd")} "$@"
""")
for name in ("rm", "tar"):
    tool("far/" + name, f"""#!/bin/sh
while [ -e "{D}/stuck" ]; do sleep 0.2; done
[ -e "{D}/slow" ] && sleep 0.5
exec {shutil.which(name)} "$@"
""")
ENV = {"HOME": D + "/home", "PATH": f"{D}/bin:{os.environ['PATH']}", "TERM": "xterm-256color", "SHELL": "/bin/sh", "LANG": "C.UTF-8",
       "XDG_CONFIG_HOME": D + "/config", "XDG_STATE_HOME": D + "/state", "XDG_RUNTIME_DIR": D + "/r", "TMPDIR": D + "/tmp",
       "DC_SESSION": "tr", "DC_SSH": D + "/bin/ssh", "HERDR_APP_HOME": D + "/app", "REX_HERDR_APP": D + "/bin/none"}


def run(*args, env=ENV):
    return subprocess.run([sys.executable, "-B", REX, *args], env=env, capture_output=True, text=True, timeout=120)


def flag(name, on):
    if on:
        open(f"{D}/{name}", "w").close()
    elif os.path.exists(f"{D}/{name}"):
        os.unlink(f"{D}/{name}")


def listed():
    return {t["id"]: t for t in json.loads(run("transfers", "ls", "--json").stdout)["transfers"]}


def row(t):
    return listed().get(t["id"]) or {**t, "state": "not listed", "stage": "not listed"}


def begin(*args):
    done = run("-S", "box", "transfers", *args[:1], "--json", *args[1:])
    if done.returncode:
        return done.stderr.strip()
    return json.loads(done.stdout)


def until(test, limit=40):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        got = test()
        if got:
            return got
        time.sleep(0.1)
    return test()


def ended(t):
    def look():
        with open(t["file"]) as f:
            now = json.load(f)
        return now if now["state"] != "running" else None
    return until(look) or {"state": "still running", "error": None, "paths": []}


def halfway():
    """a transfer of which one piece has arrived, and no other does before the hold ends"""
    flag("hold", True)
    if os.path.exists(D + "/passed"):
        os.rmdir(D + "/passed")
    t = begin("send", "--to", "~/work", big)
    until(lambda: listed().get(t["id"], {}).get("done"))
    return t


def kill(t):
    os.kill(json.loads(read(t["file"]))["pid"], 9)


def cut():
    """ends every line to the other machine, and lets no new one through"""
    flag("off", True)

    def ends(pid):
        try:
            os.killpg(pid, 9)
        except OSError:
            return True
    with open(D + "/lines") as f:
        lines = [int(pid) for pid in f.read().split()]
    check("no line is left", until(lambda: all([ends(pid) for pid in lines]), 10) and not on_line())
    open(D + "/lines", "w").close()


def on_line():
    """the programs that lines started and that still run"""
    seen = subprocess.run(["ps", "-A", "-o", "pid=,args="], capture_output=True, text=True).stdout.splitlines()
    return [x for x in seen if x.rstrip().endswith(" connect") and D + "/farhome" in environ(x.split()[0])]


def environ(pid):
    try:
        return read(f"/proc/{pid}/environ").decode(errors="replace")
    except OSError:
        return ""


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path


def read(path):
    with open(path, "rb") as f:
        return f.read()


def left():
    return [os.path.join(top, n) for top, folders, _ in os.walk(D) for n in folders if n.startswith(".rex-cp.")]


def sweeps():
    """how many programs hold or wait for the lock of a machine"""
    def holds(pid):
        try:
            return any(os.readlink(f"/proc/{pid}/fd/{fd}").startswith(D + "/state/dactyl-rex/transfers/sweep-") for fd in os.listdir(f"/proc/{pid}/fd"))
        except OSError:
            return False
    return sum(holds(pid) for pid in os.listdir("/proc") if pid.isdigit()) if os.path.isdir("/proc") else 1


def screen(terminal):
    return subprocess.run(["dcore", "read", terminal], env=ENV, capture_output=True, text=True).stdout


WORK = D + "/farhome/work"
transfers_run = transfers.runs
with open(put(D + "/cut/tar", b""), "r+b") as f:
    f.truncate((3 << 30) + 5)
subprocess.run(["sh", "-c", machinecp.APPEND, "sh", D + "/cut", str(3 << 30)], input=b"new")
now = os.stat(D + "/cut/tar")
check("a piece sent again does not copy what was there", now.st_size == (3 << 30) + 3 and now.st_blocks * 512 < 1 << 20, now)
shutil.rmtree(D + "/cut")
hidden = ".rex-cp.0123456789abcdef"
for path, ours in ((hidden, True), (hidden + "0", False), (".rex-cp.0123456789abcdeg", False), (".rex-cp.abc", False), ("x/../" + hidden, False), ("plain", False), ("link/" + hidden, True)):
    os.makedirs(D + "/ours/x", exist_ok=True)
    if not os.path.lexists(D + "/ours/link"):
        os.symlink("x", D + "/ours/link")
    os.makedirs(f"{D}/ours/{path}/a", exist_ok=True)
    code = subprocess.run(["sh", "-c", machinecp.CLEAN, "sh", f"{D}/ours/{path}"], capture_output=True).returncode
    check(f"{path} is {'' if ours else 'not '}removed", (code == 0) == ours == (not os.path.exists(f"{D}/ours/{path}/a")), code)
    check("and told before it is asked", bool(machinecp.OURS.fullmatch(f"{D}/ours/{path}")) == ours or "/../" in path)
shutil.rmtree(f"{D}/ours/{hidden}")
os.symlink(D + "/here", f"{D}/ours/{hidden}")
check("nor is a link with such a name", subprocess.run(["sh", "-c", machinecp.CLEAN, "sh", f"{D}/ours/{hidden}"]).returncode == 2 and os.path.isdir(D + "/here"))
shutil.rmtree(D + "/ours")
stage = D + "/moving/" + hidden
for name in ("one", "two"):
    for n in range(300):
        put(f"{stage}/x/{name}/{n}", b"")
tool("moving/mv", f"""#!/bin/sh
sleep 0.3
exec {shutil.which("mv")} "$@"
""")
placing = subprocess.Popen(["sh", "-c", machinecp.PLACE, "sh", stage, D + "/moving/to", "one", "two"], env={**os.environ, "PATH": f"{D}/moving:{os.environ['PATH']}"},
                           stdout=subprocess.DEVNULL)
time.sleep(0.15)
removing = subprocess.Popen(["sh", "-c", machinecp.CLEAN, "sh", stage])
code = placing.wait(), removing.wait()
check("nothing is removed while it is moved into place", code == (0, 0) and not os.path.exists(stage)
      and [len(os.listdir(f"{D}/moving/to/{name}")) for name in ("one", "two")] == [300, 300], code)
shutil.rmtree(D + "/moving")
noted = []
machine = machinecp.Machine(lambda *_: {"code": 0}, "box", None, noted.append)
with machine.stage("//srv/www") as path:
    check("a folder named with two slashes has a hidden folder that can be removed", bool(re.fullmatch(r"/srv/www/\.rex-cp\.[0-9a-f]{16}", path)), path)
check("and nothing of it stays noted", noted == [path, None], noted)
try:
    with machine.stage("/srv/\udcff"):
        pass
except machinecp.CopyError:
    pass
check("one that cannot be made there is not noted", len(noted) == 2, noted)
asked = []


def slow(_method, params):
    asked.append(params["timeout"])
    return {"code": 1, "timed_out": True, "stderr": "dHJhcA=="}


def slowly(script, **more):
    try:
        machinecp.Machine(slow, "box", lambda *_: True).repeat(script, **more)
    except machinecp.CopyError as e:
        return str(e)


check("a step that takes too long is said, and not tried again", slowly("x", doing="unpacking") == "box: unpacking took longer than 10 minutes there. Copy it in smaller parts"
      and asked == [600], asked)
asked.clear()
check("a removal has its own limit", not machinecp.Machine(slow, "box").clean("/srv/" + hidden, transfers.REMOVAL) and asked == [60], asked)
check("a path with a line break is not typed", transfers.typed(None, None, "t1", ["/srv/a\nb"]) is False)
record = {"id": "a", "file": D + "/ends/a.json", "state": "running", "pid": 1, "machine": "box", "started_ms": 1, "ended_ms": None}
put(record["file"], json.dumps(record).encode())


def ends(_record):
    put(record["file"], json.dumps({**record, "state": "done", "ended_ms": int(time.time() * 1000)}).encode())
    return False


transfers.runs, transfers.folder = ends, lambda _rex: D + "/ends"
other = put(D + "/here/other.json", json.dumps({**record, "state": "stopped"}).encode())
put(D + "/ends/b.json", json.dumps({**record, "id": "b", "file": other, "state": "stopped", "stage": "/srv/www"}).encode())
put(D + "/ends/c.json", b"[]")
check("a record names no other file, and no folder that is not a copy's", transfers.read(D + "/ends/b.json")["file"] == D + "/ends/b.json"
      and not transfers.left({**transfers.read(D + "/ends/b.json"), "pid": None}))
os.unlink(D + "/ends/b.json")
check("one that ends while it is looked at is not lost", [r["state"] for r in transfers.listed(None)] == ["done"])
for days in (29, 31):
    put(D + "/ends/d.json", json.dumps({**record, "id": "d", "state": "lost", "stage": "/srv/" + hidden, "ended_ms": int((time.time() - days * 86400) * 1000)}).encode())
    check(f"what is left on a machine is {'kept' if days < 30 else 'forgotten'} after {days} days", any(r["id"] == "d" for r in transfers.listed(None)) == os.path.exists(D + "/ends/d.json") == (days < 30))
try:
    # one that a command starts by itself takes the login's environment, and with it the real ssh
    started = subprocess.run(["dcore", "server", "start", "--json"], env=ENV, capture_output=True, text=True)
    pid = json.loads(started.stdout)["pid"]
    if os.path.isdir("/proc") and ("DC_SSH=" + D + "/bin/ssh").encode() not in read(f"/proc/{pid}/environ").split(b"\0"):
        sys.exit("the core does not have the stand-in ssh")
    far = {**ENV, "HOME": D + "/farhome", "PATH": f"{D}/far:{ENV['PATH']}", "DC_SESSION": "peer"}
    subprocess.run(["dcore", "server", "start"], env=far, capture_output=True)
    added = run("hosts", "add", "box", "ssh://me@box.example")
    check("the other machine is there", added.returncode == 0, added.stderr)

    big = put(D + "/here/data set.bin", os.urandom(1 << 20) * 23 + b"end")
    t = begin("send", "--to", "~/work", big)
    check("it goes on in the background", isinstance(t, dict) and t["state"] == "running" and t["machine"] == "box", t)
    t = ended(t)
    check("a file of 23 MB arrives", t["state"] == "done" and t["paths"] == [WORK + "/data set.bin"] and read(t["paths"][0]) == read(big), t)
    check("and says how much of it", t["done"] == t["total"] > 23 << 20 and t["size"] == os.path.getsize(big), t)
    again = ended(begin("send", "--to", "~/work", big))
    check("a second one gets a number", again["paths"] == [WORK + "/data set-2.bin"] and len(os.listdir(WORK)) == 2, again)

    tree = D + "/here/-r site"
    put(tree + "/a/line\nbreak", b"1")
    put(tree + "/it's \"q\"", b"2")
    os.symlink("a/line\nbreak", tree + "/link")
    os.symlink("/nowhere", tree + "/broken")
    os.mkfifo(tree + "/pipe")
    for want in ("-r site", "-r site-2"):
        t = ended(begin("send", "--to", WORK, tree))
        to = f"{WORK}/{want}"
        check(f"a folder arrives as {want}", t["paths"] == [to] and sorted(os.listdir(to)) == ["a", "broken", "it's \"q\"", "link"]
              and read(to + "/a/line\nbreak") == b"1" and os.readlink(to + "/link") == "a/line\nbreak" and os.readlink(to + "/broken") == "/nowhere", t)
    shut = D + "/here/shut"
    put(shut + "/in/a", b"1")
    for path in (shut + "/in", shut):
        os.chmod(path, 0o555)
    t = ended(begin("send", "--to", "~/work", shut))
    check("a folder that may not be written in arrives so", t["paths"] == [WORK + "/shut"] and read(WORK + "/shut/in/a") == b"1"
          and [os.stat(WORK + p).st_mode & 0o777 for p in ("/shut", "/shut/in")] == [0o555, 0o555] and left() == [], (t, left()))
    done = run("cp", "-r", shut, "box:work/shut-cp")
    check("dactyl cp has it too", done.returncode == 0 and os.stat(WORK + "/shut-cp").st_mode & 0o777 == 0o555 and left() == [], done.stderr)
    os.symlink("/nowhere", WORK + "/taken.txt")
    t = ended(begin("send", "--to", "~/work", put(D + "/here/taken.txt", b"new")))
    check("a dead link in the way stays", t["paths"] == [WORK + "/taken-2.txt"] and os.readlink(WORK + "/taken.txt") == "/nowhere", t)
    os.symlink(big, D + "/here/shortcut")
    t = ended(begin("send", "--to", "~/work", D + "/here/shortcut", put(D + "/here/.env", b"x")))
    check("a link is followed, and two go at once", t["paths"] == [WORK + "/shortcut", WORK + "/.env"] and not os.path.islink(WORK + "/shortcut"), t)
    check("nothing hidden is left there", left() == [], left())

    check("a name with a line break is refused", "cannot be typed" in str(begin("send", put(D + "/here/two\nlines", b"x"))))
    check("so is a missing file", "no such file" in str(begin("send", D + "/here/none")))
    check("and a machine nobody knows", run("-S", "nowhere", "transfers", "send", big).returncode == 3)

    if sys.platform == "linux":
        done = run("cp", put(os.fsencode(D) + b"/here/bad\xff", b"x"), "box:work/")
        check("dactyl cp refuses a name that is not UTF-8", done.returncode == 1 and "valid UTF-8" in done.stderr and left() == [], done.stderr)

    # typed into a terminal there
    made = subprocess.run(["dcore", "run", "--bg", "--on", "box", "--json", "--", "sh", "-c", "cd work; PS1='> ' exec sh -i"], env=ENV, capture_output=True, text=True)
    address = (json.loads(made.stdout or "{}") or {}).get("address")
    check("a terminal there", bool(address), made.stderr + made.stdout)
    if address:
        t = ended(begin("send", "--to", "~/work", "--type", address, put(D + "/here/it's $(x).txt", b"x")))
        shown = until(lambda: "it" in screen(address) and screen(address), 5)
        check("its path is typed, quoted for a shell", t["typed"] and r"work/it\'s\ \$\(x\).txt" in shown.replace("\n", ""), (t, shown))
        check("and not run", "not found" not in shown and shown.count("> ") == 1, shown)
        t = ended(begin("send", "--drop", "--to", "~/work", "--type", address, put(D + "/here/shot one.png", b"p" * 70000)))
        check("a small dropped file is kept beside the terminal", t["state"] == "done" and t["typed"] and "/files/" in t["paths"][0] and os.path.getsize(t["paths"][0]) == 70000
              and not os.path.exists(WORK + "/shot one.png"), t)
        t = ended(begin("send", "--drop", "--to", "~/work", "--type", address, put(D + "/here/large.bin", b"p" * (8 * 1024 * 1024 + 1)), D + "/here/shot one.png"))
        check("a large one goes to the folder, and those with it", t["state"] == "done" and sorted(os.path.dirname(p) for p in t["paths"]) == [WORK, WORK], t)
        t = ended(begin("send", "--to", "~/work", "--type", address.replace("t", "t9"), D + "/here/.env"))
        check("a terminal that is gone does not fail the copy", t["state"] == "done" and not t["typed"], t)

    # stopped, full
    before = sorted(os.listdir(WORK))
    flag("slow", True)
    t = halfway()
    now = row(t)
    check("it says how far it is", now["state"] == "running" and 0 < now["done"] < now["total"], now)
    check("stop ends it", run("transfers", "stop", t["id"]).returncode == 0 and t["id"] not in listed())
    check("and leaves nothing there", sorted(os.listdir(WORK)) == before and left() == [], (os.listdir(WORK), left()))

    flag("slow", False)
    flag("hold", False)

    before = sorted(os.listdir(WORK))
    flag("full", True)
    t = ended(begin("send", "--to", "~/work", big))
    flag("full", False)
    check("a full disk is said", t["state"] == "failed" and "No space left" in t["error"], t)
    check("and leaves nothing either", sorted(os.listdir(WORK)) == before and left() == [], left())
    run("transfers", "stop", t["id"])
    check("an ended one can be taken off the list", t["id"] not in listed())
    os.chmod(put(D + "/here/secret/key", b"x"), 0)
    if os.geteuid():
        t = ended(begin("send", D + "/here/secret"))
        check("a file that cannot be read stops it", t["state"] == "failed" and "Permission denied" in t["error"], t)

    # and back
    if hasattr(tarfile, "tar_filter"):
        for want in ("data set.bin", "data set-2.bin"):
            t = ended(begin("get", "--from", "~/work", "--to", D + "/got", "data set.bin"))
            check(f"a file comes back as {want}", t["paths"] == [f"{D}/got/{want}"] and read(t["paths"][0]) == read(big), t)
            check("with its own size", t["size"] == os.path.getsize(big), t)
        t = ended(begin("get", "--to", D + "/got", WORK + "/-r site", "~/work/.env"))
        check("a folder's size is that of its files", t["size"] == 3 and t["total"] > 3, t)
        check("a folder and a file", t["paths"] == [D + "/got/-r site", D + "/got/.env"] and os.readlink(D + "/got/-r site/broken") == "/nowhere", t)
        t = ended(begin("get", "--from", "~/work", "--to", D + "/got", "shut"))
        check("one that may not be written in", t["paths"] == [D + "/got/shut"] and os.stat(D + "/got/shut").st_mode & 0o777 == 0o555 and left() == [], t)
        for name, data in (("[id].tsx", b"right"), ("i.tsx", b"wrong"), ("a\\b", b"slash")):
            put(f"{WORK}/{name}", data)
        t = ended(begin("get", "--from", "~/work", "--to", D + "/got", "[id].tsx", "a\\b"))
        check("names that are patterns or have a backslash", [read(p) for p in t["paths"]] == [b"right", b"slash"], t)
        t = ended(begin("get", "--from", "~/work", "none.txt"))
        check("one that is not there", t["state"] == "failed" and "no such file" in t["error"], t)
        before = sorted(os.listdir(D + "/got"))
        flag("slow", True)
        t = begin("get", "--from", "~/work", "--to", D + "/got", "data set.bin")
        until(lambda: listed().get(t["id"], {}).get("done"))
        check("it was still on its way", listed().get(t["id"], {}).get("state") == "running")
        run("transfers", "stop", t["id"])
        t = begin("get", "--from", "~/work", "--to", D + "/got", "data set.bin")
        check("its folder there is made first", bool(until(left)))
        run("transfers", "stop", t["id"])
        check("and goes when it is stopped that early", until(lambda: not left(), 5), left())
        flag("slow", False)
        check("stop leaves nothing here or there", sorted(os.listdir(D + "/got")) == before and left() == [], left())
    else:
        print("note: this python cannot copy from a machine, those checks are left out")

    flag("slow", True)
    t = halfway()
    # a computer that shares the home folder sees another program, or none, under the number
    with open(t["file"]) as f:
        now = json.load(f)
    transfers.folder, transfers.runs = lambda _rex: os.path.dirname(t["file"]), transfers_run
    check("one that runs is known by its lock, not by its number", transfers.runs({**now, "pid": 1}) and not transfers.left({**now, "pid": 1}), now)
    kill(t)
    check("one whose program was killed is lost", until(lambda: row(t)["state"] == "lost", 5), listed())
    with open(t["file"]) as f:
        check("which its record keeps", json.load(f)["state"] == "lost")
    check("and reading the list removes what it left", until(lambda: not left(), 10) and until(lambda: row(t)["stage"] is None, 5), (left(), listed()))
    run("transfers", "stop", t["id"])
    check("then it can go", t["id"] not in listed())

    t = halfway()
    cut()
    began = time.monotonic()
    run("transfers", "stop", t["id"])
    now = row(t)
    check("one stopped while the line is down stays listed", now["state"] == "stopped" and left() == [now["stage"]], (now, left()))
    until(lambda: not transfers_run(now), 60)
    began = time.monotonic()
    check("the list says so, at once", "unfinished copy is still on box" in run("transfers", "ls").stdout and time.monotonic() - began < 3, time.monotonic() - began)
    began = time.monotonic()
    run("transfers", "stop", t["id"])
    check("nor does dismissing it wait, and the row goes", time.monotonic() - began < 3 and t["id"] not in listed() and os.path.exists(t["file"]), time.monotonic() - began)
    flag("off", False)
    flag("slow", False)
    flag("hold", False)
    time.sleep(1)
    after = ended(begin("send", "--to", "~/work", D + "/here/.env"))
    check("the next transfer goes on", after["state"] == "done", after)
    check("and has it removed", until(lambda: not left() and not os.path.exists(t["file"]), 40), (left(), listed()))

    flag("slow", True)
    t = halfway()
    kill(t)
    cut()
    run("transfers", "stop", t["id"])
    check("one that was killed goes when it is dismissed, its record stays", t["id"] not in listed() and os.path.exists(t["file"]), listed())
    flag("off", False)
    check("until it is gone there", until(lambda: listed() is not None and not os.path.exists(t["file"]), 60) and left() == [], (left(), listed()))

    t = halfway()
    kill(t)
    now = row(t)
    until(lambda: not left(), 20)
    kept = f"{D}/farhome/work/{hidden}"
    until(lambda: row(t)["stage"] is None, 10)
    now.pop("tried_ms", None)
    for host in ("f" * 32, None):
        os.makedirs(kept, exist_ok=True)
        put(t["file"], json.dumps({**now, "stage": kept, "host": host}).encode())
        looked = until(lambda: row(t).get("tried_ms"), 10)
        check(f"nothing is run on a machine that has the label of one with {'another id' if host else 'none'}", looked and os.path.isdir(kept) and row(t)["stage"] == kept, listed())
    put(t["file"], json.dumps({**now, "stage": kept}).encode())
    check("on the one it was for it is removed", until(lambda: row(t)["stage"] is None, 10) and not os.path.exists(kept), listed())

    # a removal there that does not end
    kept = f"{D}/farhome/work/{hidden}"
    os.makedirs(kept, exist_ok=True)
    flag("stuck", True)
    put(t["file"], json.dumps({**now, "stage": kept}).encode())
    other = put(os.path.dirname(t["file"]) + "/other.json", json.dumps({**now, "id": "other", "machine": "elsewhere", "stage": kept}).encode())
    run("transfers", "ls")
    check("one machine that does not answer keeps none of the others waiting", until(lambda: listed().get("other", {}).get("tried_ms"), 5) and os.path.isdir(kept), listed())
    os.unlink(other)
    flag("hold", False)
    sent = [begin("send", "--to", "~/work", D + "/here/.env") for _ in range(3)]
    check("and there is one try at a time", until(lambda: sweeps() == 1, 5), sweeps())
    flag("stuck", False)
    check("those copies arrive", [ended(s)["state"] for s in sent] == ["done"] * 3)
    check("which goes on", until(lambda: row(t)["stage"] is None, 20) and not os.path.exists(kept), listed())

    t = halfway()
    cut()
    waits = until(lambda: row(t)["waits"], 30)
    check("a lost line is waited for", bool(waits), row(t))
    flag("off", False)
    flag("slow", False)
    flag("hold", False)
    t = ended(t)
    check("and the copy goes on whole", t["state"] == "done" and read(t["paths"][0]) == read(big), t)

    flag("slow", True)
    t = halfway()
    kill(t)
    cut()
    run("hosts", "remove", "box")
    run("transfers", "stop", t["id"])
    check("nothing is waited for on a machine that was forgotten", t["id"] not in listed(), listed())
finally:
    for session in ("tr", "peer"):
        subprocess.run(["dcore", "server", "stop"], env={**ENV, "DC_SESSION": session}, capture_output=True, timeout=30)
    subprocess.run(["chmod", "-R", "u+rwX", D])
    shutil.rmtree(D, ignore_errors=True)
sys.exit(1 if failed else 0)
