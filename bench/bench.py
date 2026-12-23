#!/usr/bin/env python3
import argparse
import atexit
import json
import os
import pty
import re
import select
import shutil
import signal
import statistics
import struct
import subprocess
import sys
import tempfile
import termios
import time
import fcntl

CLK = os.sysconf("SC_CLK_TCK")
PAGE_KB = os.sysconf("SC_PAGE_SIZE") // 1024
ROOT = os.path.dirname(os.path.abspath(__file__))
ACTIVE = []


def now():
    return time.perf_counter()


def ms(a, b):
    return (b - a) * 1000.0


class Skip(Exception):
    pass


class Unsafe(Exception):
    pass


def proc_rss_mb(pid):
    with open(f"/proc/{pid}/status") as f:
        for line in f:
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024.0
    return 0.0


def proc_ticks(pid):
    with open(f"/proc/{pid}/stat") as f:
        raw = f.read()
    fields = raw[raw.rindex(")") + 2:].split()
    return int(fields[11]) + int(fields[12])


def alive(pid):
    return os.path.exists(f"/proc/{pid}")


def environ_of(pid):
    try:
        with open(f"/proc/{pid}/environ", "rb") as f:
            return f.read().split(b"\0")
    except OSError:
        return []


class Server:
    pfx = ""
    name = ""
    binary = ""

    def __init__(self, base, cfg):
        self.cfg = cfg
        self.root = tempfile.mkdtemp(prefix=f"{self.name[:2]}-", dir=base)
        self.home = os.path.join(self.root, "h")
        self.xdg = {
            "XDG_CONFIG_HOME": os.path.join(self.root, "c"),
            "XDG_STATE_HOME": os.path.join(self.root, "s"),
            "XDG_DATA_HOME": os.path.join(self.root, "d"),
            "XDG_RUNTIME_DIR": os.path.join(self.root, "r"),
        }
        os.makedirs(self.home)
        for v in self.xdg.values():
            os.makedirs(v)
        os.chmod(self.xdg["XDG_RUNTIME_DIR"], 0o700)
        if len(self.root) > 60:
            raise Unsafe(f"temp dir too long for a unix socket path: {self.root}")
        self.pids = set()
        self.started = False
        ACTIVE.append(self)

    def env(self):
        e = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": self.home,
            "SHELL": "/bin/bash",
            "TERM": "xterm-256color",
            "LANG": "C.UTF-8",
        }
        e.update(self.xdg)
        e.update(self.extra_env())
        return e

    def extra_env(self):
        return {}

    def cli(self, args, timeout=60, check=True, stdin=None):
        p = subprocess.run(
            [self.binary] + args,
            env=self.env(),
            cwd=self.home,
            stdin=stdin if stdin is not None else subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if check and p.returncode != 0:
            raise RuntimeError(f"{self.name} {' '.join(args[:3])} rc={p.returncode}: {p.stderr.strip()[:200]}")
        return p.stdout

    def server_pids(self):
        raise NotImplementedError

    def refresh_pids(self):
        try:
            self.pids.update(self.server_pids())
        except Exception:
            pass

    def verify_throwaway(self):
        marker = f"XDG_RUNTIME_DIR={self.xdg['XDG_RUNTIME_DIR']}".encode()
        pids = self.server_pids()
        if not pids:
            raise Unsafe("no server pid found")
        main = pids[0]
        if marker not in environ_of(main):
            raise Unsafe(f"server pid {main} does not carry the throwaway runtime dir")
        if self.count_live() != self.expected_live:
            raise Unsafe("throwaway server did not start with the expected terminals")

    expected_live = 0

    def stop(self):
        if self.started:
            self.refresh_pids()
            try:
                self.cli(["server", "stop"], timeout=30, check=False)
            except Exception:
                pass
            self.started = False
        self.sweep()

    def sweep(self):
        marker = f"XDG_RUNTIME_DIR={self.xdg['XDG_RUNTIME_DIR']}".encode()
        victims = set(p for p in self.pids if alive(p) and marker in environ_of(p))
        me = os.getpid()
        for d in os.listdir("/proc"):
            if d.isdigit() and int(d) != me and marker in environ_of(int(d)):
                victims.add(int(d))
        for sig in (signal.SIGTERM, signal.SIGKILL):
            for p in list(victims):
                if alive(p) and marker in environ_of(p):
                    try:
                        os.kill(p, sig)
                    except OSError:
                        pass
            deadline = now() + 3
            while now() < deadline and any(alive(p) and marker in environ_of(p) for p in victims):
                time.sleep(0.05)

    def cleanup(self):
        self.stop()
        shutil.rmtree(self.root, ignore_errors=True)
        if self in ACTIVE:
            ACTIVE.remove(self)

    def rss_mb(self):
        self.refresh_pids()
        return sum(proc_rss_mb(p) for p in self.server_pids() if alive(p))

    def ticks(self):
        return sum(proc_ticks(p) for p in self.server_pids() if alive(p))


class HerdrLike(Server):
    cfgname = ""

    def start(self):
        d = os.path.join(self.xdg["XDG_CONFIG_HOME"], self.cfgname)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "config.toml"), "w") as f:
            f.write("history_mb = 50\n")
        out = self.cli(["server", "start", "--json"], timeout=30)
        self.started = True
        self.refresh_pids()
        return out

    def server_pids(self):
        st = json.loads(self.cli(["server", "status", "--json"], timeout=15))
        pids = [st["pid"]]
        for h in st.get("holders") or []:
            pids.append(h["pid"])
        return [p for p in pids if p]

    def list(self, all_=False):
        args = ["ls", "--json"] + (["--all"] if all_ else [])
        return json.loads(self.cli(args, timeout=30))["terminals"]

    def count_live(self):
        return sum(1 for t in self.list() if t.get("state") == "live")

    def create(self, argv=None):
        args = ["run", "--bg", "--json", "--no-parent", "--cwd", self.home]
        if argv:
            args += ["--"] + argv
        return json.loads(self.cli(args, timeout=30))["address"]

    def send(self, t, text):
        self.cli(["send", t, text], timeout=30)

    def capture(self, t, lines=0):
        return self.cli(["read", t, "--lines", str(lines)], timeout=60)

    def wait_finished(self, t, timeout=300):
        end = now() + timeout
        while now() < end:
            out = json.loads(self.cli(["wait", t, "--json", "--timeout", "60"], timeout=90))
            if out.get("ended"):
                return out
        raise TimeoutError("terminal did not finish")

    def restart(self):
        self.cli(["server", "restart", "--json"], timeout=60)
        self.refresh_pids()

    def attach_first_paint_ms(self, t, marker=b"BENCH-DONE"):
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 120, 0, 0))
        answers = (
            (b"\x1b]10;?", b"\x1b]10;rgb:ffff/ffff/ffff\x1b\\"),
            (b"\x1b]11;?", b"\x1b]11;rgb:0000/0000/0000\x1b\\"),
            (b"\x1b]12;?", b"\x1b]12;rgb:ffff/ffff/ffff\x1b\\"),
            (b"\x1b[16t", b"\x1b[6;16;8t"),
            (b"\x1b[c", b"\x1b[?62;c"),
        )
        t0 = now()
        p = subprocess.Popen(
            [self.binary, "attach", t],
            env=self.env(),
            cwd=self.home,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            start_new_session=True,
        )
        os.close(slave)
        try:
            buf = b""
            answered = set()
            while now() - t0 < 10:
                r, _, _ = select.select([master], [], [], 0.05)
                if not r:
                    continue
                buf += os.read(master, 65536)
                for q, a in answers:
                    if q in buf and q not in answered:
                        answered.add(q)
                        os.write(master, a)
                if marker in buf:
                    dt = ms(t0, now())
                    os.write(master, b"\x1c")
                    try:
                        p.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        p.kill()
                        p.wait()
                    return dt
            raise TimeoutError("attach did not paint the screen")
        finally:
            os.close(master)
            if p.poll() is None:
                p.kill()
                p.wait()


