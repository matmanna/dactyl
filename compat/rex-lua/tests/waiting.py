#!/usr/bin/env python3
"""how rex.exec and proc:wait wait for a command, on a host with no interpreter and no dactyl-core"""
import errno, os, resource, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), ".."))
sys.dont_write_bytecode = True
import luahost

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL: %s %s" % (name, str(detail)[-700:]))


class Box:
    def too_many(self, procs):
        return None


def fds():
    return len(os.listdir("/proc/self/fd")) if os.path.isdir("/proc/self/fd") else 0


def cpu():
    used = resource.getrusage(resource.RUSAGE_SELF)
    return used.ru_utime + used.ru_stime


def sh(text, **opts):
    return host.op_exec({"argv": ["sh", "-c", text], "opts": opts})


def refused(pid, flags=0):
    raise OSError(errno.ENOSYS, "not here")


# closes its pipes well before it exits, so the host is always left waiting for the exit alone
LATE = "exec >&- 2>&-; sleep 0.03"


def quickest(text, tries=30):
    """the best of some tries, so that a busy machine has to be slow every time to matter"""
    best = 9
    for _ in range(tries):
        began = time.monotonic()
        sh(text)
        best = min(best, time.monotonic() - began)
        if best < 0.12:
            break
    return best


host = luahost.Host({})
host.box = Box()
real = getattr(os, "pidfd_open", None)
register = host.sel.register


def full(fd, events, data=None):
    if real and os.readlink("/proc/self/fd/%d" % fd).startswith("anon_inode:[pidfd]"):
        raise OSError(errno.ENOSPC, "no room")
    return register(fd, events, data)


def ways():
    yield "as it is"
    os.pidfd_open = refused
    yield "pidfd_open refused"
    del os.pidfd_open
    yield "no pidfd_open"
    if real:
        os.pidfd_open = real
        if os.path.isdir("/proc/self/fd"):
            host.sel.register = full
            yield "selector full"
            host.sel.register = register


for way in ways():
    took = quickest(LATE)
    check("the exit is noticed when it happens, " + way, took < 0.15, took)

    before = fds()
    for n in range(40):
        r = sh("echo %d; echo e >&2; exit 3" % n)
        if (r["code"], r["stdout"], r["stderr"], r["ok"]) != (3, "%d\n" % n, "e\n", False):
            check("output and status, " + way, False, r)
    r = sh(LATE + "; exit 4", stdout=False, stderr=False)
    check("status with no pipes, " + way, r["code"] == 4, r)
    r = sh("exec >&- 2>&-; exec sleep 30", timeout=0.1)
    check("a time limit, " + way, r["timed_out"] and r["signal"] == "SIGTERM", r)
    try:
        host.op_exec({"argv": ["/no/such/program"]})
        check("a missing program, " + way, False)
    except luahost.Failure:
        pass

    p = host.op_exec_start({"argv": ["sh", "-c", "exec >&- 2>&-; exec sleep 30"]})
    used, began = cpu(), time.monotonic()
    try:
        host.op_proc_wait({"id": p["id"], "seconds": 1})
        check("wait gives up, " + way, False)
    except luahost.Failure as e:
        check("wait gives up, " + way, str(e) == "timeout" and time.monotonic() - began >= 1, e)
    check("waiting is idle, " + way, cpu() - used < 0.3, cpu() - used)
    host.op_proc_kill({"id": p["id"], "signal": "SIGKILL"})
    r = host.op_proc_wait({"id": p["id"]})
    check("a killed command, " + way, r["signal"] == "SIGKILL", r)
    check("again once it is over, " + way, host.op_proc_wait({"id": p["id"]}) == r)

    # the command is over at once, and what it started still holds its output
    used = cpu()
    r = sh("(sleep 0.6; echo late) & echo now")
    check("output from what it started, " + way, r["ok"] and r["stdout"] == "now\nlate\n", r)
    check("waiting for that is idle, " + way, cpu() - used < 0.3, cpu() - used)

    many = [host.op_exec_start({"argv": ["sh", "-c", "echo %d; %s; exit %d" % (n, LATE, n)]})["id"] for n in range(30)]
    got = [host.op_proc_wait({"id": i}) for i in reversed(many)]
    check("many at once, " + way, [(r["code"], r["stdout"]) for r in got] == [(n, "%d\n" % n) for n in reversed(range(30))])
    check("no file left open, " + way, fds() == before and not host.sel.get_map(), (before, fds()))

print("waiting: %d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
