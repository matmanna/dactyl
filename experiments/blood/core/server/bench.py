"""times the real dactyl-core and the blood one, a new pair of processes each round, taking turns. usage: bench.py [rounds]"""
import json
import os
import statistics
import struct
import sys
import time

from rig import CREDIT, DATA, HERE, Core

HZ = os.sysconf("SC_CLK_TCK")
LINES = b"".join(b"\x1b[3%dmline %07d\x1b[0m of a busy terminal\r\n" % (i % 8, i) for i in range(1 << 19))


def cpu(pids):
    """seconds of processor time so far"""
    total = 0
    for pid in pids:
        with open(f"/proc/{pid}/stat") as f:
            fields = f.read().rsplit(")", 1)[1].split()
        total += int(fields[11]) + int(fields[12])
    return total / HZ


def awake(pids):
    """ms on a processor so far, finer than cpu() but only for threads that are still there"""
    total = 0
    for pid in pids:
        for task in os.listdir(f"/proc/{pid}/task"):
            with open(f"/proc/{pid}/task/{task}/schedstat") as f:
                total += int(f.read().split()[0])
    return total / 1e6


def pss(pids):
    """mb, with shared pages split between the processes that share them"""
    total = 0
    for pid in pids:
        with open(f"/proc/{pid}/smaps_rollup") as f:
            total += next(int(line.split()[1]) for line in f if line.startswith("Pss:"))
    return total / 1024


def one(which):
    got = {}
    t = time.perf_counter()
    core = Core(which)
    try:
        c = core.plain()
        c.call("hello")
        got["start to first answer, ms"] = (time.perf_counter() - t) * 1000

        a = c.call("terminal.run", argv=["sh", "-c", "stty raw -echo; exec cat"], size={"cols": 100, "rows": 30})["result"]["address"]
        time.sleep(0.3)
        line = json.dumps({"id": 1, "method": "terminal.get", "params": {"terminal": a}}).encode()
        t = time.perf_counter()
        for _ in range(3000):
            c.raw(line)
        got["terminal.get, us"] = (time.perf_counter() - t) / 3000 * 1e6
        t = time.perf_counter()
        for _ in range(100):
            c.call("terminal.run", argv=["true"], wait=True, rm=True)
        got["run true and wait, ms"] = (time.perf_counter() - t) * 10

        v = core.framed()
        t = time.perf_counter()
        ch = v.call("terminal.attach", terminal=a, cols=100, rows=30)["result"]["channel"]
        while v.next()[0] != ch:
            pass
        got["attach to first screen, ms"] = (time.perf_counter() - t) * 1000
        time.sleep(0.2)
        trips = []
        for _ in range(500):
            t = time.perf_counter()
            v.send(ch, DATA, b"x")
            while v.next()[0] != ch:
                pass
            trips.append((time.perf_counter() - t) * 1e6)
            v.send(ch, CREDIT, struct.pack("<I", 1))
        got["key press to echo, us"] = statistics.median(trips)

        with open(f"{core.cwd}/lines", "wb") as f:
            f.write(LINES)
        for viewer in [True, False]:
            b = c.call("terminal.run", argv=["sh", "-c", "stty raw -echo; read x; cat lines; printf 'the end'"], size={"cols": 100, "rows": 30})["result"]["address"]
            time.sleep(0.2)
            pids = core.pids()
            before = cpu(pids)
            if viewer:
                ch = v.call("terminal.attach", terminal=b, cols=100, rows=30)["result"]["channel"]
                t = time.perf_counter()
                v.send(ch, DATA, b"\n")
                stream, _ = v.stream(ch)
                spent = time.perf_counter() - t
                assert stream.endswith(LINES + b"the end"), "bytes were lost"
            else:
                w = core.plain()
                t = time.perf_counter()
                c.call("terminal.keys", terminal=b, keys=["ctrl+j"])
                w.call("terminal.wait", terminal=b, timeout=60)
                spent = time.perf_counter() - t
            name = "watched" if viewer else "unwatched"
            got[f"{name} output, mb/s"] = len(LINES) / 1e6 / spent
            got[f"{name} output, cpu ms per mb"] = (cpu(pids) - before) * 1000 / (len(LINES) / 1e6)
            c.call("terminal.rm", terminal=b)

        for _ in range(19):
            c.call("terminal.run", argv=["cat"])
        time.sleep(0.5)
        pids = core.pids()
        got["memory with 20 terminals, mb"] = pss(pids)
        before = awake(pids)
        time.sleep(3)
        got["idle cpu with 20 terminals, ms per minute"] = (awake(pids) - before) * 20
        got["processes"] = len(pids)
    finally:
        core.close()
    return got


def main():
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 7
    load = os.getloadavg()[0]
    runs = {"rust": [], "blood": []}
    for i in range(rounds):
        for which in ["rust", "blood"] if i % 2 else ["blood", "rust"]:
            runs[which].append(one(which))
    out = {"rounds": rounds, "load_before": round(load, 2), "load_after": round(os.getloadavg()[0], 2), "output_mb": round(len(LINES) / 1e6, 1), "rows": {}}
    for name in runs["rust"][0]:
        row = {}
        for which, all_ in runs.items():
            v = [r[name] for r in all_]
            row[which] = {"median": round(statistics.median(v), 3), "min": round(min(v), 3), "max": round(max(v), 3)}
        out["rows"][name] = row
        print(f"{name:45}", *(f"{w} {r['median']:g} ({r['min']:g} to {r['max']:g})  " for w, r in row.items()), flush=True)
    path = os.path.join(HERE, "..", "results.json")
    data = json.load(open(path)) if os.path.exists(path) else {}
    data["server"] = out
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    print("load", out["load_before"], out["load_after"])


if __name__ == "__main__":
    main()