class Dactyl(HerdrLike):
    name = "dactyl"
    pfx = "DC"
    cfgname = "dactyl-core"
    notes = "dcore from ~/.local/bin"

    def __init__(self, base, cfg):
        self.binary = shutil.which("dcore") or ""
        if not self.binary:
            raise Skip("dcore not on PATH")
        super().__init__(base, cfg)

    def extra_env(self):
        return {"DC_SESSION": "bench"}


class DactylMain(Dactyl):
    name = "dactyl-main"
    path = None

    def __init__(self, base, cfg):
        super().__init__(base, cfg)
        self.binary = self.path


class Herdr(HerdrLike):
    name = "herdr"
    pfx = "HC"
    cfgname = "herdr-core"

    def __init__(self, base, cfg):
        self.binary = shutil.which("hc") or ""
        if not self.binary:
            raise Skip("hc not on PATH")
        super().__init__(base, cfg)

    def extra_env(self):
        return {"HC_SESSION": "bench"}


DEFAULT_REX = os.path.expanduser("~/.local/opt/rex/1.0.1/rex")
REX_BIN = {"path": None}


def find_rex():
    for c in (REX_BIN["path"], os.environ.get("REX_BIN"), DEFAULT_REX):
        if c and os.access(c, os.X_OK):
            return c
    return shutil.which("rex") or ""


