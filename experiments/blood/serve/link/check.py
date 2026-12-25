#!/usr/bin/env python3
"""compares the models that python and blood build from the same recordings, then times both

  python3 check.py PATH/TO/compat/rex-bridge [--rounds 7] [--out FILE]"""
import argparse, json, os, statistics, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.realpath(__file__))
BLOOD = os.path.join(HERE, "..", "bin", "rexlink-blood")


def once(argv, out):
    with open(out, "wb") as f:
        begin = time.perf_counter()
        pid = os.posix_spawnp(argv[0], argv, os.environ, file_actions=[(os.POSIX_SPAWN_DUP2, f.fileno(), 1)])
        _, status = os.waitpid(pid, 0)
        took = time.perf_counter() - begin
    if status:
        sys.exit("failed: " + " ".join(argv))
    return took * 1000


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--rounds", type=int, default=7)
    ap.add_argument("--out")
    a = ap.parse_args()
    rows, load, bad = [], [os.getloadavg()], 0
    with tempfile.TemporaryDirectory(prefix="lk") as tmp:
        for name, models, sessions in (("one model of 12 sessions", 1, 12), ("400 models of 12 sessions", 400, 12), ("60 models of 64 sessions", 60, 64)):
            file = tmp + "/rec"
            subprocess.run([sys.executable, HERE + "/record.py", file, str(models), str(sessions)], check=True)
            tools = {"python": [sys.executable, "-B", HERE + "/reference.py", a.folder, file], "blood": [BLOOD, file]}
            seen = {}
            for tool, argv in tools.items():
                once(argv, tmp + "/" + tool)
                with open(tmp + "/" + tool) as f:
                    seen[tool] = [json.loads(line) for line in f]
            alike = seen["python"] == seen["blood"] and len(seen["python"]) == models
            bad += not alike
            print("%s %s: %d models, %.1f mb read" % ("ok  " if alike else "FAIL", name, len(seen["blood"]), os.path.getsize(file) / 1e6))
            if not alike:
                for i, (x, y) in enumerate(zip(seen["python"], seen["blood"])):
                    for sid in x:
                        if x[sid] != y.get(sid):
                            print(json.dumps(x[sid])[:1500], "\n", json.dumps(y.get(sid))[:1500])
                            sys.exit(1)
            got = {t: [] for t in tools}
            for _ in range(a.rounds):
                for tool, argv in tools.items():
                    got[tool].append(once(argv, os.devnull))
            values = {t: {"median": round(statistics.median(v), 2), "min": round(min(v), 2), "max": round(max(v), 2)} for t, v in got.items()}
            rows.append({"name": name, "mb": round(os.path.getsize(file) / 1e6, 2), "unit": "ms", "values": values})
            print("     ", values)
    load.append(os.getloadavg())
    print("load", load)
    if a.out:
        with open(a.out, "w") as f:
            json.dump({"load": load, "rounds": a.rounds, "rows": rows}, f, indent=1)
    return bad > 0


sys.exit(main())
