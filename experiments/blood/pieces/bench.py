#!/usr/bin/env python3
"""times the rust and blood pieces, taking turns: whole-command wall clock, median of the rounds.

the get rows need the environment to point at a throwaway dactyl-core, with `dcore` on PATH."""
import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.realpath(__file__))
BIN = os.path.join(os.path.dirname(HERE), "bin")


def once(argv):
    start = time.perf_counter()
    pid = os.posix_spawnp(argv[0], argv, os.environ, file_actions=[
        (os.POSIX_SPAWN_OPEN, 1, os.devnull, os.O_WRONLY, 0), (os.POSIX_SPAWN_OPEN, 0, os.devnull, os.O_RDONLY, 0)])
    _, status, usage = os.wait4(pid, 0)
    took = time.perf_counter() - start
    if status != 0:
        sys.exit("failed: " + " ".join(argv))
    return took * 1000, usage.ru_maxrss / 1024


def measure(tools, rounds, per_round):
    """tools: name -> argv. returns name -> (median ms, peak mb)"""
    times = {name: [] for name in tools}
    peak = {name: 0 for name in tools}
    for _ in range(rounds):
        for name, argv in tools.items():
            best = []
            for _ in range(per_round):
                ms, mb = once(argv)
                best.append(ms)
                peak[name] = max(peak[name], mb)
            times[name].append(statistics.median(best))
    return {name: (statistics.median(times[name]), peak[name]) for name in tools}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=7)
    ap.add_argument("--out")
    a = ap.parse_args()
    rows = []
    load = [os.getloadavg()]

    def add(name, unit, got, which=0):
        rows.append({"name": name, "unit": unit, "values": {k: round(v[which], 3) for k, v in got.items()}})
        print(name + ": " + ", ".join("%s %.3f %s" % (k, v[which], unit) for k, v in got.items()), flush=True)

    tmp = tempfile.mkdtemp(prefix="pb-")
    try:
        pages = os.path.join(tmp, "pages")
        with open(pages, "w") as f:
            subprocess.run([sys.executable, os.path.join(HERE, "gen.py"), "3000"], stdout=f, check=True)
        stitch = {"rust": os.path.join(BIN, "stitch-rust"), "blood": os.path.join(BIN, "stitch-blood")}
        outs = {k: subprocess.run([v, pages], capture_output=True, check=True).stdout for k, v in stitch.items()}
        if outs["rust"] != outs["blood"]:
            sys.exit("the stitch programs disagree")
        for repeats in (1, 10):
            got = measure({k: [v, pages, str(repeats)] for k, v in stitch.items()}, a.rounds, 3)
            add("stitch: 4,920 pages of 50 rows, merged %d time%s, ms" % (repeats, "" if repeats == 1 else "s"), "ms", got)
            if repeats == 10:
                add("stitch: peak memory, mb", "mb", got, 1)
        one = os.path.join(tmp, "one")
        with open(one, "w") as f:
            f.write("50\n" + ("row".ljust(120) + "\n") * 50)
        got = measure({k: [v, one] for k, v in stitch.items()}, a.rounds, 40)
        add("stitch: one page, nothing to merge, ms", "ms", got)

        dcore = shutil.which("dcore")
        host = os.path.join(BIN, "dactyl-lua-blood")
        if dcore and os.environ.get("XDG_RUNTIME_DIR"):
            made = subprocess.run([host, "do", "-e", 'return rex.call("terminal.run", { argv = { "sleep", "600" }, cwd = "/", no_parent = true, rm = true }).address'],
                                  capture_output=True, text=True, check=True).stdout.strip().strip('"')
            try:
                tools = {"rust": [dcore, "get", made, "--json"], "blood": [os.path.join(BIN, "dcget"), "get", made]}
                seen = {k: json.loads(subprocess.run(v, capture_output=True, check=True).stdout) for k, v in tools.items()}
                for v in seen.values():
                    v.pop("idle_ms", None)
                    v.pop("foreground", None)
                if seen["rust"] != seen["blood"]:
                    sys.exit("the get programs disagree")
                got = measure(tools, a.rounds, 40)
                add("get one terminal as json, ms", "ms", got)
            finally:
                subprocess.run([host, "do", "-e", 'rex.call("terminal.kill", { terminal = "%s" })' % made], capture_output=True)
        else:
            print("no dcore or no XDG_RUNTIME_DIR: skipping the get rows")
        got = measure({"true": ["true"]}, a.rounds, 40)
        add("for scale: /usr/bin/true, ms", "ms", got)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    load.append(os.getloadavg())
    if a.out:
        with open(a.out, "w") as f:
            json.dump({"rounds": a.rounds, "load_average": load, "rows": rows}, f, indent=2)


main()