class Rex(Server):
    name = "rex"
    pfx = "REX"

    def __init__(self, base, cfg):
        self.binary = find_rex()
        if not self.binary:
            raise Skip("no rex binary (set REX_BIN or --rex-bin)")
        self.sid = None
        super().__init__(base, cfg)

    def extra_env(self):
        return {"REX_RUNTIME_DIR": self.xdg["XDG_RUNTIME_DIR"], "REX_AUTOSTART": "0"}

    def start(self):
        out = self.cli(["server", "start"], timeout=30)
        self.started = True
        self.refresh_pids()
        return out

    def server_pids(self):
        st = json.loads(self.cli(["server", "status", "--json"], timeout=15))
        return [st["pid"]] if st.get("pid") else []

    def list(self, all_=False):
        if self.sid is None:
            ss = json.loads(self.cli(["ls", "--json"], timeout=30))["sessions"]
            if not ss:
                return []
            self.sid = ss[0]["session_id"]
        return json.loads(self.cli(["block", "ls", "-s", self.sid, "--json"], timeout=30))["blocks"]

    def count_live(self):
        return len(self.list())

    def create(self, argv=None):
        cmd = ["--shell=none", "--cwd", self.home]
        if argv:
            cmd.append("--keep-open")
        tail = ["--"] + (argv or ["/bin/bash"])
        if self.sid is None:
            out = json.loads(self.cli(["new", "--json"] + cmd + tail, timeout=30))
            self.sid = out["session_id"]
            return out["initial_windows"][0]["block_ids"][0]
        out = json.loads(self.cli(["run", "--json", "-s", self.sid] + cmd + tail, timeout=30))
        return out["block_ids"][0]

    def send(self, t, text):
        self.cli(["send", "-b", t, text + "\r"], timeout=30)

    def capture(self, t, lines=0):
        return self.cli(["capture", "-b", t], timeout=60)

    def wait_finished(self, t, timeout=300):
        end = now() + timeout
        while now() < end:
            p = subprocess.run(
                [self.binary, "wait", t, "--json", "--for", "60s"],
                env=self.env(), cwd=self.home, stdin=subprocess.DEVNULL,
                capture_output=True, text=True, timeout=90,
            )
            if p.returncode == 0 and p.stdout.strip():
                return json.loads(p.stdout)
        raise TimeoutError("terminal did not finish")

    def restart(self):
        self.cli(["server", "stop"], timeout=60)
        self.start()

    def attach_first_paint_ms(self, t):
        raise Skip("rex 1.0.1 has no cli attach command")


TOOLS = {"dactyl-main": DactylMain, "dactyl": Dactyl, "herdr": Herdr, "rex": Rex}

