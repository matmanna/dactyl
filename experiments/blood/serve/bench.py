#!/usr/bin/env python3
"""times the python and the blood server with one client, taking turns, on a throwaway dactyl-core

  python3 bench.py PATH/TO/compat/rex-serve/dactyl-rexd [--rounds 7] [--mb 32] [--out FILE]"""
import argparse, itertools, json, os, select, socket, statistics, struct, time
import rig

KINDS = ("python", "blood", "blood-direct")


def family(pid):
    out = [pid]
    for task in os.listdir("/proc/%d/task" % pid):
        with open("/proc/%d/task/%s/children" % (pid, task)) as f:
            for child in f.read().split():
                out += family(int(child))
    return out


def cpu(pid):
    """seconds on a cpu so far, over the threads alive now"""
    total = 0
    for task in os.listdir("/proc/%d/task" % pid):
        try:
            with open("/proc/%d/task/%s/schedstat" % (pid, task)) as f:
                total += int(f.read().split()[0])
        except OSError:
            pass
    return total / 1e9


def memory(pid, field):
    with open("/proc/%d/smaps_rollup" % pid) as f:
        return next(int(line.split()[1]) for line in f if line.startswith(field + ":")) / 1024


def until(read, needle, limit=60):
    """bytes read before and with the needle"""
    count, tail, end = 0, b"", time.monotonic() + limit
    while time.monotonic() < end:
        got = read()
        if not got:
            raise EOFError
        count += len(got)
        tail = tail[-64:] + got
        if needle in tail:
            return count
        tail = tail[-64:]
    raise TimeoutError(needle)


