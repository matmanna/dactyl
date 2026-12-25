#!/usr/bin/env python3
"""times the python and blood command lines, and dcore where it has a like command, taking turns against one
throwaway dactyl-core. every number is a whole command, from starting it to its exit"""
import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import time

from lab import BLOOD, PY, Lab

PEAK = r"""
#include <spawn.h>
#include <stdio.h>
#include <sys/resource.h>
#include <sys/wait.h>
extern char **environ;
int main(int n, char **v) { pid_t p; int s; struct rusage u;
  if (posix_spawnp(&p, v[1], 0, 0, v + 1, environ)) return 1;
  wait4(p, &s, 0, &u); fprintf(stderr, "\npeak %ld\n", u.ru_maxrss); return 0; }
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=7)
    ap.add_argument("--each", type=int, default=10)
    ap.add_argument("--loops", type=int, default=7)
    ap.add_argument("part", choices=["commands", "loop", "submit"])
    ap.add_argument("--out")
    a = ap.parse_args()
    lab = Lab()
    null = os.open(os.devnull, os.O_RDWR)
    load = [os.getloadavg()]
    rows = []

    def once(argv, env, want=0):
        start = time.perf_counter()
        pid = os.posix_spawn(argv[0], argv, env, file_actions=[(os.POSIX_SPAWN_DUP2, null, 0), (os.POSIX_SPAWN_DUP2, null, 1)])
        _, status = os.waitpid(pid, 0)
        took = (time.perf_counter() - start) * 1000
        if os.waitstatus_to_exitcode(status) != want:
            sys.exit(f"{argv} ended with {os.waitstatus_to_exitcode(status)}")
        return took

    def add(name, unit, got):
        row = {"name": name, "unit": unit, "values": {k: {"median": round(statistics.median(v), 3), "min": round(min(v), 3), "max": round(max(v), 3), "runs": len(v)}
                                                      for k, v in got.items()}}
        rows.append(row)
        print(name + ": " + ", ".join(f"{k} {v['median']} ({v['min']}-{v['max']})" for k, v in row["values"].items()), flush=True)

    through = {**lab.env, "DACTYL_BLOOD_CONNECT": "1"}

    def sides(argv, dcore=None):
        out = {"python": ([PY, *argv], lab.env), "blood": ([BLOOD, *argv], lab.env)}
        if argv[0] != "version":
            out["blood, dcore connect"] = ([BLOOD, *argv], through)
        if dcore:
            out["dcore"] = ([lab.core, *dcore], lab.env)
        return out

    def turns(name, tools, want=0, each=a.each):
        times = {k: [] for k in tools}
        for k, (argv, env) in tools.items():
            once(argv, env, want)
        for _ in range(a.rounds):
            for k, (argv, env) in tools.items():
                times[k] += [once(argv, env, want) for _ in range(each)]
        add(name + ", ms", "ms", times)

    try:
        # an agent's loop: type a line into a waiting program, wait for it to end with status 3, read what it printed
        def loop(rounds, submit, tools):
            took = {}
            for n in range(a.loops):
                for k in tools:
                    space = f"loop{n}"
                    blocks = [lab.start("read x; echo got $x; exit 3", space) for _ in range(rounds)]
                    time.sleep(0.3)
                    tool = {"python": PY, "dcore": lab.core}.get(k, BLOOD)
                    env = through if k.endswith("connect") else lab.env
                    start = time.perf_counter()
                    for i, b in enumerate(blocks):
                        if k == "dcore":
                            three = [["send", b[6:], f"go {i}"], ["wait", b[6:]], ["read", b[6:]]]
                        elif submit:
                            three = [["send", "--submit", "-b", b, f"go {i}"], ["wait", b], ["capture", "-b", b, "--trim"]]
                        else:
                            three = [["send", "-b", b, f"go {i}\n"], ["wait", b], ["capture", "-b", b, "--trim"]]
                        done = [subprocess.run([tool, *argv], env=env, stdin=null, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for argv in three]
                        if f"got go {i}" not in done[2].stdout.decode() or done[1].returncode != (0 if k == "dcore" else 3):
                            sys.exit(f"{k} round {i}: {done}")
                    took.setdefault(k, []).append((time.perf_counter() - start) * 1000)
                    for b in blocks:
                        lab.call("terminal.rm", {"terminal": b[6:]})
            return took
        if a.part == "loop":
            add("50 rounds of send, wait, capture (150 commands), ms", "ms", loop(50, False, ["python", "blood", "blood, dcore connect"]))
        elif a.part == "submit":
            add("10 rounds of send --submit, wait, capture (30 commands), ms", "ms", loop(10, True, ["python", "blood", "dcore"]))
        else:
            with open(lab.dir + "/peak.c", "w") as f:
                f.write(PEAK)
            subprocess.run(["cc", "-O1", "-o", lab.dir + "/peak", lab.dir + "/peak.c"], check=True)
            shell = lab.start("stty raw -echo; exec cat >/dev/null", "typed")
            line = lab.start("stty raw -echo; exec cat >/dev/null", "submitted")
            page = lab.start("seq 2000; exec sleep 600", "page")
            kept = lab.start("exit 0", "kept")
            time.sleep(0.5)
            t = line[6:]
            commands = [
                ("version", ["version"], ["--version"], 0),
                ("ls --json, 4 sessions", ["ls", "--json"], ["ls", "--json"], 0),
                ("send TEXT", ["send", "-b", shell, "hello"], None, 0),
                ("send --submit TEXT", ["send", "--submit", "-b", line, "hello"], ["send", t, "hello"], 0),
                ("wait for a program that has ended", ["wait", kept], ["wait", kept[6:]], 0),
                ("capture, 2000 lines", ["capture", "-b", page], ["read", page[6:], "--lines", "1000000"], 0),
            ]
            for name, argv, dcore, want in commands:
                said = {k: lab.run(full, env)[:2] for k, (full, env) in sides(argv).items()}
                if len(set(said.values())) != 1:
                    sys.exit(f"{name}: the two do not say the same: {said}")
                slow = "--submit" in argv
                turns(name, sides(argv, dcore), want, 2 if slow else a.each)

            peaks = {}
            for name, argv, dcore, _ in commands:
                for k, (full, env) in sides(argv, dcore).items():
                    for _ in range(3):
                        err = subprocess.run([lab.dir + "/peak", *full], env=env, stdin=null, stdout=null, stderr=subprocess.PIPE, text=True).stderr
                        peaks.setdefault(name, {}).setdefault(k, []).append(int(re.search(r"peak (\d+)", err)[1]) / 1024)
            for name, got in peaks.items():
                add(name + ", peak memory of its largest process, mb", "mb", got)

            def tree(pid):
                total = 0
                for p in [pid] + [int(c) for c in open(f"/proc/{pid}/task/{pid}/children").read().split()]:
                    total += int(re.search(r"Pss:\s+(\d+)", open(f"/proc/{p}/smaps_rollup").read())[1])
                return total / 1024
            held = {}
            for _ in range(3):
                for k, (argv, env) in sides(["wait", shell], ["wait", t, "--timeout", "600"]).items():
                    p = subprocess.Popen(argv, env=env, stdin=null, stdout=null)
                    time.sleep(0.4)
                    held.setdefault(k, []).append(tree(p.pid))
                    p.kill()
                    p.wait()
            add("memory held while waiting, all its processes (pss), mb", "mb", held)

            # how long after the program ends does the command return: the program writes the time as its last act
            late = {}
            for _ in range(a.rounds):
                for k in sides(["wait", ""], ["wait", ""]):
                    block = lab.start(f"sleep 0.3; date +%s%N >{lab.dir}/ended", "ends")
                    argv, env = sides(["wait", block], ["wait", block[6:]])[k]
                    subprocess.run(argv, env=env, stdin=null, stdout=null)
                    late.setdefault(k, []).append(time.time() * 1000 - int(open(lab.dir + "/ended").read()) / 1e6)
            add("wait: from the program's last act to the command's exit, ms", "ms", late)

            for i in range(96):
                lab.start("exec sleep 600", f"many{i}")
            turns("ls --json, 100 sessions", sides(["ls", "--json"], ["ls", "--json"]))
            turns("for scale", {"/usr/bin/true": (["/usr/bin/true"], lab.env)})
    finally:
        lab.close()
    load.append(os.getloadavg())
    print("load", load)
    if a.out:
        with open(a.out, "w") as f:
            json.dump({"rounds": a.rounds, "runs_per_round": a.each, "load_average": load, "rows": rows}, f, indent=2)


main()
