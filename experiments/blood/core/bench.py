"""times every finished piece, taking turns, and writes pieces to results.json. usage: bench.py [rounds]"""
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = [
    # name, piece, generator, repeats, programs
    ("wire bulk", "wire", "wire-bench", 10, ["rust", "rust-slices", "blood"]),
    ("wire echo", "wire", "wire-echo", 10, ["rust", "rust-slices", "blood"]),
    ("relay build log", "relay", "log-bench", 20, ["rust", "rust-hint", "blood-plain", "blood"]),
    ("relay full-screen repaint", "relay", "tui-bench", 20, ["rust", "rust-hint", "blood-plain", "blood"]),
    ("relay images", "relay", "image-bench", 20, ["rust", "rust-hint", "blood-plain", "blood"]),
    ("gate typing", "gate", "gate-bench", 40, ["rust", "blood"]),
]


def once(program, path, repeats):
    """(seconds, seconds on a processor, output)"""
    start = time.perf_counter()
    child = subprocess.Popen([program, path, str(repeats)], stdout=subprocess.PIPE)
    out = child.stdout.read()
    _, status, usage = os.wait4(child.pid, 0)
    took = time.perf_counter() - start
    child.returncode = os.waitstatus_to_exitcode(status)
    if child.returncode:
        sys.exit(f"{program} exited with {child.returncode}")
    return took, usage.ru_utime + usage.ru_stime, out


def main():
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 7
    result = {"rounds": rounds, "load_before": round(os.getloadavg()[0], 2), "work": {}}
    with tempfile.TemporaryDirectory() as tmp:
        for name, piece, kind, repeats, programs in WORK:
            path = os.path.join(tmp, "input")
            with open(path, "wb") as f:
                subprocess.run([sys.executable, os.path.join(HERE, "gen.py"), kind], stdout=f, check=True)
            times = {p: [] for p in programs}
            work = {p: [] for p in programs}
            outputs = set()
            for turn in range(rounds):
                for i in range(len(programs)):
                    p = programs[(i + turn) % len(programs)]
                    took, busy, out = once(os.path.join(HERE, "bin", f"{piece}-{p}"), path, repeats)
                    times[p].append(took)
                    work[p].append(busy)
                    outputs.add(out)
            if len(outputs) != 1:
                sys.exit(f"{name}: the programs printed different totals")
            result["work"][name] = {
                "input_bytes": os.path.getsize(path),
                "repeats": repeats,
                "ms": {
                    p: {
                        "median": round(statistics.median(t) * 1000, 1),
                        "min": round(min(t) * 1000, 1),
                        "max": round(max(t) * 1000, 1),
                    }
                    for p, t in times.items()
                },
                "cpu_ms": {p: round(statistics.median(t) * 1000, 1) for p, t in work.items()},
            }
            for p, t in result["work"][name]["ms"].items():
                print(f"{name:28} {p:12} {t['median']:8.1f} ms  ({t['min']:.1f} to {t['max']:.1f})  cpu {result['work'][name]['cpu_ms'][p]}", flush=True)
    result["load_after"] = round(os.getloadavg()[0], 2)
    path = os.path.join(HERE, "results.json")
    whole = json.load(open(path)) if os.path.exists(path) else {}
    whole["pieces"] = result
    with open(path, "w") as f:
        json.dump(whole, f, indent=2)
        f.write("\n")
    print("load", result["load_before"], result["load_after"])


if __name__ == "__main__":
    main()
