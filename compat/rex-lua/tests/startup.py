#!/usr/bin/env python3
"""start-up time: `config check` on a one line file, median of N runs. needs no dactyl-core

usage: python3 tests/startup.py [-n 40] RUNNER [RUNNER...]   runners are paths to a dactyl-lua
"""
import os, statistics, subprocess, sys, tempfile, time

args = sys.argv[1:]
runs = 40
if args[:1] == ["-n"]:
    runs, args = int(args[1]), args[2:]
if not args:
    sys.exit(__doc__)
with tempfile.TemporaryDirectory() as folder:
    config = os.path.join(folder, "one.lua")
    with open(config, "w") as f:
        f.write('rex.action{ name = "a", title = "A", run = function() end }\n')
    for runner in args:
        times = []
        for _ in range(runs):
            started = time.perf_counter()
            subprocess.run([sys.executable, "-B", runner, "config", "check", config], check=True, capture_output=True)
            times.append((time.perf_counter() - started) * 1000)
        print("%.1f ms  median of %d  %s" % (statistics.median(times), runs, runner))
