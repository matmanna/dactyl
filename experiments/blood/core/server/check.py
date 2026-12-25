"""asks the real core and the blood one the same things and compares every answer and every byte of a stream"""
import json
import random
import sys
import time

from rig import AUTOMATIC, CLOSE, DATA, FACTS, FOCUS, RESIZE, Core

VARIES = {"pid", "created_ms", "finished_ms", "uptime_ms"}
bad = 0
count = 0


def plain(v, home):
    if isinstance(v, dict):
        # the real core looks at the foreground process now and then. the blood one never does
        return {k: ("n" if k in VARIES and x is not None else plain(x, home)) for k, x in v.items() if k != "foreground"}
    if isinstance(v, list):
        return [plain(x, home) for x in v]
    if isinstance(v, str):
        return v.replace(home, "/home")
    return v


def differences(a, b, at=""):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            yield from differences(a.get(k, "(absent)"), b.get(k, "(absent)"), f"{at}.{k}")
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            yield from differences(x, y, f"{at}[{i}]")
    elif a != b:
        a, b = str(a), str(b)
        i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        yield f"  {at} at {i}\n    rust  {a[max(0, i - 60):i + 200]}\n    blood {b[max(0, i - 60):i + 200]}"


def same(name, rust, blood):
    global bad, count
    count += 1
    found = list(differences(rust, blood))
    bad += bool(found)
    print("same" if not found else "DIFF", name, flush=True)
    for line in found[:8]:
        print(line, flush=True)


def both(name, ask):
    a, b = (plain(ask(c), c.cwd) for c in cores)
    same(name, a, b)


def calls(name, *script):
    """one plain connection, the calls in order, raw replies compared after the fields that differ are blanked"""

    def ask(core):
        c = core.plain()
        out = []
        for step in script:
            if isinstance(step, float):
                time.sleep(step)
                continue
            line = step if isinstance(step, bytes) else json.dumps({"jsonrpc": "2.0", "id": 1, "method": step[0], "params": step[1]}).encode()
            reply = c.raw(line)
            parsed = json.loads(reply)
            # key order and spacing count too
            out.append([parsed, reply.decode().strip() == json.dumps(parsed, separators=(",", ":"), ensure_ascii=False)])
        return out

    both(name, ask)


def attach(name, argv, act=None, **params):
    """every byte a viewer gets, from the first paint to the close"""

    def ask(core):
        c = core.framed()
        t = c.call("terminal.run", argv=argv, size={"cols": 80, "rows": 24})["result"]["address"]
        time.sleep(0.3)
        r = c.call("terminal.attach", **{"terminal": t, "cols": 80, "rows": 24, **params})
        channel = r["result"]["channel"]
        out = [r["result"]]
        if act:
            act(c, channel, out)
        got, close = c.stream(channel)
        out += [got, close and plain(json.loads(close), core.cwd)]
        out.append(plain(c.call("terminal.read", terminal=t, lines=500), core.cwd))
        c.call("terminal.rm", terminal=t)
        for x in out:
            if isinstance(x, dict) and "terminal" in x:
                x["terminal"]["address"] = "t"
        return [repr(x) if isinstance(x, bytes) else x for x in out]

    both(name, ask)


def say(*steps):
    def act(c, channel, out):
        for kind, payload in steps:
            if kind == "wait":
                got, _ = c.stream(channel, until=payload, quiet=6)
                out.append(repr(got))
            elif kind == "sleep":
                time.sleep(payload)
            else:
                c.send(channel, kind, payload)

    return act


