#!/usr/bin/env python3
"""ls, send, wait and capture answered by dactyl-core against the python they stand in for: the same standard
output, standard error, exit status and typed bytes, on a throwaway dactyl-core. needs dcore on PATH
    test_fast.py            compare
    test_fast.py bench      time both, taking turns. with another compat/rex-cli/dactyl as BEFORE=, that one too"""
import importlib.machinery
import importlib.util
import json
import os
import re
import shutil
import signal
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import types

HERE = os.path.dirname(os.path.realpath(__file__))
CLI = os.path.join(HERE, "dactyl")
D = tempfile.mkdtemp(prefix="df-")
SOCK = D + "/r/dactyl-core/df.sock"
CORE = D + "/bin/dcore"
STARTED = D + "/python-started"
ENV = {
    "HOME": D + "/home", "PATH": D + "/bin:/usr/bin:/bin", "TERM": "xterm-256color", "SHELL": "/bin/sh", "LANG": "C.UTF-8",
    "XDG_CONFIG_HOME": D + "/config", "XDG_STATE_HOME": D + "/state", "XDG_DATA_HOME": D + "/data", "XDG_CACHE_HOME": D + "/cache",
    "XDG_RUNTIME_DIR": D + "/r", "TMPDIR": D + "/tmp", "DC_SESSION": "df", "HERDR_APP_HOME": D + "/app", "REX_HERDR_APP": D + "/bin/none",
}
SLOW = {"DACTYL_CLI_FAST": "0"}
# for the test's own errands, which must not count as python having run
ASIDE = {**SLOW, "DACTYL_CLI_PYTHON": sys.executable}
passed = failed = 0


def script(name, body):
    path = f"{D}/bin/{name}"
    with open(path, "w") as f:
        f.write("#!/bin/sh\n" + body + "\n")
    os.chmod(path, 0o755)
    return path


def full(env):
    return {k: v for k, v in {**ENV, **(env or {})}.items() if v is not None}


def run(argv, env=None, stdin=b"", timeout=60):
    done = subprocess.run(argv, env=full(env), input=stdin, capture_output=True, cwd=D + "/work", timeout=timeout)
    return done.returncode, done.stdout, done.stderr


def py(*argv):
    code, out, err = run([CLI, *argv], ASIDE)
    if code:
        raise SystemExit(f"{argv}: {code} {err}")
    return out.decode()


def new(*argv):
    return json.loads(py(argv[0], "--json", *argv[1:]))


def call(method, params):
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(SOCK)
        s.sendall(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode() + b"\n")
        reply = json.loads(s.makefile().readline())
    if "error" in reply:
        raise SystemExit(f"{method}: {reply['error']}")
    return reply["result"]


def check(name, want, got):
    global passed, failed
    if want == got:
        passed += 1
    else:
        failed += 1
        print(f"FAIL: {name}\n  python {want!r:.1500}\n  core   {got!r:.1500}")


def started():
    """whether python ran since the last time this was asked"""
    ran = os.path.exists(STARTED)
    if ran:
        os.unlink(STARTED)
    return ran


def both(*argv, env=None, stdin=b"", fast=None, name=None):
    """fast: whether the core must have answered alone (True), or must have handed it over (False)"""
    name = name or " ".join(argv) + (f" {env}" if env else "")
    want = run([CLI, *argv], {**(env or {}), **SLOW}, stdin)
    started()
    got = run([CLI, *argv], env, stdin)
    check(name, want, got)
    if fast is not None:
        check(name + ": answered by the core", fast, not started())


def pair(name, make, act, look=lambda target: None, fast=True):
    """a fresh target for each side, the same action on both, then what each target shows"""
    seen = []
    for env in (SLOW, {}):
        target = make()
        started()
        got = act(env, target)
        if not env and fast:
            check(name + ": answered by the core", False, started())
        seen.append((got, look(target)))
    check(name, *seen)


def shows(target, text, timeout=10):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        out = call("terminal.read", {"terminal": target[6:], "lines": 1000000})["text"]
        if text in out:
            return out
        time.sleep(0.03)
    return f"never showed {text}: {out[-500:]}"


