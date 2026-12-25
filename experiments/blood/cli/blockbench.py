#!/usr/bin/env python3
"""runs compat/rex-lua/examples/files.lua in a pty under the python block host and the blood one: checks that both send
the terminal the same bytes, then times the first drawing and the redraw after a key. DACTYL_LUA_DIR names the folder
with dactyl-block and rex.lua"""
import argparse
import fcntl
import json
import os
import pty
import re
import select
import statistics
import struct
import sys
import termios
import time

from lab import HERE, Lab

LUA = os.path.realpath(os.environ.get("DACTYL_LUA_DIR") or os.path.join(HERE, "..", "..", "..", "compat", "rex-lua"))
BLOOD = os.path.join(os.path.dirname(HERE), "bin", "dactyl-block-blood")
END = b"\x1b[?2026l"


class Term:
    def __init__(self, argv, env, cwd):
        self.start = time.perf_counter()
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            fcntl.ioctl(1, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
            os.chdir(cwd)
            os.execve(argv[0], argv, env)

    def frame(self):
        """the bytes up to the end of the next drawing"""
        data = b""
        end = time.monotonic() + 10
        while not data.endswith(END):
            if not select.select([self.fd], [], [], max(0, end - time.monotonic()))[0]:
                sys.exit(f"no drawing: {data!r}")
            data += os.read(self.fd, 65536)
        return data

    def settle(self):
        """every byte until a quarter second of silence. a key that changes nothing draws nothing"""
        data = b""
        while select.select([self.fd], [], [], 0.25)[0]:
            data += os.read(self.fd, 65536)
        return data

    def press(self, key):
        start = time.perf_counter()
        os.write(self.fd, key)
        data = self.frame()
        return (time.perf_counter() - start) * 1000, data

    def quit(self):
        os.write(self.fd, b"q")
        data = b""
        while True:
            try:
                got = os.read(self.fd, 65536)
            except OSError:
                break
            if not got:
                break
            data += got
        return data, os.waitstatus_to_exitcode(os.waitpid(self.pid, 0)[1])


def memory(pid):
    pids, total = [pid], 0
    for p in pids:
        pids += [int(c) for c in open(f"/proc/{p}/task/{p}/children").read().split()]
        total += int(re.search(r"Pss:\s+(\d+)", open(f"/proc/{p}/smaps_rollup").read())[1])
    return total / 1024


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=7)
    ap.add_argument("--keys", type=int, default=100)
    ap.add_argument("--out")
    a = ap.parse_args()
    lab = Lab()
    try:
        folder = lab.dir + "/home/things"
        for n in range(40):
            os.makedirs(f"{folder}/folder {n:02}")
        for n in range(200):
            open(f"{folder}/file {n:03}.txt", "w").close()
        open(folder + "/caf\u00e9 \u65e5\u672c.txt", "w").close()
        example = LUA + "/examples/files.lua"
        env = {**lab.env, "DACTYL_LUA_DIR": LUA, "PWD": folder}
        tools = {"python": [LUA + "/dactyl-block", "run", example], "blood": [BLOOD, "run", example]}

        def begin(name):
            # each run starts without a saved state, which the python host keeps and the blood one does not
            for base, _, files in os.walk(lab.dir + "/state"):
                for f in files:
                    if f == "files.json":
                        os.unlink(os.path.join(base, f))
            return Term(tools[name], env, folder)

        seen = {}
        for name in tools:
            t = begin(name)
            got = [t.frame() + t.settle()]
            for key in (b"j", b"j", b"G", b"k", b"\x1b[5~", b"g", b"/", b"c", b"a", b"f", b"\r", b"\x1b", b"\x1b[B", b"\r", b"h", b"."):
                os.write(t.fd, key)
                got.append(t.settle())
            seen[name] = got + [t.quit()]
        steps = len(seen["python"])
        for n in range(steps):
            if seen["python"][n] != seen["blood"][n]:
                print(f"DIFF at step {n}\n  python {seen['python'][n]!r}\n  blood  {seen['blood'][n]!r}")
        if seen["python"] != seen["blood"]:
            sys.exit(1)
        print(f"{steps} steps, the same bytes from both")

        load = [os.getloadavg()]
        first, keys, mem = ({k: [] for k in tools} for _ in range(3))
        for _ in range(a.rounds):
            for name in tools:
                for _ in range(5):
                    t = begin(name)
                    t.frame()
                    first[name].append((time.perf_counter() - t.start) * 1000)
                    t.quit()
                t = begin(name)
                t.frame()
                time.sleep(0.1)
                for n in range(a.keys):
                    keys[name].append(t.press(b"j")[0])
                    time.sleep(0.002)
                mem[name].append(memory(t.pid))
                t.quit()
        load.append(os.getloadavg())
        rows = []
        for title, unit, got in (("files.lua, start to first drawing, ms", "ms", first), ("files.lua, key to redraw, ms", "ms", keys),
                                 ("files.lua, memory of the host and lua (pss), mb", "mb", mem)):
            row = {"name": title, "unit": unit, "values": {k: {"median": round(statistics.median(v), 3), "min": round(min(v), 3), "max": round(max(v), 3), "runs": len(v)}
                                                         for k, v in got.items()}}
            rows.append(row)
            print(title + ": " + ", ".join(f"{k} {v['median']} ({v['min']}-{v['max']})" for k, v in row["values"].items()))
        print("load", load)
        if a.out:
            with open(a.out, "w") as f:
                json.dump({"rounds": a.rounds, "load_average": load, "rows": rows}, f, indent=2)
    finally:
        lab.close()


main()
