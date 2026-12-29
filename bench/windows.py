#!/usr/bin/env python3
"""Start each desktop window on a virtual display and time it until its terminal is drawn."""
import argparse
import atexit
import json
import os
import shutil
import signal
import struct
import subprocess
import sys
import time

import bench
import record
from bench import CLK, HerdrLike, Rex, Skip, Unsafe, alive, ms, now, proc_ticks, summarize

WIDTH, HEIGHT = 1280, 800
# bytes of the fill color in the server's blue, green, red order
FILL = b"\xaa\x00\xff"
FILLED = 0.10
PAINT = """#!/bin/bash
case "${1:-}" in -*c) exec bash "$@" ;; esac
paint() {
  read -r rows cols < <(stty size </dev/tty)
  printf -v line '%*s' "$cols" ''
  printf '\\033[H\\033[48;2;255;0;170m'
  for ((i = 1; i <= rows; i++)); do printf '\\033[%d;1H%s' "$i" "$line"; done
}
trap paint WINCH
paint
while :; do sleep 3600 & wait $!; done
"""

METRICS = [
    ("window_draw_ms", "start until the terminal is drawn", "ms"),
    ("window_launch_ms", "launcher start until the terminal is drawn", "ms"),
    ("window_mem_mb", "memory with one terminal", "MB"),
    ("window_cpu_pct", "cpu with one idle terminal (1 core = 100)", "%"),
]
DISPLAY = {"name": None, "proc": None}