class Relay(threading.Thread):
    """the core's socket by another path, to know when a wait has subscribed"""

    def __init__(self):
        super().__init__(daemon=True)
        self.path = f"{D}/r/relay{len(os.listdir(D + '/r'))}.sock"
        self.subscribed = threading.Event()
        self.listener = socket.socket(socket.AF_UNIX)
        self.listener.bind(self.path)
        self.listener.listen(16)
        self.start()

    def run(self):
        while True:
            near, far = self.listener.accept()[0], socket.socket(socket.AF_UNIX)
            far.connect(SOCK)
            asked = threading.Event()
            threading.Thread(target=self.copy, args=(near, far, asked, None), daemon=True).start()
            threading.Thread(target=self.copy, args=(far, near, None, asked), daemon=True).start()

    def copy(self, source, to, asking, asked):
        try:
            while data := source.recv(65536):
                if asking and b"events.subscribe" in data:
                    asking.set()
                to.sendall(data)
                if asked and asked.is_set():
                    self.subscribed.set()
            to.shutdown(socket.SHUT_WR)
        except OSError:
            pass


def waiting(env, *argv, **options):
    """rex wait, once the core will tell it what happens"""
    relay = Relay()
    p = subprocess.Popen([CLI, "wait", *argv], env=full({**env, "DC_SOCKET": relay.path}), stdout=subprocess.PIPE, stderr=subprocess.PIPE, **options)
    while p.poll() is None and not relay.subscribed.wait(0.02):
        pass
    return p


def listing_checks(sock):
    for argv in (["ls"], ["session", "ls"], ["ls", "--json"], ["ls", "-q"], ["ls", "--quiet"], ["ls", "--json", "-q"], ["ls", "--quiet", "-q"]):
        both(*argv, fast=True)
    for argv in (["ls", "--short=false"], ["ls", "--short=no", "-q"], ["ls", "--short=maybe"], ["ls", "--json=false"], ["ls", "-qv"], ["ls", "-qz"],
                 ["ls", "--nope"], ["ls", "-z"], ["ls", "extra"], ["ls", "--", "x"], ["ls", "-h"], ["ls", "--help"], ["session", "ls", "--help"],
                 ["ls", "--color"], ["ls", "--timeout", "soon"], ["ls", "--timeout=0", "-q"], ["ls", "-S", sock, "-q"], ["ls", "-q", "--server=unix://" + sock],
                 ["ls", "--autostart=false"], ["ls", "-S", "box"], ["ls", "ls"], ["ls", ""], ["ls", "-"]):
        both(*argv, fast=False)
    for argv in (["-S", sock, "ls", "-q"], ["-S=" + sock, "ls", "-q"], ["-v", "ls"], ["--timeout", "1m30s", "ls"], ["--color=never", "ls"], ["-x", "ls"]):
        both(*argv, fast=False)
    both("ls", "-q", env={"DC_SESSION": "elsewhere", "REX_SERVER": sock}, fast=False)
    both("ls", "-q", env={"DC_SESSION": "elsewhere", "DC_SOCKET": sock}, fast=True)
    both("ls", env={"DC_SESSION": "x" * 120}, fast=False, name="ls with a session name too long for a socket")
    both("ls", env={"DC_SESSION": "../up"}, fast=False)
    for more in ({"LANG": "C"}, {"LANG": None}, {"LANG": "xx_XX.ISO-8859-1"}, {"LC_ALL": "en_US.UTF-8"}, {"PYTHONIOENCODING": "ascii"}):
        both("ls", env=more)
        both("ls", "--json", env=more)
    os.makedirs(D + "/config2/dactyl-core", exist_ok=True)
    with open(D + "/config2/dactyl-core/config.toml", "w") as f:
        f.write(f'# socket = "/no"\nsocket = "{sock}" # here\n')
    both("ls", "-q", env={"DC_SESSION": "elsewhere", "XDG_CONFIG_HOME": D + "/config2"}, fast=True, name="ls with a socket in config.toml")


