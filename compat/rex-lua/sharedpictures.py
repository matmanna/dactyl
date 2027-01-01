"""kitty pictures a program hands over in shared memory (t=s), put into the stream itself. the window takes no others,
a second window would find the memory gone, and it does not reach another machine"""
import base64
import contextlib
import mmap
import os
import re
import zlib

import _posixshmem

START = b"\x1b_G"
KEYS = re.compile(rb"\x1b_G([^;\x1b]*)([;\x1b])")
LONGEST_KEYS, LONGEST_NAME, CHUNK = 512, 4096, 4096
DEPTH = {b"24": 3, b"32": 4}


def read_memory(name, size, offset):
    """what the program left there. like a terminal, this removes it"""
    fd = _posixshmem.shm_open(name, os.O_RDONLY, mode=0)
    try:
        with contextlib.suppress(OSError):
            _posixshmem.shm_unlink(name)
        room = os.fstat(fd).st_size
        size = size or room - offset
        if offset < 0 or size <= 0 or offset + size > room:
            raise ValueError("the memory is smaller than the picture")
        with mmap.mmap(fd, room, prot=mmap.PROT_READ) as memory:
            return memory[offset:offset + size]
    finally:
        os.close(fd)


def inline(keys, payload):
    """the same command with the picture in it"""
    fields = dict(part.split(b"=", 1) for part in keys.split(b",") if b"=" in part)
    raw = fields.get(b"f", b"32") in DEPTH and b"o" not in fields
    size = int(fields.get(b"S", 0))
    if raw:
        size = int(fields[b"s"]) * int(fields[b"v"]) * DEPTH[fields.get(b"f", b"32")]
    data = read_memory(base64.b64decode(payload).decode(), size, int(fields.get(b"O", 0)))
    for key in (b"t", b"S", b"O", b"m"):
        fields.pop(key, None)
    if raw:
        data = zlib.compress(data, 1)
        fields[b"o"] = b"z"
    elif b"o" in fields:
        fields[b"S"] = b"%d" % len(data)
    data = base64.b64encode(data)
    quiet = b"q=" + fields[b"q"] + b"," if b"q" in fields else b""
    first = b",".join(k + b"=" + v for k, v in fields.items()) + b","
    return b"".join(b"\x1b_G%sm=%d;%s\x1b\\" % (quiet if at else first, at + CHUNK < len(data), data[at:at + CHUNK])
                    for at in range(0, len(data), CHUNK))


class Pictures:
    def __init__(self):
        self.held, self.ready = b"", False

    def feed(self, data):
        self.held += data
        self.ready = True

    def take(self):
        """the next bytes for the terminal, with at most one picture made"""
        held, at = self.held, 0
        self.ready = False
        while True:
            start = held.find(START, at)
            if start < 0:
                # the start of a picture may be cut
                end = len(held) - next((n for n in (2, 1) if held.endswith(START[:n])), 0)
                return self.cut(end)
            keys = KEYS.match(held, start)
            if not keys:
                if len(held) - start > LONGEST_KEYS:
                    at = start + len(START)
                    continue
                return self.cut(start)
            at = keys.end(1)
            if b"t=s" not in keys[1].split(b","):
                continue
            end = held.find(b"\x1b\\", at)
            if end < 0:
                if len(held) - at > LONGEST_NAME:
                    continue
                return self.cut(start)
            try:
                made = inline(keys[1], held[keys.end():end])
            except (OSError, ValueError, KeyError):
                # the window then says what is wrong with it
                continue
            self.ready = True
            self.held = held[end + 2:]
            return held[:start] + made

    def cut(self, end):
        out, self.held = self.held[:end], self.held[end:]
        return out