class Bare:
    """the same attach with no bridge: this client on dactyl-core's own socket"""

    def __init__(self, r, addr):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(10)
        self.sock.connect(r.core_socket)
        self.sock.sendall(b'{"jsonrpc":"2.0","id":1,"method":"hello","params":{"framed":true}}\n')
        self.buf = b""
        while b"\n" not in self.buf:
            self.buf += self.sock.recv(65536)
        self.buf = self.buf.split(b"\n", 1)[1]
        self.channel, self.owed = 0, 0
        self.frame(0, 0, json.dumps({"jsonrpc": "2.0", "id": 2, "method": "terminal.attach", "params": {
            "terminal": addr, "cols": 100, "rows": 30, "history": 2000, "observe": True, "resize_notifications": True}}).encode())

    def frame(self, channel, kind, data):
        self.sock.sendall(struct.pack("<IBI", channel, kind, len(data)) + data)

    def read(self):
        """the terminal bytes of what one read brings"""
        while True:
            out, at, buf = [], 0, self.buf
            while len(buf) >= at + 9:
                channel, kind, n = struct.unpack_from("<IBI", buf, at)
                if len(buf) < at + 9 + n:
                    break
                if channel:
                    self.channel = channel
                    if kind == 0:
                        out.append(buf[at + 9:at + 9 + n])
                at += 9 + n
            self.buf = buf[at:]
            if out:
                data = b"".join(out)
                self.frame(self.channel, 1, struct.pack("<I", len(data)))
                return data
            got = self.sock.recv(1 << 18)
            if not got:
                raise EOFError
            self.buf += got


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("python")
    ap.add_argument("--rounds", type=int, default=7)
    ap.add_argument("--mb", type=int, default=32)
    ap.add_argument("--clients", type=int, default=20)
    ap.add_argument("--out")
    a = ap.parse_args()
    rows, load, marks = {}, [os.getloadavg()], itertools.count()

    def add(name, unit, kind, value):
        rows.setdefault(name, {"unit": unit, "values": {}})["values"].setdefault(kind, []).append(value)

    r = rig.Rig(a.python)
    try:
        with open(r.root + "/text", "w") as f:
            line = "\x1b[32m%08d\x1b[0m the quick brown fox jumps over the lazy dog, then runs off \x1b[1mhome\x1b[0m again\n"
            n = 0
            while f.tell() < a.mb << 20:
                f.write("".join(line % i for i in range(n, n + 5000)))
                n += 5000
        size = os.path.getsize(r.root + "/text")
        r.term("still", ["sh", "-c", "seq 1 500; echo ready-mark; sleep 9999"])
        still = r.rpc("terminal.list", {"all": True})["terminals"][0]["address"]
        r.term("echo", ["sh", "-c", "stty -icanon; sleep 9999"])
        loud = r.term("loud", ["sh", "-c", "while read x; do cat %s/text; echo printed-$x-; done" % r.root])
        time.sleep(0.5)

        def throughput(kind, read, go, pids):
            # a mark of its own for every run, as a stream opens with what was printed before
            mark = "m%d" % next(marks)
            before = [cpu(p) for p in pids]
            begin = time.perf_counter()
            go(mark)
            count = until(read, b"printed-%s-" % mark.encode())
            took = time.perf_counter() - begin
            spent = [cpu(p) - b for p, b in zip(pids, before)]
            add("output of a busy terminal", "mb/s", kind, count / took / 1e6)
            # over 1: the terminal adds a carriage return to each line, and frames have headers
            add("bytes received for each byte printed", "", kind, count / size)
            if pids:
                add("cpu per mb relayed, bridge", "ms", kind, spent[0] * 1000 / (count / 1e6))
                add("cpu per mb relayed, bridge and its dcore children", "ms", kind, sum(spent) * 1000 / (count / 1e6))
            time.sleep(0.4)

        for turn in range(a.rounds):
            order = KINDS[turn % 3:] + KINDS[:turn % 3]
            for kind in order:
                proc, path, took = r.start(kind)
                add("start to first answered request", "ms", kind, took * 1000)
                time.sleep(0.2)
                ctl = rig.Control(path)
                at = ctl.places()
                got = []
                for _ in range(8):
                    begin = time.perf_counter()
                    ws = ctl.stream(at["still"])
                    until(lambda: ws.next()[1], b"ready-mark")
                    got.append((time.perf_counter() - begin) * 1000)
                    ws.sock.close()
                    time.sleep(0.02)
                add("attach to first screen", "ms", kind, statistics.median(got))

                ws = ctl.stream(at["echo"])
                until(lambda: ws.next()[1], b"rex1")
                time.sleep(0.1)
                while ws.buf or select_ready(ws.sock):
                    ws.next()
                got = []
                for i in range(41):
                    letter = "abcdefghij"[i % 10]
                    begin = time.perf_counter()
                    ctl.ws.send(1, json.dumps({"type": "request", "id": "k", "method": "client.key", "payload": dict(
                        at["echo"], key={"key": letter, "text": letter, "mods": "", "action": "press"})}).encode())
                    until(lambda: ws.next()[1], letter.encode())
                    got.append((time.perf_counter() - begin) * 1000)
                    ctl.ws.next()
                    time.sleep(0.005)
                add("first key press to echo", "ms", kind, got[0])
                add("later key press to echo", "ms", kind, statistics.median(got[1:]))
                ws.sock.close()
                ws = ctl.stream(at["loud"])
                until(lambda: ws.next()[1], b"rex1")
                time.sleep(0.2)
                ws.sock.settimeout(30)
                while select_ready(ws.sock):
                    ws.sock.recv(1 << 18)
                throughput(kind, lambda: ws.sock.recv(1 << 18), lambda mark: ctl.call(
                    "com.superlogical.terminal.write", dict(at["loud"], args={"data": mark + "\r"})), family(proc.pid))
                ws.sock.close()
                r.stop(proc)

                proc, path, _ = r.start(kind)
                held = []
                for i in range(a.clients):
                    one = rig.Control(path)
                    ws = one.stream(one.places()["still"])
                    until(lambda: ws.next()[1], b"ready-mark")
                    held.append((one, ws))
                    if i + 1 in (1, a.clients):
                        time.sleep(0.3)
                        many = "%d attached client%s" % (i + 1, "" if i == 0 else "s")
                        add("memory, " + many, "mb", kind, memory(proc.pid, "Rss"))
                        add("memory with dcore children (pss), " + many, "mb", kind, sum(memory(p, "Pss") for p in family(proc.pid)))
                        add("processes, " + many, "", kind, len(family(proc.pid)))
                r.stop(proc)

            bare = Bare(r, still)
            begin = time.perf_counter()
            bare = Bare(r, still)
            until(bare.read, b"ready-mark")
            add("attach to first screen", "ms", "no bridge", (time.perf_counter() - begin) * 1000)
            bare = Bare(r, loud)
            bare.read()
            time.sleep(0.2)
            while select_ready(bare.sock):
                bare.read()
            throughput("no bridge", bare.read, lambda mark: r.rpc("terminal.send", {"terminal": loud, "text": mark, "enter": True}), [])
            bare.sock.close()

        up = {k: r.start(k) for k in KINDS}
        held = []
        for k in KINDS:
            one = rig.Control(up[k][1])
            held.append((one, one.stream(one.places()["still"])))
        time.sleep(7)
        for _ in range(a.rounds):
            before = {k: [cpu(p) for p in family(up[k][0].pid)] for k in KINDS}
            time.sleep(2)
            for k in KINDS:
                spent = [cpu(p) - b for p, b in zip(family(up[k][0].pid), before[k])]
                add("idle, one attached client: cpu per minute, bridge", "ms", k, spent[0] * 1000 * 30)
                add("idle, one attached client: cpu per minute, bridge and its dcore children", "ms", k, sum(spent) * 1000 * 30)
    finally:
        r.end()
    load.append(os.getloadavg())
    out = {"load": load, "rounds": a.rounds, "mb": a.mb, "rows": []}
    for name, row in rows.items():
        cells = {k: {"median": round(statistics.median(v), 3), "min": round(min(v), 3), "max": round(max(v), 3)} for k, v in row["values"].items()}
        out["rows"].append({"name": name, "unit": row["unit"], "values": cells})
        print("| %s, %s | %s |" % (name, row["unit"], " | ".join("%s %.4g (%.4g to %.4g)" % (k, c["median"], c["min"], c["max"])
                                                               for k, c in cells.items())))
    print("load", load)
    if a.out:
        with open(a.out, "w") as f:
            json.dump(out, f, indent=1)


def select_ready(sock):
    return bool(select.select([sock], [], [], 0)[0])


main()
