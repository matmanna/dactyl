#!/usr/bin/env python3
"""Time run-dactyl.sh until it starts the window process, with a stand-in for the window app."""
import argparse
import os
import shutil
import statistics
import subprocess
import tempfile
import time

import bench
import record

STAND_IN = """#!/bin/sh
case "${1:-}" in
  '') date +%s%N >"$HERDR_APP_HOME/started.new"; mv "$HERDR_APP_HOME/started.new" "$HERDR_APP_HOME/started"; exec sleep 5 ;;
  status) [ -e "$HERDR_APP_HOME/started" ] || exit 2; echo '  "layout": "dactyl"' ;;
esac
"""


class Launcher:
    def __init__(self, source, root):
        self.home = os.path.join(root, "a")
        self.script = os.path.join(source, "clients", "linux", "setup", "run-dactyl.sh")
        stubs = os.path.join(root, "bin")
        for folder in (stubs, os.path.join(root, "h"), os.path.join(root, "r")):
            os.makedirs(folder)
        with open(os.path.join(stubs, "herdr-app"), "w") as f:
            f.write(STAND_IN)
        os.chmod(os.path.join(stubs, "herdr-app"), 0o755)
        self.env = {"PATH": f"{stubs}:{os.environ.get('PATH', '/usr/bin:/bin')}", "HOME": os.path.join(root, "h"), "LANG": "C.UTF-8",
                    "XDG_RUNTIME_DIR": os.path.join(root, "r"), "XDG_STATE_HOME": os.path.join(root, "s"), "DC_SESSION": "bench",
                    "DACTYL_APP_HOME": self.home, "DACTYL_CORE": "/bin/true"}

    def run(self):
        started = os.path.join(self.home, "started")
        if os.path.exists(started):
            os.unlink(started)
        t0 = time.time_ns()
        with open(os.path.join(os.path.dirname(self.home), "log"), "w") as log:
            subprocess.run(["bash", self.script], env=self.env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, check=True, timeout=60)
        t1 = time.time_ns()
        with open(started) as f:
            at = int(f.read())
        return {"start": (at - t0) / 1e6, "return": (t1 - t0) / 1e6}


ROWS = [("first", "start", "first launch in a new home, until the window process starts"),
        ("again", "start", "launch with nothing changed, until the window process starts"),
        ("again", "return", "launch with nothing changed, until the launcher returns")]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--source", action="append", help="a checkout to measure (default: this one). repeat to compare")
    ap.add_argument("--base", default=f"/tmp/dbench-{os.getuid()}")
    a = ap.parse_args()
    here = os.path.dirname(bench.ROOT)
    sources = [os.path.abspath(s) for s in a.source or [here]]
    os.makedirs(a.base, exist_ok=True)
    found = [{"first": [], "again": []} for _ in sources]
    with tempfile.TemporaryDirectory(prefix="la-", dir=a.base) as root:
        launchers = [Launcher(s, os.path.join(root, str(i))) for i, s in enumerate(sources)]
        # turns are taken, so a slow minute on the machine hits every checkout
        for _ in range(a.runs):
            for launcher, times in zip(launchers, found):
                shutil.rmtree(launcher.home, ignore_errors=True)
                times["first"].append(launcher.run())
        for launcher in launchers:
            launcher.run()
        for _ in range(a.runs):
            for launcher, times in zip(launchers, found):
                times["again"].append(launcher.run())
    print(f"{a.runs} runs, median (min to max), ms")
    print("\n| | " + " | ".join(str(record.commit(s))[:7] + ("-dirty" if str(record.commit(s)).endswith("-dirty") else "") for s in sources) + " |")
    print("| --- |" + " ---: |" * len(sources))
    for case, key, label in ROWS:
        cells = []
        for times in found:
            values = [t[key] for t in times[case]]
            cells.append(f"{statistics.median(values):.0f} ({min(values):.0f} to {max(values):.0f})")
        print(f"| {label} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
