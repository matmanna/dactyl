"""limits on the lua interpreter. they catch accidents and careless scripts, not a hostile one"""
import ctypes
import os
import re
import resource
import signal
import subprocess
import sys
import time

import hostos

# 0 turns a limit off
LIMITS = {
    "memory_mb": 1024, "cpu_seconds": 60, "file_mb": 4096, "tasks": 16, "cpu_percent": 0,
    "calls": 200000, "opens": 200, "processes": 256,
}
SWITCHES = {"sandbox": True, "cgroup": True, "clean_env": False, "native": False}
OPENS = {"session.new_window", "session.new_split", "session.new_block", "session.create", "terminal.run"}
WINDOW = 10.0
MAX_REQUEST = 256 << 20
SECRET = re.compile(r"TOKEN|SECRET|PASSW|PASSPHRASE|CREDENTIAL|COOKIE|(API|ACCESS|PRIVATE)_?KEY|_KEY$|_PAT$|_DSN$|DATABASE_URL|_AUTH(_|$)", re.I)
PR_SET_PDEATHSIG, PR_SET_NO_NEW_PRIVS = 1, 38


# shutil.which, without importing shutil on every run
def which(name):
    folders = [""] if os.path.dirname(name) else os.environ.get("PATH", os.defpath).split(os.pathsep)
    if hostos.MAC and folders != [""]:
        # launchd and ssh leave homebrew's folder out of PATH
        folders += ["/opt/homebrew/bin", "/usr/local/bin"]
    for folder in folders:
        path = os.path.join(folder or ".", name)
        if os.access(path, os.X_OK) and not os.path.isdir(path):
            return path
    return None


def settings_file():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "dactyl", "lua.conf")


def settings():
    """defaults, then lua.conf, then DACTYL_LUA_<NAME> for one run"""
    found = dict(LIMITS, **SWITCHES)
    given = []
    try:
        with open(settings_file()) as f:
            for line in f:
                key, eq, value = line.split("#")[0].partition("=")
                if eq:
                    given.append((key.strip(), value.strip(), settings_file()))
                elif key.strip():
                    sys.stderr.write("dactyl-lua: %s: expected name = value, got %s\n" % (settings_file(), key.strip()))
    except (OSError, UnicodeError):
        pass
    for key in found:
        name = "DACTYL_LUA_" + key.upper()
        if os.environ.get(name):
            given.append((key, os.environ[name], name))
    for key, value, where in given:
        word = value.lower()
        if key in SWITCHES and word in ("1", "true", "on", "yes", "0", "false", "off", "no"):
            found[key] = word in ("1", "true", "on", "yes")
        elif key in LIMITS and (word == "off" or re.fullmatch(r"\d{1,9}", word)):
            found[key] = 0 if word == "off" else int(word)
        else:
            sys.stderr.write("dactyl-lua: %s: ignoring %s = %s\n" % (where, key, value))
    if not found["sandbox"]:
        found.update({k: 0 for k in LIMITS}, cgroup=False, clean_env=False, native=True)
    return found


def script_name(boot):
    source = boot.get("source") or {}
    if source.get("file"):
        return os.path.basename(source["file"])
    if "code" in source:
        return "the inline script"
    if boot.get("plugin"):
        return "plugin " + boot["plugin"]
    if boot.get("kind") == "block" and boot.get("flavor"):
        return "block " + boot["flavor"]
    if boot.get("action") or boot.get("binding"):
        return "action " + (boot.get("action") or boot["binding"])
    return os.path.basename(boot.get("config") or "the script")


def parents():
    """(pid, parent) of every process that can be read"""
    if hostos.MAC:
        import macproc
        yield from ((p.pid, p.ppid) for p in macproc.processes())
        return
    for entry in os.listdir("/proc") if os.path.isdir("/proc") else []:
        if entry.isdigit():
            try:
                with open("/proc/%s/stat" % entry, "rb") as f:
                    yield int(entry), int(f.read().rpartition(b")")[2].split()[1])
            except (OSError, ValueError, IndexError):
                continue


def descendants(pid):
    children = {}
    for child, parent in parents():
        children.setdefault(parent, []).append(child)
    found, todo = [], [pid]
    while todo:
        new = children.get(todo.pop(), [])
        found += new
        todo += new
    return found


def mac_holders(outputs):
    """the processes that have the other end of one of these pipes open"""
    import macproc
    wanted = {macproc.pipe(os.getpid(), f.fileno())[1] for f in outputs}
    for pid in macproc.pids() if wanted else []:
        try:
            if pid != os.getpid() and any(mine in wanted for mine, _ in macproc.pipes(pid)):
                yield pid
        except OSError:
            continue


