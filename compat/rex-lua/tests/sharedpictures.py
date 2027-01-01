"""pictures in shared memory: what is refused, and that nothing of them stays behind or is lost"""
import base64
import contextlib
import importlib
import mmap
import os
import random
import re
import signal
import sys
import tempfile
import time
import zlib

import _posixshmem

from harness import MAC, check, finish

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), ".."))
import pluginpane
import sharedpictures

NAME = "/dpic-%d" % os.getpid()
NOISE = random.Random(2).randbytes(12000)


def leave(data=b"", size=0):
    fd = _posixshmem.shm_open(NAME, os.O_CREAT | os.O_EXCL | os.O_RDWR, mode=0o600)
    os.ftruncate(fd, size or len(data))
    if data:
        with mmap.mmap(fd, len(data)) as memory:
            memory[:] = data
    os.close(fd)


def left():
    """whether the memory is still there. it is gone after this"""
    try:
        _posixshmem.shm_unlink(NAME)
    except FileNotFoundError:
        return False
    return True


def command(keys):
    return b"\x1b_G%s;%s\x1b\\" % (keys, base64.b64encode(NAME.encode()))


def sent(keys):
    pictures, out = sharedpictures.Pictures(), b""
    pictures.feed(command(keys) + b"after")
    while pictures.ready:
        out += pictures.take()
    return out


def refused(name, keys):
    try:
        out = sent(keys)
    except Exception as e:
        out = repr(e)
    check(name + " passes unchanged", out == command(keys) + b"after", out[:200])
    check(name + " leaves no memory", not left())


leave(NOISE)
parts = re.findall(rb"\x1b_G([^;]*);", sent(b"a=f,q=2,t=s,f=24,s=40,v=100,i=4"))
check("each part of an animation's frame says it is one", len(parts) > 2 and all(b"a=f" in p.split(b",") and b"q=2" in p for p in parts), parts)
leave(NOISE)
parts = re.findall(rb"\x1b_G([^;]*);", sent(b"a=T,t=s,f=24,s=40,v=100,i=4"))
check("the later parts of a picture say only whether more follow", parts[1:] == [b"m=1"] * (len(parts) - 2) + [b"m=0"], parts)
leave(NOISE)
check("a png is sent as it is", sent(b"a=T,t=s,f=100,S=300").startswith(b"\x1b_Ga=T,f=100,m=0;" + base64.b64encode(NOISE[:300])))

for name, keys in (("no width", b"a=T,t=s,f=24,v=5"), ("a width of zero", b"a=T,t=s,f=24,s=0,v=5"), ("a height below zero", b"a=T,t=s,s=-5,v=5"),
                   ("two sides below zero", b"a=T,t=s,s=-5,v=-5"), ("an unknown format", b"a=T,t=s,f=8,s=5,v=5"),
                   ("a picture larger than its memory", b"a=T,t=s,f=24,s=400,v=100"), ("an offset below zero", b"a=T,t=s,f=24,s=4,v=1,O=-4")):
    leave(NOISE)
    refused(name, keys)
leave(size=400_100_000)
refused("a raw picture of more than 400 MB", b"a=T,t=s,s=10001,v=10000")
leave(size=400_100_000)
refused("a png of more than 400 MB", b"a=T,t=s,f=100")

compress = zlib.compress


def no_room(*_):
    raise MemoryError


zlib.compress = no_room
leave(NOISE)
refused("a picture there is no room for", b"a=T,t=s,f=24,s=40,v=100")
zlib.compress = compress

pictures = sharedpictures.Pictures()
leave(NOISE)
pictures.feed(b"text" + command(b"a=T,t=s,f=24,s=40,v=100") + b"\x1b_Ga=T,t=s")
with contextlib.suppress(AttributeError):
    pictures.drop()
check("a picture still waiting at the end leaves no memory", not left())

pictures.held = b""
out = []
for part in (b"text\x1b", b"[0m\x1b_", b"Ga=d;\x1b\\", b"\x1b"):
    pictures.feed(part)
    out.append(pictures.take())
check("a start cut at the end of a read is held", out == [b"text", b"\x1b[0m", b"\x1b_Ga=d;\x1b\\", b""], out)


# the rest of a stream is read, however long its pictures take
def slow(*_):
    time.sleep(0.1)
    return b""


inline, sharedpictures.inline, pluginpane.NO_REASON = sharedpictures.inline, slow, 0.2
data = command(b"t=s") * 5 + b"x" * 150000
with tempfile.TemporaryFile() as f:
    f.write(data)
    f.seek(0)
    block, drawn, ends = pluginpane.Block.__new__(pluginpane.Block), [], []
    block.viewers, block.tail, block.program_focus, block.out = None, b"", False, bytearray()
    block.write, block.finished = drawn.append, ends.append
    block.stream = s = pluginpane.Stream(1, os.dup(f.fileno()))
    block.on_host({"ended": 1, "result": "done", "count": len(data)})
    while not ends:
        if not s.pictures.ready:
            block.from_stream()
        if s.pictures.ready:
            block.draw_stream()
        block.check_stream()
    block.hang_up()
check("the bytes behind slow pictures are drawn before the end", b"".join(drawn) == b"x" * 150000, (s.count, len(data)))
sharedpictures.inline = inline

if not MAC:
    signal.alarm(20)
    os.mkfifo("/dev/shm" + NAME)
    refused("a fifo", b"a=T,t=s,f=24,s=4,v=1")
    signal.alarm(0)

# what an import without it does comes last, as the module is loaded again
leave(NOISE)
had, sys.modules["_posixshmem"] = sys.modules["_posixshmem"], None
try:
    importlib.reload(sharedpictures)
    out = sent(b"a=T,t=s,f=24,s=40,v=100")
except ImportError as e:
    out = e
sys.modules["_posixshmem"] = had
check("a python without shared memory passes the command on", out == command(b"a=T,t=s,f=24,s=40,v=100") + b"after", out)
left()

if not MAC:
    pread, memory_map = os.pread, mmap.mmap

    def shrink(fd):
        again = os.open("/proc/self/fd/%d" % fd, os.O_RDWR)
        os.ftruncate(again, 0)
        os.close(again)

    def read(fd, *args):
        shrink(fd)
        return pread(fd, *args)

    def mapped(fd, *args, **more):
        found = memory_map(fd, *args, **more)
        shrink(fd)
        return found

    importlib.reload(sharedpictures)
    leave(NOISE)
    # reading a map of it would end this test with SIGBUS
    os.pread, mmap.mmap = read, mapped
    refused("memory that becomes smaller", b"a=T,t=s,f=24,s=40,v=100")
    os.pread, mmap.mmap = pread, memory_map
finish("shared pictures")
