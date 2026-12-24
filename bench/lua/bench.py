#!/usr/bin/env python3
"""lua benchmarks: the programs in programs/ under luajit, lua 5.1, dactyl-lua and rex."""
import argparse
import json
import os
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import record  # noqa: E402

DACTYL_LUA = os.path.join(ROOT, "compat", "rex-lua", "dactyl-lua")
REX = os.path.expanduser("~/.local/opt/rex/1.0.1/rex")
REX_PREVIEW = os.path.expanduser("~/.local/opt/rex/1.1.0-preview.4/rex")
ALL = ["luajit", "lua5.1", "dactyl", "rex", "rex-preview"]
# what one round of each program must return
EXPECTED = {
    "arithmetic": 654046868, "block_logic": 27402, "closures": 62527500, "config_load": 503194,
    "coroutines": 3083776, "errors": 28201, "function_calls": -45819, "json": 17334, "metamethods": 240095,
    "method_calls": 285001, "number_lists": 10092331, "small_tables": 900060300, "sorting": 3309534,
    "string_building": 139397, "string_patterns": 165330, "table_fields": 6268800, "table_loops": 1813510,
    "varargs": 128112003, "word_count": 27370,
}


class Runtime:
    """one way to run a lua file, in its own scratch folders"""

    def __init__(self, name, base, rex_bin, dactyl_lua):
        self.label = name
        self.name, self.dir = name, os.path.join(base, name.replace(".", "").replace(" ", "-"))
        for sub in ("bin", "h", "r", "s", "c", "d", "t"):
            os.makedirs(os.path.join(self.dir, sub), mode=0o700)
        stub = os.path.join(self.dir, "bin", "systemctl")
        with open(stub, "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
        os.chmod(stub, 0o755)
        d = self.dir
        self.env = {
            "PATH": os.path.join(d, "bin") + ":/usr/local/bin:/usr/bin:/bin", "HOME": d + "/h",
            "XDG_RUNTIME_DIR": d + "/r", "XDG_STATE_HOME": d + "/s", "XDG_CONFIG_HOME": d + "/c",
            "XDG_DATA_HOME": d + "/d", "TMPDIR": d + "/t", "HERDR_APP_HOME": d + "/h/app",
            "LANG": os.environ.get("LANG", "C.UTF-8"),
        }
        self.server = None
        self.versions = {}
        if name.startswith("dactyl"):
            core = os.environ.get("DACTYL_LUA_DCORE") or os.environ.get("DACTYL_CORE") or shutil.which("dcore")
            if not (core and shutil.which("luajit") or core and shutil.which("lua5.1")):
                raise LookupError("needs dcore and luajit or lua5.1")
            os.symlink(os.path.realpath(core), d + "/bin/dcore")
            self.env["DC_SESSION"] = "bench"
            self.argv = [sys.executable, dactyl_lua, "do"]
            lua = shutil.which("luajit") or shutil.which("lua5.1")
            self.versions = {"dactyl-lua": record.scripts(os.path.dirname(dactyl_lua)), "lua": record.binary(lua, ("-v",), self.env),
                             "dactyl-core": record.binary(core, env=self.env)}
            self.server = json.loads(self.cli(["dcore", "server", "status", "--json"]))["pid"]
        elif name.startswith("rex"):
            if not os.access(rex_bin, os.X_OK):
                raise LookupError("no rex binary at " + rex_bin)
            self.rex = rex_bin
            self.env.update(REX_RUNTIME_DIR=d + "/r", REX_AUTOSTART="0")
            self.argv = [rex_bin, "do"]
            self.versions = {"rex": record.binary(rex_bin, ("version",), self.env)}
            self.label = self.cli([rex_bin, "version"]).decode().split("\n")[0]
            self.cli([rex_bin, "server", "start"])
            self.server = json.loads(self.cli([rex_bin, "server", "status", "--json"]))["pid"]
        else:
            path = shutil.which(name)
            if not path:
                raise LookupError(name + " is not installed")
            self.argv = [path]
            self.versions = {name: record.binary(path, ("-v",), self.env)}

    def cli(self, argv):
        return subprocess.run(argv, env=self.env, cwd=self.dir, check=True, capture_output=True, timeout=60).stdout

    def inline(self, code):
        return self.argv + ["-e", code]

    def run(self, args, rounds=None):
        env = dict(self.env, BENCH_ROUNDS=str(rounds)) if rounds else self.env
        start = time.perf_counter()
        done = subprocess.run(self.argv + args, env=env, cwd=self.dir, capture_output=True, text=True, timeout=900)
        wall = time.perf_counter() - start
        if done.returncode:
            raise RuntimeError("%s %s: %s" % (self.name, " ".join(args), done.stderr.strip()[-600:]))
        return wall, done.stdout

    def stop(self):
        if not self.server:
            return
        if self.name.startswith("dactyl"):
            for t in json.loads(self.cli(["dcore", "ls", "--json"]))["terminals"]:
                subprocess.run(["dcore", "kill", t["address"]], env=self.env, capture_output=True, timeout=30)
        else:
            subprocess.run([self.rex, "server", "stop"], env=self.env, capture_output=True, timeout=30)
        if ours(self.server, self.dir):
            os.kill(self.server, signal.SIGTERM)
            for _ in range(50):
                if not ours(self.server, self.dir):
                    break
                time.sleep(0.1)
        self.server = None


def ours(pid, folder):
    try:
        with open("/proc/%d/environ" % pid, "rb") as f:
            return ("XDG_RUNTIME_DIR=" + folder + "/r").encode() in f.read().split(b"\0")
    except OSError:
        return False


def descendants(pid):
    found = [pid]
    for p in found:
        try:
            for task in os.listdir("/proc/%d/task" % p):
                with open("/proc/%d/task/%s/children" % (p, task)) as f:
                    found += [int(c) for c in f.read().split()]
        except OSError:
            pass
    return found


def peak_kb(pid):
    try:
        with open("/proc/%d/status" % pid) as f:
            return next(int(line.split()[1]) for line in f if line.startswith("VmHWM:"))
    except (OSError, StopIteration):
        return 0


def comm(pid):
    try:
        with open("/proc/%d/comm" % pid) as f:
            return f.read().strip()
    except OSError:
        return None


def program_memory_mb(rt, name, every=0.002):
    """peak resident memory of the processes one run of a program adds: each one's own peak, read until it ends"""
    before = set(descendants(rt.server)) if rt.server else set()
    p = subprocess.Popen(rt.argv + [program(name)], env=rt.env, cwd=rt.dir, stdout=subprocess.PIPE, text=True)
    found = {}
    try:
        while p.poll() is None:
            pids = descendants(p.pid)
            if rt.name.startswith("rex"):
                pids += [c for c in descendants(rt.server) if c not in before]
            for pid in pids:
                found[pid] = max(found.get(pid, 0), peak_kb(pid))
            time.sleep(every)
        check(name, p.stdout.read())
    finally:
        if p.poll() is None:
            p.kill()
        p.wait()
        p.stdout.close()
    return round(sum(found.values()) / 1024, 1)


def idle_memory_mb(rt):
    """peak resident memory of the processes a script adds when all it does is sleep"""
    sleeper = ("os.execute('sleep 1')" if rt.name.startswith("lua") else "rex.sleep(1)")
    before = set(descendants(rt.server)) if rt.server else set()
    p = subprocess.Popen(rt.inline(sleeper), env=rt.env, cwd=rt.dir, stdout=subprocess.DEVNULL)
    time.sleep(0.6)
    pids = descendants(p.pid)
    if rt.name.startswith("rex"):
        pids += [c for c in descendants(rt.server) if c not in before]
    found = {}
    for pid in pids:
        name = comm(pid)
        if name and name not in ("sh", "sleep"):
            found["%s:%d" % (name, pid)] = peak_kb(pid)
    p.wait()
    return {k: round(v / 1024, 1) for k, v in found.items()}


def check(name, out):
    fields = out.split()
    if len(fields) != 2 or int(fields[1]) != EXPECTED[name]:
        raise RuntimeError("%s: wrong answer %r, expected %d" % (name, out, EXPECTED[name]))
    return float(fields[0])


def program(name):
    return os.path.join(HERE, "programs", name + ".lua")


def median(values):
    return statistics.median(values)


def table(results, runtimes):
    def row(label, cells):
        return "| " + " | ".join([label] + cells) + " |"

    lines = [row("ms, whole command", runtimes), row("---", ["---"] * len(runtimes))]
    for name in sorted(EXPECTED):
        lines.append(row(name.replace("_", " "), ["%.0f" % results[r]["programs"][name]["wall_ms"] for r in runtimes]))
    lines.append(row("all 19", ["%.0f" % sum(p["wall_ms"] for p in results[r]["programs"].values()) for r in runtimes]))
    lines.append(row("empty script", ["%.1f" % results[r]["startup_ms"] for r in runtimes]))
    lines.append(row("memory, script that only sleeps, MB", ["%.0f" % sum(results[r]["idle_memory_mb"].values()) for r in runtimes]))
    lines.append(row("peak memory, highest of the 19, MB", ["%.0f" % max(p["memory_mb"] for p in results[r]["programs"].values()) for r in runtimes]))
    return "\n".join(lines)


CALLS = [
    ("host_us", "call answered by the host, us"), ("core_us", "one request to dactyl-core, us"),
    ("list_us", "terminal.list, us"), ("view_us", "rex.session.view, us"), ("title_us", "a block's title, us"),
    ("events_per_s", "events handled per second"),
]


def calls_table(results, runtimes):
    lines = ["| one after another | " + " | ".join(runtimes) + " |", "|" + " --- |" * (len(runtimes) + 1)]
    for key, label in CALLS:
        lines.append("| %s | %s |" % (label, " | ".join("%.0f" % results[r]["calls"][key] for r in runtimes)))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--quick", action="store_true", help="one round of each program, answers only")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--only", action="append", choices=ALL)
    ap.add_argument("--rex-bin", default=os.environ.get("REX_BIN") or REX)
    ap.add_argument("--rex-preview-bin", default=os.environ.get("REX_PREVIEW_BIN") or REX_PREVIEW, help="a second rex to measure")
    ap.add_argument("--before", metavar="DACTYL_LUA", help="an older copy of dactyl-lua, measured beside this one")
    ap.add_argument("--no-calls", action="store_true", help="leave out the host call and event timings")
    ap.add_argument("--out", help="json path (default: bench/results/<time>-lua-<mode>.json). --quick writes none")
    a = ap.parse_args()
    missing = sorted(set(EXPECTED) ^ {n[:-4] for n in os.listdir(os.path.join(HERE, "programs")) if n.endswith(".lua")})
    if missing:
        sys.exit("programs and expected answers differ: " + " ".join(missing))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    base = tempfile.mkdtemp(prefix="lb-")
    started, results = [], {}
    try:
        names = a.only or (ALL[:3] if a.quick else ALL)
        if a.before and "dactyl" in names:
            names = names[:names.index("dactyl")] + ["dactyl before"] + names[names.index("dactyl"):]
        for name in names:
            path = os.path.abspath(a.before) if name == "dactyl before" else DACTYL_LUA
            try:
                rt = Runtime(name, base, a.rex_preview_bin if name == "rex-preview" else a.rex_bin, path)
            except LookupError as e:
                print("skipped %s: %s" % (name, e), file=sys.stderr)
                continue
            started.append(rt)
        if a.quick:
            for rt in started:
                for name in sorted(EXPECTED):
                    check(name, rt.run([program(name)], rounds=1)[1])
                print("%s: %d answers ok" % (rt.name, len(EXPECTED)))
            return
        report = record.start("lua", "full" if a.runs >= 5 else "quick", {"runs": a.runs, "programs": sorted(EXPECTED), "login_scope": False})
        times = {rt.name: {n: [] for n in EXPECTED} for rt in started}
        empty = {rt.name: [] for rt in started}
        # runtimes take turns, so a busy moment on the machine lands on all of them
        for i in range(a.runs):
            for name in sorted(EXPECTED):
                for rt in started:
                    wall, out = rt.run([program(name)])
                    times[rt.name][name].append((wall, check(name, out)))
                print("run %d/%d %s" % (i + 1, a.runs, name), file=sys.stderr)
        for i in range(a.runs * 4):
            for rt in started:
                empty[rt.name].append(rt.run(rt.inline("return 1")[len(rt.argv):])[0])
        for rt in started:
            results[rt.label] = {
                "programs": {n: {"wall_ms": median(w for w, _ in v) * 1000, "inside_ms": median(s for _, s in v) * 1000}
                             for n, v in times[rt.name].items()},
                "startup_ms": median(empty[rt.name]) * 1000,
                "idle_memory_mb": idle_memory_mb(rt),
            }
            for name in sorted(EXPECTED):
                results[rt.label]["programs"][name]["memory_mb"] = median(program_memory_mb(rt, name) for _ in range(3))
            report["versions"][rt.label] = rt.versions
        calls = [rt for rt in started if rt.name.startswith("dactyl") and not a.no_calls]
        seen = {rt.name: [] for rt in calls}
        for _ in range(a.runs):
            for rt in calls:
                seen[rt.name].append(json.loads(rt.run([os.path.join(HERE, "calls.lua")])[1].strip().splitlines()[-1]))
        for rt in calls:
            results[rt.label]["calls"] = {k: median(s[k] for s in seen[rt.name]) for k in seen[rt.name][0]}
        if results:
            print(table(results, list(results)))
            if any(rt.name.startswith("dactyl") for rt in started):
                print("\ndactyl ran without the systemd scope a login session adds around lua, so its times leave that out")
        if seen:
            print("\n" + calls_table(results, list(seen)))
        if results:
            report["results"] = results
            print("\njson: " + record.write(report, a.out))
    finally:
        for rt in started:
            rt.stop()
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    main()
