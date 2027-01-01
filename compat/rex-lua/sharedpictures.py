"""kitty pictures a program hands over in shared memory (t=s), put into the stream itself. the window takes no others,
a second window would find the memory gone, and it does not reach another machine"""
import base64
import contextlib
import mmap
import os
import re
import sys
import zlib

START = b"\x1b_G"
KEYS = re.compile(rb"\x1b_G([^;\x1b]*)([;\x1b])")
LONGEST_KEYS, LONGEST_NAME, CHUNK = 512, 4096, 4096
DEPTH = {b"24": 3, b"32": 4}
PNG = b"100"
# kitty takes no larger ones either
LARGEST = 400_000_000
LINUX = sys.platform == "linux"
WAITING = re.compile(rb"\x1b_G([^;\x1b]*);([^\x1b]*)\x1b\\")
REFUSED = (ImportError, KeyError, MemoryError, OSError, ValueError)


def open_memory(payload):
    """what the program left there. like a terminal, this removes it"""
    # not every python has it, and only these pictures need it
    import _posixshmem
    name = base64.b64decode(payload).decode()
    # a fifo of that name would hold the pane
    fd = _posixshmem.shm_open(name, os.O_RDONLY | (os.O_NONBLOCK if LINUX else 0), mode=0)
    with contextlib.suppress(OSError):
        _posixshmem.shm_unlink(name)
    return fd


def read_memory(fd, size, offset):
    room = os.fstat(fd).st_size
    size = size or room - offset
    if offset < 0 or size <= 0 or offset + size > room:
        raise ValueError("the memory is smaller than the picture")
    if size > LARGEST:
        raise ValueError("the picture is too large")
    if not LINUX:
        # macos reads shared memory through a map only
        with mmap.mmap(fd, room, prot=mmap.PROT_READ) as memory:
            return memory[offset:offset + size]
    # a map would end the pane with SIGBUS if the program made the memory smaller
    parts = []
    while size:
        part = os.pread(fd, size, offset)
        if not part:
            raise ValueError("the memory became smaller")
        parts.append(part)
        size, offset = size - len(part), offset + len(part)
    return b"".join(parts)


def size_of(fields):
    """how many bytes the command says there are, 0 for all"""
    kind = fields.get(b"f", b"32")
    if kind == PNG:
        return int(fields.get(b"S", 0))
    wide, high = int(fields[b"s"]), int(fields[b"v"])
    if wide <= 0 or high <= 0:
        raise ValueError("the picture has no size")
    size = wide * high * DEPTH[kind]
    if size > LARGEST:
        raise ValueError("the picture is too large")
    return int(fields.get(b"S", 0)) if b"o" in fields else size


def inline(keys, payload):
    """the same command with the picture in it"""
    fields = dict(part.split(b"=", 1) for part in keys.split(b",") if b"=" in part)
    fd = open_memory(payload)
    try:
        data = read_memory(fd, size_of(fields), int(fields.get(b"O", 0)))
    finally:
        os.close(fd)
    for key in (b"t", b"S", b"O", b"m"):
        fields.pop(key, None)
    if b"o" not in fields and fields.get(b"f") != PNG:
        data = zlib.compress(data, 1)
        fields[b"o"] = b"z"
    elif b"o" in fields:
        fields[b"S"] = b"%d" % len(data)
    data = base64.b64encode(data)
    # the later parts of an animation's frame have to say so too
    later = b"a=f," if fields.get(b"a") == b"f" else b""
    later += b"q=" + fields[b"q"] + b"," if b"q" in fields else b""
    first = b",".join(k + b"=" + v for k, v in fields.items()) + b","
    return b"".join(b"\x1b_G%sm=%d;%s\x1b\\" % (later if at else first, at + CHUNK < len(data), data[at:at + CHUNK])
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
            # most output has none, and in is the faster one to say so
            start = held.find(START, at) if at or START in held else -1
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
            except REFUSED:
                # the window then says what is wrong with it
                continue
            self.ready = True
            self.held = held[end + 2:]
            return held[:start] + made

    def cut(self, end):
        out, self.held = self.held[:end], self.held[end:]
        return out

    def drop(self):
        """remove the memory of those still waiting"""
        for keys, payload in WAITING.findall(self.held):
            if b"t=s" in keys.split(b","):
                with contextlib.suppress(*REFUSED):
                    os.close(open_memory(payload))
        self.held, self.ready = b"", False
