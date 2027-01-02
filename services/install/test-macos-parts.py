#!/usr/bin/env python3
"""the parts of Dactyl that ask the system something, on a real mac: processes, ports, notices, launchd, lua, the browser pane, terminals

  test-macos-parts.py <releases folder> <out> [part]...

for a throwaway machine: it starts a launchd job for this user and shows a notification. every part runs, and the last lines say
which failed. needs node, and luajit for the lua parts
"""
import ast
import json
import os
import plistlib
import pty
import re
import resource
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
LUA = REPO / "compat" / "rex-lua"
sys.dont_write_bytecode = True
sys.path[:0] = [str(LUA), str(REPO / "clients" / "linux" / "setup"), str(REPO / "clients" / "linux" / "browser")]

D = Path(tempfile.mkdtemp(prefix="dmp.", dir="/tmp")).resolve()
ENV = {}
OUT = None
PARTS = []


# all parts together, in seconds. the step in macos.yml has a little more
TOTAL = 2400


def part(seconds):
    def keep(f):
        f.seconds = seconds
        PARTS.append(f)
        return f
    return keep


class Late(BaseException):
    """not an Exception, so that nothing in a part takes it for its own"""


def late(*_):
    # what a part does on its way out has a limit too
    signal.alarm(30)
    raise Late


def check(name, ok, got=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else ": %r" % (got,)), flush=True)
    if not ok:
        check.failed += 1