def start_display():
    r, w = os.pipe()
    p = subprocess.Popen(["Xvfb", "-displayfd", str(w), "-screen", "0", f"{WIDTH}x{HEIGHT}x24", "-nolisten", "tcp", "-noreset"],
                         pass_fds=[w], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.close(w)
    with os.fdopen(r) as f:
        number = f.readline().strip()
    if not number:
        raise SystemExit("Xvfb did not start")
    DISPLAY.update(name=f":{number}", proc=p)


def stop_display():
    p = DISPLAY["proc"]
    if p and p.poll() is None:
        p.terminate()
        p.wait()


def filled():
    raw = subprocess.run(["xwd", "-root", "-silent", "-display", DISPLAY["name"]], capture_output=True).stdout
    if len(raw) < 100:
        return 0.0
    header = struct.unpack(">25I", raw[:100])
    pixels = raw[header[0] + header[19] * 12:]
    return pixels.count(FILL) / (WIDTH * HEIGHT)


def children(pid):
    kids = {}
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                with open(f"/proc/{d}/stat") as f:
                    raw = f.read()
            except OSError:
                continue
            kids.setdefault(int(raw[raw.rindex(")") + 2:].split()[1]), []).append(int(d))
    out, todo = [], [pid]
    while todo:
        p = todo.pop()
        out.append(p)
        todo += kids.get(p, [])
    return out


def pss_mb(pid):
    try:
        with open(f"/proc/{pid}/smaps_rollup") as f:
            for line in f:
                if line.startswith("Pss:"):
                    return int(line.split()[1]) / 1024.0
    except OSError:
        pass
    return 0.0


def ticks(pids):
    total = 0
    for p in pids:
        try:
            total += proc_ticks(p)
        except OSError:
            pass
    return total


class WindowMixin:
    app = ""
    app_version = None
    proc = None
    launcher = None

    def extra_env(self):
        paint = os.path.join(self.root, "paint.sh")
        if not os.path.exists(paint):
            with open(paint, "w") as f:
                f.write(PAINT)
            os.chmod(paint, 0o755)
        e = {**super().extra_env(), "DISPLAY": DISPLAY["name"], "SHELL": paint}
        for k in ("VK_DRIVER_FILES", "VK_ICD_FILENAMES"):
            if os.environ.get(k):
                e[k] = os.environ[k]
        return e

    def first_start(self):
        pass

    def open(self, command=None):
        with open(os.path.join(self.root, "app.log"), "ab") as log:
            self.proc = subprocess.Popen(command or [self.app], env=self.env(), cwd=self.home, stdin=subprocess.DEVNULL,
                                         stdout=log, stderr=log, start_new_session=True)

    def draw_ms(self, timeout=30, first=False, command=None):
        self.proc = None
        if filled() > 0:
            raise RuntimeError("an earlier window is still on the display")
        t0 = now()
        self.open(command)
        if first:
            self.first_start()
        while now() - t0 < timeout:
            if filled() >= FILLED:
                return ms(t0, now())
            # a launcher ends once its window answers
            if self.proc.poll() is not None and not (command and self.proc.returncode == 0):
                raise RuntimeError(f"window ended with {self.proc.returncode}: {self.log_tail()}")
            time.sleep(0.02)
        raise TimeoutError(f"terminal was not drawn in {timeout} s: {self.log_tail()}")

    def log_tail(self):
        with open(os.path.join(self.root, "app.log"), errors="replace") as f:
            return " / ".join(f.read().strip().splitlines()[-3:])[-400:]

    def launched(self):
        """windows of this run whose launcher has ended"""
        marker = f"XDG_RUNTIME_DIR={self.xdg['XDG_RUNTIME_DIR']}".encode()
        found = []
        for d in os.listdir("/proc"):
            try:
                if d.isdigit() and marker in bench.environ_of(int(d)) and os.path.samefile(f"/proc/{d}/exe", self.app):
                    found.append(int(d))
            except OSError:
                pass
        return found

    def close(self):
        if self.proc is None:
            return
        pids = children(self.proc.pid)
        if self.launcher:
            pids += [p for w in self.launched() for p in children(w) if p not in pids]
        for sig in (signal.SIGTERM, signal.SIGKILL):
            for p in pids:
                try:
                    os.kill(p, sig)
                except OSError:
                    pass
            end = now() + 3
            while now() < end and (self.proc.poll() is None or any(alive(p) for p in pids)):
                time.sleep(0.05)
        end = now() + 5
        while filled() > 0 and now() < end:
            time.sleep(0.05)

    def shot(self, path):
        subprocess.run(["import", "-window", "root", "-display", DISPLAY["name"], path], check=False)


class HerdrWindow(WindowMixin, HerdrLike):
    name = "herdr"
    cfgname = "herdr-core"
    app_version = ("--version",)

    def __init__(self, base, cfg):
        self.binary = shutil.which("hc") or ""
        self.app = shutil.which("herdr-app") or ""
        if not self.binary or not self.app:
            raise Skip("needs hc and herdr-app on PATH")
        super().__init__(base, cfg)
        self.app_home = os.path.join(self.root, "a")
        os.makedirs(self.app_home)

    def extra_env(self):
        # HERDR_APP_NO_UPDATE and the telemetry setting keep a benchmark from calling out
        return {**super().extra_env(), "HERDR_APP_HOME": self.app_home, "HERDR_APP_NO_UPDATE": "1",
                "HERDR_CORE_DIRS": os.path.dirname(self.binary)}

    def prepare(self):
        with open(os.path.join(self.app_home, "settings.json"), "w") as f:
            json.dump({"telemetry": False}, f)
        with open(os.path.join(self.app_home, "shared.json"), "w") as f:
            json.dump({"frame.welcomed": "done", "dactyl.news.offer": False}, f)

    def do(self, *args):
        return subprocess.run([self.app, *args], env=self.env(), cwd=self.home, capture_output=True, text=True, timeout=30)

    def first_start(self):
        end = now() + 30
        while self.do("status").returncode != 0:
            if now() > end or self.proc.poll() is not None:
                raise RuntimeError(f"window did not answer: {self.log_tail()}")
            time.sleep(0.1)
        for args in self.setup:
            r = self.do("do", *args)
            if r.returncode != 0:
                raise RuntimeError(f"{args[0]}: {(r.stderr or r.stdout).strip()[:200]}")

    setup = [["space.new"]]


class DactylWindow(HerdrWindow):
    name = "dactyl"
    cfgname = "dactyl-core"
    source = os.path.dirname(bench.ROOT)
    core = None

    def __init__(self, base, cfg):
        super().__init__(base, cfg)
        self.binary = self.core or shutil.which("dcore") or ""
        if not self.binary:
            raise Skip("needs dcore")

    def extra_env(self):
        return {**super().extra_env(), "HERDR_CORE_DIRS": os.path.join(self.source, "compat", "herdr-app"),
                "DACTYL_CORE": self.binary, "DACTYL_APP_HOME": self.app_home}

    def prepare(self):
        self.launcher = ["bash", os.path.join(self.source, "clients", "linux", "setup", "run-dactyl.sh")]
        super().prepare()
        os.makedirs(os.path.join(self.app_home, "dactyl"))
        with open(os.path.join(self.app_home, "dactyl", "telemetry.json"), "w") as f:
            json.dump({"share": False, "chosen": True}, f)
        setup = os.path.join(self.source, "clients", "linux", "setup", "install.sh")
        subprocess.run(["bash", setup, "--home", self.app_home, "--no-switch"], env=self.env(), cwd=self.home,
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=60)

    setup = [["layout.switch", "--name", "dactyl"], ["space.new"]]


class DactylMainWindow(DactylWindow):
    name = "dactyl-main"


class RexWindow(WindowMixin, Rex):
    client = ""

    def __init__(self, base, cfg):
        self.app = shutil.which(self.client) or ""
        if not self.app:
            raise Skip(f"{self.client} not on PATH")
        super().__init__(base, cfg)

    def prepare(self):
        self.create([self.env()["SHELL"]])


class RexiaWindow(RexWindow):
    name = client = "rexia"


class RuneWindow(RexWindow):
    name = client = "rex-rune"


TOOLS = {c.name: c for c in (DactylMainWindow, DactylWindow, HerdrWindow, RexiaWindow, RuneWindow)}


class Session:
    """one server and one window home, opened once untimed so first-run work is done"""

    def __init__(self, cls, base, cfg, shots, versions):
        self.srv = cls(base, cfg)
        versions[cls.name] = {"server": self.srv.version(), "app": record.binary(self.srv.app, self.srv.app_version, self.srv.env())}
        self.cfg = cfg
        self.srv.start()
        self.srv.verify_throwaway()
        self.srv.prepare()
        try:
            self.srv.draw_ms(cfg["first"], first=True)
            time.sleep(3)
        finally:
            if shots:
                self.srv.shot(os.path.join(shots, f"{cls.name}.png"))
        self.srv.close()

    def run(self):
        try:
            r = {"window_draw_ms": self.srv.draw_ms()}
            time.sleep(self.cfg["settle"])
            pids = children(self.srv.proc.pid)
            r["window_mem_mb"] = sum(pss_mb(p) for p in pids)
            a, t0 = ticks(pids), now()
            time.sleep(self.cfg["cpu_window"])
            r["window_cpu_pct"] = (ticks(pids) - a) / CLK / (now() - t0) * 100.0
        finally:
            self.srv.close()
        if self.srv.launcher:
            try:
                r["window_launch_ms"] = self.srv.draw_ms(command=self.srv.launcher)
            finally:
                self.srv.close()
        return r


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", action="append", choices=list(TOOLS))
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--rex-bin", help="path to the rex server the rex windows attach to")
    ap.add_argument("--main-source", help="a checkout to compare against, shown as dactyl-main")
    ap.add_argument("--main-dcore", help="the dcore for --main-source")
    ap.add_argument("--first-timeout", type=float, default=60, help="seconds to wait for the untimed first start")
    ap.add_argument("--shots", help="folder for one screenshot per window")
    ap.add_argument("--base", default=f"/tmp/dbench-{os.getuid()}")
    ap.add_argument("--out", help="json path (default: bench/results/<time>-windows-full.json)")
    a = ap.parse_args()
    bench.REX_BIN["path"] = a.rex_bin
    for need in ("Xvfb", "xwd"):
        if not shutil.which(need):
            raise SystemExit(f"needs {need}")
    names = [n for n in TOOLS if n in (a.only or TOOLS) and (n != "dactyl-main" or a.main_source)]
    if a.main_source:
        DactylMainWindow.source = os.path.abspath(a.main_source)
        DactylMainWindow.core = os.path.abspath(a.main_dcore) if a.main_dcore else None
    os.makedirs(a.base, exist_ok=True)
    if a.shots:
        os.makedirs(a.shots, exist_ok=True)
    signal.signal(signal.SIGINT, bench.on_signal)
    signal.signal(signal.SIGTERM, bench.on_signal)
    atexit.register(stop_display)
    atexit.register(bench.cleanup_all)
    start_display()

    cfg = {"runs": a.runs, "first": a.first_timeout, "settle": 3.0, "cpu_window": 3.0}
    report = record.start("windows", "full" if a.runs >= 5 else "quick", {
        **cfg, "display": f"Xvfb {WIDTH}x{HEIGHT}", "history": f"history_mb = {bench.HISTORY_MB} for dactyl and herdr, rex at its default"})
    report["tools"] = {}
    sessions = {}

    def attempt(name, fn):
        entry = report["tools"][name]
        try:
            return fn()
        except Skip as e:
            entry["status"] = f"not run: {e}"
        except (Unsafe, Exception) as e:
            entry["status"] = f"failed: {type(e).__name__}: {e}"
        sessions.pop(name, None)
        print(f"[{name}] {entry['status']}", file=sys.stderr, flush=True)
        return None

    for name in names:
        report["tools"][name] = {"status": "ok", "runs": []}
        s = attempt(name, lambda: Session(TOOLS[name], a.base, cfg, a.shots, report["versions"]))
        if s:
            sessions[name] = s
        else:
            bench.cleanup_except([s.srv for s in sessions.values()])
    # one run of each window per round, so a slow minute on the machine hits all of them
    for i in range(cfg["runs"]):
        for name in list(sessions):
            print(f"[{name}] run {i + 1}/{cfg['runs']}", file=sys.stderr, flush=True)
            r = attempt(name, sessions[name].run)
            if r:
                report["tools"][name]["runs"].append(r)
            else:
                bench.cleanup_except([s.srv for s in sessions.values()])
    for entry in report["tools"].values():
        entry["summary"] = {k: summarize([r.get(k) for r in entry["runs"]]) for k, _, _ in METRICS}
    print(f"json: {record.write(report, a.out)}")
    if all(e["status"] != "ok" for e in report["tools"].values()):
        raise SystemExit("no window was measured")


if __name__ == "__main__":
    main()
