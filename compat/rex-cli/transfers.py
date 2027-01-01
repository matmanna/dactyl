"""dactyl transfers: files and folders sent to a machine, or fetched from it, by a program of their own that goes on
after the command that started it

nothing is replaced: a name that is taken gets a number. what was sent is typed into a terminal as a dropped file is
"""
import base64
import contextlib
import fcntl
import glob
import hashlib
import json
import os
import re
import signal
import subprocess
import tempfile
import time
import uuid

import coreconn
import hostos
import machinecp
from agentprompts import look, modes, program
from sendagent import dropped

# seconds before each new try after the line to the machine went away
PAUSES = (1, 2, 4, 8, 15, 30)
# seconds an ended one stays listed
KEPT = {"done": 3600, "failed": 86400, "lost": 86400}
# and one that left something on its machine
LEFT = 30 * 86400
# seconds between two tries to remove what a copy left on a machine
TRIED = 10
# seconds one of those tries may take
REMOVAL = 60
# the core takes this much for a terminal in one message
PUT = 8 << 20
# what a terminal could take as a key, or not take at all
UNTYPED = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]")


class Stopped(BaseException):
    pass


def folder(rex):
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    path = os.path.join(base, "dactyl-rex", "transfers")
    try:
        return coreconn.private_dir(path)
    except OSError as e:
        raise rex.Fail(rex.FAILED, f"rex: {path}: {e.strerror}")


def write(record):
    new = record["file"] + ".new"
    # a signal may write it again in between, so nothing is held in a buffer
    fd = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, json.dumps(record).encode())
    finally:
        os.close(fd)
    os.replace(new, record["file"])


def beside(path):
    """the file that the program of a record keeps locked"""
    return path.removesuffix(".json") + ".lock"


def runs(record):
    """whether its program is at work. another computer with this home folder, or a sandbox, does not see its pid"""
    try:
        with open(beside(record["file"])) as f:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except OSError:
        pass
    return False


def seen(pid):
    try:
        if hostos.MAC:
            import macproc
            return "transfers" in macproc.arguments(pid)[0]
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return b"transfers" in f.read().split(b"\0")
    except (OSError, ValueError, TypeError):
        return False


def remove(path):
    for name in (path, path + ".new", beside(path)):
        with contextlib.suppress(OSError):
            os.unlink(name)


def read(path):
    try:
        with open(path) as f:
            record = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(record, dict) or not {"id", "state", "pid", "machine", "started_ms", "ended_ms"} <= record.keys():
        return None
    # the state folder may have been moved, and nothing else is written or removed for what a record says
    return {**record, "file": path}


