#!/usr/bin/env python3
"""how long a lua block takes to handle one key and redraw

runs compat/rex-lua/examples/tasks.lua in a pseudo-terminal and times each action from the key being written
until the whole redraw has been read back. stdlib only, linux only. see bench/README.md
"""
import argparse
import fcntl
import json
import os
import pty
import select
import shutil
import signal
import socket
import statistics
import struct
import subprocess
import sys
import tempfile
import termios
import threading
import time

import record

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLOCK = os.path.join(ROOT, "compat", "rex-lua", "examples", "tasks.lua")
FRAME_BLOCK = os.path.join(ROOT, "bench", "tasks_frame.lua")
SYNC_START, SYNC_END = b"\x1b[?2026h", b"\x1b[?2026l"
WORDS = ["ship", "the map", "seed", "tide", "paint", "night", "kite", "export", "orch", "label"]
# the block host asks dactyl-core which session it is in. these answer in its place, so none is needed:
# a socket held by this script, and for runtimes from before they used the socket, a program in place of dcore
CORE = """import json, sys
for line in sys.stdin:
    print(json.dumps({"id": json.loads(line)["id"], "result": {"terminals": []}}), flush=True)
"""


def answer(conn):
    with conn, conn.makefile("rwb") as f:
        try:
            for line in f:
                f.write(json.dumps({"id": json.loads(line)["id"], "result": {"terminals": []}}).encode() + b"\n")
                f.flush()
        except OSError:
            pass


def stand_in(folder):
    path = os.path.join(folder, "dactyl-core", "default.sock")
    os.makedirs(os.path.dirname(path), mode=0o700)
    server = socket.socket(socket.AF_UNIX)
    server.bind(path)
    server.listen()

    def serve():
        while True:
            try:
                conn = server.accept()[0]
            except OSError:
                return
            threading.Thread(target=answer, args=(conn,), daemon=True).start()

    threading.Thread(target=serve, daemon=True).start()
    program = os.path.join(folder, "bin", "dcore")
    os.makedirs(os.path.dirname(program))
    with open(program, "w") as f:
        f.write("#!%s\n%s" % (sys.executable, CORE))
    os.chmod(program, 0o700)
    return server


ORDER = ["move the selection", "mark a task done", "type in the filter", "clear the filter",
         "group by project", "change the sort order", "background update",
         "background update, sorted by progress"]


