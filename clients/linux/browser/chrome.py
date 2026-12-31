"""a chromium process driven over its debugging pipe, so no tcp port is opened"""
import fcntl
import json
import os
import re
import select
import shutil
import subprocess
import sys
import time

NAMES = {
    "chrome": ("google-chrome-stable", "google-chrome"), "chromium": ("chromium", "chromium-browser"),
    "brave": ("brave-browser", "brave"), "edge": ("microsoft-edge-stable", "microsoft-edge"),
    "helium": ("helium-browser", "helium"),
}
# macos has no command for these: the program is inside the app
APPS = {"chrome": "Google Chrome", "chromium": "Chromium", "brave": "Brave Browser", "edge": "Microsoft Edge", "helium": "Helium"}
APP_FOLDERS = ("/Applications", "~/Applications")


# dash, the sh of debian and ubuntu, takes one digit in 3<&10
MOVE = "import os, sys; r, w = int(sys.argv[1]), int(sys.argv[2]); os.dup2(r, 3); os.dup2(w, 4); os.close(r); os.close(w); os.execv(sys.argv[3], sys.argv[3:])"


class Closed(Exception):
    pass


def places(browser):
    """the commands and files that can be this browser, a key of NAMES"""
    found = list(NAMES[browser])
    if sys.platform == "darwin":
        app = APPS[browser]
        found += [os.path.join(os.path.expanduser(folder), app + ".app", "Contents", "MacOS", app) for folder in APP_FOLDERS]
    return found


def installed(browser):
    return next(filter(None, map(shutil.which, places(browser))), None)


def find(browser="auto"):
    """the program to run: the environment's, else the asked one (a key of NAMES or a path), else the first installed"""
    for asked in (os.environ.get("DACTYL_BROWSER_CHROME"), os.environ.get("CHROME")):
        if asked:
            return shutil.which(asked)
    if browser == "auto":
        return next(filter(None, map(installed, NAMES)), None)
    return installed(browser) if browser in NAMES else shutil.which(browser)


def brand(binary):
    name = os.path.basename(binary)
    return next((b for b, names in NAMES.items() if name in names or name == APPS[b]), None)


def arguments(profile, width, height):
    return [
        "--headless=new", "--remote-debugging-pipe", f"--user-data-dir={profile}", f"--window-size={width},{height}",
        "--no-first-run", "--no-default-browser-check", "--disable-background-networking", "--disable-sync",
        "--disable-features=Translate,MediaRouter", "--hide-crash-restore-bubble", "--hide-scrollbars", "about:blank",
    ]


# chromium writes an event's session last
SESSION = re.compile(rb',"sessionId":"([0-9A-F]+)"}$')


class Chrome:
    def __init__(self, binary, profile, width, height):
        to_r, to_w = os.pipe()
        from_r, from_w = os.pipe()
        # chrome reads 3 and writes 4. numbers from 10 up cannot be 3 or 4 themselves
        r = fcntl.fcntl(to_r, fcntl.F_DUPFD, 10)
        w = fcntl.fcntl(from_w, fcntl.F_DUPFD, 10)
        try:
            self.proc = subprocess.Popen(
                [sys.executable, "-I", "-S", "-c", MOVE, str(r), str(w), binary, *arguments(profile, width, height)],
                pass_fds=(r, w), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                start_new_session=True)
        finally:
            for fd in (r, w, to_r, from_w):
                os.close(fd)
        self.out = to_w
        self.inp = from_r
        os.set_blocking(self.inp, False)
        os.set_blocking(self.proc.stderr.fileno(), False)
        self.errors = b""
        self.buf = b""
        self.last = 0
        self.then = {}
        # sessions whose events go on as they came, to a function given for each
        self.handed = {}

    def send(self, method, params=None, session=None, then=None):
        self.last += 1
        message = {"id": self.last, "method": method, "params": params or {}}
        if session:
            message["sessionId"] = session
        if then:
            self.then[self.last] = then
        try:
            os.write(self.out, json.dumps(message, separators=(",", ":")).encode() + b"\0")
        except OSError:
            raise Closed()
        return self.last

    def listen(self):
        """keeps the end of what chromium wrote to its errors, and keeps that pipe from filling"""
        try:
            while True:
                data = os.read(self.proc.stderr.fileno(), 1 << 16)
                if not data:
                    return
                self.errors = (self.errors + data)[-4096:]
        except (OSError, ValueError):
            pass

    def said(self, lines=6):
        """the last lines chromium wrote to its errors"""
        self.listen()
        kept = [line.strip() for line in self.errors.decode("utf-8", "replace").splitlines() if line.strip()]
        return kept[-lines:]

    def read(self):
        """the events that have arrived. answers go to the function given with their request"""
        self.listen()
        try:
            data = os.read(self.inp, 1 << 20)
        except BlockingIOError:
            return []
        except OSError:
            raise Closed()
        if not data:
            raise Closed()
        self.buf += data
        *whole, self.buf = self.buf.split(b"\0")
        events = []
        for raw in whole:
            if self.handed and raw.startswith(b'{"method"'):
                session = SESSION.search(raw, max(len(raw) - 80, 0))
                to = session and self.handed.get(session[1].decode())
                if to:
                    to(raw)
                    continue
            try:
                message = json.loads(raw)
            except ValueError:
                continue
            if "id" in message:
                then = self.then.pop(message["id"], None)
                if then:
                    then(message.get("result"), message.get("error"))
            elif "method" in message:
                events.append(message)
        return events

    def close(self):
        """asks chromium to leave, which is when it writes its newest cookies, and stops it when it does not"""
        try:
            self.send("Browser.close")
            end = time.monotonic() + 3
            while self.proc.poll() is None and time.monotonic() < end:
                # a chromium that cannot write its last pictures would not leave
                select.select([self.inp], [], [], 0.05)
                self.listen()
                try:
                    os.read(self.inp, 1 << 20)
                except OSError:
                    pass
        except (Closed, OSError, ValueError):
            pass
        for fd in (self.out, self.inp):
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            if self.proc.poll() is None:
                self.proc.terminate()
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        except OSError:
            pass
        self.listen()
        self.proc.stderr.close()
