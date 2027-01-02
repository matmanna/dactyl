#!/usr/bin/env python3
"""asks the python and the blood server the same things about the same terminals and compares the answers

  python3 parity.py PATH/TO/compat/rex-serve/dactyl-rexd"""
import json, re, subprocess, sys, time
import rig

LONG = "x" * 3000
SHOW = r"""stty raw -echo; printf '\033[?2004hready:'; while :; do dd bs=4096 count=1 2>/dev/null | tr '\033\r' 'E.'; done"""
passed, failed = 0, 0


def check(name, ok, detail=""):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else ": %s" % str(detail)[:1500]))


VARY = {"pid", "instance_id", "started_at", "connected_at", "client_id", "ticket", "revision", "generation", "endpoint", "addresses", "seq",
        "updated_at", "reconnect_token"}


def plain(x, owner):
    """the answer without what differs between any two runs"""
    if isinstance(x, dict):
        return {k: plain(v, owner) for k, v in x.items() if k not in VARY or v == owner}
    if isinstance(x, list):
        return [plain(v, owner) for v in x]
    return round(x, 9) if isinstance(x, float) else x


def first(a, b, at="$"):
    """where two answers part"""
    if type(a) is not type(b):
        return "%s: %r / %r" % (at, a, b)
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                return "%s.%s only in %s" % (at, k, "python" if k in a else "blood")
            if got := first(a[k], b[k], "%s.%s" % (at, k)):
                return got
    elif isinstance(a, list):
        if len(a) != len(b):
            return "%s: %d / %d items" % (at, len(a), len(b))
        for i, (x, y) in enumerate(zip(a, b)):
            if got := first(x, y, "%s[%d]" % (at, i)):
                return got
    elif a != b:
        return "%s: %r / %r" % (at, a, b)
    return ""


def requests(at, sid, view):
    one, two = at["one"], at["two"]
    wid = view["windows"][0]["window_id"]
    term = "com.superlogical.terminal."
    out = [(m, {}) for m in ("server.status", "server.version", "server.whoami", "hosts.list", "client.list", "session.list", "nope",
                             "session.view", "session.attach", "session.attach_all", "data.connect", term + "nope", "block.method")]
    out += [("client.set_label", {"label": "caf\u00e9 \"q\""}), ("client.list", {}), ("session.view", {"session_id": sid}),
            ("session.view", {"session_id": 5}), ("session.view", {"session_id": "session:none"}), ("session.list_blocks", {"session_id": sid}),
            ("session.list_clients", {"session_id": sid}), ("session.own_block", {"session_id": sid}),
            ("block.creator_list", {}), ("session.describe_block", dict(one)),
            ("session.disown_block", {"session_id": sid, "block_ids": [one["block_id"], one["block_id"]]}),
            ("session.own_block", {"session_id": sid, "block_ids": ["block:none"]}),
            ("session.focus_block", dict(two)), ("session.view", {"session_id": sid}), ("session.focus_block", dict(one)),
            ("session.focus_window", {"session_id": sid, "window_id": view["windows"][-1]["window_id"]}), ("session.view", {"session_id": sid}),
            ("session.focus_window", {"session_id": sid, "window_id": wid}), ("session.focus_window", {"session_id": sid, "window_id": "w"}),
            ("data.connect", dict(one, data_ref_id="terminal")), ("data.connect", dict(one, data_ref_id="x")),
            ("data.connect", dict(one, block_id="block:none", data_ref_id="terminal")),
            ("block.event", dict(one, event={"type": "focus"})), ("block.event", dict(one, event={"type": "dance"})), ("block.event", dict(one)),
            ("client.key", dict(one, key={"key": "a", "action": "release"})), ("client.key", {"session_id": sid, "key": None}),
            ("session.bootstrap", {"event_scope": "all"}), ("session.bootstrap", {"event_scope": "x"}),
            ("session.bootstrap", {"event_scope": "session", "attach_session_ids": [sid, "no"], "data_tickets": [
                {"creator_name": "com.superlogical.terminal", "data_ref_id": "terminal", "subprotocol": rig.DATA}, {"creator_name": "x"}]}),
            ("session.attach_all", {"event_scope": "all"}), (term + "resize", dict(one, args={"columns": 0, "rows": 5})),
            (term + "resize", dict(one, args={"columns": 40, "rows": 5})), (term + "write", dict(one)), (term + "write", dict(one, args={"data": 4}))]
    for name in at:
        out += [(term + m, dict(at[name])) for m in ("title", "process", "program_status", "pwd", "size")]
        out.append(("block.method", dict(at[name], method="size")))
        out += [(term + "format", dict(at[name], args=a)) for a in ({}, {"format": "text", "trim": True, "unwrap": True}, {"format": "html"},
                {"format": "vt"}, {"format": "vt", "max_bytes": 70}, {"format": "text", "max_bytes": 9}, {"format": "text", "max_bytes": -1},
                {"format": "text", "max_bytes": 900000}, {"format": "pdf"})]
        out += [(term + "blob_read", dict(at[name], args=a)) for a in ({}, {"offset": 5, "max_bytes": 11}, {"id": 99}, {"offset": -1})]
        out.append((term + "modes", dict(at[name])))
    out += [("session.detach", {"session_id": sid}), ("session.own_block", {"session_id": sid})]
    return out


