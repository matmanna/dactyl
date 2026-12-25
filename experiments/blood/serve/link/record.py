#!/usr/bin/env python3
"""writes a made-up recording of what a rex server sends the bridge

  python3 record.py FILE ROUNDS [SESSIONS]"""
import json, random, struct, sys

path, rounds, sessions = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 12
rng = random.Random(7)
TERMINAL = "com.superlogical.terminal"
hexid = lambda n=32: "".join(rng.choice("0123456789abcdef") for _ in range(n))


def frame(text):
    data, n = text.encode(), len(text.encode())
    # one message in ten arrives in two parts, as rfc 6455 allows
    if n > 400 and rng.random() < 0.1:
        return head(1, 200) + data[:200] + head(0x80, n - 200) + data[200:]
    return head(0x81, n) + data


def head(first, n):
    return bytes([first]) + (bytes([n]) if n < 126 else b"\x7e" + struct.pack(">H", n) if n < 65536 else b"\x7f" + struct.pack(">Q", n))


def layout(ids, rect):
    if len(ids) == 1:
        return {"rect": rect, "block_id": ids[0]}
    cut, ratio = rng.randint(1, len(ids) - 1), round(rng.uniform(0.2, 0.8), 6)
    return {"rect": rect, "split": {"split_id": "split:" + hexid(), "direction": rng.choice(("horizontal", "vertical")), "ratio": ratio,
                                    "before": layout(ids[:cut], rect), "after": layout(ids[cut:], rect)}}


def view(sid, revision):
    windows = []
    for w in range(rng.randint(1, 5)):
        layers = []
        for kind in ["tiled"] + ["floating"] * (rng.random() < 0.15):
            blocks = [{"block_id": "block:" + hexid(), "label": rng.choice(("shell", "caf\u00e9 \U0001f600", "a\x1b[31mb", "logs \"x\"\n")),
                       "creator_name": TERMINAL if rng.random() < 0.9 else "org.example.files",
                       "flavor": TERMINAL + ".shell" if rng.random() < 0.9 else "org.example.files.tree", "host_id": hexid(), "owner": "client:" + hexid()}
                      for _ in range(rng.randint(1, 6))]
            layers.append({"layer_id": "layer:" + hexid(), "kind": kind, "bounds": [0, 0, 1, 1],
                           "layout": layout([b["block_id"] for b in blocks], [0, 0, 1, 1]), "blocks": blocks})
        windows.append({"window_id": "window:" + hexid(), "label": rng.choice(("code", "Window " + hexid(8), "t\u00eate\u00a0\x07", "")),
                        "focused_block_id": layers[0]["blocks"][0]["block_id"], "layers": layers})
    return {"session_id": sid, "label": "session " + hexid(4), "windows": windows, "active_window_id": windows[0]["window_id"], "revision": revision}


with open(path, "wb") as f:
    ids, n, seq = ["session:" + hexid() for _ in range(sessions)], 1, 0
    send = lambda m: f.write(frame(json.dumps(m, separators=(",", ":"))))
    f.write(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n\r\n")
    send({"type": "welcome", "protocol": "rex.control.v1", "client": {"id": "client:x"}, "api_revision": 31})
    send({"type": "response", "id": "1", "seq": 0, "payload": {"sessions": []}})
    for r in range(rounds):
        for _ in range(20):
            seq += 1
            sid = rng.choice(ids)
            send({"type": "event", "seq": seq, "payload": {"type": "session_event", "payload": {"session_id": sid, "event": rng.choice((
                {"type": "session_view_changed", "payload": {"revision": seq}},
                {"type": "block_event", "payload": {"block_id": "block:" + hexid(), "creator_name": TERMINAL, "name": "title_changed",
                                                    "payload": {"title": "building \u2026 %d%%" % rng.randint(0, 100)}}}))}}})
        n += 1
        send({"type": "response", "id": str(n), "seq": seq, "payload": {"sessions": [{"session_id": s, "label": "x"} for s in ids]}})
        for s in ids:
            n += 1
            send({"type": "response", "id": str(n), "seq": seq, "payload": view(s, r)})
