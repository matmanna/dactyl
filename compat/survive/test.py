#!/usr/bin/env python3
"""terminals outlive a dactyl-core update and restart: updates through core/distribution/install.sh, as dactyl update does

  DCORE=path python3 -B test.py
"""
import hashlib, json, os, shutil, signal, subprocess, sys, tarfile, tempfile, time

HERE = os.path.dirname(os.path.realpath(__file__))
INSTALL = os.path.join(HERE, "..", "..", "core", "distribution", "install.sh")
DCORE = os.environ.get("DCORE") or sys.exit("needs DCORE=path to a dactyl-core")

ROOT = os.path.realpath(tempfile.mkdtemp(prefix="sv"))
HOME, RUN, STATE, REL = (ROOT + "/" + name for name in ("h", "r", "s", "rel"))
BIN = HOME + "/.local/bin"
for folder in (HOME, RUN, STATE, REL + "/core", BIN, ROOT + "/next"):
    os.makedirs(folder, mode=0o700)
# built from nothing, so no DC_* or XDG_* of a terminal running this reaches the scratch server
ENV = {"HOME": HOME, "XDG_RUNTIME_DIR": RUN, "XDG_STATE_HOME": STATE, "DC_SESSION": "survive",
       "PATH": BIN + ":/usr/bin:/bin", "SHELL": "/bin/sh", "LANG": "C.UTF-8"}
CORE = BIN + "/dactyl-core"
failed, programs = [], []


def check(name, ok, detail=""):
    if not ok:
        failed.append(name)
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, "" if ok or not detail else ": %s" % str(detail)[-600:]))


def run(*argv, env=ENV):
    return subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60)


def dcore(*argv):
    got = run(CORE, *argv)
    if got.returncode:
        raise RuntimeError("dcore %s: %s" % (" ".join(argv), got.stderr or got.stdout))
    return got.stdout


def says(terminal, text, seconds=10):
    end = time.monotonic() + seconds
    while True:
        got = run(CORE, "read", terminal, "--lines", "200").stdout
        if text in got or time.monotonic() > end:
            return text in got
        time.sleep(0.05)


def born(pid):
    """the start time of a live process, so a reused pid does not count"""
    try:
        with open("/proc/%d/stat" % pid) as f:
            fields = f.read().rsplit(")", 1)[1].split()
    except OSError:
        return None
    return None if fields[0] in "ZX" else fields[19]


def mine():
    """processes running a binary from the scratch folder, and nothing else"""
    for name in os.listdir("/proc"):
        if name.isdigit():
            try:
                if os.readlink("/proc/%s/exe" % name).startswith(ROOT + "/"):
                    yield int(name)
            except OSError:
                pass


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def server_pid():
    return json.loads(dcore("server", "status", "--json"))["pid"]


def survived(after, terminals, round_):
    for name, terminal, pid, start in terminals:
        check("%s: %s is the same process" % (after, name), born(pid) == start, (pid, start, born(pid)))
        check("%s: %s keeps its earlier output" % (after, name), says(terminal, "before-%d" % pid, 2))
        got = run(CORE, "send", terminal, "%s-%s" % (round_, name))
        check("%s: %s takes new input" % (after, name), got.returncode == 0 and says(terminal, "got-%s-%s" % (round_, name)),
              got.stderr)


def main():
    shutil.copy(DCORE, CORE)
    os.chmod(CORE, 0o755)
    # the same program with other bytes, so the update has something to swap in
    new = ROOT + "/next/dactyl-core"
    shutil.copy(DCORE, new)
    os.chmod(new, 0o755)
    with open(new, "ab") as f:
        f.write(b"\nsurvive-test second build\n")
    version = run(new, "--version").stdout.split()[-1]

    dcore("server", "start")
    terminals = []
    for name in ("one", "two"):
        script = "echo before-$$; while read line; do echo got-$line; done"
        dcore("run", "--bg", "--no-parent", "--name", name, "--", "sh", "-c", script)
        end = time.monotonic() + 10
        pid = None
        while not pid and time.monotonic() < end:
            words = run(CORE, "read", name).stdout.split()
            pid = next((int(w[7:]) for w in words if w.startswith("before-") and w[7:].isdigit()), None)
            time.sleep(0.05)
        if not pid:
            raise RuntimeError("%s printed nothing" % name)
        programs.append((pid, born(pid)))
        terminals.append((name, name, pid, born(pid)))

    archive = REL + "/dactyl-core.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(new, "dactyl-core")
    target = "linux-" + os.uname().machine
    with open(REL + "/core/latest.json", "w") as f:
        json.dump({"version": version, "targets": {target: {"url": "file://" + archive, "sha256": digest(archive)}}}, f)

    before = server_pid()
    got = run("sh", INSTALL, env=dict(ENV, DACTYL_RELEASES_URL="file://" + REL))
    check("the installer updates a running core", got.returncode == 0 and "dcore updated" in got.stdout, got.stdout + got.stderr)
    check("the new binary is installed", digest(CORE) == digest(new))
    updated = server_pid()
    check("the server was replaced", updated != before, (before, updated))
    survived("after the update", terminals, "update")

    dcore("server", "restart")
    check("the server was restarted", server_pid() != updated)
    survived("after a restart", terminals, "restart")


try:
    main()
except Exception as e:
    check("the test ran to the end", False, e)
finally:
    if os.path.exists(CORE):
        run(CORE, "server", "stop")
    for _ in range(50):
        if not list(mine()):
            break
        time.sleep(0.1)
    for pid in [*mine(), *(p for p, start in programs if born(p) == start)]:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
    shutil.rmtree(ROOT, ignore_errors=True)

print("%d failed" % len(failed))
sys.exit(1 if failed else 0)
