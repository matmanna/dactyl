"""what linux and macos do differently: the folder for sockets, who is at the other end of one, and the program that opens a link"""
import os
import re
import struct
import sys

MAC = sys.platform == "darwin"


def state_home(env):
    return env.get("XDG_STATE_HOME") or os.path.join(env.get("HOME") or os.path.expanduser("~"), ".local", "state")


def given_runtime(env):
    """the session's own runtime folder, or None. macos has none, and some ssh logins on linux have none"""
    run = env.get("XDG_RUNTIME_DIR")
    if run:
        return run
    run = "/run/user/%d" % os.getuid()
    return run if os.path.isdir(run) else None


def runtime_dir(env=None):
    """the folder for sockets and short-lived files. $TMPDIR is too long for a socket path on macos, so the fallback is beside the state"""
    env = os.environ if env is None else env
    run = given_runtime(env)
    if run:
        return run
    run = os.path.join(state_home(env), "dactyl", "run")
    os.makedirs(run, mode=0o700, exist_ok=True)
    st = os.lstat(run)
    if os.path.islink(run) or st.st_uid != os.getuid():
        raise PermissionError(1, "not a folder of yours", run)
    if st.st_mode & 0o077:
        os.chmod(run, 0o700)
    return run


def session_name(env):
    """DC_SESSION as dactyl-core's paths.rs takes it. raises ValueError for one that it refuses"""
    raw = env.get("DC_SESSION") or ""
    name = raw.strip() or "default"
    if name in (".", "..") or re.search(r"[\x00-\x1f\x7f-\x9f/\\:*?\"<>|]", name) or re.search(r"[\x1c-\x1f]", raw):
        raise ValueError("DC_SESSION %r can't be a folder name: use letters, digits, - _ ." % name)
    return name


def core_socket(env=None):
    """where dactyl-core listens, as its paths.rs has it. raises ValueError for a session it refuses"""
    env = os.environ if env is None else env
    if env.get("DC_SOCKET"):
        return env["DC_SOCKET"]
    session = session_name(env)
    run = given_runtime(env)
    folder = os.path.join(run, "dactyl-core") if run else os.path.join(state_home(env), "dactyl-core", session)
    return os.path.join(folder, session + ".sock")


def peer(sock):
    """(pid, uid, gid) of the process at the other end of a unix socket"""
    import socket
    if not MAC:
        return struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    # SOL_LOCAL, then LOCAL_PEERCRED with a struct xucred and LOCAL_PEERPID
    version, uid, _, gid = struct.unpack_from("=2Ih2xI", sock.getsockopt(0, 1, 76))
    if version:
        raise OSError("the other end of the socket cannot be told")
    return struct.unpack("i", sock.getsockopt(0, 2, 4))[0], uid, gid


def opener():
    """the program that opens a link or a file as the desktop would"""
    return "open" if MAC else "xdg-open"
