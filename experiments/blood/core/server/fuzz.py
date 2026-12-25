"""damaged frames on both cores: after each seed the core must still answer, with the same terminals. usage: fuzz.py [seeds]"""
import json
import random
import struct
import sys
import time

from rig import Core, Framed


def frames(r, terminal):
    calls = [("terminal.get", {"terminal": terminal}), ("terminal.attach", {"terminal": terminal, "cols": 80, "rows": 24}), ("terminal.read", {"terminal": terminal, "lines": 3}),
             ("terminal.attach", {"terminal": terminal, "cols": r.choice([0, 1, 2, 300]), "rows": r.choice([0, 1, 2, 90]), "history": r.randrange(1 << 20)}), ("terminal.list", {}),
             ("terminal.keys", {"terminal": terminal, "keys": ["a", "up"]}), ("terminal.wait", {"terminal": terminal, "timeout": 0.01}), ("$/cancelRequest", {"id": 3})]
    out = bytearray()
    for i in range(r.randrange(1, 40)):
        kind = r.randrange(9)
        channel = r.choice([0, 1, 1, 1, 2, 3, 9, 0xFFFFFFFF])
        payload = r.choice([b"", b"x", b"\x01", b"\x50\x00\x18\x00", b"\x00\x00\x00\x00", b"\x01\x00\x01\x00", b'{"bg":"#zz","cell_width":-1}', r.randbytes(r.choice([1, 2, 3, 5, 9, 40])),
                            b"\x1b[200~" + r.randbytes(9), b"\x1b_Gi=1;OK\x1b\\", b"\x1b[?62c"])
        if channel == 0:
            method, params = r.choice(calls)
            kind, payload = r.choice([0, 0, 0, kind]), json.dumps({"id": i, "method": method, "params": params}).encode()
        frame = bytearray(struct.pack("<IBI", channel, kind, len(payload)) + payload)
        if r.randrange(6) == 0:
            frame[r.randrange(len(frame))] = r.randrange(256)
        out += frame
    return bytes(out)


def main():
    seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    for which in ["rust", "blood"]:
        core = Core(which)
        try:
            c = core.plain()
            t = c.call("terminal.run", argv=["sh", "-c", "stty raw -echo; while :; do printf '\\033_Gi=1,a=q;AAAA\\033\\\\\\033[cabc\\033[31'; sleep 0.01; done"], size={"cols": 80, "rows": 24})["result"]["address"]
            for seed in range(seeds):
                r = random.Random(seed)
                f = Framed(core.path)
                try:
                    f.s.sendall(frames(r, t))
                    time.sleep(r.choice([0, 0.002, 0.02]))
                except OSError:
                    pass
                f.s.close()
                if core.child.poll() is not None:
                    raise SystemExit(f"{which} core ended at seed {seed}: {open(core.root + '/log').read()[-600:]}")
            state = core.plain().call("terminal.get", terminal=t)["result"]["state"]
            print(f"{which}: {seeds} connections of damaged frames, still answering, terminal {state}")
        finally:
            core.close()


if __name__ == "__main__":
    main()