def compare():
    both("ls", fast=True, name="ls with no sessions")
    both("ls", "--json", fast=True, name="ls --json with no sessions")
    both("send", "x")
    both("wait", "nothing")
    work = new("new", "work", "--window", "main", "--", "sh", "-c", "echo one; echo two; exec sleep 600")
    new("new", "w\u00f6rk \u00e9 \U0001f600 \"q\" \\ \u200b", "--", "sleep", "600")
    dup = [new("new", "dup", "--", "sleep", "600") for _ in range(2)]
    second = json.loads(py("window", "new", "-s", "work", "extra", "--json", "--", "sleep", "600"))
    third = json.loads(py("split", "-s", "work", "-w", "1", "--label", "logs", "--json", "--", "sh", "-c", "printf 'log  \\n\\n'; exec sleep 600"))
    odd = new("new", "odd", "--", "sleep", "600")["block_ids"][0]
    py("block", "rename", odd, "\u00c9t\u00e9 \u0130")
    kept = new("new", "keeper", "--keep-open", "--", "sh", "-c", "echo kept; exit 3")["block_ids"][0]
    call("terminal.run", {"argv": ["sleep", "600"], "cwd": "/", "no_parent": True})
    time.sleep(0.5)
    sid, wid, bid, log = work["session_id"], work["window_id"], work["block_ids"][0], third["block_ids"][0]

    listing_checks(SOCK)

    for argv in (["-b", bid], ["-b", bid[6:]], ["-b", "logs"], ["-b", "LOGS", "--trim"], ["-b", "logs", "--unwrap"], ["-blogs"], ["-b=logs"], ["--block=logs"],
                 ["-b", "logs", "--format", "vt"], ["-b", "logs", "--format=html", "--trim"], ["-s", "work", "-b", "logs", "--trim"], ["-b", kept],
                 ["-s", sid, "-b", "logs"], ["-s", sid[-6:], "-b", "logs"], ["-s", bid, "-b", "logs"], ["-b", "\u00e9T\u00c9 i\u0307"], ["-b", "nope", "-b", "logs"]):
        both("capture", *argv, fast=True)
    both("block", "capture", "-b", "logs", fast=True)
    for argv in (["-b", "logs", "--format", "png"], ["-b", "nothere"], ["-s", "work"], ["-s", "work", "-w", "2"], ["-s", "work", "-w", "1"], ["-w", "main"],
                 ["-w", wid], ["-s", "dup"], ["-s", "nothere"], ["-s", "dup", "-b", "logs"], ["-s", "work", "-w", "9", "-b", "logs"], ["-w", "extra", "-b", "logs"],
                 ["-b", "block:nothere"], ["-b", ""], [], ["-b", "t"], ["--trim", "extra"], ["-b", "logs", "extra"], ["-b"], ["-b", "logs", "--trim=true"]):
        both("capture", *argv, fast=False)
    for env in ({"REX_BLOCK": log}, {"REX_BLOCK": "block:t99"}, {"REX_SESSION": "work"}, {"DC_TERMINAL_ID": log[6:], "DC_SESSION": None, "DC_SOCKET": SOCK}):
        both("capture", env=env, fast=False)
    both("capture", "-b", "logs", env={"REX_BLOCK": bid}, fast=True)
    check("bytes that are not text", *(run([CLI.encode(), b"capture", b"-b", b"\xff\xfe"], env) for env in (SLOW, {})))

    # the window's document: names, order, a placed terminal, an unnamed space
    def document(value):
        now = call("doc.get", {"name": "herdr-app"}) or {}
        call("doc.set", {"name": "herdr-app", "version": now.get("version") or 0, "value": value})
    tabs = [{"id": second["window_id"][7:], "name": "tab two", "root": {"type": "row", "children": [{"content": {"terminal": log[6:]}}, {"content": None}]}},
            {"id": wid[7:], "name": None, "root": {"content": {"terminal": bid[6:]}}}]
    usual = [{"id": dup[1]["session_id"][8:], "name": "From Window", "tabs": []}, {"id": sid[8:], "name": "", "tabs": tabs}]
    for name, value, fast in (("usual", {"spaces": usual}, True), ("empty", {}, True), ("null spaces", {"spaces": None}, True), ("a list", [], True),
                              ("two spaces of one id", {"spaces": usual + usual[:1]}, False), ("a space that is no object", {"spaces": [7, *usual]}, True),
                              ("moved", {"spaces": [{"id": "sp-other", "name": "Moved", "tabs": [{"id": "tb-x", "root": {"content": {"terminal": log[6:]}}}]}]}, True)):
        document(value)
        for argv in (["ls"], ["ls", "--json"], ["capture", "-s", "from window", "-b", "logs"], ["capture", "-s", "work", "-b", "logs"], ["capture", "-s", "moved", "-b", "logs"]):
            both(*argv, fast=fast if argv[0] == "ls" else None, name=f"with a document, {name}: " + " ".join(argv))
    document({"spaces": [{"id": sid[8:], "name": "a\x1b]0;b\x07", "tabs": []}]})
    both("ls", fast=False, name="ls with a control character in a name")
    both("ls", "--json", fast=True, name="ls --json with a control character in a name")
    document(None)

    # typing: a program that prints what it reads, byte for byte
    def ready(name, body, *flags):
        def make():
            block = new("new", name, *flags, "--", "sh", "-c", "stty raw -echo; echo ready; " + body)["block_ids"][0]
            shows(block, "ready")
            return block
        return make
    raw, end = ready("typing", "exec od -An -c -v"), "~" * 40

    def typed(b):
        """all that arrived before a mark typed after it. od prints lines of 16 bytes, so one of 32 marks is full"""
        run([CLI, "send", "-b", b, "#" * 32], ASIDE)
        line = "   #" * 16
        return shows(b, line).split(line)[0]
    for name, argv, stdin in (("text", ["a b\u00e9'\"$x\x1b[A" + end], b""), ("stdin", [], b"one\ntwo\r\nthree\r" + end.encode()), ("block send", ["-s", "typing", end], b""),
                              ("submit", ["--submit", "line\n" + end], b""), ("submit stdin", ["--submit"], b"piped\n\n" + end.encode() + b"\n")):
        pair("send " + name, raw, lambda env, b: run([CLI, "send", "-b", b, *(argv[2:] if "-s" in argv else argv)], env, stdin), typed)
    for name, argv in (("dash", ["-"]), ("empty", [""]), ("nothing on stdin", [])):
        pair("send " + name, raw, lambda env, b: run([CLI, "send", "-b", b, *argv], env), typed)
    for argv in ([], ["--submit"]):
        def crash(env, b):
            code, out, err = run([CLI, "send", "-b", b, *argv], env, b"ok \xff\xfe no")
            return code, out, err
        pair(f"send {argv} bytes that are not text", raw, crash, typed, fast=False)
    long = b"0123456789" * 20000
    pair("send 200 kb to a program that is not reading yet", ready("sink", "sleep 1; head -c 200000 | cksum", "--keep-open"),
         lambda env, b: run([CLI, "send", "-b", b], env, long), lambda b: shows(b, " 200000"))
    pair("send 2 mb to a program that echoes it", ready("echo", "head -c 2000000 | tee /dev/tty | cksum", "--keep-open"),
         lambda env, b: run([CLI, "send", "-b", b], env, long * 10), lambda b: re.findall(r"\d+ 2000000", shows(b, " 2000000", 30)))
    quits = lambda: new("new", "quits", "--", "sh", "-c", "read x")["block_ids"][0]
    pair("send that ends the program", quits, lambda env, b: run([CLI, "send", "-b", b, "x\n"], env))
    pair("send --submit that ends the program", quits, lambda env, b: run([CLI, "send", "--submit", "-b", b, "x"], env))
    for argv in (["a", "b"], ["-b", "nothere", "x"], ["-b"], ["--submit", "-b", kept, "x"], ["-b", kept, "x"], ["--help"], ["--submit=maybe", "x"], ["-s", "dup", "x"],
                 ["-b", "logs", "--", "x"], ["x"], ["-b", "logs", "-w", "1", ""]):
        both("send", *argv)

    # waiting
    for name, body, argv in (("7", "read x; exit 7", ["--json"]), ("0", "read x", ["--json"]), ("plain", "read x; exit 2", []), ("200", "read x; exit 200", []),
                             ("signal", "read x; kill -9 $$", ["--json"]), ("--for", "sleep 600", ["--for", "300ms", "--json"]), ("--for 0", "sleep 600", ["--for", "0"]),
                             ("--for in time", "read x; exit 4", ["--for=30s"]), ("-s", "read x; exit 5", ["-s", "waits"])):
        made = []
        make = lambda: (made.append(new("new", "waits", "--", "sh", "-c", body)), made[-1]["block_ids"][0])[1]

        def act(env, b):
            p = waiting(env, *argv, b)
            if body.startswith("read"):
                call("terminal.send", {"terminal": b[6:], "text": "\n", "force": True})
            out, err = p.communicate(timeout=60)
            run([CLI, "kill", made[-1]["session_id"]], ASIDE)
            return p.returncode, out, err
        pair("wait " + name, make, act)
    for kind in ("session", "window", "removed"):
        def act(env, made):
            target = {"window": ["-s", "goes", "1"], "session": ["goes"], "removed": [made["block_ids"][0]]}[kind]
            p = subprocess.Popen([CLI, "wait", "--json", *target], env=full(env), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            time.sleep(0.5)
            running = p.poll() is None
            py("kill", made["session_id"])
            out, err = p.communicate(timeout=10)
            return running, p.returncode, out.decode().replace(made["session_id"], "SESSION").replace(made["window_id"], "WINDOW"), err
        pair("wait for a " + kind, lambda: new("new", "goes", "--", "sleep", "600"), act, fast=kind == "removed")
    for argv in ([kept], ["--json", kept], ["-s", "keeper", kept]):
        both("wait", *argv, fast=True)

    def killed(b, how):
        """b's program, by a signal, and then the shell that the core starts in its place"""
        def pid():
            return call("terminal.get", {"terminal": b[6:]})["pid"]
        was = pid()
        os.kill(was, how)
        for name, done in (("just now", lambda: pid() != was), ("and replaced by a shell", lambda: pid() not in (was, None))):
            end = time.monotonic() + 30
            while not done() and time.monotonic() < end:
                time.sleep(0.02)
            yield name
    ended = (1, b'{"exit_code":1,"error":"exit status 1"}\n', b"")
    for how in (signal.SIGKILL, signal.SIGTERM):
        b = new("new", "killed", "--", "sleep", "600")["block_ids"][0]
        for when in killed(b, how):
            for env in (SLOW, {}):
                started()
                check(f"wait for a program ended by {how.name} {when} {env}", ended, run([CLI, "wait", "--json", "--for", "20s", b], env))
                check(f"wait for a program ended by {how.name} {when} {env}: answered by the core", not env, not started())
    b = new("new", "plain")["block_ids"][0]
    for when in ("at first", *list(killed(b, signal.SIGKILL))[1:]):
        for env in (SLOW, {}):
            check(f"wait for a plain shell, {when} {env}", (1, b"", b""), run([CLI, "wait", "--json", "--for", "300ms", b], env))
    for argv in (["nothere"], [], ["logs", "b"], ["--for", "1x", "logs"], ["-s", "work", "nothere"], ["-s", "nothere", "logs"], ["-s", "dup", "logs"], ["dup"],
                 ["--for", "200ms", "work"], ["--for", "200ms", "--json", "-s", "work", "1"], ["--help"], ["--for", "200ms", "-w", "9", "logs"]):
        both("wait", *argv, fast=False)

    def interrupted(env, ignored=False):
        ignore = (lambda: signal.signal(signal.SIGINT, signal.SIG_IGN)) if ignored else None
        p = waiting(env, "--for", "2s" if ignored else "30s", "logs", preexec_fn=ignore)
        p.send_signal(signal.SIGINT)
        return p.communicate(timeout=60), p.returncode
    check("ctrl+c during wait", interrupted(SLOW), interrupted({}))
    check("ctrl+c that the caller ignores", interrupted(SLOW, True), interrupted({}, True))

    def quit_at(ms):
        p = subprocess.Popen([CLI, "wait", "--for", "5s", "logs"], env=full(SLOW), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        time.sleep(ms / 1000)
        p.send_signal(signal.SIGINT)
        return p.communicate(timeout=60)[1], p.returncode
    # python can print a traceback, or drop the signal, until the script has set its own handler
    with open(CLI) as f:
        guard = next(n for n, line in enumerate(f, 1) if "_signal.signal(" in line)
    for ms in (0, 5, 10, 20, 40, 80, 160, 320):
        said = [quit_at(ms) for _ in range(20)]
        late = [err for err, _ in said if b'rex-cli/rex"' in err or any(int(n) > guard for n in re.findall(rb'rex-cli/dactyl", line (\d+)', err))]
        check(f"ctrl+c {ms} ms after rex starts", [], late)

    for argv in (["ls"], ["config", "check"], ["skill", "show"], ["help"]):
        p = subprocess.run(["sh", "-c", 'exec "$@" >&-', "sh", CLI, *argv], env=full(SLOW), stderr=subprocess.PIPE)
        check(f"{argv} with stdout closed", (0, b""), (p.returncode, p.stderr))

    def into(env, target, *argv):
        if target == "closed":
            r, out = os.pipe()
            os.close(r)
        else:
            out = os.open(target, os.O_WRONLY)
        p = subprocess.Popen([CLI, *argv], env=full(env), stdout=out, stderr=subprocess.PIPE)
        os.close(out)
        return p.communicate(timeout=5)[1], p.returncode
    for target in ("closed", "/dev/full"):
        for argv in (["ls"], ["ls", "--json"], ["capture", "-b", "logs"], ["wait", "--json", kept]):
            check(f"{argv} into {target}", into(SLOW, target, *argv), into({}, target, *argv))
    for argv in (["skill", "show"], ["ls", "--help"], ["config", "check"]):
        check(f"{argv} into closed", (b"", 0), into(SLOW, "closed", *argv))

    def on_terminal(env, *argv):
        import pty
        main, side = pty.openpty()
        p = subprocess.Popen([CLI, *argv], env=full(env), stdin=side, stdout=side, stderr=side)
        os.close(side)
        out = b""
        try:
            while chunk := os.read(main, 65536):
                out += chunk
        except OSError:
            pass
        os.close(main)
        return p.wait(5), out
    for argv in (["ls"], ["ls", "--json"], ["capture", "-b", "logs"], ["wait", "--json", kept]):
        check(f"{argv} in a terminal", on_terminal(SLOW, *argv), on_terminal({}, *argv))


class FakeCore(threading.Thread):
    """a dactyl-core that answers with what it is told to. None: it hangs up"""

    def __init__(self, answers):
        super().__init__(daemon=True)
        self.answers = {"terminal.list": {"terminals": [{"address": "t1", "state": "live", "labels": {"rex.label": "one", "herdr.space": "sp1"}}]}, "doc.get": None, **answers}
        self.path = f"{D}/r/fake{len(os.listdir(D + '/r'))}.sock"
        self.listener = socket.socket(socket.AF_UNIX)
        self.listener.bind(self.path)
        self.listener.listen(16)
        self.start()

    def run(self):
        while True:
            threading.Thread(target=self.serve, args=(self.listener.accept()[0],), daemon=True).start()

    def serve(self, conn):
        with conn, conn.makefile("rb") as lines:
            for line in lines:
                ask = json.loads(line)
                if ask["method"] not in self.answers:
                    answer = {"error": {"code": -32601, "message": "unknown method", "data": {"kind": "unknown_method"}}}
                elif self.answers[ask["method"]] == "hang up":
                    return
                elif self.answers[ask["method"]] == "silence":
                    continue
                elif "error" in (self.answers[ask["method"]] or {}):
                    answer = self.answers[ask["method"]]
                else:
                    answer = {"result": self.answers[ask["method"]]}
                conn.sendall(json.dumps({"jsonrpc": "2.0", "id": ask["id"], **answer}).encode() + b"\n")


def cores():
    """an older core, a newer launcher, and cores that refuse, hang up or say nothing"""
    def refuse(kind):
        return {"error": {"code": -32000, "message": f"because {kind}", "data": {"kind": kind}}}
    old = script("old-dcore", f'case "$1" in dactyl-cli) echo "error: unrecognized subcommand" >&2; exit 2 ;; esac\nexec {CORE} "$@"')
    both("ls", env={"REX_DCORE": old}, fast=False, name="a dcore from before this")
    noisy = script("noisy-dcore", 'echo yes no')
    both("capture", "-b", "x", env={"REX_DCORE": noisy}, fast=False, name="a dcore that says something else")
    both("ls", env={"REX_DCORE": D + "/bin/no-such"}, fast=False, name="no dcore")
    # the same words whether it was gone before the request or read it first
    loader = importlib.machinery.SourceFileLoader("rexcli", HERE + "/rex")
    rex = importlib.util.module_from_spec(importlib.util.spec_from_loader("rexcli", loader))
    loader.exec_module(rex)
    for name, body, want in (("something else", "echo yes no", "rex: {} did not answer as dactyl-core does"),
                             ("why it cannot", "echo because >&2; exit 2", "rex: dactyl-core closed the connection: because")):
        for early in (True, False):
            path = script("brief-dcore", body if early else "read x; " + body)
            core = rex.Core(types.SimpleNamespace(dcore=path, core_env=lambda: full(None), opts={}, timeout=10))
            if early:
                core.proc.wait()
            try:
                got = core.call("hello")
            except (rex.Fail, ValueError) as e:
                got = getattr(e, "code", None), str(e)
            core.close()
            check(f"a dcore that says {name} and is gone {'before' if early else 'after'} the request", (4, want.format(path)), got)
    check("another edition", (1, b"no\n", b""), run([CORE, "dactyl-cli", "check", "0"]))
    check("used by hand", 2, run([CORE, "dactyl-cli"])[0])
    away = {"PATH": D + "/only:/usr/bin:/bin"}
    os.makedirs(D + "/only")
    shutil.copy(D + "/bin/python3", D + "/only/python3")
    os.symlink(os.path.realpath(CORE), D + "/only/dactyl-core")
    if not shutil.which("dcore", path="/usr/bin:/bin"):
        both("ls", env=away, fast=True, name="only dactyl-core on PATH, as a system package leaves it")

    ls, one = ["ls", "--json"], ["-b", "one"]
    text = {"read_formats": {"hello": {"features": ["read_formats"]}, "terminal.read": {"text": "plain text"}}}
    for name, argv, answers, fast in (
            ("no read_formats", ["capture", *one], {"hello": {"features": []}, "terminal.read": {"text": "plain text"}}, False),
            ("a machine that ignores the format", ["capture", *one], text["read_formats"], False),
            ("no framed mode", ["send", *one, "x"], {"hello": {}, "terminal.get": {"cols": 80, "rows": 24}}, False),
            ("no document", ls, {"doc.get": refuse("internal")}, True),
            ("a refused list", ls, {"terminal.list": refuse("internal")}, True),
            ("a list that hangs up", ls, {"terminal.list": "hang up"}, False),
            ("a refused text", ["send", "--submit", *one, "x"], {"terminal.send": refuse("blocked")}, True),
            ("a text for a terminal that is gone", ["send", "--submit", *one, "x"], {"terminal.send": refuse("not_found")}, True),
            ("a text it calls wrong", ["send", "--submit", *one, "x"], {"terminal.send": refuse("usage")}, True),
            ("a core that hangs up on a text", ["send", "--submit", *one, "x"], {"terminal.send": "hang up"}, True),
            ("a refused wait", ["wait", "one"], {"events.subscribe": refuse("internal")}, True),
            ("a wait that hangs up", ["wait", "one"], {"events.subscribe": "hang up"}, False),
            ("no answer", ls, {"terminal.list": "silence"}, True)):
        both(*argv, env={"DC_SOCKET": FakeCore(answers).path}, fast=fast, name="fake core, " + name)

    # with no core running, both start one
    for env, session in ((SLOW, "auto1"), ({}, "auto2")):
        got = run([CLI, "ls", "--json"], {"DC_SESSION": session, **env})
        run([CORE, "server", "stop"], {"DC_SESSION": session})
        check(f"ls starts a core {env}", (0, b'{"sessions":[]}\n'), got[:2])


def start(body, space):
    """a terminal in a session, without the cost of a command line"""
    labels = {"herdr.space": space, "herdr.tab": space, "rex.session": space, "rex.keep_open": "1"}
    return "block:" + call("terminal.run", {"argv": ["sh", "-c", body], "cwd": "/", "no_parent": True, "labels": labels})["address"]


def bench(rounds=9, each=10):
    null = os.open(os.devnull, os.O_RDWR)
    sides = {"python": (CLI, SLOW), "core": (CLI, {})}
    if os.environ.get("BEFORE"):
        sides = {"before": (os.environ["BEFORE"], {}), **sides}

    def show(name, times):
        cells = [f"{statistics.median(v):.2f} ({min(v):.2f}-{max(v):.2f})" for v in times.values()]
        print(f"| {name} | " + " | ".join(cells) + " |", flush=True)

    def turns(name, argv, each=each):
        times = {k: [] for k in sides}
        for turn in range(rounds + 1):
            for k, (cli, env) in sides.items():
                for _ in range(each if turn else 1):
                    begin = time.perf_counter()
                    pid = os.posix_spawn(cli, [cli, *argv], full(env), file_actions=[(os.POSIX_SPAWN_DUP2, null, 0), (os.POSIX_SPAWN_DUP2, null, 1)])
                    status = os.waitpid(pid, 0)[1]
                    if status:
                        sys.exit(f"{argv} ended with {status}")
                    if turn:
                        times[k].append((time.perf_counter() - begin) * 1000)
        show(name, times)

    print(f"load {os.getloadavg()}\n| ms | " + " | ".join(sides) + " |\n| ---" + " | ---" * len(sides) + " |")
    sink = "stty raw -echo; exec cat >/dev/null"
    shell, line, page, kept = start(sink, "typed"), start(sink, "submitted"), start("seq 2000; exec sleep 600", "page"), start("exit 0", "kept")
    time.sleep(0.5)
    turns("ls --json", ["ls", "--json"])
    turns("send TEXT", ["send", "-b", shell, "hello"])
    turns("send --submit TEXT", ["send", "--submit", "-b", line, "hello"], 2)
    turns("wait, already ended", ["wait", kept])
    turns("capture, 2000 lines", ["capture", "-b", page])
    turns("window ls (always python)", ["window", "ls", "-A"])
    times = {k: [] for k in sides}
    for n in range(7):
        for k, (cli, env) in sides.items():
            blocks = [start("read x; echo got $x; exit 3", f"loop{n}") for _ in range(50)]
            time.sleep(0.3)
            begin = time.perf_counter()
            for i, b in enumerate(blocks):
                done = [subprocess.run([cli, *argv], env=full(env), stdin=null, stdout=subprocess.PIPE)
                        for argv in (["send", "-b", b, f"go {i}\n"], ["wait", b], ["capture", "-b", b, "--trim"])]
                if f"got go {i}" not in done[2].stdout.decode() or done[1].returncode != 3:
                    sys.exit(f"{k} round {i}: {done}")
            times[k].append((time.perf_counter() - begin) * 1000)
            for b in blocks:
                call("terminal.rm", {"terminal": b[6:]})
    show("50 rounds of send, wait, capture", times)
    print(f"load {os.getloadavg()}")


found = shutil.which("dcore") or sys.exit("test_fast.py needs dcore on PATH")
for folder in ("home", "config", "state", "data", "cache", "bin", "app", "work", "tmp"):
    os.makedirs(f"{D}/{folder}")
os.makedirs(D + "/r", 0o700)
script("systemctl", "exit 0")
os.symlink(os.path.realpath(found), CORE)
if sys.argv[1:] != ["bench"]:
    script("python3", f': >{STARTED}\nexec {sys.executable} "$@"')
pid = json.loads(run([CORE, "server", "start", "--json"])[1])["pid"]
try:
    with open(CLI) as f:
        edition = re.search(r"dactyl-cli check (\d+)", f.read())[1]
    if run([CORE, "dactyl-cli", "check", edition])[1] != b"yes\n":
        sys.exit("this dcore does not answer for the launcher: nothing to compare")
    if sys.argv[1:] == ["bench"]:
        bench()
    else:
        compare()
        cores()
finally:
    run([CORE, "server", "stop"])
    try:
        os.kill(pid, 15)
    except OSError:
        pass
    shutil.rmtree(D, ignore_errors=True)
if sys.argv[1:] != ["bench"]:
    print(f"passed {passed}, failed {failed}")
sys.exit(bool(failed))