def until(true, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        if true():
            return True
        time.sleep(0.1)
    return bool(true())


def run(*argv, timeout=60, env=None, **options):
    p = subprocess.run([str(a) for a in argv], env=env or ENV, capture_output=True, text=True, errors="replace", timeout=timeout, **options)
    return p.returncode, p.stdout, p.stderr


def out(*argv, **options):
    code, said, wrong = run(*argv, **options)
    if code:
        raise RuntimeError("%s ended with %d: %s%s" % (argv[0], code, said, wrong))
    return said


def suite(name, *argv, seconds=300, env=None):
    """a test of the repository, whole. its output goes to a file and its end to the log"""
    log = OUT / (name + ".log")
    print("     %s, at most %d s" % (name, seconds), flush=True)
    began = time.time()
    with open(log, "w") as f:
        p = subprocess.Popen([str(a) for a in argv], env=env or ENV, cwd=REPO, stdin=subprocess.DEVNULL, stdout=f, stderr=f, start_new_session=True)
        try:
            code = p.wait(seconds)
        except subprocess.TimeoutExpired:
            # python says where it was
            os.killpg(p.pid, signal.SIGABRT)
            time.sleep(2)
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            code = "none in %d s" % seconds
        except Late:
            os.killpg(p.pid, signal.SIGKILL)
            print("     " + "\n     ".join(log.read_text(errors="replace").splitlines()[-20:]), flush=True)
            raise
    text = log.read_text(errors="replace")
    lines = text.splitlines()
    shown = [line for line in lines if re.search(r"FAIL|Error|Traceback|not ok", line)][:60] + lines[-60 if isinstance(code, str) else -6:] if code else lines[-3:]
    print("\n".join("     " + line[:300] for line in shown))
    check("%s: %d ok, %.0f s" % (name, len(re.findall(r"^ok ", text, re.M)), time.time() - began), code == 0, code)


def prepare(dist):
    for name in ("bin", "h", "t", "core"):
        (D / name).mkdir()
    archive = next(Path(dist).glob("core/**/*macos-aarch64*.tar.gz"))
    with tarfile.open(archive) as t:
        t.extractall(D / "core")
    core = next(D.glob("core/**/Contents/MacOS/dactyl-core"))
    for name in ("dactyl-core", "dcore"):
        (D / "bin" / name).symlink_to(core)
    # the python of the command line tools comes before any other
    (D / "bin" / "python3").symlink_to("/usr/bin/python3")
    for tool in ("node", "luajit"):
        if shutil.which(tool):
            (D / "bin" / tool).symlink_to(shutil.which(tool))
    # linux's script command takes the command another way
    (D / "bin" / "script").write_text("#!/usr/bin/python3\nimport os, sys\nsys.path.insert(0, %r)\nfrom harness import IN_TTY\n"
                                      "os.execv(sys.executable, [sys.executable, '-c', IN_TTY, 'sh', '-c', sys.argv[2]])\n" % str(LUA / "tests"))
    (D / "bin" / "script").chmod(0o755)
    # macos has no timeout or setsid command, and the tests use both
    (D / "bin" / "setsid").write_text("#!/usr/bin/python3\nimport os, sys\nif os.getpgrp() == os.getpid() and os.fork():\n    os._exit(0)\n"
                                      "os.setsid()\nos.execvp(sys.argv[1], sys.argv[1:])\n")
    (D / "bin" / "setsid").chmod(0o755)
    (D / "bin" / "timeout").write_text("#!/usr/bin/python3\nimport subprocess, sys\ntry:\n    sys.exit(subprocess.run(sys.argv[2:], timeout=float(sys.argv[1])).returncode)\n"
                                       "except subprocess.TimeoutExpired:\n    sys.exit(124)\n")
    (D / "bin" / "timeout").chmod(0o755)
    ENV.update(HOME=str(D / "h"), USER=os.environ.get("USER", ""), LOGNAME=os.environ.get("USER", ""), TMPDIR=str(D / "t"), LANG="en_US.UTF-8",
               TERM="xterm-256color", SHELL="/bin/bash", PATH="%s/bin:/usr/bin:/bin:/usr/sbin:/sbin" % D, PYTHONDONTWRITEBYTECODE="1", PYTHONFAULTHANDLER="1", PYTHONUNBUFFERED="1")


@part(60)
def syntax():
    bad = []
    names = subprocess.run(["git", "-C", str(REPO), "ls-files", "compat", "clients", "agents", "services"], capture_output=True, text=True).stdout.split("\n")
    files = [REPO / n for n in names if n]
    scripts = [f for f in files if f.suffix == ".py" or not f.suffix and f.is_file() and f.open("rb").readline().startswith(b"#!/usr/bin/env python3")]
    for f in scripts:
        try:
            ast.parse(f.read_text())
        except SyntaxError as e:
            bad.append("%s: %s" % (f, e))
    check("%d python files parse in %s" % (len(scripts), sys.version.split()[0]), scripts and not bad, bad)


@part(60)
def processes():
    import hostos
    import macproc
    held = D / "held.txt"
    held.write_text("x" * 100)
    Path(str(held) + ".log").write_text("z" * 10)
    code = """import os, sys, time
f = open(sys.argv[1]); f.seek(42)
a = open(sys.argv[1] + ".log", "a"); a.write("y" * 7); a.flush()
print("up", os.ttyname(0), flush=True)
x = sum(range(20000000))
time.sleep(60)"""
    pid, fd = pty.fork()
    if not pid:
        os.chdir("/usr")
        os.execve("/usr/bin/python3", ["python3", "-c", code, str(held), ""], dict(ENV, OSC7577_TOKEN="a=b c"))
    try:
        tty = os.read(fd, 100).decode().split()[1]
        p = macproc.process(pid)
        print("    ", p, macproc.program(pid))
        check("a process, its parent, user and group", (p.pid, p.ppid, p.uid, p.group, p.front) == (pid, os.getpid(), os.getuid(), pid, pid), p)
        check("when it started", abs(p.started - time.time()) < 20, p.started)
        check("its terminal", macproc.tty(p.device) == tty, (macproc.tty(p.device), tty))
        check("its folder", macproc.folder(pid) == "/usr", macproc.folder(pid))
        args, env = macproc.arguments(pid)
        check("its arguments", args[-2:] == [str(held), ""], args)
        check("its environment", env.get("OSC7577_TOKEN") == "a=b c", sorted(env))
        files = [(path, at) for _, path, at in macproc.files(pid)]
        check("a file it has open and how far it is in it", (str(held), 42) in files, files)
        check("one it adds lines to", (str(held) + ".log", 17) in files, files)
        until(lambda: macproc.cpu_seconds(pid) > 0.05, 5)
        check("its time on the processor", 0.05 < macproc.cpu_seconds(pid) < 60, macproc.cpu_seconds(pid))
    finally:
        os.kill(pid, signal.SIGKILL)
        # before the wait: a program on macos does not end while its terminal has output that nobody reads
        os.close(fd)
        os.waitpid(pid, 0)
    child = subprocess.Popen(["/bin/sleep", "60"], stdout=subprocess.PIPE)
    try:
        import sandbox
        # with system integrity protection on, macos hides the environment of its own programs. hosted macs have it off
        print("     %s its own programs' environment is %s" % (run("csrutil", "status")[1].strip(),
                                                                "shown" if macproc.arguments(child.pid)[1] else "hidden"))
        check("who holds the other end of a pipe", list(sandbox.mac_holders([child.stdout])) == [child.pid], list(sandbox.mac_holders([child.stdout])))
        check("what a process started", child.pid in [int(x) for x in sandbox.descendants(os.getpid())])
    finally:
        child.kill()
        child.wait()
    try:
        macproc.process(child.pid)
        check("one that ended is an error", False)
    except OSError as e:
        print("     ended:", repr(e))
        check("one that ended is an error", True)
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(D / "peer.sock"))
    server.listen(1)
    pid = os.fork()
    if not pid:
        s = socket.socket(socket.AF_UNIX)
        s.connect(str(D / "peer.sock"))
        s.recv(1)
        os._exit(0)
    conn, _ = server.accept()
    check("the process at the other end of a socket", hostos.peer(conn) == (pid, os.getuid(), os.getgid()), hostos.peer(conn))
    conn.close()
    os.waitpid(pid, 0)