def holders(procs):
    """(pid, whether it is in the command's group) of the processes that have the output of these commands open"""
    if hostos.MAC:
        groups, found = {p.group for p in procs}, []
        for pid in mac_holders([f for p in procs for f in (p.popen.stdout, p.popen.stderr) if f and not f.closed]):
            try:
                found.append((pid, os.getpgid(pid) in groups))
            except OSError:
                continue
        return found
    pipes = {"pipe:[%d]" % os.fstat(f.fileno()).st_ino for p in procs for f in (p.popen.stdout, p.popen.stderr)
             if f and not f.closed}
    groups = {p.group for p in procs}
    found = []
    for entry in os.listdir("/proc") if pipes and os.path.isdir("/proc") else []:
        if not entry.isdigit() or int(entry) == os.getpid():
            continue
        folder = "/proc/%s/fd/" % entry
        try:
            if any(os.readlink(folder + fd) in pipes for fd in os.listdir(folder)):
                found.append((int(entry), os.getpgid(int(entry)) in groups))
        except OSError:
            continue
    return found


def signal_holders(found, sig):
    """a daemon has a group of its own and is left"""
    for pid, ours in found:
        if ours:
            try:
                os.kill(pid, sig)
            except OSError:
                pass


def stop_commands(procs):
    """end the commands a script started, and what those started. detached ones are left"""
    left = []
    for p in procs:
        if p.detach:
            continue
        if p.popen.poll() is not None:
            if p.open:
                left.append(p)
            continue
        under = descendants(p.popen.pid)
        try:
            p.popen.send_signal(signal.SIGTERM)
        except OSError:
            pass
        for pid in under:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
    signal_holders(holders(left), signal.SIGTERM)