class Block:
    def __init__(self, args, folder):
        self.cols, self.rows = args.cols, args.lines
        self.bytes = []
        env = {k: os.environ[k] for k in ("LANG", "DACTYL_LUA_BIN") if k in os.environ}
        self.stand_in = os.path.join(folder, "bin", "dcore")
        env.update(PATH=os.path.dirname(self.stand_in) + ":" + os.environ.get("PATH", "/usr/bin:/bin"), HOME=folder,
                   XDG_RUNTIME_DIR=folder, XDG_STATE_HOME=os.path.join(folder, "state"), XDG_CONFIG_HOME=folder,
                   TERM="xterm-256color")
        shutil.rmtree(env["XDG_STATE_HOME"], ignore_errors=True)
        options = {"count": args.count, "every": 0, "all_rows": args.all_rows}
        command = [sys.executable, "-B", os.path.join(args.runtime, "dactyl-block"), "run", args.block, "--id", "bench",
                   "--options", json.dumps(options)]
        self.socket = os.path.join(folder, "dactyl-block", "bench.sock")
        start = time.perf_counter()
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", self.rows, self.cols, 0, 0))
            os.execve(sys.executable, command, env)
        self.frame()
        self.first_draw = (time.perf_counter() - start) * 1000

    def frame(self, seconds=20):
        """read until one whole redraw has arrived: the end of synchronized output, or else every row of a full repaint"""
        data, end = bytearray(), time.monotonic() + seconds
        while True:
            if SYNC_START in data:
                if SYNC_END in data:
                    break
            else:
                home = data.find(b"\x1b[H")
                if home >= 0 and data.count(b"\x1b[K", home) >= self.rows:
                    break
            if not select.select([self.fd], [], [], max(0, end - time.monotonic()))[0]:
                raise RuntimeError("no redraw: %r" % bytes(data[-600:]))
            try:
                data += os.read(self.fd, 65536)
            except OSError:
                raise RuntimeError("the block stopped: %r" % bytes(data[-900:]))
        if b"failed" in data:
            raise RuntimeError("the block reported an error: %r" % bytes(data[-600:]))
        return data

    def timed(self, send):
        if select.select([self.fd], [], [], 0)[0]:
            raise RuntimeError("the block drew without being asked: %r" % os.read(self.fd, 600))
        start = time.perf_counter_ns()
        send()
        data = self.frame()
        took = (time.perf_counter_ns() - start) / 1e6
        self.bytes.append(len(data))
        return took

    def key(self, text):
        return self.timed(lambda: os.write(self.fd, text.encode()))

    def method(self, name):
        s = socket.socket(socket.AF_UNIX)
        s.connect(self.socket)
        try:
            return self.timed(lambda: s.sendall(json.dumps({"method": name}).encode() + b"\n"))
        finally:
            s.close()

    def processes(self):
        """the block and what it started, without the stand-in for dcore"""
        parents = {}
        for pid in filter(str.isdigit, os.listdir("/proc")):
            try:
                with open("/proc/%s/stat" % pid) as f:
                    parents[int(pid)] = int(f.read().rsplit(")", 1)[1].split()[1])
            except OSError:
                pass
        found = [self.pid]
        for pid in found:
            found += [child for child, parent in parents.items() if parent == pid]
        kept = []
        for pid in found:
            with open("/proc/%d/cmdline" % pid, "rb") as f:
                if self.stand_in.encode() not in f.read().split(b"\0"):
                    kept.append(pid)
        return kept

    def memory(self):
        """proportional set size of those processes, in MB"""
        total = 0
        for pid in self.processes():
            with open("/proc/%d/smaps_rollup" % pid) as f:
                total += next(int(line.split()[1]) for line in f if line.startswith("Pss:"))
        return total / 1024

    def close(self):
        os.kill(self.pid, signal.SIGTERM)
        end = time.monotonic() + 10
        while time.monotonic() < end:
            if select.select([self.fd], [], [], 0.05)[0]:
                try:
                    os.read(self.fd, 65536)
                except OSError:
                    pass
            if os.waitpid(self.pid, os.WNOHANG)[0]:
                break
        else:
            os.kill(self.pid, signal.SIGKILL)
            os.waitpid(self.pid, 0)
        os.close(self.fd)


def actions(block, warmup, times):
    """(name, samples) for each action, the first warmup of each thrown away"""
    total = warmup + times

    def repeat(step):
        return [step(n) for n in range(total)][warmup:]

    yield "move the selection", repeat(lambda n: block.key("j" if n % 90 < 45 else "k"))
    yield "mark a task done", repeat(lambda n: block.key(" "))
    typed, cleared, n = [], [], 0
    while len(typed) < total or len(cleared) < total:
        block.key("/")
        typed += [block.key(ch) for ch in WORDS[n % len(WORDS)]]
        cleared.append(block.key("\x1b"))
        n += 1
    yield "type in the filter", typed[warmup:total]
    yield "clear the filter", cleared[warmup:total]
    yield "group by project", repeat(lambda n: block.key("p"))
    if total % 2:
        block.key("p")
    yield "change the sort order", repeat(lambda n: block.key("s"))
    yield "background update", repeat(lambda n: block.method("refresh"))
    # the example's fourth order is by progress, which an update changes, so every one of these sorts again
    for _ in range((3 - total) % 4):
        block.key("s")
    yield "background update, sorted by progress", repeat(lambda n: block.method("refresh"))