@part(120)
def reporter():
    """a stand-in codex in a terminal, as the resume reporter sees it"""
    codex = D / "bin" / "codex"
    codex.write_text("#!/usr/bin/env python3\nimport time\nprint('up', flush=True)\ntime.sleep(60)\n")
    codex.chmod(0o755)
    pid, fd = pty.fork()
    if not pid:
        os.chdir("/usr")
        os.execve(str(codex), [str(codex), "--yolo"], dict(ENV, OSC7577_TOKEN="tok"))
    os.read(fd, 100)
    code = """import importlib.util, json, sys
s = importlib.util.spec_from_file_location("r", sys.argv[1]); r = importlib.util.module_from_spec(s); s.loader.exec_module(r)
print(json.dumps([[p, r.agent(p["argv"])] for p in r.processes()]))"""
    try:
        env = dict(ENV, PYTHONPATH=str(LUA))
        found = json.loads(out("python3", "-c", code, REPO / "agents/resume/dactyl-agent-resume.py", env=env))
        mine = [(p, a) for p, a in found if p["pid"] == pid]
        check("the reporter finds it, its folder and its terminal", mine and mine[0][0]["token"] == "tok" and mine[0][0]["cwd"] == "/usr"
              and mine[0][0]["tty"].startswith("/dev/ttys"), found)
        check("and what it is", mine and mine[0][1] == ["codex", ["--yolo"]], mine)
    finally:
        os.kill(pid, signal.SIGKILL)
        os.close(fd)
        os.waitpid(pid, 0)
    suite("resume-test", "python3", REPO / "agents/resume/test.py", seconds=60, env=dict(ENV, PYTHONPATH=str(LUA)))


@part(120)
def launchd():
    import agents
    home = D / "launchd"
    (home / ".claude").mkdir(parents=True)
    env = dict(ENV, HOME=str(home))
    share = home / ".local/share/dactyl"
    job = "gui/%d/%s" % (os.getuid(), agents.LABEL)
    print(out("python3", REPO / "clients/linux/setup/resume.py", env=env))
    shown = lambda: run("launchctl", "print", job)[1]  # noqa: E731
    check("launchd runs the reporter", until(lambda: "state = running" in shown()), shown()[:1500])
    pid = re.search(r"pid = (\d+)", shown())
    time.sleep(3)
    check("and it goes on running", pid and pid[0] in shown(), shown()[:1500])
    status = lambda: json.loads(out("python3", REPO / "clients/linux/setup/agents.py", "status", env=env))["reporter"]  # noqa: E731
    check("settings see it on", status() == {"ready": True, "on": True}, status())
    out("python3", REPO / "clients/linux/setup/agents.py", "off", "reporter", env=env)
    check("off ends it", status() == {"ready": True, "on": False} and until(lambda: run("kill", "-0", pid[1])[0] != 0), status())
    out("python3", REPO / "clients/linux/setup/agents.py", "on", "reporter", env=env)
    check("on starts it again", status()["on"] and until(lambda: "state = running" in shown()), shown()[:1500])
    out("python3", REPO / "clients/linux/setup/resume.py", env=env)
    check("a second install replaces it", until(lambda: "state = running" in shown()), shown()[:1500])
    shutil.copy(REPO / "services/install/uninstall.sh", share)
    print(out("sh", share / "uninstall.sh", env=env))
    check("the uninstall ends it and removes its file", not shown() and not list(home.glob("Library/LaunchAgents/*")), shown())


@part(120)
def desktop():
    suite("desktop-test", "node", REPO / "clients/linux/tools/test-desktop.mjs", seconds=60)
    # with no notifier in this home, osascript shows it
    code, said, wrong = run("sh", REPO / "clients/linux/mods/dactyl-toast/notify-mac.sh", "--wait", "", "", "-t", 'a "quote" & <b>')
    check("osascript takes a notice's title and text as arguments", code == 0, said + wrong)
    code, said, wrong = run("osascript", "-e", "on run argv", "-e", 'return (item 1 of argv) & "|" & (item 2 of argv)', "-e", "end run", "--", "-t", 'a "q" <b>')
    print("     arguments as it reads them:", repr(said), wrong)
    check("and reads them unchanged", said.strip() == '-t|a "q" <b>', said)
    (D / "note.txt").write_text("hello\n")
    script = re.search(r"MAC_OPEN = `(.*?)`", (REPO / "clients/linux/shared/dactyl-desktop.js").read_text(), re.S)[1]
    for target in (D / "note.txt", D / "bin" / "timeout", D):
        code, said, wrong = run("sh", "-c", script, "sh", target)
        check("open takes %s" % target.name, code == 0, said + wrong)
    clip = re.search(r"const CLIP = ((?:.|\n)*?);\n", (REPO / "clients/linux/mods/dactyl-go/main.js").read_text())[1]
    clip = json.loads(out("node", "-p", "JSON.stringify(%s)" % clip))
    code, said, wrong = run("sh", "-c", clip, "sh", "copied \u00e9 text")
    check("copying reaches the clipboard", code == 0 and out("pbpaste") == "copied \u00e9 text", (code, wrong))


# what is in the windows of the notification center. with words, presses what has one of them as its name or action
SEEN = """function run(words) {
  const get = (f) => { try { return f(); } catch (e) { return undefined; } };
  const out = [];
  let done = "";
  const walk = (e, depth) => {
    if (done || depth > 14 || out.length > 200) return;
    const acts = (get(() => e.actions()) || []).map((a) => [a, String(get(() => a.name())).split("\\n")[0].replace("Name:", ""), String(get(() => a.description()))]);
    const texts = [get(() => e.name()), get(() => e.description()), get(() => e.value())].filter((t) => typeof t === "string");
    out.push(" ".repeat(depth) + [get(() => e.role()), get(() => e.subrole()), JSON.stringify(texts), JSON.stringify(acts.map((a) => a[1]))].join(" "));
    const hit = acts.find((a) => words.includes(a[1]) || words.includes(a[2])) || (texts.some((t) => words.some((w) => t === w || t.includes(w + ","))) && acts.find((a) => a[1] === "AXPress"));
    if (hit) { hit[0].perform(); done = "pressed " + hit[1]; return; }
    for (const c of get(() => e.uiElements()) || []) walk(c, depth + 1);
  };
  let found = 0;
  for (const p of Application("System Events").processes.whose({ bundleIdentifier: "com.apple.notificationcenterui" })()) { found++; for (const w of get(() => p.windows()) || []) walk(w, 0); }
  out.push("processes of the notification center: " + found);
  return out.join("\\n") + "\\n" + done;
}"""