METRICS = [
    ("cold_start_ms", "server cold start", "ms"),
    ("cli_floor_ms", "cli call floor (ls, idle)", "ms"),
    ("create_1_ms", "create 1 terminal, ready", "ms"),
    ("create_10_ms", "create 10 terminals, ready", "ms"),
    ("create_50_ms", "create 50 terminals, ready", "ms"),
    ("throughput_s", "output of N bytes, until finished", "s"),
    ("throughput_mb_s", "output rate", "MB/s"),
    ("roundtrip_ms", "input round trip (median of samples)", "ms"),
    ("capture_screen_ms", "capture screen only", "ms"),
    ("capture_history_ms", "capture, 100000 lines of history", "ms"),
    ("capture_history_kb", "bytes returned by that capture", "KB"),
    ("attach_first_paint_ms", "attach, time until screen painted", "ms"),
    ("rss_idle_mb", "rss idle, 0 terminals", "MB"),
    ("rss_10_mb", "rss with 10 terminals", "MB"),
    ("rss_50_mb", "rss with 50 terminals", "MB"),
    ("rss_after_tp_mb", "rss after output test", "MB"),
    ("cpu_idle_50_pct", "cpu idle, 50 terminals (1 core = 100)", "%"),
    ("restart_back_ms", "server restart until list answers", "ms"),
    ("restart_survived", "terminals and programs survived restart", "ratio"),
    ("restart_count_kept", "terminal count unchanged after restart", "ratio"),
]


def poll_marker(srv, t, marker, timeout=20):
    end = now() + timeout
    while now() < end:
        if marker in srv.capture(t):
            return now()
    raise TimeoutError(f"marker {marker} not seen")


def probe_ready(srv, t, n):
    end = now() + 30
    while now() < end:
        if srv.capture(t).strip():
            return
    raise TimeoutError("terminal never showed a prompt")


def cpu_window(srv, seconds):
    srv.refresh_pids()
    a = srv.ticks()
    t0 = now()
    time.sleep(seconds)
    b = srv.ticks()
    return (b - a) / CLK / (now() - t0) * 100.0