def until(ctl, ws, needle, seconds=5):
    got, end = b"", time.monotonic() + seconds
    while needle not in got and time.monotonic() < end:
        got += ws.next()[1]
    return got


def screen(r, addr, text):
    for _ in range(100):
        got = r.rpc("terminal.read", {"terminal": addr, "lines": 200}).get("text") or ""
        if text in got:
            return got
        time.sleep(0.05)
    return ""


def events_of(r, paths):
    """the same changes, seen by a client of each server at once"""
    ctls = {k: rig.Control(p) for k, p in paths.items()}
    for c in ctls.values():
        c.call("session.attach_all", {"event_scope": "all"})
        c.places()
    time.sleep(0.3)

    def settle():
        time.sleep(0.4)

    four = r.term("four", ["bash", "--norc", "--noprofile"], tab="t9")
    settle()
    r.rpc("terminal.label", {"terminal": four, "labels": {"rex.window.label": "named"}})
    settle()
    send(r, four, "printf '\\033]2;new title\\007\\033]7501;state=blocked:kind=permission:app=testagent:msg=%s\\033\\\\' "
                    "$(printf 'may I' | base64); sleep 5")
    settle()
    settle()
    for m in ("terminal.kill", "terminal.rm"):
        r.rpc(m, {"terminal": four})
        settle()
    out = {}
    for k, c in ctls.items():
        c.call("server.status")
        out[k] = [plain(e, "") for e in c.events]
    return out


def send(r, addr, text):
    subprocess.run([r.env["DACTYL_CORE"], "send", "--force", addr, text], env=r.env, capture_output=True, timeout=10)