@part(360)
def notices():
    """the notifier app as the installer places it, in the home of the person at the screen: macos knows apps by user, not by HOME"""
    place = Path(os.environ["HOME"]) / ".dactyl-test"
    # macos keeps an answer for each identifier, so an earlier run on the same mac must not have used it
    fresh = "dev.dactyl.test%d" % time.time()
    shutil.rmtree(place, ignore_errors=True)
    said = D / "clicked"
    try:
        def lay(name, ident=None):
            home = place / name
            (home / "notifier").mkdir(parents=True)
            (home / "app").mkdir()
            app = home / "notifier/Dactyl.app"
            out("tar", "-xf", next(Path(sys.argv[1]).resolve().glob("app/**/dactyl-notifier-*.tar.gz")), "-C", home / "notifier")
            stub = home / "app/herdr-app"
            stub.write_text('#!/bin/sh\nprintf "%%s\\n" "$HERDR_APP_HOME $*" >>"%s"\n' % said)
            stub.chmod(0o755)
            if ident:
                out("plutil", "-replace", "CFBundleIdentifier", "-string", ident, app / "Contents/Info.plist")
                out("codesign", "--force", "--sign", "-", "--options", "runtime", app)
            run("/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister", "-f", app)
            return app, app / "Contents/MacOS/Dactyl"

        app, _ = lay("shipped")
        info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
        check("its name, identifier and icon", (info["CFBundleName"], info["CFBundleIdentifier"], (app / "Contents/Resources/Dactyl.icns").read_bytes()[:4])
              == ("Dactyl", "dev.dactyl.notifier", b"icns"), info)
        check("its signature", run("codesign", "--verify", "--strict", app)[0] == 0)
        _, exe = lay("quiet", fresh + ".quiet")
        time.sleep(3)
        check("the person was not asked yet", out(exe, "status").strip() == "unasked", out(exe, "status"))
        # the kind that needs no answer, which nobody gives here
        code, _, wrong = run(exe, "post", "t1", 'a "title"', "body", "/h", "t1", env=dict(ENV, DACTYL_NOTIFY_QUIET="1"))
        check("macos takes a notification", code == 0, wrong)
        check("and knows it as allowed quietly", out(exe, "status").strip() == "quiet", out(exe, "status"))
        code, _, wrong = run(exe, "remove", "t1", str(time.time()))
        check("and takes it back", code == 0, wrong)
        code, _, wrong = run(exe, "focus", "/h o", 't"1')
        asked = said.read_text() if said.exists() else ""
        check("a click's handler asks the window for that terminal", code == 0 and asked == '/h o do agent.focus {"terminal":"t\\"1"}\n', (code, wrong, asked))
        said.unlink()

        # with the question: told and not checked, unless macos shows it here and it can be answered
        run("launchctl", "kickstart", "gui/%d/com.apple.notificationcenterui" % os.getuid())
        app, exe = lay("loud", fresh + ".loud")
        time.sleep(3)
        # an answer from before, which macos no longer has
        out("defaults", "write", fresh + ".loud", "answered", "-bool", "true")
        seen = lambda *words: run("osascript", "-l", "JavaScript", "-e", SEEN, *words, timeout=90)[1].strip()  # noqa: E731
        first = subprocess.Popen([str(exe), "post", "t2", "Dactyl test", "body", "/h", "t2"], env=ENV, stderr=subprocess.PIPE, text=True)
        time.sleep(5)
        run("screencapture", "-x", OUT / "notice-question.png")
        print("     the question:\n" + seen())
        pressed = seen("Allow").splitlines()[-1:]
        answered = bool(pressed) and pressed[0].startswith("pressed")
        print("     answered:", pressed)
        wrong = first.communicate(timeout=60)[1]
        print("     the first notification ended with", first.returncode, wrong.strip())
        check("it ends with an answer or gives up", first.returncode in (0, 1, 3), first.returncode)
        print("     the answer:", out(exe, "status").strip())
        asks = lambda: run("pgrep", "-f", "%s ask" % exe)[1].split()  # noqa: E731
        if not answered:
            # macos may read denied here: only the asking process knows that there is no answer
            check("with no answer it gives up, and the question stays open", first.returncode == 1 and len(asks()) == 1, (first.returncode, asks()))
            started = time.time()
            code, _, wrong = run(exe, "post", "t3", "Dactyl test", "body", "/h", "t3")
            check("the next notification does not wait for it", code == 1 and time.time() - started < 10 and len(asks()) == 1, (code, wrong, asks()))
            for pid in asks():
                os.kill(int(pid), signal.SIGTERM)
            time.sleep(4)
            print("     the answer once nothing asks:", out(exe, "status").strip())
            started = time.time()
            code, _, wrong = run(exe, "post", "t4", "Dactyl test", "body", "/h", "t4")
            print("     a notification then ended with", code, wrong.strip(), "after %d s, asking: %s" % (time.time() - started, asks()))
            check("a question that went away is not taken for a no", code == 1, code)
            print("     asked again:", run(exe, "ask")[2].strip())
            run("pkill", "-f", "%s ask" % exe)
            if out(exe, "status").strip() == "denied":
                out("defaults", "write", fresh + ".loud", "answered", "-bool", "true")
                check("after a no from the person nothing is shown", run(exe, "post", "t5", "Dactyl test", "body", "/h", "t5")[0] == 3)
        if first.returncode == 0:
            time.sleep(2)
            run("screencapture", "-x", OUT / "notice.png")
            print("     the notification:\n" + seen())
            pressed = seen("Dactyl test").splitlines()[-1:]
            print("     clicked:", pressed)
            if pressed and pressed[0].startswith("pressed"):
                until(said.exists, 10)
                check("a real click reaches the window", said.exists() and said.read_text() == '/h do agent.focus {"terminal":"t2"}\n', said.exists() and said.read_text())
            (app / "Contents/Resources/LICENSE").write_text("another")
            out("codesign", "--force", "--sign", "-", "--options", "runtime", app)
            print("     the answer after another signature:", out(exe, "status").strip())
        _, exe = lay("gone", fresh + ".gone")
        time.sleep(3)
        asker = subprocess.Popen([str(exe), "ask"], env=ENV, stderr=subprocess.PIPE, text=True)
        time.sleep(5)
        check("the question waits", asker.poll() is None, asker.poll())
        run("pkill", "-x", "usernoted")
        try:
            told = asker.communicate(timeout=15)[1].strip()
        except subprocess.TimeoutExpired:
            asker.kill()
            told = "it went on waiting"
        print("     macos's notification service restarted during the question:", asker.returncode, told)
        check("that is not a no either", asker.returncode != 3, told)
        print("     macos's log:\n" + run("sh", "-c", "/usr/bin/log show --last 3m --style compact --predicate 'process == \"usernoted\"' | grep -iE 'dactyl|askpermissions|authoriz' | tail -n 80", timeout=120)[1])
    finally:
        run("pkill", "-f", "%s/.*Dactyl ask" % place)
        for name in ("quiet", "loud", "gone"):
            run("defaults", "delete", "%s.%s" % (fresh, name))
        shutil.rmtree(place, ignore_errors=True)


