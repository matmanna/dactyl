"""one connection to dactyl-core: its unix socket when that is plainly the user's own, else `dcore connect`"""
import errno
import io
import os
import re
import socket
import stat
import struct
import subprocess
import sys

PIPE = subprocess.PIPE
# the longest unix socket path on linux, less what dcore adds to it for a holder
MAX_PATH = 107 - len(".holder.sock") - 9


def is_dcore(binary, env):
    """only the program itself chooses its socket as socket_path does; a script by its name can do anything"""
    # slow to import, and the lua host starts without it
    import shutil
    found = shutil.which(binary, path=env.get("PATH"))
    try:
        found = os.path.realpath(found or "")
        with open(found, "rb") as f:
            return os.path.basename(found) in ("dcore", "dactyl-core") and f.read(4) == b"\x7fELF"
    except OSError:
        return False


def names_socket(env):
    """whether config.toml may set `socket`. dcore ignores a broken file, so only dcore can say"""
    base = env.get("XDG_CONFIG_HOME") or env.get("HOME") and os.path.join(env["HOME"], ".config")
    if not base:
        return True
    try:
        with open(os.path.join(base, "dactyl-core", "config.toml"), "rb") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return any(b"socket" in line or b"\\" in line for line in lines if not line.lstrip().startswith(b"#"))


def config_socket(env):
    """`socket` in dactyl-core's config.toml, or None"""
    base = env.get("XDG_CONFIG_HOME") or os.path.join(env.get("HOME") or "", ".config")
    try:
        with open(os.path.join(base, "dactyl-core", "config.toml"), encoding="utf-8") as f:
            text = f.read()
    except (OSError, ValueError):
        return None
    try:
        import tomllib
    except ImportError:  # python before 3.11
        top = re.split(r"(?m)^[ \t]*\[", text)[0]
        found = re.search(r"""(?m)^[ \t]*(["']?)socket\1[ \t]*=[ \t]*(["'])(.*?)\2""", top)
        return found[3] if found else None
    try:
        path = tomllib.loads(text).get("socket")
    except ValueError:
        return None
    return path if isinstance(path, str) else None


def socket_path(env):
    """the path `dcore connect` opens (core's paths.rs), or None when that is for dcore to say"""
    session = env.get("DC_SESSION", "").strip(" \t\r\n") or "default"
    if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]*", session):
        return None
    path = env.get("DC_SOCKET")
    if not path:
        if names_socket(env):
            return None
        run = env.get("XDG_RUNTIME_DIR")
        if not run:
            run = "/run/user/%d" % os.getuid()
            if not os.path.isdir(run):
                return None
        path = os.path.join(run, "dactyl-core", session + ".sock")
    return path if os.path.isabs(path) and len(os.fsencode(path)) <= MAX_PATH else None


def ours(path):
    """a socket of this user, in a folder nobody else can write to"""
    me = os.geteuid()
    folder, sock = os.lstat(os.path.dirname(path)), os.lstat(path)
    return (stat.S_ISDIR(folder.st_mode) and folder.st_uid == me and not folder.st_mode & 0o022
            and stat.S_ISSOCK(sock.st_mode) and sock.st_uid == me)


def private_dir(path):
    """the folder at path, made if need be, for this user only. raises OSError when it is a link or not this user's"""
    os.makedirs(path, mode=0o700, exist_ok=True)
    st = os.lstat(path)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
        raise PermissionError(errno.EPERM, "not a folder of yours", path)
    os.chmod(path, 0o700)
    return path


class Input:
    def __init__(self, sock):
        self.sock = sock

    def write(self, data):
        self.sock.sendall(data)
        return len(data)

    def flush(self):
        pass

    def close(self):
        try:
            self.sock.shutdown(socket.SHUT_WR)
        except OSError:
            pass


class Output(io.RawIOBase):
    def __init__(self, sock):
        self.sock = sock

    def readable(self):
        return True

    def fileno(self):
        return self.sock.fileno()

    def readinto(self, buf):
        try:
            return self.sock.recv_into(buf)
        except ConnectionError:
            return 0


class Direct:
    """an open socket in the shape of the `dcore connect` child, which only copies bytes"""

    def __init__(self, sock, bufsize):
        self.sock, self.returncode = sock, None
        self.stdin, self.stdout, self.stderr = Input(sock), Output(sock), io.BytesIO()
        if bufsize:
            self.stdout = io.BufferedReader(self.stdout)

    def poll(self):
        if self.returncode is None:
            try:
                if not self.sock.recv(1, socket.MSG_PEEK | socket.MSG_DONTWAIT):
                    self.kill()
            except BlockingIOError:
                pass
            except OSError:
                self.kill()
        return self.returncode

    def wait(self, timeout=None):
        """until the core has ended its side, as the child does"""
        if self.returncode is None:
            self.sock.settimeout(timeout)
            try:
                while self.sock.recv(65536):
                    pass
            except socket.timeout:
                raise subprocess.TimeoutExpired("dactyl-core", timeout)
            except OSError:
                pass
            self.kill()
        return self.returncode

    def kill(self):
        if self.returncode is None:
            self.returncode = 0
            # another thread may be reading
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self.stdout.close()
            self.sock.close()

    terminate = kill


def direct(env=None, bufsize=-1):
    """a Direct, or None when `dcore connect` has to start the core, choose the socket or say what is wrong"""
    if sys.platform != "linux":
        return None
    path = socket_path(os.environ if env is None else env)
    if not path:
        return None
    sock = None
    try:
        if ours(path):
            sock = socket.socket(socket.AF_UNIX)
            sock.connect(path)
            peer = struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            if peer[1] == os.geteuid():
                return Direct(sock, bufsize)
    except (OSError, ValueError):
        pass
    if sock:
        sock.close()
    return None


def connect(binary, env=None, bufsize=-1, **options):
    """raises OSError when the binary cannot be run"""
    if is_dcore(binary, os.environ if env is None else env):
        found = direct(env, bufsize)
        if found:
            return found
    return subprocess.Popen([binary, "connect"], stdin=PIPE, stdout=PIPE, env=env, bufsize=bufsize, **options)