@contextlib.contextmanager
def locked(rex, name, wait=True):
    with open(os.path.join(folder(rex), name), "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            yield False
        else:
            yield True


def change(rex, path, was=None, **what):
    """changes a record that no program of its own writes any more, and removes it once it says nothing.
    was: only while it has this state. returns what is there then"""
    with locked(rex, "records.lock"):
        record = read(path)
        if not record or was not in (None, record["state"]):
            return record
        record.update(what)
        if record.get("stage") or not (record.get("dismissed") or record["state"] == "stopped"):
            write(record)
        else:
            remove(path)
        return record


def left(record):
    """whether a hidden folder of a copy that is over may still be on its machine"""
    return bool(machinecp.OURS.fullmatch(record.get("stage") or "")) and not runs(record)


def there(rex, ctx, record):
    """whether its label still names the machine it was for"""
    return bool(record.get("host")) and any((h["label"], h["id"]) == (record["machine"], record["host"]) for h in rex.hosts(ctx))


def sweep(rex, ctx, only=None, now=False):
    """removes what copies left, in a process of its own for each machine. now: also what was tried a moment ago"""
    def due(machine):
        return [r for r in map(read, glob.glob(os.path.join(folder(rex), "*.json"))) if r and left(r) and machine in (None, r["machine"])
                and (now or time.time() - r.get("tried_ms", 0) / 1000 > TRIED)]

    def run(name, up):
        up([])
        if not now and not os.environ.get("REX_DCORE"):
            ctx.opts["autostart"] = False
        machine, tried = machinecp.Machine(lambda method, params: ctx.core.call(method, params, limit=params["timeout"] + 5), name), set()
        with locked(rex, f"sweep-{hashlib.sha256(name.encode()).hexdigest()[:16]}.lock", False) as mine:
            # one that is dismissed meanwhile is taken along
            while mine and (record := next((r for r in due(name) if r["id"] not in tried), None)):
                tried.add(record["id"])
                if there(rex, ctx, record) and machine.clean(record["stage"], REMOVAL):
                    change(rex, record["file"], stage=None)
                else:
                    change(rex, record["file"], tried_ms=int(time.time() * 1000))

    for name in {r["machine"] for r in due(only)}:
        with contextlib.suppress(rex.Fail):
            rex.in_background(ctx, lambda _say, up, name=name: run(name, up))


def listed(rex):
    out = []
    for path in glob.glob(os.path.join(folder(rex), "*.json")):
        record = read(path)
        if record and record["state"] == "running" and not runs(record):
            # it may have ended well since
            record = change(rex, path, "running", state="lost", error="its program was ended from outside", ended_ms=int(time.time() * 1000))
        if not record:
            continue
        if record["ended_ms"] and time.time() - record["ended_ms"] / 1000 > (LEFT if record.get("stage") else KEPT.get(record["state"], 0)):
            remove(path)
            continue
        if not record.get("dismissed"):
            out.append(record)
    return sorted(out, key=lambda r: r["started_ms"])


def downloads():
    try:
        named = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        named = ""
    home = os.path.expanduser("~")
    # it answers with the home folder when there is none
    return named if os.path.isabs(named) and os.path.normpath(named) != home else os.path.join(home, "Downloads")


def typed(rex, ctx, address, paths):
    """types the paths as a drop does. False when the program there would take them for an answer"""
    # the other machine named them
    if any(UNTYPED.search(p) for p in paths):
        return False
    rec = ctx.core.call("terminal.get", {"terminal": address})
    if rec.get("state") != "live":
        return False

    def data(call):
        if look(call, address):
            raise rex.Fail(rex.FAILED, "it waits for an answer")
        text = " ".join(dropped(p, program(rec)) for p in paths) + " "
        return (f"\x1b[200~{text}\x1b[201~" if 2004 in modes(call, address) else text).encode()

    rex.raw_input(ctx, address, data)
    return True


def gone(rex, error):
    """whether the line was the problem"""
    return getattr(error, "code", None) == rex.UNREACHABLE or getattr(error, "kind", "") == "unavailable"


def fresh(ctx):
    if ctx._core is not None:
        ctx._core.close()
        ctx._core = None


def start(rex, ctx, opts, record, work):
    """work(machine, progress, placing) in a process of its own. prints the record, which goes on changing in its file"""
    def run(say, up):
        for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(number, stop)
        record["pid"] = os.getpid()
        last = 0

        def progress(_text, done, total, size=None):
            nonlocal last
            if time.monotonic() - last > 0.4 or done == total:
                last = time.monotonic()
                record.update(done=done, total=total, size=size, waits=None)
                write(record)

        def again(error, tries):
            if not gone(rex, error) or tries > len(PAUSES):
                return False
            record["waits"] = str(error).removeprefix("Error: ").removeprefix("rex: ")
            write(record)
            fresh(ctx)
            time.sleep(PAUSES[tries - 1])
            return True

        def placing():
            closing.append("placing")
            for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
                signal.signal(number, signal.SIG_IGN)

        def holds(stage):
            record["stage"] = stage
            write(record)

        def call(method, params):
            if "stopped" in closing:
                fresh(ctx)
                closing.clear()
            return ctx.core.call(method, params, limit=params["timeout"] + 30)

        own = open(beside(record["file"]), "w")
        fcntl.flock(own, fcntl.LOCK_EX)
        write(record)
        up([record])
        try:
            record["paths"] = work(machinecp.Machine(call, record["machine"], again, holds), progress, placing)
            placing()
            record["state"] = "done"
            if record["terminal"] and record["kind"] == "send":
                try:
                    fresh(ctx)
                    record["typed"] = typed(rex, ctx, record["terminal"], record["paths"])
                except (rex.Fail, OSError):
                    pass
        except Stopped:
            if not record["stage"]:
                remove(record["file"])
            return
        except (machinecp.CopyError, rex.Fail) as e:
            record.update(state="failed", error=re.sub(r"^(rex|Error): ", "", str(e)))
            if "placing" in closing and gone(rex, e):
                record["error"] += ". It may have arrived"
        except OSError as e:
            record.update(state="failed", error=": ".join(x for x in (e.filename, e.strerror or str(e)) if x))
        except Exception as e:
            record.update(state="failed", error=str(e) or type(e).__name__)
        record.update(ended_ms=int(time.time() * 1000), waits=None)
        write(record)

    closing = []

    def stop(*_):
        # a second signal would leave the copy's folder there
        for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(number, signal.SIG_IGN)
        # an answer is still on its way on the open connection
        closing.append("stopped")
        if record["stage"]:
            record.update(state="stopped", ended_ms=int(time.time() * 1000), waits=None)
            write(record)
        else:
            remove(record["file"])
        raise Stopped

    sweep(rex, ctx, record["machine"], True)
    made = rex.in_background(ctx, run)["forwards"][0]
    if opts.get("json"):
        return rex.emit_json(made)
    rex.emit(made["id"])


def begin(rex, ctx, host, kind, names, terminal, to):
    ident = uuid.uuid4().hex[:12]
    return {"id": ident, "file": os.path.join(folder(rex), ident + ".json"), "kind": kind, "machine": ctx.machine, "host": host, "terminal": terminal,
            "names": names[:3], "count": len(names), "to": to, "state": "running", "done": 0, "total": 0, "size": None, "waits": None, "error": None,
            "paths": [], "typed": False, "started_ms": int(time.time() * 1000), "ended_ms": None, "pid": None, "stage": None}


def machine_of(rex, ctx):
    if not ctx.machine:
        raise rex.Fail(rex.USAGE, "rex: name the machine with -S")
    host = next((h for h in rex.hosts(ctx) if ctx.machine in (h["label"], h["id"])), None)
    if not host:
        raise rex.Fail(rex.NOT_FOUND, f'Error: host "{ctx.machine}" not found')
    ctx.machine = host["label"]
    return host["id"]


def small(sources):
    return all(os.path.isfile(src) and os.path.getsize(src) <= PUT for src in sources)


def put(ctx, terminal, sources, progress):
    """what the window does with a small dropped file: the core keeps it as long as the terminal"""
    total, done, paths = sum(os.path.getsize(src) for src in sources), 0, []
    for src in sources:
        with open(src, "rb") as f:
            data = f.read(PUT + 1)
        paths.append(ctx.core.call("terminal.put", {"terminal": terminal, "name": machinecp.base(src), "data": base64.b64encode(data).decode()}, limit=300)["path"])
        done += len(data)
        progress("", done, max(total, done), max(total, done))
    return paths


def send(rex, ctx, opts, pos):
    if not pos:
        raise rex.Fail(rex.USAGE, "rex: transfers send needs a FILE")
    to = opts.get("to") or "~"
    sources = [os.path.abspath(os.path.expanduser(p)) for p in pos]
    for src in sources:
        if not os.path.exists(src):
            raise rex.Fail(rex.FAILED, f"rex: {src}: no such file")
        if not machinecp.is_plain(src):
            raise rex.Fail(rex.FAILED, f"rex: {src} is not a file or a directory")
    names = [machinecp.base(src) for src in sources]
    for name in [*names, to]:
        if UNTYPED.search(name):
            raise rex.Fail(rex.FAILED, f"rex: {rex.shown(name)}: a path with control characters cannot be typed into a terminal")
    host = machine_of(rex, ctx)
    terminal = opts.get("type")
    record = begin(rex, ctx, host, "send", names, terminal, to)
    if opts.get("drop"):
        if not terminal:
            raise rex.Fail(rex.USAGE, "rex: --drop needs --type")
        if small(sources):
            record["to"] = None
            return start(rex, ctx, opts, record, lambda _machine, progress, _placing: put(ctx, terminal, sources, progress))
    start(rex, ctx, opts, record, lambda machine, progress, placing:
          machinecp.upload(machine, sources, to.rstrip("/") + "/", progress, True, placing))


def get(rex, ctx, opts, pos):
    if not pos:
        raise rex.Fail(rex.USAGE, "rex: transfers get needs a PATH")
    near = opts.get("from") or "~"
    paths = [p if p.startswith(("/", "~/")) or p == "~" else near.rstrip("/") + "/" + p for p in pos]
    to = os.path.abspath(os.path.expanduser(opts.get("to") or downloads()))
    host = machine_of(rex, ctx)
    record = begin(rex, ctx, host, "get", [p.rstrip("/").rpartition("/")[2] or p for p in paths], opts.get("type"), to)
    start(rex, ctx, opts, record, lambda machine, progress, placing:
          machinecp.download(machine, paths, to.rstrip("/") + "/", True, progress, True, placing))


def ls(rex, ctx, opts, pos):
    found = [r for r in listed(rex) if ctx.machine in (None, r["machine"])]
    sweep(rex, ctx)
    if opts.get("json"):
        return rex.emit_json({"folder": folder(rex), "transfers": found})
    rex.table(["ID", "STATE", "MACHINE", "WHAT", "DONE", "TO"], [
        [r["id"], r["state"], r["machine"], ("send " if r["kind"] == "send" else "get ") + ", ".join(r["names"]) + (" ..." if r["count"] > 3 else ""),
         f"{r['done'] * 100 // r['total']}%" if r["total"] else "-", r["to"] or "beside the terminal"] for r in found])
    for r in found:
        if r["state"] != "running" and r.get("stage"):
            rex.emit(f"{r['id']}: an unfinished copy is still on {r['machine']}")


def stop(rex, ctx, opts, pos):
    if not pos:
        raise rex.Fail(rex.USAGE, "rex: transfers stop needs an ID")
    known = {r["id"]: r for r in listed(rex)}
    for ident in pos:
        if ident not in known:
            raise rex.Fail(rex.NOT_FOUND, f'Error: transfer "{ident}" not found')
    for r in (known[i] for i in pos):
        if r["state"] == "running":
            if runs(r) and not seen(r["pid"]):
                raise rex.Fail(rex.FAILED, f"rex: {r['id']} runs on another computer or in a sandbox, so it can only be stopped there")
            try:
                os.kill(r["pid"], signal.SIGTERM)
            except OSError:
                pass
            until = time.monotonic() + 10
            while runs(r) and time.monotonic() < until:
                time.sleep(0.05)
        elif left(r) and there(rex, ctx, r):
            change(rex, r["file"], dismissed=True)
            sweep(rex, ctx, r["machine"], True)
        elif not runs(r) or not r.get("stage"):
            remove(r["file"])


def command(rex, verb, ctx, opts, pos):
    {"send": send, "get": get, "ls": ls, "stop": stop}[verb](rex, ctx, opts, pos)