def main():
    r = rig.Rig(sys.argv[1])
    kinds = ("python", "blood", "blood-direct")
    try:
        sh = ["bash", "--norc", "--noprofile"]
        one, two, three = r.term("one", sh), r.term("two", sh), r.term("three", sh, tab="t2")
        r.rpc("terminal.label", {"terminal": three, "labels": {"rex.label": "caf\u00e9 \"3\"\n\U0001f600"}})
        r.term("loose", ["python3", "/usr/lib/python3.14/this.py", "x"], space=None)
        r.term("five", sh, space="s2", tab="")
        r.term("six", ["cat"], space="s3", tab="t7")
        leaf = lambda i, a, w: {"id": i, "type": "block", "content": {"terminal": a}, "size": {"weight": w}}
        extra = [r.term("n%d" % i, ["cat"]) for i in range(4)]
        root = {"id": "r1", "type": "row", "children": [leaf("b1", one, 3), {"id": "c1", "type": "column", "size": {"weight": 1.7}, "children": [
            leaf("b2", two, 1), leaf("x", "gone", 1), leaf("b4", extra[0], 0.3), leaf("b5", extra[1], 5)]}, leaf("b6", extra[2], 1)]}
        doc = {"spaces": [{"id": "s3", "name": "", "tabs": []}, {"id": "s1", "name": "work", "folder": "/", "tabs": [
            {"id": "t2", "name": "logs", "root": leaf("b3", three, 1)}, {"id": "t1", "name": "code", "root": root}]}]}
        r.rpc("doc.set", {"name": "herdr-app", "value": doc, "version": r.rpc("doc.get", {"name": "herdr-app"}).get("version", 0)})
        send(r, two, "printf '\\033]2;a title\\007\\033]7501;state=working:kind=x:app=agent\\033\\\\'; sleep 60")
        paths, ctls = {}, {}
        for k in kinds:
            _, paths[k], _ = r.start(k)
        time.sleep(0.5)
        answers = {}
        for k in kinds:
            ctl = rig.Control(paths[k])
            listed = ctl.call("session.list")["sessions"]
            sid = next(s["session_id"] for s in listed if s["label"] == "work")
            early = ctl.ask("session.view", {"session_id": sid})
            at = ctl.places()
            view = ctl.call("session.view", {"session_id": sid})
            owner = view["windows"][0]["layers"][0]["blocks"][0]["owner"]
            answers[k] = [("welcome", {}, plain({k: v for k, v in ctl.welcome.items() if k != "client"}, owner)), ("session.view before attach", {}, plain(early, owner))]
            for m, p in requests(at, sid, view):
                got = ctl.ask(m, p)
                answers[k].append((m, p, plain(got, owner)))
        for k in kinds[1:]:
            for (m, p, a), (_, _, b) in zip(answers["python"], answers[k]):
                    check("%s: %s %s" % (k, m, json.dumps(p)[:70]), a == b, first(a, b))

        print("# input and output")
        shown = {}
        for k in kinds:
            keys = r.term("keys-" + k, ["sh", "-c", SHOW])
            screen(r, keys, "ready:")
            time.sleep(0.4)
            ctl = rig.Control(paths[k])
            here = ctl.places()["keys-" + k]
            ws = ctl.stream(here)
            for text in ("k", "\u00e9\U0001f600"):
                ctl.call("com.superlogical.terminal.write", dict(here, args={"data": text}))
                time.sleep(0.05)
            for key in ({"key": "enter"}, {"key": "c", "mods": "ctrl", "unshifted_codepoint": 99}, {"key": "a", "text": "a"},
                        {"key": "arrow_up"}, {"key": "tab", "mods": "shift"}, {"key": "x", "mods": "alt", "unshifted_codepoint": 120, "text": "x"},
                        {"key": "space", "text": " "}, {"key": "f5"}):
                ctl.call("client.key", dict(here, key=dict({"action": "press", "mods": ""}, **key)))
                time.sleep(0.05)
            ctl.call("block.event", dict(here, event={"type": "paste", "payload": {"text": "a\r\nb\nc\x1bd"}}))
            ctl.call("block.event", dict(here, event={"type": "key", "payload": {"key": "z", "text": "z", "mods": "", "action": "press"}}))
            got = until(ctl, ws, b"201~z")
            # cut into messages differently, so compared as one run of bytes
            got = got.replace(b"%d" % ws.nonce, b"N")
            shown[k] = got[got.index(b"\x1b_rex1"):], screen(r, keys, "201~z").replace(" ", "")
            r.rpc("terminal.kill", {"terminal": keys})
            r.rpc("terminal.rm", {"terminal": keys})
        for k in kinds[1:]:
            check("%s: what was typed" % k, shown[k][1] and shown[k][1] == shown["python"][1], (shown["python"][1], shown[k][1]))
        check("the typed bytes are the expected ones", "ready:k" in shown["python"][1], shown["python"][1])

        print("# a long output, byte for byte")
        for k in kinds:
            big = r.term("big-" + k, ["sh", "-c", "read x; stty -opost; seq 1 150000; echo finished; sleep 100"])
            time.sleep(0.4)
            ctl = rig.Control(paths[k])
            here = ctl.places()["big-" + k]
            ws = ctl.stream(here)
            until(ctl, ws, b"cols")
            ctl.call("com.superlogical.terminal.write", dict(here, args={"data": "\r"}))
            got = until(ctl, ws, b"finished", 20)
            text = re.sub(rb"\x1b\[[0-9;?]*[a-zA-Z]", b"", got).replace(b"\r", b"")
            want = "".join("%d\n" % i for i in range(1, 150001)).encode()
            check("%s: every line of seq arrives in order" % k, want in text, (len(got), text[:200], text[-200:]))
            r.rpc("terminal.kill", {"terminal": big})
            while True:
                op, data = ws.next()
                if b"child_exited" in data:
                    break
            check("%s: the end of the program is told" % k, True)
            r.rpc("terminal.rm", {"terminal": big})
            while op != 8:
                op, data = ws.next()
            check("%s: a removed terminal closes its stream" % k, data[:2] == b"\x0f\xa0", data)

        print("# a client that stops reading")
        for k in kinds:
            loud = r.term("loud-" + k, ["sh", "-c", "yes " + LONG])
            time.sleep(0.4)
            ctl = rig.Control(paths[k])
            ws = ctl.stream(ctl.places()["loud-" + k])
            time.sleep(1)
            begin = time.monotonic()
            other = rig.Control(paths[k])
            other.call("session.list")
            check("%s: does not hold up another" % k, time.monotonic() - begin < 0.5)
            r.rpc("terminal.kill", {"terminal": loud})
            r.rpc("terminal.rm", {"terminal": loud})
            ws.sock.close()

        print("# events")
        seen = events_of(r, paths)
        for k in kinds[1:]:
            a, b = seen["python"], seen[k]
            check("%s: the same %d events" % (k, len(a)), a == b, first(a, b) + "\n" + "\n".join(map(str, a)) + "\n--\n" + "\n".join(map(str, b)))
    finally:
        r.end()
    print("%d passed, %d failed" % (passed, failed))
    return failed > 0


sys.exit(main())