def one_run(cls, base, cfg, log):
    srv = cls(base, cfg)
    r = {}
    errors = {}

    def step(key, fn):
        try:
            v = fn()
            if isinstance(v, dict):
                r.update(v)
            elif v is not None:
                r[key] = v
        except Skip as e:
            errors[key] = f"skipped: {e}"
        except Unsafe:
            raise
        except Exception as e:
            errors[key] = f"{type(e).__name__}: {e}"
            log(f"    {key}: {errors[key]}")

    try:
        def cold():
            t0 = now()
            srv.start()
            while True:
                try:
                    srv.list()
                    break
                except Exception:
                    if now() - t0 > 30:
                        raise
                    time.sleep(0.002)
            dt = ms(t0, now())
            srv.verify_throwaway()
            return dt

        cold_ms = cold()
        r["cold_start_ms"] = cold_ms
        time.sleep(1.0)

        def floor():
            xs = []
            for _ in range(15):
                t0 = now()
                srv.list()
                xs.append(ms(t0, now()))
            return statistics.median(xs)

        step("cli_floor_ms", floor)
        step("rss_idle_mb", srv.rss_mb)

        terms = []
        acc = {"t": 0.0}

        def grow(to):
            t0 = now()
            while len(terms) < to:
                terms.append(srv.create())
            srv.expected_live = len(terms)
            probe_ready(srv, terms[-1], len(terms))
            acc["t"] += ms(t0, now())
            return acc["t"]

        step("create_1_ms", lambda: grow(1))
        step("create_10_ms", lambda: grow(10))
        step("rss_10_mb", lambda: (time.sleep(0.5), srv.rss_mb())[1])
        step("create_50_ms", lambda: grow(50))
        step("rss_50_mb", lambda: (time.sleep(0.5), srv.rss_mb())[1])

        def idle_cpu():
            time.sleep(1.0)
            return cpu_window(srv, cfg["cpu_window"])

        step("cpu_idle_50_pct", idle_cpu)

        def roundtrip():
            t = terms[0]
            xs = []
            for i in range(cfg["rt_samples"]):
                n = 1000 + i
                t0 = now()
                srv.send(t, f"echo RT$(({n}+1))")
                t1 = poll_marker(srv, t, f"RT{n + 1}")
                xs.append(ms(t0, t1))
            return statistics.median(xs)

        step("roundtrip_ms", roundtrip)


        def throughput():
            nbytes = cfg["bytes"]
            script = f"yes 0123456789abcdef | head -c {nbytes}; echo; echo BENCH-DONE"
            t0 = now()
            t = srv.create(["sh", "-c", script])
            srv.wait_finished(t)
            dt = now() - t0
            return {"throughput_s": dt, "throughput_mb_s": nbytes / 1e6 / dt}

        step("throughput_s", throughput)
        step("rss_after_tp_mb", srv.rss_mb)

        hist = {}

        def scrollback_terminal():
            script = "seq 1 500000; echo BENCH-DONE; exec sleep 3600"
            t = srv.create(["sh", "-c", script])
            poll_marker(srv, t, "BENCH-DONE", timeout=60)
            hist["t"] = t

        step("scrollback", scrollback_terminal)

        def cap_screen():
            xs = []
            for _ in range(cfg["cap_samples"]):
                t0 = now()
                srv.capture(hist["t"], 0)
                xs.append(ms(t0, now()))
            return statistics.median(xs)

        def cap_hist():
            xs = []
            size = 0
            for _ in range(cfg["cap_samples"]):
                t0 = now()
                out = srv.capture(hist["t"], 100_000)
                xs.append(ms(t0, now()))
                size = len(out.encode())
            return {"capture_history_ms": statistics.median(xs), "capture_history_kb": size / 1024.0}

        step("capture_screen_ms", cap_screen)
        step("capture_history_ms", cap_hist)

        def attach():
            xs = [srv.attach_first_paint_ms(hist["t"]) for _ in range(cfg["cap_samples"])]
            return statistics.median(xs)

        step("attach_first_paint_ms", attach)

        def restart():
            t = terms[0]
            srv.send(t, "echo SHPID-$$")
            end = now() + 20
            pid = None
            while now() < end and pid is None:
                m = re.search(r"^SHPID-(\d+)", srv.capture(t), re.M)
                if m:
                    pid = m.group(1)
            if pid is None:
                raise RuntimeError("no shell pid")
            srv.send(t, "BM=keepme")
            time.sleep(0.2)
            before = srv.count_live()
            srv.expected_live = before
            t0 = now()
            srv.restart()
            while True:
                try:
                    after = srv.count_live()
                    break
                except Exception:
                    if now() - t0 > 60:
                        raise
                    time.sleep(0.005)
            back = ms(t0, now())
            srv.expected_live = after
            srv.verify_throwaway()
            ok_prog = False
            try:
                srv.send(t, 'echo "AFT-$BM-$$"')
                end = now() + 20
                while now() < end and not ok_prog:
                    ok_prog = f"AFT-keepme-{pid}" in srv.capture(t)
            except Exception:
                pass
            survived = 1.0 if (after == before and ok_prog) else 0.0
            return {
                "restart_back_ms": back,
                "restart_survived": survived,
                "restart_count_kept": 1.0 if after == before else 0.0,
            }

        step("restart_back_ms", restart)
    finally:
        srv.cleanup()
    return r, errors


def summarize(vals):
    vals = [v for v in vals if v is not None]
    if not vals:
        return None
    return {"median": statistics.median(vals), "min": min(vals), "max": max(vals), "n": len(vals)}


def fmt(s, unit):
    if s is None:
        return "n/a"
    d = 2 if unit in ("s", "MB/s", "ratio") else 1
    if unit == "ratio":
        return f"{s['median']:.2f}"
    return f"{s['median']:.{d}f} ({s['min']:.{d}f}-{s['max']:.{d}f})"


def native_floor(nbytes):
    t0 = now()
    subprocess.run(
        ["sh", "-c", f"yes 0123456789abcdef | head -c {nbytes} > /dev/null"],
        check=True,
        stdin=subprocess.DEVNULL,
    )
    return now() - t0


def cleanup_except(keep):
    for s in list(ACTIVE):
        if s not in keep:
            s.cleanup()