def server(session):
    """dactyl-core with no XDG_RUNTIME_DIR, as a mac has it"""
    env = dict(ENV, DC_SESSION=session)
    out("dcore", "server", "start", env=env)
    return env


def stop(env):
    for t in json.loads(out("dcore", "ls", "--all", "--json", env=env))["terminals"]:
        run("dcore", "kill", t["address"], env=env)
    run("dcore", "server", "stop", env=env)


@part(90)
def ports():
    env = server("ports")
    held = []
    try:
        for command in ("exec python3 -u -m http.server 48123 --bind 127.0.0.1", "python3 -u -m http.server 48124; :"):
            out("dcore", "run", "--bg", command, env=env)
        listed = lambda: json.loads(out("dcore", "ls", "--json", env=env))["terminals"]  # noqa: E731
        terms = [{"address": t["address"], "pid": json.loads(out("dcore", "get", t["address"], "--json", env=env))["pid"]} for t in listed()]
        code = """import * as p from "%s";
import { spawn, spawnSync } from "node:child_process";
const sh = (s, ...a) => spawnSync("sh", ["-c", s, "sh", ...a.map(String)], { encoding: "utf8" });
const terms = JSON.parse(process.argv[1]);
const r = sh(p.LIST, ...terms.map((t) => t.pid));
const old = spawn("python3", ["-m", "http.server", "48125", "--bind", "127.0.0.1"], { stdio: "ignore" });
await new Promise((d) => setTimeout(d, 3000));
const taken = [...p.takenPorts(sh(p.TAKEN).stdout)];
const runs = () => old.exitCode === null && old.signalCode === null;
sh(p.STOP, old.pid, "another time", "/none");
await new Promise((d) => setTimeout(d, 500));
const kept = runs();
const began = spawnSync("ps", ["-o", "lstart=", "-p", String(old.pid)], { env: { ...process.env, LC_ALL: "C" }, encoding: "utf8" }).stdout.trim();
sh(p.STOP, old.pid, began, "/none");
await new Promise((d) => setTimeout(d, 500));
const ended = !runs();
old.kill();
console.log(JSON.stringify({ code: r.status, err: r.stderr, raw: r.stdout, listing: p.parseListing(r.stdout).terminals, rows: p.sessionPorts(p.parseListing(r.stdout), terms), taken, kept, ended }));
""" % (REPO / "clients/linux/mods/dactyl-ports/ports.js")
        until(lambda: all(socket.socket().connect_ex(("127.0.0.1", port)) == 0 for port in (48123, 48124)), 15)
        r = json.loads(out("node", "--input-type=module", "-e", code, json.dumps(terms)))
        print(r["raw"][:1500])
        rows = {row["port"]: row for row in r["rows"]}
        check("the two ports, each in its own terminal", sorted(rows) == [48123, 48124] and rows[48123]["terminal"] != rows[48124]["terminal"], r["rows"])
        check("who can reach them", [rows.get(p, {}).get("reach") for p in (48123, 48124)] == ["loopback", "any"], r["rows"])
        check("the name of the program", rows and all("ython" in row["name"] for row in r["rows"]), r["rows"])
        check("a terminal that runs has a mark", all(t["id"] for t in r["listing"]), r["listing"])
        check("ports in use on this mac", {48123, 48124, 48125} <= set(r["taken"]), r["taken"])
        check("another start time stops nothing", r["kept"])
        check("its own does", r["ended"])
    finally:
        for p in held:
            p.kill()
        stop(env)


