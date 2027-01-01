#!/usr/bin/env python3
"""a rex plugin with terminal blocks, as STREAM.md describes them. STREAM_LOG gets one json line per message read.

echo      says its size, then every key it reads. d ends it, s stops it, f fails it, h hangs up without a word
picture   sends one kitty picture and says what the terminal answered
memory    sends pictures in shared memory: one in parts, one at an offset, and one whose memory is not there
gallery   draws its picture when paint is called, and again only when its size changes, as a curses program does
viewer    claims text files, and says what it was given
anything  takes any file no other block does. neither takes a file whose name starts with no
web       has a ui no terminal can show
"""
import base64
import json
import os
import random
import re
import select
import socket
import struct
import sys
import time
from multiprocessing import resource_tracker, shared_memory

ins, outs = (int(n) for n in os.environ["REX_PLUGIN_PIPES"].split(","))
log = open(os.environ["STREAM_LOG"], "a", buffering=1) if os.environ.get("STREAM_LOG") else None
deaf = os.environ.get("STREAM_DEAF")
blocks, streams = {}, {}
state = {"seq": 0, "endpoint": None}
NO_ARGS = {"type": "object", "properties": {}, "additionalProperties": False}
PIXEL = base64.b64encode(bytes([200, 40, 40]) * 64).decode()
MEMORY = random.Random(1).randbytes(8192)
PICTURE = "\x1b_Ga=T,f=24,s=8,v=8,i=77,c=6,r=3;%s\x1b\\" % PIXEL


def send(**message):
    os.write(outs, json.dumps(message).encode() + b"\n")


def reply(to, result=None, error=None):
    send(type="reply", id=to["id"], **({"error": error} if error else {"result": result or {}}))


def act(block, kind, **payload):
    state["seq"] += 1
    send(type="block.action", block_id=block, seq=state["seq"], action={"type": kind, "payload": payload})


def flavor(name, ui, **more):
    return dict({"name": name, "title": name.capitalize(), "description": "a block for the tests", "ui": ui}, **more)


def welcome(hello):
    claims = [{"types": ["text/*"], "rank": "default", "many": True}]
    return {"api_revision": int(os.environ.get("STREAM_REVISION") or min(57, hello["api_revision"])), "version": "1.0", "creators": [{
        "name": "example.stream", "title": "Stream", "description": "terminal blocks", "data_streams": True,
        "flavors": [flavor("echo", ["terminal"], options_schema={"type": "object", "additionalProperties": False, "properties": {
                        "word": {"type": "string"}}}),
                    flavor("picture", ["terminal"], methods=[]),
                    flavor("memory", ["terminal"], methods=[]),
                    flavor("gallery", ["terminal"], methods=["paint"]),
                    flavor("viewer", ["terminal"], open=claims, methods=["open", "drop"]),
                    flavor("anything", ["terminal"], open=[{"types": ["*/*"], "rank": "fallback"}], methods=["open"]),
                    flavor("web", ["com.example.web"])],
        "api": {"methods": {
            "count": {"description": "how often a key was read", "input_schema": NO_ARGS},
            "say": {"title": "Say", "input_schema": {"type": "object", "properties": {"text": {"type": "string"}},
                                                     "required": ["text"]}},
            "api": {"input_schema": {"type": "object"}},
            "paint": {"input_schema": NO_ARGS},
            "fault": {"input_schema": NO_ARGS},
            "finish": {"input_schema": NO_ARGS},
            "wait": {"input_schema": NO_ARGS},
            "drop": {"input_schema": {"type": "object"}},
            "open": {"input_schema": {"type": "object"}}}, "events": {"said": {}}}}]}


def leave(name, data):
    made = shared_memory.SharedMemory(name, create=True, size=len(data))
    made.buf[:len(data)] = data
    made.close()
    # the one who reads it removes it
    resource_tracker.unregister(made._name, "shared_memory")
    return base64.b64encode(made._name.encode()).decode()


def draw(block, text):
    for s in streams.values():
        if s["block"] == block:
            write(s, text)


def write(s, text):
    data = text.encode()
    s["count"] += len(data)
    s["sock"].sendall(data)


def close(number, result, message=None, **more):
    s = streams.pop(number)
    s["sock"].close()
    send(type="data.closed", block_id=s["block"], stream_id=number, count=s["count"], terminal_result=result,
         **({"message": message} if message else {}), **more)


def dial(message):
    reply(message)
    sock = socket.socket(socket.AF_UNIX)
    sock.connect(state["endpoint"])
    token = message["token"]
    # the token may arrive in pieces, so the host has to wait for all 17 bytes
    preface = b"\x01" + base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
    sock.sendall(preface[:5])
    sock.sendall(preface[5:])
    s = streams[message["stream_id"]] = {"sock": sock, "block": message["block_id"], "count": 0, "data": b""}
    held = blocks[message["block_id"]]
    size = message["size"]
    write(s, "\x1b[?1049h\x1b[2J\x1b[H%s %s #%d\r\n" % (held["flavor"], held["word"], message["stream_id"]))
    write(s, "size %dx%d cell %dx%d\r\n" % (size["columns"], size["rows"], size["cell_width"], size["cell_height"]))
    if held["flavor"] == "picture":
        write(s, PICTURE + "\r\n")
    if held["flavor"] == "memory":
        pid = os.getpid()
        write(s, "before\x1b_Ga=t,q=2,f=32,t=s,s=64,v=32,S=8192,i=5;%s\x1b\\between" % leave("dstream-%d-a" % pid, MEMORY))
        text = "\x1b_Ga=t,f=24,t=s,s=4,v=2,O=16,i=6;%s\x1b\\after" % leave("dstream-%d-b" % pid, bytes(16) + b"abc" * 8)
        write(s, text[:1])
        time.sleep(0.1)
        write(s, text[1:20])
        time.sleep(0.1)
        write(s, text[20:])
        write(s, "\x1b_Ga=t,f=24,t=s,s=1,v=1,i=7;%s\x1b\\last\r\n" % base64.b64encode(b"/dstream-none").decode())
    for item in held["items"]:
        write(s, "opened %s\r\n" % item)