def cleanup_all(*_):
    for s in list(ACTIVE):
        try:
            s.cleanup()
        except Exception:
            pass


def on_signal(signum, _frame):
    cleanup_all()
    sys.exit(130)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--only", action="append", choices=list(TOOLS), help="repeat for more than one tool")
    ap.add_argument("--rex-bin", help="path to the rex binary (default: $REX_BIN, then the bundled path, then PATH)")
    ap.add_argument("--main-dcore", help="a second dcore to compare against, shown as dactyl-main")
    ap.add_argument("--out")
    ap.add_argument("--runs", type=int)
    ap.add_argument("--base", default=f"/tmp/dbench-{os.getuid()}")
    a = ap.parse_args()
    REX_BIN["path"] = a.rex_bin
    DactylMain.path = os.path.abspath(a.main_dcore) if a.main_dcore else None

    cfg = (
        {"runs": 3, "bytes": 20_000_000, "cpu_window": 3.0, "rt_samples": 10, "cap_samples": 5}
        if a.quick
        else {"runs": 5, "bytes": 100_000_000, "cpu_window": 8.0, "rt_samples": 20, "cap_samples": 10}
    )
    if a.runs:
        cfg["runs"] = a.runs
    os.makedirs(a.base, exist_ok=True)
    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)
    atexit.register(cleanup_all)

    def log(msg):
        print(msg, file=sys.stderr, flush=True)

    out = a.out or os.path.join(ROOT, "results", time.strftime("%Y%m%d-%H%M%S") + ("-quick" if a.quick else "") + ".json")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)

    report = {
        "mode": "quick" if a.quick else "full",
        "config": cfg,
        "host": {"cpus": os.cpu_count(), "kernel": os.uname().release},
        "native_floor_s": None,
        "tools": {},
    }
    try:
        report["native_floor_s"] = native_floor(cfg["bytes"])
    except Exception:
        pass

    names = [n for n in TOOLS if n in (a.only or TOOLS) and (n != "dactyl-main" or a.main_dcore)]
    for name in names:
        report["tools"][name] = {"status": "ok", "runs": [], "errors": []}
    # one run of each tool per round, so a slow minute on the machine hits all of them
    for i in range(cfg["runs"]):
        for name in names:
            entry = report["tools"][name]
            if entry["status"] != "ok":
                continue
            log(f"[{name}] run {i + 1}/{cfg['runs']}")
            try:
                r, errs = one_run(TOOLS[name], a.base, cfg, log)
                entry["runs"].append(r)
                entry["errors"].append(errs)
            except Skip as e:
                entry["status"] = f"not run: {e}"
                log(f"  {entry['status']}")
            except Unsafe as e:
                entry["status"] = f"aborted: {e}"
                log(f"  {entry['status']}")
                cleanup_all()
    for entry in report["tools"].values():
        entry["summary"] = {
            key: summarize([r.get(key) for r in entry["runs"]]) for key, _, _ in METRICS
        }

    with open(out, "w") as f:
        json.dump(report, f, indent=2)

    cols = names
    lines = [
        f"mode: {report['mode']}, runs per tool: {cfg['runs']}, output test: {cfg['bytes'] // 1_000_000} MB, "
        f"native pipe floor for it: {report['native_floor_s']:.2f} s"
        if report["native_floor_s"]
        else f"mode: {report['mode']}",
        "",
        "| metric | " + " | ".join(cols) + " |",
        "| --- | " + " | ".join("---" for _ in cols) + " |",
    ]
    for key, label, unit in METRICS:
        cells = []
        for c in cols:
            e = report["tools"][c]
            cells.append(fmt(e["summary"].get(key), unit) if e["status"] == "ok" else e["status"][:40])
        lines.append(f"| {label} ({unit}) | " + " | ".join(cells) + " |")
    lines.append("")
    lines.append("cells: median (min-max) over runs")
    for c in cols:
        errs = {}
        for er in report["tools"][c]["errors"]:
            for k, v in er.items():
                errs.setdefault(k, v)
        for k, v in errs.items():
            lines.append(f"{c} {k}: {v}")
    lines.append(f"json: {out}")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
