#!/usr/bin/env python3
"""a standard Windows user for one run on GitHub's own machine: dactyl-core brings programs back only for a user without
administrator rights, and GitHub's account has them. anywhere else this refuses. run by itself, it removes the user"""
import contextlib
import ctypes
import os
import pathlib
import secrets
import subprocess
import sys
import time
from ctypes import wintypes as w

NAME = "dactyl-resume"
NOT_FOUND, EXISTS, IS_MEMBER = 2221, 2224, 1378


class Info(ctypes.Structure):
    _fields_ = [("name", w.LPWSTR), ("password", w.LPWSTR), ("password_age", w.DWORD), ("privilege", w.DWORD),
                ("home", w.LPWSTR), ("comment", w.LPWSTR), ("flags", w.DWORD), ("script", w.LPWSTR)]


class Startup(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("reserved", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR),
                *((x, w.DWORD) for x in ("x", "y", "width", "height", "columns", "rows", "fill", "flags")),
                ("show", w.WORD), ("reserved2_size", w.WORD), ("reserved2", ctypes.c_void_p),
                ("stdin", w.HANDLE), ("stdout", w.HANDLE), ("stderr", w.HANDLE)]


class Started(ctypes.Structure):
    _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("process_id", w.DWORD), ("thread_id", w.DWORD)]


def only_on_github():
    if sys.platform != "win32" or os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise RuntimeError("a user is made and removed only on a Windows machine of GitHub's own")


def dll(name):
    return ctypes.WinDLL(name, use_last_error=True)


def ok(answer):
    if not answer:
        raise ctypes.WinError(ctypes.get_last_error())


def exists():
    info = ctypes.c_void_p()
    code = dll("netapi32").NetUserGetInfo(None, NAME, 0, ctypes.byref(info))
    if not code:
        dll("netapi32").NetApiBufferFree(info)
    return code != NOT_FOUND


def account_id():
    sid, domain = ctypes.create_string_buffer(68), ctypes.create_unicode_buffer(256)
    sid_size, domain_size, kind, text = w.DWORD(68), w.DWORD(256), w.DWORD(), w.LPWSTR()
    api = dll("advapi32")
    ok(api.LookupAccountNameW(None, f"{os.environ['COMPUTERNAME']}\\{NAME}", sid, ctypes.byref(sid_size), domain, ctypes.byref(domain_size), ctypes.byref(kind)))
    ok(api.ConvertSidToStringSidW(sid, ctypes.byref(text)))
    return text.value


def profile(sid):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList\{sid}") as key:
            return pathlib.Path(winreg.ExpandEnvironmentStrings(winreg.QueryValueEx(key, "ProfileImagePath")[0]))
    except FileNotFoundError:
        return None


def remove():
    """ends the user's programs, then deletes its profile and the user. gives what is left"""
    only_on_github()
    if not exists():
        return []
    sid = account_id()
    folder, end = profile(sid), time.monotonic() + 60
    while True:
        subprocess.run(["taskkill", "/F", "/FI", f"USERNAME eq {NAME}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        # windows lets go of the profile a moment after the last program of the user
        if profile(sid) is None or dll("userenv").DeleteProfileW(sid, None, None) or time.monotonic() > end:
            break
        time.sleep(1)
    code = dll("netapi32").NetUserDel(None, NAME)
    left = [f"the profile {folder}"] if profile(sid) or folder and folder.exists() else []
    return left + ([f"the user, error {code}"] if exists() else [])


class User:
    def __init__(self, password):
        self.password, self.sid, self.left = password, account_id(), ["everything"]

    def profile(self):
        return profile(self.sid)

    def run(self, command, folder, said, seconds):
        """runs a command as the user, with the environment of a new login and none of this one, and gives its exit code"""
        import msvcrt
        api, kernel, started = dll("advapi32"), dll("kernel32"), Started()
        # it takes no longer one. the password is an argument of the function and in no command line
        line = ctypes.create_unicode_buffer(subprocess.list2cmdline(map(str, command)), 1024)
        with open(os.devnull, "rb") as nothing, open(said, "wb") as out:
            handles = [msvcrt.get_osfhandle(f.fileno()) for f in (nothing, out)]
            for handle in handles:
                os.set_handle_inheritable(handle, True)
            # 0x100 is STARTF_USESTDHANDLES, 1 LOGON_WITH_PROFILE, 0x08000000 CREATE_NO_WINDOW
            startup = Startup(cb=ctypes.sizeof(Startup), flags=0x100, stdin=handles[0], stdout=handles[1], stderr=handles[1])
            ok(api.CreateProcessWithLogonW(NAME, ".", self.password, 1, None, line, 0x08000000, None, str(folder), ctypes.byref(startup), ctypes.byref(started)))
        process, code = w.HANDLE(started.process), w.DWORD()
        try:
            if kernel.WaitForSingleObject(process, seconds * 1000):
                return None
            ok(kernel.GetExitCodeProcess(process, ctypes.byref(code)))
            return code.value
        finally:
            kernel.CloseHandle(process)
            kernel.CloseHandle(w.HANDLE(started.thread))


@contextlib.contextmanager
def made():
    only_on_github()
    # windows asks for three kinds of characters
    password = secrets.token_urlsafe(32) + "aA1-"
    print(f"::add-mask::{password}", flush=True)
    net = dll("netapi32")
    # 1 is USER_PRIV_USER, 0x201 UF_SCRIPT and UF_NORMAL_ACCOUNT
    info = Info(name=NAME, password=password, privilege=1, comment="for one run of the windows job", flags=0x201)
    if code := net.NetUserAdd(None, 1, ctypes.byref(info), None):
        raise RuntimeError("there is a user of this name already" if code == EXISTS else f"the user cannot be made: error {code}")
    user = None
    try:
        # NetUserAdd leaves out the group that every standard user is in
        member = w.LPWSTR(NAME)
        if (code := net.NetLocalGroupAddMembers(None, "Users", 3, ctypes.byref(member), 1)) not in (0, IS_MEMBER):
            raise RuntimeError(f"the user cannot join Users: error {code}")
        user = User(password)
        yield user
    finally:
        left = remove()
        if user:
            user.left = left
        elif left:
            print("left behind:", *left, flush=True)


if __name__ == "__main__":
    try:
        left = remove()
    except RuntimeError as e:
        sys.exit(str(e))
    sys.exit(f"left behind: {', '.join(left)}" if left else 0)