def call(message):
    method, args, block = message["method"], message["args"], message["block_id"]
    held = blocks[block]
    if method == "count":
        reply(message, {"count": held["count"], "blocks": len(blocks), "pid": os.getpid()})
    elif method == "say":
        draw(block, "said %s\r\n" % args["text"])
        reply(message)
        act(block, "event", name="said", payload={"text": args["text"]})
    elif method == "api":
        reply(message)
        act(block, "api", target="server", method=args["method"], id="r1", args=args.get("args") or {})
    elif method == "paint":
        held["painted"] = True
        draw(block, PICTURE + "\r\n")
        reply(message)
    elif method == "fault":
        reply(message)
        send(type="block.fault", block_id=block, message="it broke", stack="line 1")
    elif method == "finish":
        reply(message)
        act(block, "close")
    elif method == "wait":
        pass
    elif any(i.get("name", "").startswith("no") for i in args.get("items", [])):
        reply(message, {"declined": True})
    else:
        names = ["%s %s %s" % (i.get("kind"), i.get("name"), i.get("mime")) for i in args["items"]]
        held["items"] += names
        for name in names:
            draw(block, "%s %s\r\n" % ({"open": "opened", "drop": "dropped"}[method], name))
        reply(message)


def handle(message):
    kind, block = message["type"], message.get("block_id")
    if kind == "hello":
        state["endpoint"] = message["data_endpoint"]
        send(type="welcome", **welcome(message))
    elif kind == "ping":
        if not deaf or not os.path.exists(deaf):
            reply(message)
    elif kind == "block.create":
        blocks[block] = {"flavor": message["flavor"], "word": message["options"].get("word", "-"), "count": 0, "items": []}
        reply(message)
    elif kind == "block.restore":
        with open(os.path.join(message["dir"], "block.json")) as f:
            blocks[block] = json.load(f)
        blocks[block]["word"] += "+restored"
        reply(message)
    elif kind == "block.snapshot":
        with open(os.path.join(message["dir"], "block.json"), "w") as f:
            json.dump(blocks[block], f)
        reply(message)
    elif kind == "terminal.open":
        dial(message)
    elif kind == "block.call":
        call(message)
    elif kind == "block.close":
        blocks.pop(block, None)
        reply(message)
    elif kind == "block.event":
        send(type="ack", block_id=block, seq=message["seq"])
        if message["event"]["type"] == "api_response":
            draw(block, "answer %s\r\n" % json.dumps(message["event"]["payload"])[:60])
    elif kind == "shutdown":
        send(type="bye")
        sys.exit(0)


def frame(number, kind, payload):
    s = streams[number]
    if kind == 2:
        size, held = struct.unpack(">IIII", payload), blocks[s["block"]]
        if held["flavor"] == "gallery":
            if held.get("painted") and size != held.get("size"):
                write(s, "\x1b[2J\x1b[Hdrawn for %d rows\r\n" % size[1] + PICTURE + "\r\n")
            held["size"] = size
        else:
            write(s, "size %dx%d cell %dx%d\r\n" % size)
    if kind != 1:
        return
    held = blocks[s["block"]]
    text = payload.decode("utf-8", "replace")
    answer = re.search(r"\x1b_G([^\x1b]*)\x1b\\", text)
    if answer:
        return write(s, "picture %s\r\n" % answer[1])
    held["count"] += len(text)
    write(s, "key %r\r\n" % text)
    if text in ("d", "s", "f"):
        close(number, {"d": "done", "s": "stopped", "f": "failed"}[text], {"f": "no luck"}.get(text))
    elif text == "h":
        streams.pop(number)["sock"].close()


def main():
    buffer = b""
    while True:
        socks = {s["sock"]: n for n, s in streams.items()}
        ready = select.select([ins, *socks], [], [])[0]
        for sock in [s for s in ready if s in socks and socks[s] in streams]:
            number = socks[sock]
            s = streams[number]
            data = sock.recv(65536)
            if not data:
                close(number, "failed", "the host hung up")
                continue
            s["data"] += data
            while number in streams and len(s["data"]) >= 5:
                kind, size = struct.unpack(">BI", s["data"][:5])
                if len(s["data"]) < 5 + size:
                    break
                payload, s["data"] = s["data"][5:5 + size], s["data"][5 + size:]
                frame(number, kind, payload)
        if ins not in ready:
            continue
        data = os.read(ins, 65536)
        if not data:
            return
        buffer += data
        while b"\n" in buffer:
            line, buffer = buffer.split(b"\n", 1)
            if log:
                log.write(line.decode() + "\n")
            handle(json.loads(line))


if __name__ == "__main__":
    main()
