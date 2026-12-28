#!/usr/bin/env python3
"""a block plugin that speaks the protocol rex gives a command plugin, as STREAM.md describes it.

the same file runs on rex and on dactyl. WIRE_LOG, from the entry's env, gets one json line per message read
"""
import json
import os
import select
import sys

ins, outs = (int(n) for n in os.environ["REX_PLUGIN_PIPES"].split(","))
log = open(os.environ["WIRE_LOG"], "a", buffering=1) if os.environ.get("WIRE_LOG") else None
blocks = {}


def send(**message):
    os.write(outs, json.dumps(message).encode() + b"\n")


def reply(to, result=None, error=None):
    send(type="reply", id=to["id"], **({"error": error} if error else {"result": result or {}}))


def handle(message):
    kind, block = message["type"], message.get("block_id")
    if kind == "hello":
        send(type="welcome", version="1.0", api_revision=message["api_revision"], creators=[{
            "name": "example.wire", "title": "Wire", "description": "counts, over rex's plugin pipes",
            "flavors": [{"name": "counter", "title": "Counter", "description": "a number that survives a restart",
                         "options_schema": {"type": "object", "properties": {"from": {"type": "integer"}}}}],
            "api": {"methods": {
                "add": {"description": "add to the number", "input_schema": {"type": "object"}},
                "refuse": {"description": "answer with an error", "input_schema": {"properties": {}}},
                "leave": {"description": "end the program", "input_schema": {}}}}}])
    elif kind == "ping":
        reply(message)
    elif kind == "block.create":
        blocks[block] = message["options"].get("from", 0)
        print("counter from %d" % blocks[block], flush=True)
        reply(message)
    elif kind == "block.restore":
        with open(os.path.join(message["dir"], "count")) as f:
            blocks[block] = int(f.read())
        print("counter back at %d" % blocks[block], flush=True)
        reply(message)
    elif kind == "block.snapshot":
        with open(os.path.join(message["dir"], "count"), "w") as f:
            f.write(str(blocks[block]))
        reply(message)
    elif kind == "block.call":
        if message["method"] == "add":
            blocks[block] += message["args"].get("n", 1)
            reply(message, {"count": blocks[block]})
        elif message["method"] == "leave":
            sys.exit(3)
        else:
            reply(message, error={"code": "bad_request", "message": "not this time"})
    elif kind == "block.event":
        send(type="ack", block_id=block, seq=message["seq"])
    elif kind == "block.close":
        blocks.pop(block, None)
        reply(message)
    elif kind == "shutdown":
        sys.exit(0)


def main():
    buffer = b""
    while True:
        select.select([ins], [], [])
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
