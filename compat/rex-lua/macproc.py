"""what linux reads from /proc, on macos: libproc and sysctl through ctypes. the numbers are from sys/proc_info.h and sys/sysctl.h"""
import collections
import ctypes
import errno
import os
import struct
import sys

ALL_PIDS, FDS, TASK, BSD, VNODES = 1, 1, 4, 3, 9
FD_VNODE, FD_PIPE, FD_VNODE_PATH, FD_PIPE_INFO = 1, 6, 2, 6
CTL_KERN, KERN_PROCARGS2 = 1, 49
BSD_INFO = struct.Struct("=12I16s32s5Ii2Q")
FILE_INFO, VNODE_INFO, PATH_MAX = 24, 152, 1024
# a pipe's struct stat comes before its two handles
PIPE_HANDLES = FILE_INFO + 136
ZOMBIE = 5

Process = collections.namedtuple("Process", "pid ppid uid name group device front started zombie")


class Lib:
    def __init__(self):
        self.c = ctypes.CDLL(None, use_errno=True)
        self.c.proc_pidinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_int]
        self.c.proc_pidfdinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_int]
        self.c.proc_listpids.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_int]
        self.c.proc_pidpath.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        self.c.devname.argtypes = [ctypes.c_int32, ctypes.c_uint16]
        self.c.devname.restype = ctypes.c_char_p

    def filled(self, call, size):
        buf = ctypes.create_string_buffer(size)
        got = call(buf, size)
        if got <= 0:
            code = ctypes.get_errno() or errno.ESRCH
            raise OSError(code, os.strerror(code))
        return buf.raw[:got]

    def info(self, pid, kind, size):
        return self.filled(lambda buf, n: self.c.proc_pidinfo(pid, kind, 0, buf, n), size)

    def fd_info(self, pid, fd, kind, size):
        return self.filled(lambda buf, n: self.c.proc_pidfdinfo(pid, fd, kind, buf, n), size)

    def path(self, pid):
        return self.filled(lambda buf, n: self.c.proc_pidpath(pid, buf, n), 4096)

    def pids(self):
        # more room than was asked for, as processes start between the two calls
        size = max(self.c.proc_listpids(ALL_PIDS, 0, None, 0), 4096) + 4096
        return self.filled(lambda buf, n: self.c.proc_listpids(ALL_PIDS, 0, buf, n), size)

    def args(self, pid):
        name, size = (ctypes.c_int * 3)(CTL_KERN, KERN_PROCARGS2, pid), ctypes.c_size_t(1 << 20)
        buf = ctypes.create_string_buffer(size.value)
        if self.c.sysctl(name, 3, buf, ctypes.byref(size), None, ctypes.c_size_t(0)) != 0:
            code = ctypes.get_errno()
            raise OSError(code, os.strerror(code))
        return buf.raw[:size.value]

    def device(self, number):
        name = self.c.devname(number, 0o020000)
        return name.decode() if name else None

    def ticks(self):
        """nanoseconds in one unit of the kernel's clock"""
        base = (ctypes.c_uint32 * 2)()
        self.c.mach_timebase_info(base)
        return base[0] / base[1] if base[1] else 1.0


lib = Lib() if sys.platform == "darwin" else None


def text(raw):
    return raw.split(b"\0", 1)[0].decode("utf-8", "replace")


def pids():
    raw = lib.pids()
    return [p for p in struct.unpack("=%di" % (len(raw) // 4), raw[:len(raw) // 4 * 4]) if p > 0]


def process(pid):
    """raises OSError for one that is gone or another user's"""
    raw = lib.info(pid, BSD, BSD_INFO.size)
    if len(raw) < BSD_INFO.size:
        raise ProcessLookupError(errno.ESRCH, os.strerror(errno.ESRCH))
    f = BSD_INFO.unpack(raw)
    # p_comm holds 16 letters, the longer name 32
    name = text(f[13]) or text(f[12])
    return Process(f[3], f[4], f[5], name, f[15], f[17], f[18], f[20] + f[21] / 1e6, f[1] == ZOMBIE)


def processes():
    for pid in pids():
        try:
            yield process(pid)
        except OSError:
            continue


def tty(device):
    """the path of a terminal's device, or None for a process with no terminal"""
    if device in (0, 0xffffffff):
        return None
    name = lib.device(ctypes.c_int32(device).value)
    return "/dev/" + name if name and name.startswith("tty") else None


def split_args(raw):
    """(arguments, environment) from KERN_PROCARGS2: a count, the program's path, zeros, the arguments, the environment"""
    count = struct.unpack_from("=i", raw)[0]
    at = raw.index(b"\0", 4)
    while at < len(raw) and raw[at] == 0:
        at += 1
    words = raw[at:].split(b"\0")
    env = {}
    for word in words[count:]:
        if not word:
            break
        name, eq, value = word.partition(b"=")
        if eq:
            env.setdefault(name.decode("utf-8", "surrogateescape"), value.decode("utf-8", "surrogateescape"))
    return [w.decode("utf-8", "replace") for w in words[:count]], env


def arguments(pid):
    """(arguments, environment). macos leaves the environment of its own programs out"""
    try:
        return split_args(lib.args(pid))
    except (ValueError, struct.error):
        raise OSError(errno.EINVAL, "its arguments cannot be read")


def program(pid):
    return text(lib.path(pid))


def folder(pid):
    return text(lib.info(pid, VNODES, 2 * (VNODE_INFO + PATH_MAX))[VNODE_INFO:VNODE_INFO + PATH_MAX])


def descriptors(pid):
    size = 8 * 4096
    # a full answer may have been cut
    while len(raw := lib.info(pid, FDS, size)) >= size:
        size *= 2
    return list(struct.iter_unpack("=iI", raw[:len(raw) // 8 * 8]))


def files(pid):
    """(number, path, position) of the files a process holds open"""
    for fd, kind in descriptors(pid):
        if kind != FD_VNODE:
            continue
        try:
            raw = lib.fd_info(pid, fd, FD_VNODE_PATH, FILE_INFO + VNODE_INFO + PATH_MAX)
        except OSError:
            continue
        yield fd, text(raw[FILE_INFO + VNODE_INFO:]), struct.unpack_from("=q", raw, 8)[0]


def pipe(pid, fd):
    """the handles of this end of a pipe and of the other"""
    return struct.unpack_from("=2Q", lib.fd_info(pid, fd, FD_PIPE_INFO, PIPE_HANDLES + 24), PIPE_HANDLES)


def pipes(pid):
    for fd, kind in descriptors(pid):
        if kind == FD_PIPE:
            try:
                yield pipe(pid, fd)
            except OSError:
                continue


def cpu_seconds(pid):
    user, system = struct.unpack_from("=2Q", lib.info(pid, TASK, 96), 16)
    return (user + system) * lib.ticks() / 1e9