@part(150)
def lua():
    env = server("lua")
    config = D / "h/.config/dactyl"
    config.mkdir(parents=True)
    (D / "plug.sh").write_text('#!/bin/sh\necho "plugin up $DACTYL_FLAVOR"\nread line\n')
    (D / "plug.sh").chmod(0o755)
    (config / "init.lua").write_text('rex.block_type{ name = "t.hello", title = "Hello", draw = function() return rex.tui.text("drawn by lua") end }\n'
                                     'rex.plugin{ name = "plug", command = { "%s" }, flavors = { { flavor = "t.plug" } } }\n' % (D / "plug.sh"))
    try:
        said = out(LUA / "dactyl-lua", "do", "-e", 'return rex.call("server.status").pid', env=env)
        pid = json.loads(out("dcore", "server", "status", "--json", env=env))["pid"]
        check("a script reaches dactyl-core", said.strip() == str(pid), said)
        rex = REPO / "compat/rex-cli/rex"
        types = out("python3", rex, "block", "types", env=env)
        check("the block and the plugin are listed", "t.hello" in types and "t.plug" in types, types)
        anchor = out("python3", rex, "run", "--", "sleep", "600", env=env).strip()
        for flavor, want in (("t.hello", "drawn by lua"), ("t.plug", "plugin up")):
            code, said, wrong = run("python3", rex, "block", "new", "-b", anchor, flavor, env=env)
            screens = lambda: "".join(run("dcore", "read", t["address"], env=env)[1]  # noqa: E731
                                      for t in json.loads(out("dcore", "ls", "--json", env=env))["terminals"])
            check("%s is drawn in a terminal" % flavor, code == 0 and until(lambda: want in screens(), 15), (code, said, wrong, screens()))
        folder = D / "h/.local/state/dactyl/run"
        found = sorted(str(f.relative_to(folder)) for f in folder.glob("**/*"))
        print("     in the runtime folder:", found)
        check("its sockets are in one private folder", found and folder.stat().st_mode & 0o777 == 0o700, found)
        check("and fit in a socket's path", all(len(str(f)) < 104 for f in folder.glob("**/*")))
        print(out(LUA / "dactyl-block", "list", env=env))
    finally:
        stop(env)


@part(700)
def browser():
    import chrome
    print("     found:", chrome.find())
    check("a browser is found in Applications", chrome.find())
    suite("browser-config", "python3", REPO / "clients/linux/browser/test_config.py", seconds=60)
    suite("browser-test", "python3", REPO / "clients/linux/browser/test.py", seconds=60)
    # a home of its own has no keychain, and chrome waits for one
    wrapper = D / "bin" / "mock-chrome"
    wrapper.write_text('#!/bin/sh\nexec "%s" --use-mock-keychain "$@"\n' % chrome.find())
    wrapper.chmod(0o755)
    (D / "up.html").write_text("<title>up</title>up")
    page = "file://%s/up.html" % D
    for name, program in (("chrome", chrome.find()), ("chrome with a stand-in keychain", str(wrapper))):
        c = chrome.Chrome(program, str(D / ("profile-" + name.replace(" ", "-"))), 800, 600)
        began, seen = time.time(), []
        c.send("Target.setDiscoverTargets", {"discover": True})
        c.send("Target.createTarget", {"url": page})
        try:
            until(lambda: seen.extend(e for e in c.read() if e["params"].get("targetInfo", {}).get("title", "").startswith("up")) or seen, 20)
        except chrome.Closed:
            pass
        print("     %s: %s after %.1f s, said %r" % (name, "answers" if seen else "nothing", time.time() - began, c.said(1)))
        check(name + " draws a page over its pipe", seen)
        c.close()
    suite("browser-real", "python3", REPO / "clients/linux/browser/real-test.py", seconds=540, env=dict(ENV, DACTYL_BROWSER_CHROME=str(wrapper)))


HOLDER = """import importlib.util, os, sys
s = importlib.util.spec_from_file_location("r", sys.argv[1]); r = importlib.util.module_from_spec(s); s.loader.exec_module(r)
pane = r.Pane(dict(os.environ), sys.argv[2])
while pane.code is None:
    pane.pump()
    if pane.title and pane.pictures and not os.path.exists(sys.argv[3] + ".up"):
        open(sys.argv[3] + ".up", "w").close()
    if os.path.exists(sys.argv[3] + ".press"):
        os.unlink(sys.argv[3] + ".press")
        pane.press(10, 5)
"""