def scripts():
    get = {"terminal": "t1"}
    calls(
        "calls",
        ["terminal.list", {}],
        ["terminal.run", {"argv": ["sh", "-c", "echo hi; sleep 300"], "name": "one", "labels": {"b": "2", "a": "1"}}],
        0.3,
        ["terminal.list", {}],
        ["terminal.list", {"labels": {"a": "1"}}],
        ["terminal.list", {"labels": {"a": "2"}}],
        ["terminal.get", get],
        ["terminal.get", {"terminal": "one"}],
        ["terminal.read", get],
        ["terminal.read", {"terminal": "one", "lines": 5}],
        ["terminal.get", {"terminal": "zz"}],
        ["terminal.get", {"terminal": "t9"}],
        ["terminal.get", {}],
        ["terminal.get", {"terminal": 5}],
        ["terminal.get", {"terminal": True}],
        ["terminal.get", {"terminal": "t1", "bogus": 1}],
        b'{"id":6,"method":"terminal.get"}',
        b'{"id":6}',
        b"[1]",
        b'{"method":"terminal.list","id":null}',
        b'  {"id" : "a\\u00e9\\"b" , "method":"terminal.list"}  ',
        ["nope", {}],
        ["terminal.attach", {"terminal": "t1"}],
        ["terminal.attach", {"terminal": "t1", "cols": 80, "rows": 24}],
        ["terminal.wait", {"terminal": "t1", "timeout": 0.2}],
        ["terminal.run", {"argv": ["true"], "name": "one"}],
        ["terminal.run", {"argv": ["true"], "name": "Bad Name"}],
        ["terminal.run", {"argv": ["true"], "name": "t7"}],
        ["terminal.run", {"argv": ["true"], "size": {"cols": 0, "rows": 5}}],
        ["terminal.run", {"argv": ["true"], "line": "true"}],
        ["terminal.rm", get],
        ["terminal.kill", get],
        ["terminal.kill", get],
        ["terminal.send", {"terminal": "t1", "text": "x"}],
        ["terminal.keys", {"terminal": "t1", "keys": ["enter"]}],
        ["terminal.read", get],
        ["terminal.list", {}],
        ["terminal.list", {"all": True}],
        ["terminal.wait", get],
        ["terminal.rm", get],
        ["terminal.rm", get],
        ["terminal.run", {"argv": ["nosuchprogram"]}],
    )
    calls(
        "waited runs",
        ["terminal.run", {"line": "echo out; echo err >&2; exit 3", "wait": True}],
        ["terminal.run", {"line": "seq 1 5000", "wait": True, "rm": True}],
        ["terminal.run", {"line": "seq 1 5000", "wait": True}],
        ["terminal.run", {"line": "seq 1 100000 | tr '\\n' ' '", "wait": True, "rm": True}],
        ["terminal.run", {"line": "printf '\\303\\251 \\377 \\033[31mred\\033[0m\\ttab'", "wait": True, "rm": True}],
        ["terminal.run", {"line": "kill -9 $$", "wait": True, "rm": True}],
        ["terminal.run", {"line": "sleep 9", "wait": True, "timeout": 0.3}],
        ["terminal.run", {"line": "echo $TERM $COLORTERM $TERM_PROGRAM $TERM_PROGRAM_VERSION $PAGER $PWD $X; stty size; tty | cut -c1-8", "wait": True, "rm": True, "env": {"X": "y z"}, "cwd": "/usr"}],
    )
    calls(
        "typing",
        ["terminal.run", {"argv": ["cat", "-v"], "name": "typed", "size": {"cols": 60, "rows": 10}}],
        0.9,
        ["terminal.send", {"terminal": "typed", "text": "hello there"}],
        ["terminal.keys", {"terminal": "typed", "keys": ["a", "shift+b", "up", "f5", "alt+x", "space", "ctrl+l", "enter"]}],
        ["terminal.keys", {"terminal": "typed", "keys": ["hyper+x"]}],
        ["terminal.keys", {"terminal": "typed", "keys": ["f13"]}],
        0.2,
        ["terminal.read", {"terminal": "typed"}],
        ["terminal.send", {"terminal": "typed", "text": "x", "if": "idle"}],
        ["terminal.keys", {"terminal": "typed", "keys": ["ctrl+d"]}],
        ["terminal.wait", {"terminal": "typed", "timeout": 5}],
    )
    calls(
        "bracketed send",
        ["terminal.run", {"line": "printf '\\033[?2004h'; exec cat -v", "size": {"cols": 60, "rows": 10}, "name": "br"}],
        0.9,
        ["terminal.send", {"terminal": "br", "text": "two\nlines", "wait": True, "timeout": 0.3}],
        ["terminal.read", {"terminal": "br"}],
        ["terminal.kill", {"terminal": "br"}],
    )


