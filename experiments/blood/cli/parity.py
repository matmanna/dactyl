#!/usr/bin/env python3
"""runs each command under the python cli and the blood one against one throwaway dactyl-core and compares
standard output, standard error and exit status. DACTYL_CLI names another python launcher to compare with"""
import json
import os
import re
import signal
import subprocess
import sys
import time

from lab import BLOOD, PY, Lab

lab = Lab()
same = different = 0


def check(name, a, b):
    global same, different
    if a == b:
        same += 1
    else:
        different += 1
        print(f"DIFF {name}\n  python {a!r}\n  blood  {b!r}")


def both(*argv, env=None, stdin=b"", name=None):
    check(name or " ".join(argv) + (f" {env}" if env else ""), *(lab.run([tool, *argv], env, stdin) for tool in (PY, BLOOD)))


def pair(name, make, act, look):
    """a fresh target for each side, the same action on both, then what each target shows"""
    seen = []
    for tool in (PY, BLOOD):
        target = make()
        got = act(tool, target)
        seen.append((got, look(target)))
    check(name, *seen)


def shows(target, text, timeout=5):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        out = lab.py("capture", "-b", target, "--trim")
        if text in out:
            return out
        time.sleep(0.05)
    return "never showed " + text + ": " + out


try:
    both("ls")
    both("ls", "--json")
    both("send", "x")
    both("wait", "nothing")
    work = lab.new("new", "work", "--window", "main", "--", "sh", "-c", "echo one; echo two; exec sleep 600")
    lab.new("new", "w\u00f6rk \u00e9 \U0001f600 \"q\" \\ \x7f", "--", "sleep", "600")
    dup = [lab.new("new", "dup", "--", "sleep", "600") for _ in range(2)]
    second = json.loads(lab.py("window", "new", "-s", "work", "extra", "--json", "--", "sleep", "600"))
    third = json.loads(lab.py("split", "-s", "work", "-w", "1", "--label", "logs", "--json", "--", "sh", "-c", "printf 'log  \\n\\n'; exec sleep 600"))
    kept = lab.new("new", "keeper", "--keep-open", "--", "sh", "-c", "echo kept; exit 3")
    lab.py("api", "call", "terminal.run", json.dumps({"argv": ["sleep", "600"], "cwd": "/", "no_parent": True}))
    time.sleep(0.5)
    sid, wid, bid = work["session_id"], work["window_id"], work["block_ids"][0]
    log = third["block_ids"][0]

    for argv in (["version"], ["version", "--json"], ["version", "--json=false"], ["version", "x"], ["version", "--", "x"], ["version", "--help"],
                 ["-S", "box", "version"], ["--timeout", "3s", "version"], ["-v", "version"], ["-vv", "version"]):
        both(*argv)
    both("version", env={"REX_DCORE": "/no/such/dcore"})
    both("version", "--json", env={"REX_DCORE": "/no/such/dcore"})
    both("version", env={"REX_DCORE": "false"})
    os.rename(lab.dir + "/bin/dcore", lab.dir + "/bin/dcore-away")
    both("version", name="version with only dactyl-core on PATH")
    os.rename(lab.dir + "/bin/dcore-away", lab.dir + "/bin/dcore")

    for argv in (["ls"], ["session", "ls"], ["ls", "--json"], ["ls", "-q"], ["ls", "--quiet"], ["ls", "--short=false"], ["ls", "--short=no", "-q"],
                 ["ls", "--short=maybe"], ["ls", "--short="], ["ls", "--json", "-q"], ["ls", "-qv"], ["ls", "-qz"], ["ls", "--nope"], ["ls", "-z"], ["ls", "extra"],
                 ["ls", "--", "x"], ["ls", "-h"], ["ls", "--help"], ["session", "ls", "--help"], ["--color", "loud", "ls"], ["--color=never", "ls", "-q"],
                 ["ls", "--color"], ["--timeout", "soon", "ls"], ["--timeout", "1m30s", "ls", "-q"], ["--timeout=0", "ls", "-q"], ["--timeout", "it's", "ls"],
                 ["--timeout", "1s5", "ls"], ["--timeout", "1.5", "ls", "-q"], ["--timeout", ".5s", "ls"], ["--nope", "ls"], ["-x", "ls"],
                 ["-S", lab.sock, "ls", "-q"], ["-S" + lab.sock, "ls", "-q"], ["-S=" + lab.sock, "ls", "-q"], ["ls", "-q", "--server=unix://" + lab.sock],
                 ["--autostart=false", "ls", "-q"]):
        both(*argv)
    both("--autostart=false", "ls", env={"DC_SESSION": "absent"})
    both("ls", "-q", env={"DC_SESSION": "elsewhere", "REX_SERVER": lab.sock})
    both("ls", "-q", env={"DC_SESSION": "elsewhere", "DC_SOCKET": lab.sock})

    os.makedirs(lab.dir + "/config2/dactyl-core")
    with open(lab.dir + "/config2/dactyl-core/config.toml", "w") as f:
        f.write(f'# socket = "/no"\nsocket = "{lab.sock}" # here\n[resume]\nsocket = "/no"\n')
    both("--autostart=false", "ls", "-q", env={"DC_SESSION": "elsewhere", "XDG_CONFIG_HOME": lab.dir + "/config2"}, name="ls with a socket in config.toml")

    for argv in (["-b", bid], ["-b", bid[6:]], ["-b", "logs"], ["-b", "LOGS", "--trim"], ["-b", "logs", "--unwrap"], ["-b", "logs", "--format", "vt"],
                 ["-b", "logs", "--format=html"], ["-b", "logs", "--format", "png"], ["-b", "nothere"], ["-s", "work"], ["-s", "work", "-w", "2"],
                 ["-s", "work", "-w", "1"], ["-s", "work", "-w", "9"], ["-s", "work", "-w", "MAIN"], ["-w", "main"], ["-w", "1"], ["-w", wid], ["-w", wid[-6:]],
                 ["-s", sid], ["-s", sid[-6:]], ["-s", "dup"], ["-s", "W\u00d6RK \u00c9 \U0001f600 \"Q\" \\ \x7f"], ["-s", bid], ["-s", "nothere"], ["-s", "dup", "-b", "logs"],
                 ["-s", "work", "-b", "logs", "--trim"], ["-w", "extra", "-b", "logs"], ["-s", "keeper", "--trim"], ["-b", "block:nothere"], ["-b", ""], [],
                 ["-b", "t"], ["--trim", "extra"]):
        both("capture", *argv)
    both("block", "capture", "-b", "logs")
    for env in ({"REX_BLOCK": log}, {"REX_BLOCK": log[6:]}, {"REX_BLOCK": "block:t99"}, {"REX_SESSION": "work"}, {"REX_SESSION": "gone"},
                {"DC_TERMINAL_ID": log[6:]}, {"DC_TERMINAL_ID": log[6:], "DC_SESSION": None, "DC_SOCKET": lab.sock}):
        both("capture", env=env)
        both("capture", "-w", "1", env=env)

    app = {"REX_HERDR_APP": lab.script("app", 'case "$1" in status) cat $HERDR_APP_HOME/status ;; ls) cat $HERDR_APP_HOME/ls ;; esac')}
    focus = {"space": sid[8:], "tab": second["window_id"][7:], "focused_pane": "p2"}
    panes = {"spaces": [{"id": sid[8:], "tabs": [{"id": wid[7:], "terminals": [{"pane": "p1", "terminal": bid[6:]}, {"pane": "p2", "terminal": log[6:]}]}]}]}
    for status, listing in ((focus, panes), ({**focus, "focused_pane": "p9"}, panes), ({}, {}), (None, None)):
        for name, value in (("status", status), ("ls", listing)):
            with open(f"{lab.dir}/app/{name}", "w") as f:
                f.write("" if value is None else json.dumps(value))
        for argv in ([], ["-s", "work"], ["-w", "2"], ["-s", "dup"]):
            both("capture", *argv, env=app, name=f"capture {argv} with a window showing {status}")

    # the window's document: names, order, a placed terminal, an unnamed space
    spaces = [{"id": dup[1]["session_id"][8:], "name": "From Window", "tabs": []},
              {"id": sid[8:], "name": "", "tabs": [
                  {"id": second["window_id"][7:], "name": "tab two", "root": {"type": "row", "children": [{"content": {"terminal": log[6:]}}, {"content": None}]}},
                  {"id": wid[7:], "name": None, "root": {"content": {"terminal": bid[6:]}}}]}]
    def document(value):
        now = json.loads(lab.py("api", "call", "doc.get", '{"name":"herdr-app"}')) or {}
        lab.py("api", "call", "doc.set", json.dumps({"name": "herdr-app", "version": now.get("version") or 0, "value": value}))
    document({"spaces": spaces})
    for argv in (["ls"], ["ls", "--json"], ["capture", "-s", "work", "-w", "1"], ["capture", "-s", "work", "-w", "2"], ["capture", "-w", "tab two"],
                 ["capture", "-s", "from window"], ["capture", "-w", "main"]):
        both(*argv, name="with a document: " + " ".join(argv))
    document(None)

    # typing: a program that prints what it reads, byte for byte
    raw = lambda: lab.new("new", "typing", "--", "sh", "-c", "stty raw -echo; echo ready; exec od -An -c -v")["block_ids"][0]
    ready = lambda: (lambda b: (shows(b, "ready"), b)[1])(raw())
    end = "~" * 40
    for name, argv, stdin in (("text", ["a b\u00e9'\"$x\x1b[A" + end], b""), ("stdin", [], b"one\ntwo\r\nthree\r" + end.encode()),
                              ("submit", ["--submit", "line\n" + end], b""), ("submit stdin", ["--submit"], b"piped\n\n" + end.encode() + b"\n"),
                              ("dash", ["-" ], b""), ("empty", [""], b"")):
        wants = end if name not in ("dash", "empty") else "ready"
        pair("send " + name, ready, lambda tool, b: lab.run([tool, "send", "-b", b, *argv], stdin=stdin),
             lambda b: (time.sleep(0.3), shows(b, "   ~   ~" if wants == end else "ready"))[1])
    sink = lambda: lab.new("new", "sink", "--keep-open", "--", "sh", "-c", "stty raw -echo; echo ready; sleep 1; head -c 200000 | cksum")["block_ids"][0]
    ready_sink = lambda: (lambda b: (shows(b, "ready"), b)[1])(sink())
    long = b"0123456789" * 20000
    pair("send 200 kb to a program that is not reading yet", ready_sink, lambda tool, b: lab.run([tool, "send", "-b", b], stdin=long), lambda b: shows(b, " 200000"))
    echo = lambda: (lambda b: (shows(b, "ready"), b)[1])(
        lab.new("new", "echo", "--keep-open", "--", "sh", "-c", "stty raw -echo; echo ready; head -c 2000000 | tee /dev/tty | cksum")["block_ids"][0])
    pair("send 2 mb to a program that echoes it", echo, lambda tool, b: lab.run([tool, "send", "-b", b], stdin=long * 10),
         lambda b: re.findall(r"\d+ 2000000", shows(b, " 2000000", 20)))
    quits = lambda: lab.new("new", "quits", "--", "sh", "-c", "read x")["block_ids"][0]
    pair("send that ends the program", quits, lambda tool, b: lab.run([tool, "send", "-b", b, "x\n"]), lambda b: None)
    for argv in (["a", "b"], ["-b", "nothere", "x"], ["-b"], ["--submit", "-b", kept["block_ids"][0], "x"], ["-b", kept["block_ids"][0], "x"], ["--help"],
                 ["--submit=maybe", "x"], ["-s", "dup", "x"], ["-b", "logs", "--", "x"]):
        both("send", *argv)

    # waiting
    for name, script, argv in (("7", "sleep 0.4; exit 7", ["--json"]), ("0", "sleep 0.4", ["--json"]), ("plain", "sleep 0.4; exit 2", []),
                               ("signal", "sleep 0.4; kill -9 $$", ["--json"]), ("--for", "sleep 600", ["--for", "300ms", "--json"]),
                               ("--for in time", "sleep 0.4; exit 4", ["--for=5s"]), ("-s", "sleep 0.4; exit 5", ["-s", "waits"])):
        blocks = []
        make = lambda: (blocks.append(lab.new("new", "waits", "--", "sh", "-c", script)), blocks[-1]["block_ids"][0])[1]

        def act(tool, b, argv=argv):
            got = lab.run([tool, "wait", *argv, b])
            lab.run([PY, "kill", blocks[-1]["session_id"]])
            return got
        pair("wait " + name, make, act, lambda b: None)
    for kind in ("session", "window"):
        def act(tool, made, kind=kind):
            p = subprocess.Popen([tool, "wait", "--json", *(["-s", "goes", "1"] if kind == "window" else ["goes"])], env=lab.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            time.sleep(0.5)
            running = p.poll() is None
            lab.py("kill", made["session_id"])
            start = time.monotonic()
            out, err = p.communicate(timeout=10)
            text = out.decode().replace(made["session_id"], "SESSION").replace(made["window_id"], "WINDOW")
            return running, p.returncode, text, err, time.monotonic() - start < 2
        pair("wait for a " + kind, lambda: lab.new("new", "goes", "--", "sleep", "600"), act, lambda b: None)
    for argv in (["nothere"], [], ["a", "b"], ["--for", "1x", "logs"], ["-s", "work", "nothere"], ["-s", "nothere", "logs"], ["-s", "dup", "logs"], ["dup"],
                 ["--for", "200ms", "work"], ["--for", "200ms", "--json", "-s", "work", "1"], [kept["block_ids"][0]], ["--json", kept["block_ids"][0]], ["--help"],
                 ["--for", "200ms", "-w", "9", "logs"]):
        both("wait", *argv)

    def interrupted(tool):
        p = subprocess.Popen([tool, "wait", "logs"], env=lab.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        time.sleep(0.5)
        p.send_signal(signal.SIGINT)
        return p.communicate(timeout=5), p.returncode
    check("ctrl+c during wait", interrupted(PY), interrupted(BLOOD))

    # no reader on the other end, and a server that never answers
    def closed(tool):
        r, w = os.pipe()
        os.close(r)
        p = subprocess.Popen([tool, "ls"], env=lab.env, stdout=w, stderr=subprocess.PIPE)
        os.close(w)
        return p.communicate(timeout=5)[1], p.returncode
    check("ls into a closed pipe", closed(PY), closed(BLOOD))
    import socket
    dead = socket.socket(socket.AF_UNIX)
    dead.bind(lab.dir + "/r/dead.sock")
    dead.listen(8)
    both("-S", lab.dir + "/r/dead.sock", "--timeout", "300ms", "ls")
    both("-S", lab.dir + "/r/dead.sock", "--timeout", "300ms", "send", "-b", "logs", "hi")
    dead.close()

    # blood reaching the core through `dcore connect`, as the python cli always does
    for argv in (["ls", "--json"], ["capture", "-b", "logs"]):
        check("through dcore connect: " + " ".join(argv), lab.run([PY, *argv]), lab.run([BLOOD, *argv], {"DACTYL_BLOOD_CONNECT": "1"}))
    b = ready()
    check("through dcore connect: send", (0, "", ""), lab.run([BLOOD, "send", "-b", b, end], {"DACTYL_BLOOD_CONNECT": "1"}))
    check("through dcore connect: it arrived", True, "   ~   ~" in shows(b, "   ~   ~"))

    # with no core running, both start one
    for tool, session in ((PY, "auto1"), (BLOOD, "auto2")):
        got = lab.run([tool, "ls", "--json"], {"DC_SESSION": session})
        lab.run([lab.core, "server", "stop"], {"DC_SESSION": session})
        check("ls starts a core: " + os.path.basename(tool), (0, '{"sessions":[]}\n'), got[:2])
finally:
    lab.close()
print(f"{same} same, {different} different")
sys.exit(1 if different else 0)