@part(180)
def pages():
    """dactyl page and send-to-agent with no XDG_RUNTIME_DIR. the browser runs below the terminal's own program, which answers for a window"""
    import termios
    import chrome
    check("this python can put typed keys back", isinstance(getattr(termios, "TIOCSTI", None), int))
    wrapper = D / "bin" / "mock-chrome"
    wrapper.write_text('#!/bin/sh\nexec "%s" --use-mock-keychain "$@"\n' % chrome.find())
    wrapper.chmod(0o755)
    page = "file://%s/pick.html" % D
    (D / "pick.html").write_text("<title>pick</title><button id=go style='position:fixed;inset:0;width:100%;height:100%'>Go</button>")
    (D / "holder.py").write_text(HOLDER)
    env = dict(server("pages"), DACTYL_BROWSER_CHROME=str(wrapper))
    dactyl = REPO / "compat/rex-cli/dactyl"
    try:
        one = out(dactyl, "run", "--shell", "none", "--env", "DACTYL_BROWSER_CHROME=%s" % wrapper, "--", "python3", D / "holder.py",
                  REPO / "clients/linux/browser/real-test.py", page, D / "holder", env=env).strip()
        check("the browser draws a page in a terminal", until(lambda: (D / "holder.up").exists(), 40), run(dactyl, "capture", "-b", one, env=env))
        folder = D / "h/.local/state/dactyl/browser/dactyl-browser"
        socks = list(folder.glob("*.sock"))
        check("its socket is beside its state, in a private folder", len(socks) == 1 and folder.stat().st_mode & 0o777 == 0o700 and len(str(socks[0])) < 104, socks)
        code, said, wrong = run(dactyl, "page", "address", one, env=env)
        check("dactyl page finds it below the terminal's program", said.strip() == page, (code, said, wrong))
        asked = subprocess.Popen([str(dactyl), "page", "pick", one], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        for _ in range(10):
            time.sleep(2)
            if asked.poll() is not None:
                break
            (D / "holder.press").touch()
        else:
            asked.kill()
        said, wrong = asked.communicate(timeout=30)
        found = json.loads(said or "{}")
        print("     picked:", {k: v for k, v in found.items() if k != "html"}, wrong)
        check("a pick gives the element and its picture", found.get("selector") == "#go" and Path(found.get("picture") or "/none").is_file(), said + wrong)
        code, said, wrong = run(dactyl, "page", "screenshot", one, env=env)
        shot = Path(said.strip() or "/none")
        check("a screenshot is in Dactyl in Pictures", shot.parent == D / "h/Pictures/Dactyl" and shot.read_bytes()[:4] == b"\x89PNG", (code, said, wrong))
        beside = out(dactyl, "split", "-b", one, "--shell", "none", "--", "sleep", "600", env=env).strip()
        code, said, wrong = run(dactyl, "send-to-agent", "--agents-only", "words", env=dict(env, REX_BLOCK=beside))
        check("with no agent there, send-to-agent says so", (code, said) == (3, "") and "Traceback" not in wrong, (code, said, wrong))
        print("     it said:", wrong.strip())
    finally:
        stop(env)


@part(1800)
def suites():
    short = dict(ENV, XDG_RUNTIME_DIR=str(D / "r"), XDG_STATE_HOME=str(D / "s"), DC_SESSION="check")
    for name in ("r", "s"):
        (D / name).mkdir(mode=0o700)
    suite("colors", "python3", REPO / "clients/linux/tools/test_colors.py", seconds=60)
    suite("macos-py", "python3", LUA / "tests/macos.py", seconds=60)
    suite("cli-python", "bash", REPO / "compat/rex-cli/test.sh", env=dict(short, DACTYL_CLI_FAST="0"), seconds=420)
    suite("agent-pane", "python3", REPO / "compat/rex-cli/test_agent_pane.py", env=short, seconds=90)
    suite("forward", "python3", REPO / "compat/rex-cli/test_forward.py", env=short, seconds=180)
    suite("lua-suite", "sh", LUA / "tests/smoke.sh", env=short, seconds=800)
    suite("bridge", "python3", REPO / "compat/rex-bridge/test.py", env=short, seconds=180)
    suite("rex-serve", "sh", REPO / "compat/rex-serve/test.sh", env=short, seconds=180)


# leaves its terminal's session and keeps the slave open
ESCAPED = """import os, sys, time
if os.fork():
    time.sleep(0.3)
    os._exit(0)
os.setsid()
open(sys.argv[1], "a").write("%d\\n" % os.getpid())
time.sleep(300)"""

HOLDERS = "lsof -n /dev/ptmx | awk 'NR>1{print $1}' | sort | uniq -c | sort -rn | head"


@part(120)
def terminals():
    """terminals opened and ended in every way give their pseudo terminal back"""
    home = D / "term"
    for name in ("h", "r", "s", "c"):
        (home / name).mkdir(parents=True)
    env = dict(ENV, HOME=str(home / "h"), DC_SESSION="parts", XDG_RUNTIME_DIR=str(home / "r"), XDG_STATE_HOME=str(home / "s"),
               XDG_CONFIG_HOME=str(home / "c"), SHELL="/bin/sh")
    left = home / "left"
    limit = lambda: int(out("sysctl", "-n", "kern.tty.ptmx_max"))  # noqa: E731

    def shown():
        print("     $ %s\n%s     $ sysctl kern.tty.ptmx_max\n     %d" % (HOLDERS, run("sh", "-c", HOLDERS)[1], limit()), flush=True)

    def dc(*argv):
        return run("dactyl-core", *argv, env=env, timeout=30, cwd=home)

    def start(*argv):
        code, said, wrong = dc("run", "--bg", "--no-parent", "--json", *argv)
        return (json.loads(said)["address"], "") if not code else ("", said + wrong)

    def masters():
        # of the holder, which alone opens terminals
        pids = [line.split()[0] for line in out("ps", "-ax", "-o", "pid=", "-o", "args=").splitlines() if str(home) in line and " hold " in line]
        return sum(line.endswith("/dev/ptmx") for pid in pids for line in run("lsof", "-n", "-P", "-p", pid)[1].splitlines())

    def end_left():
        for pid in left.read_text().split() if left.exists() else []:
            try:
                os.kill(int(pid), signal.SIGKILL)
            except OSError:
                pass
        left.unlink(missing_ok=True)

    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    held = []

    def fill():
        """every pseudo terminal there still is, and the error at the end of them"""
        try:
            while True:
                held.append(os.openpty())
        except OSError as e:
            return e

    def free():
        while held:
            for fd in held.pop():
                os.close(fd)

    def ways(i):
        k = i % 9
        if k < 3:
            start(*[["--"], ["--keep", "--"], ["--rm", "--"]][k], "true")
        elif k == 3:
            dc("kill", start("--", "sleep", "300")[0])
        elif k == 4:
            start("--", "/usr/bin/python3", "-c", ESCAPED, str(left))
        elif k == 5:
            # never reads what is sent to it
            t = start("--", "sh", "-c", "stty raw; exec sleep 300")[0]
            dc("send", t, "x" * 100000)
            dc("kill", t)
        elif k == 6:
            start("--", "head", "-c", "2000000", "/dev/zero")
        elif k == 7:
            start("--", "/no/such/program")
        else:
            start("--", "sh", "-c", 'trap "" HUP; sleep 300 & echo $! >>"$0"', str(left))

    try:
        resource.setrlimit(resource.RLIMIT_NOFILE, (8192 if hard == resource.RLIM_INFINITY else min(8192, hard), hard))
        shown()
        first, wrong = start("--", "sleep", "300")
        check("a terminal starts", first, wrong)
        began = masters()
        check("the holder has its pseudo terminal open", began, began)
        fill()
        room = len(held)
        free()
        for i in range(99):
            ways(i)
        check("99 ended terminals leave the holder what it had", until(lambda: masters() == began, 10), (began, masters()))
        fill()
        print("     free pseudo terminals: %d before, %d after, with programs that outlived theirs still running" % (room, len(held)))
        free()
        end_left()
        for _ in range(5):
            start("--keep", "--", "sleep", "3")
        dc("server", "restart")
        check("and so do those that end after the core restarted", until(lambda: masters() == began, 10), (began, masters()))
        time.sleep(1)
        fill()
        check("the mac has as many free as before", len(held) == room, (room, len(held)))
        free()
        shown()
    finally:
        free()
        resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))
        end_left()
        dc("server", "stop")