def streams():
    attach("cat", ["cat"], say((DATA, b"abc\r"), ("wait", b"abc\r\nabc\r\n"), (DATA, b"\x04")))
    attach("history", ["sh", "-c", "seq 1 300; sleep 0.8; echo end"], history=100)
    attach("history all", ["sh", "-c", "seq 1 300; sleep 0.8; echo end"], history=100000)
    attach("observer", ["sh", "-c", "sleep 0.8; echo end"], say((DATA, b"ignored\r")), observe=True)
    attach("colors", ["sh", "-c", "printf '\\033[1;31mbold\\033[0m\\033[5;10Hhere\\033]2;a title\\007\\033[?1h\\033[?2004h\\033[3;8r'; sleep 0.8; echo end"])
    attach("alternate screen", ["sh", "-c", "seq 1 40; printf '\\033[?1049h\\033[2;2Hfull'; sleep 0.8; printf '\\033[?1049lback'"], history=20)
    attach("half a sequence", ["sh", "-c", "printf 'abc\\033[3'; sleep 0.8; printf '1mred'"])
    attach("resize", ["sh", "-c", "read x; stty size; read x"], say((RESIZE, b"\x64\x00\x1e\x00"), (DATA, b"\r"), ("wait", b"30 100\r\n"), (DATA, b"\r")))
    attach("focus", ["sh", "-c", "printf '\\033[?1004h'; stty -echo -icanon; dd bs=1 count=6 2>/dev/null | cat -v"], say((FOCUS, b"\x00"), (FOCUS, b"\x01")))
    attach("queries", ["sh", "-c", "sleep 0.6; stty -echo -icanon; printf '\\033[c\\033[>q\\033[5n\\033]11;?\\007'; dd bs=1 count=60 2>/dev/null | cat -v"],
           say((FACTS, b'{"bg":"#ffffff"}'), ("sleep", 1.0), (DATA, b"x" * 60)))
    attach("image query", ["sh", "-c", "sleep 0.6; stty -echo -icanon; printf '\\033_Gi=31,s=1,v=1,a=q,t=d,f=24;AAAA\\033\\\\\\033[c'; dd bs=1 count=30 2>/dev/null | cat -v"],
           say(("wait", b"\x1b[c"), (AUTOMATIC, b"\x1b_Gi=31;OK\x1b\\"), ("sleep", 0.3), (DATA, b"y" * 30)))
    attach("image query without an answer", ["sh", "-c", "sleep 0.6; stty -echo -icanon; printf '\\033_Gi=31,s=1,v=1,a=q,t=d,f=24;AAAA\\033\\\\\\033[c'; dd bs=1 count=30 2>/dev/null | cat -v"],
           say(("wait", b"\x1b[c"), ("sleep", 0.4), (DATA, b"y" * 30)))
    attach("a lot", ["sh", "-c", "sleep 0.8; seq 1 200000"])