def keep_reading(procs):
    """something reads what the detached commands print once this process is gone, or their next line ends them"""
    for p in procs:
        for pipe in (p.popen.stdout, p.popen.stderr) if p.detach and p.popen.poll() is None else ():
            if pipe and not pipe.closed:
                os.set_blocking(pipe.fileno(), True)
                subprocess.Popen(["cat"], stdin=pipe, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def terminals_in(request):
    """how many terminals a call opens: the blocks of its layout, or one"""
    args = request.get("args")
    args = args if isinstance(args, dict) else {}
    windows = args.get("initial_windows")
    todo = [w.get("layout") for w in windows if isinstance(w, dict)] if isinstance(windows, list) else []
    todo.append(args.get("layout"))
    blocks = 0
    while todo:
        node = todo.pop()
        if isinstance(node, dict):
            blocks += "block" in node
            split = node.get("split")
            if isinstance(split, dict):
                todo += [split.get("before"), split.get("after")]
    return max(1, blocks)


def scope(conf):
    """the systemd-run prefix for a cgroup of its own, or nothing when there is no user manager to ask"""
    run = which("systemd-run")
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    props = []
    if conf["memory_mb"]:
        props += ["MemoryMax=%dM" % conf["memory_mb"], "MemorySwapMax=0"]
    if conf["tasks"]:
        props.append("TasksMax=%d" % conf["tasks"])
    if conf["cpu_percent"]:
        props.append("CPUQuota=%d%%" % conf["cpu_percent"])
    if not (conf["cgroup"] and props and run and runtime and os.path.exists(os.path.join(runtime, "systemd", "private"))):
        return []
    argv = [run, "--user", "--scope", "--quiet", "--collect"]
    for prop in props:
        argv += ["-p", prop]
    # asking costs a second systemd-run, so an answer of yes is kept until the runtime folder is cleared
    kept = os.path.join(runtime, "dactyl-lua.scope")
    try:
        with open(kept) as f:
            if f.read() == " ".join(argv):
                return argv + ["--"]
    except (OSError, UnicodeError):
        pass
    try:
        # systemd-run prints its own error, so find out first whether it can do this
        ok = subprocess.run(argv + ["--", "true"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, timeout=3).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        ok = False
    if not ok:
        return []
    try:
        with open(kept, "w") as f:
            f.write(" ".join(argv))
    except OSError:
        pass
    return argv + ["--"]


def forget_scope():
    try:
        os.unlink(os.path.join(os.environ.get("XDG_RUNTIME_DIR", ""), "dactyl-lua.scope"))
    except OSError:
        pass


def is_script(interpreter):
    try:
        with open(which(interpreter) or interpreter, "rb") as f:
            return f.read(2) == b"#!"
    except OSError:
        return False


class Box:
    def __init__(self, boot):
        self.name = script_name(boot)
        self.conf = settings()
        self.proc = None
        self.scoped = False
        self.since = 0.0
        self.calls = self.opens = 0
        self.heard = False

    def start(self, interpreter, script):
        """returns the interpreter's process, the pipe to read from it and the pipe to write to it"""
        conf = self.conf
        to_read, to_write = os.pipe()
        from_read, from_write = os.pipe()
        env = dict(os.environ)
        hidden = [k for k in env if SECRET.search(k)] if conf["clean_env"] else []
        for k in hidden + [k for k in env if k.startswith("LUA_INIT")]:
            del env[k]
        env.update(DACTYL_LUA_IN="/dev/fd/%d" % to_read, DACTYL_LUA_OUT="/dev/fd/%d" % from_write,
                   DACTYL_LUA_NATIVE="1" if conf["native"] else "0", DACTYL_LUA_HIDDEN=" ".join(hidden))
        prefix = scope(conf)
        self.scoped = bool(prefix)
        options = {}
        if conf["sandbox"]:
            options["preexec_fn"] = self.confine(interpreter)
        try:
            self.proc = subprocess.Popen(prefix + [interpreter, script], env=env, pass_fds=(to_read, from_write), **options)
        finally:
            os.close(to_read)
            os.close(from_write)
        return self.proc, from_read, to_write

    def confine(self, interpreter):
        conf = self.conf
        wanted = [(resource.RLIMIT_CORE, 0)]
        if conf["memory_mb"]:
            wanted.append((resource.RLIMIT_DATA, conf["memory_mb"] << 20))
        if conf["file_mb"]:
            wanted.append((resource.RLIMIT_FSIZE, conf["file_mb"] << 20))
        # stops fork. a cgroup counts tasks itself, and a wrapper script has to fork to start lua
        if conf["tasks"] and not self.scoped and not is_script(interpreter):
            wanted.append((resource.RLIMIT_NPROC, 0))
        # a terminal's background group is stopped when it reads, so scripts on a terminal stay in ours
        own_group = not os.isatty(0)
        try:
            prctl = ctypes.CDLL(None).prctl
        except (OSError, AttributeError):
            prctl = None

        def prepare():
            if own_group:
                os.setpgid(0, 0)
            if prctl:
                prctl(PR_SET_PDEATHSIG, int(signal.SIGKILL), 0, 0, 0)
                prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0)
            for kind, value in wanted:
                try:
                    hard = resource.getrlimit(kind)[1]
                    value = value if hard == resource.RLIM_INFINITY else min(value, hard)
                    resource.setrlimit(kind, (value, value))
                except (OSError, ValueError):
                    pass

        return prepare

    def cpu(self):
        if hostos.MAC:
            import macproc
            try:
                return macproc.cpu_seconds(self.proc.pid)
            except OSError:
                return 0.0
        try:
            with open("/proc/%d/stat" % self.proc.pid, "rb") as f:
                fields = f.read().rpartition(b")")[2].split()
            return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
        except (OSError, ValueError, IndexError):
            return 0.0

    def listen(self, host):
        """wait for the interpreter's next request, ending it if it only burns cpu"""
        limit = self.conf["cpu_seconds"]
        began = None
        while b"\n" not in host.lua_buf:
            host.pump(min(1.0, limit / 2) if limit else None)
            if len(host.lua_buf) > MAX_REQUEST:
                self.end(host, "it sent the host more than %d MB in one call" % (MAX_REQUEST >> 20))
            if limit and b"\n" not in host.lua_buf:
                used = self.cpu()
                began = used if began is None else began
                if used - began >= limit:
                    self.end(host, "it ran for %d seconds of cpu time without returning to the host (cpu_seconds)" % limit)

    def count(self, host, request):
        self.heard = True
        now = time.monotonic()
        if now - self.since >= WINDOW:
            self.since, self.calls, self.opens = now, 0, 0
        self.calls += 1
        if self.conf["calls"] and self.calls > self.conf["calls"]:
            self.end(host, "it made more than %d calls in 10 seconds (calls)" % self.conf["calls"])
        if request.get("op") == "call" and request.get("method") in OPENS:
            self.opens += terminals_in(request)
            if self.conf["opens"] and self.opens > self.conf["opens"]:
                self.end(host, "it asked for more than %d terminals in 10 seconds (opens)" % self.conf["opens"])

    def too_many(self, procs):
        limit = self.conf["processes"]
        if limit and sum(p.popen.poll() is None for p in procs) >= limit:
            return "%d commands are already running (processes)" % limit

    def say(self, host, why):
        text = "".join(c if c.isprintable() else "?" for c in "%s was ended: %s" % (self.name, why))
        # a block draws on the alternate screen, so leave it before printing
        if hasattr(host, "restore"):
            host.restore()
            host.op_block_log({"text": text})
        sys.stderr.write("Error: %s. limits are in %s\n" % (text, settings_file()))

    def end(self, host, why):
        self.say(host, why)
        self.proc.kill()
        host.shutdown(1)

    def ended(self, host, code):
        """the status to exit with when the interpreter stopped by itself"""
        # it never started, so ask about the scope again next time
        if self.scoped and not self.heard:
            forget_scope()
        if code == -signal.SIGXFSZ:
            self.say(host, "it wrote a file past %d MB (file_mb)" % self.conf["file_mb"])
        elif code == -signal.SIGKILL and self.scoped:
            self.say(host, "the system killed it, most likely for using more than %d MB of memory (memory_mb)"
                     % self.conf["memory_mb"])
        elif code in (-signal.SIGKILL, -signal.SIGSEGV, -signal.SIGABRT, -signal.SIGBUS):
            self.say(host, "lua stopped with " + signal.Signals(-code).name)
        else:
            return code
        return 1