def main():
    global OUT
    if sys.platform != "darwin":
        sys.exit("needs a mac")
    dist, folder, *wanted = sys.argv[1:]
    unknown = set(wanted) - {f.__name__ for f in PARTS}
    if unknown:
        sys.exit("no part called %s. the parts are %s" % (", ".join(sorted(unknown)), ", ".join(f.__name__ for f in PARTS)))
    OUT = Path(folder).resolve()
    OUT.mkdir(parents=True, exist_ok=True)
    prepare(Path(dist).resolve())
    failed, end = [], time.time() + TOTAL
    signal.signal(signal.SIGALRM, late)
    for f in PARTS:
        if wanted and f.__name__ not in wanted:
            continue
        check.failed, began = 0, time.time()
        seconds = min(f.seconds, int(end - began))
        print("\n== %s, at most %d s" % (f.__name__, max(seconds, 0)), flush=True)
        if seconds < 1:
            check("the parts before it left time for it", False, "%d s for all of them" % TOTAL)
            failed.append(f.__name__ + " (not run)")
            continue
        signal.alarm(seconds)
        try:
            f()
            signal.alarm(0)
        except Late:
            signal.alarm(0)
            traceback.print_exc(file=sys.stdout)
            check("%s ends in time" % f.__name__, False, "it was still here after %d s" % seconds)
        except Exception:
            signal.alarm(0)
            traceback.print_exc(file=sys.stdout)
            check.failed += 1
        print("     %.0f s" % (time.time() - began), flush=True)
        if check.failed:
            failed.append("%s (%d)" % (f.__name__, check.failed))
    for line in subprocess.run(["ps", "-ax", "-o", "pid=", "-o", "args="], capture_output=True, text=True, timeout=30).stdout.splitlines():
        if str(D) in line:
            os.kill(int(line.split()[0]), signal.SIGTERM)
    shutil.rmtree(D, ignore_errors=True)
    print("\nfailed: " + ", ".join(failed) if failed else "\npassed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