def two_viewers():
    """the second viewer takes the size, the first gets it back, and both see the same bytes"""

    def ask(core):
        a, b = core.framed(), core.framed()
        t = a.call("terminal.run", argv=["sh", "-c", "while read x; do stty size; done"])["result"]["address"]
        time.sleep(0.3)
        out = []
        ca = a.call("terminal.attach", terminal=t, cols=80, rows=24)["result"]["channel"]
        cb = b.call("terminal.attach", terminal=t, cols=100, rows=30)["result"]["channel"]
        for c, channel, kind, payload in [(a, ca, DATA, b"\r"), (a, ca, FOCUS, b"\x01"), (a, ca, DATA, b"\r"), (b, cb, RESIZE, b"\x5a\x00\x14\x00"), (b, cb, DATA, b"\r"), (b, cb, CLOSE, b""), (a, ca, DATA, b"\r")]:
            c.send(channel, kind, payload)
            time.sleep(0.15)
            out.append(repr(a.stream(ca, quiet=0.3)[0]))
            out.append(repr(b.stream(cb, quiet=0.3)[0]))
        a.call("terminal.kill", terminal=t)
        a.call("terminal.rm", terminal=t)
        return out

    both("two viewers", ask)


def damaged(seed):
    """requests with bytes changed: the same kind of answer, and the core still there after. message texts for bad json differ"""
    r = random.Random(seed)
    good = [b'{"jsonrpc":"2.0","id":1,"method":"terminal.get","params":{"terminal":"zz"}}', b'{"id":"a","method":"terminal.list","params":{"all":true,"labels":{"a":"b"}}}',
            b'{"id":2,"method":"terminal.read","params":{"terminal":"zz","lines":10}}', b'{"id":3,"method":"nope","params":[1,2.5,-3e4,null,"\\u00e9"]}']
    lines = []
    for _ in range(300):
        line = bytearray(r.choice(good))
        for _ in range(r.randrange(3)):
            i = r.randrange(len(line))
            what = r.randrange(3)
            if what == 0:
                line[i] = r.choice(b'{}[]",:0a \\\x01\xff')
            elif what == 1:
                del line[i]
            else:
                line[i:i] = line[i:i + r.randrange(9)]
        lines.append(bytes(line).replace(b"\n", b" "))

    def ask(core):
        out = []
        for line in lines:
            c = core.plain()
            c.s.settimeout(0.5)
            try:
                v = json.loads(c.raw(line) or b"{}")
            except TimeoutError:
                v = "no answer"
            c.s.close()
            if isinstance(v, dict) and "error" in v and v["error"]["code"] in (-32700, -32600, -32602):
                v = [v["id"], v["error"]["code"]]
            out.append([line, v])
        return out

    both(f"damaged requests {seed}", ask)


def noise(seed):
    """a terminal fed a file of generated bytes: the stream and the text left behind"""
    r = random.Random(seed)
    parts = [b"text ", b"\r\n", b"\x1b[31m", b"\x1b[0m", b"\x1b[H", b"\x1b[2J", b"\x1b[K", b"\x1b[5;5H", b"\x1b]2;t\x07", b"\x1b[?1049h", b"\x1b[?1049l",
             b"\xc3\xa9", b"\xe2\x9c\x8d\xef\xb8\x8f", b"\xff", b"\x1b[c", b"\x1b[6n", b"\x1b[?2048h", b"\x1b]11;?\x07", b"\x1b(0", b"\x1b[2;9r", b"\t", b"\x1b[999m", b"\x1b[>1u", b"\x1b[<u"]
    data = bytearray(b"".join(r.choice(parts) for _ in range(4000)))
    if seed % 2:
        for _ in range(200):
            data[r.randrange(len(data))] = r.randrange(256)
    for core in cores:
        with open(f"{core.cwd}/noise", "wb") as f:
            f.write(data)
    attach(f"noise {seed}", ["sh", "-c", "sleep 0.5; stty raw -echo; cat noise; sleep 0.1"])


if __name__ == "__main__":
    cores = [Core("rust"), Core("blood")]
    try:
        scripts()
        streams()
        two_viewers()
        for seed in range(1, 4):
            damaged(seed)
        for seed in range(1, int(sys.argv[1]) + 1 if len(sys.argv) > 1 else 9):
            noise(seed)
    finally:
        for core in cores:
            core.close()
    print(f"{count - bad} of {count} scenarios the same")
    sys.exit(bad > 0)
