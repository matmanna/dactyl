"""what the python tests here share"""
import os
import subprocess
import sys
import time

sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), ".."))
MAC = sys.platform == "darwin"

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL: %s %s" % (name, str(detail)[-900:]))


def finish(label):
    print("%s passed: %d, failed: %d" % (label, passed, failed))
    sys.exit(1 if failed else 0)


# runs a command in a terminal of its own and prints what it said. pty.spawn never ends on a mac with python 3.9
IN_TTY = """import os, pty, sys
pid, fd = pty.fork()
if not pid:
    os.execvp(sys.argv[1], sys.argv[1:])
while True:
    try:
        said = os.read(fd, 65536)
    except OSError:
        break
    if not said:
        break
    os.write(1, said)
sys.exit(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]))"""


def run(*argv):
    p = subprocess.run(list(argv), capture_output=True, text=True, timeout=60)
    return p.returncode, p.stdout, p.stderr


def until(test, seconds=10):
    end = time.monotonic() + seconds
    while True:
        value = test()
        if value or time.monotonic() > end:
            return value
        time.sleep(0.05)


def ended(pid):
    """whether a process is gone, or only waits to be collected"""
    if MAC:
        import macproc
        try:
            return macproc.process(pid).zombie
        except OSError:
            return True
    try:
        with open("/proc/%d/stat" % pid) as f:
            return f.read().rpartition(")")[2].split()[0] == "Z"
    except OSError:
        return True


def pids():
    if MAC:
        import macproc
        return macproc.pids()
    return [int(e) for e in os.listdir("/proc") if e.isdigit()]


def program(pid):
    """(arguments, environment) of a process. raises OSError"""
    if MAC:
        import macproc
        return macproc.arguments(pid)
    with open("/proc/%d/cmdline" % pid, "rb") as f:
        argv = f.read().decode("utf-8", "replace").split("\0")[:-1]
    with open("/proc/%d/environ" % pid, "rb") as f:
        env = dict(v.split("=", 1) for v in f.read().decode("utf-8", "replace").split("\0") if "=" in v)
    return argv, env