def percentile(samples, share):
    ordered = sorted(samples)
    return ordered[min(len(ordered) - 1, int(share * len(ordered)))]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runtime", default=os.path.join(ROOT, "compat", "rex-lua"), help="folder with the dactyl-block to run")
    ap.add_argument("--block", default=BLOCK)
    ap.add_argument("--frame", dest="block", action="store_const", const=FRAME_BLOCK,
                    help="the same board drawn with frame:print and frame:list")
    ap.add_argument("--all-rows", action="store_true", help="the block hands over every row on each draw")
    ap.add_argument("--count", type=int, default=4000)
    ap.add_argument("--cols", type=int, default=120)
    ap.add_argument("--lines", type=int, default=40)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--times", type=int, default=300, help="measured presses of each action in a run")
    ap.add_argument("--warmup", type=int, default=30)
    ap.add_argument("--starts", type=int, default=10, help="starts timed for the first draw, 1 or more")
    ap.add_argument("--out", help="json path (default: bench/results/<time>-blocks-<mode>.json)")
    args = ap.parse_args()
    args.runtime, args.block = os.path.abspath(args.runtime), os.path.abspath(args.block)

    base = os.path.join(os.path.expanduser("~"), ".cache")
    os.makedirs(base, exist_ok=True)
    folder = tempfile.mkdtemp(prefix="dblk-", dir=base)
    if args.block == FRAME_BLOCK:
        args.block = os.path.join(folder, "tasks_frame.lua")
        with open(FRAME_BLOCK) as source, open(args.block, "w") as f:
            f.write(source.read().replace("@TASKS@", BLOCK))
    found = {name: {"median": [], "p95": [], "bytes": []} for name in ORDER}
    memory, starts = [], []
    report = record.start("blocks", "full" if args.runs >= 3 and args.times >= 300 and args.starts >= 10 else "quick", {
        "block": os.path.basename(args.block), "count": args.count, "size": [args.cols, args.lines], "runs": args.runs,
        "times": args.times, "warmup": args.warmup, "starts": args.starts, "all_rows": args.all_rows})
    lua = shutil.which(os.environ.get("DACTYL_LUA_BIN") or "luajit") or shutil.which("lua5.1")
    report["versions"] = {"runtime": record.scripts(args.runtime), "lua": record.binary(lua, ("-v",)) if lua else None}
    server = stand_in(folder)
    try:
        for _ in range(args.starts):
            block = Block(args, folder)
            starts.append(block.first_draw)
            block.close()
        for run in range(args.runs):
            block = Block(args, folder)
            try:
                block.bytes.clear()
                for name, samples in actions(block, args.warmup, args.times):
                    found[name]["median"].append(statistics.median(samples))
                    found[name]["p95"].append(percentile(samples, 0.95))
                    found[name]["bytes"].append(statistics.median(block.bytes[-len(samples):]))
                    print("run %d  %-24s %7.2f ms  p95 %7.2f ms" % (run + 1, name, found[name]["median"][-1],
                                                                   found[name]["p95"][-1]), file=sys.stderr)
                memory.append(block.memory())
            finally:
                block.close()
    finally:
        server.close()
        shutil.rmtree(folder, ignore_errors=True)

    result = {
        "first_draw_ms": statistics.median(starts), "memory_mb": statistics.median(memory),
        "actions": {name: {k: statistics.median(v) for k, v in values.items()} for name, values in found.items()},
    }
    print("| action | median ms | p95 ms | bytes written |\n| --- | --- | --- | --- |")
    for name, row in result["actions"].items():
        print("| %s | %.2f | %.2f | %d |" % (name, row["median"], row["p95"], row["bytes"]))
    print("| first draw | %.0f | | |" % result["first_draw_ms"])
    print("| memory, MB | %.0f | | |" % result["memory_mb"])
    report.update(result)
    print("json: " + record.write(report, args.out))


if __name__ == "__main__":
    main()
