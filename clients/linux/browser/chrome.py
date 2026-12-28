"""a chromium process driven over its debugging pipe, so no tcp port is opened"""
import fcntl
import json
import os
import shutil
import subprocess

NAMES = ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser", "brave-browser", "microsoft-edge-stable")


class Closed(Exception):
    pass


def find():
    for asked in (os.environ.get("DACTYL_BROWSER_CHROME"), os.environ.get("CHROME")):
        if asked:
            return shutil.which(asked)
    for name in NAMES:
        found = shutil.which(name)
        if found:
            return found
    return None


def arguments(profile, width, height):
    return [
        "--headless=new", "--remote-debugging-pipe", f"--user-data-dir={profile}", f"--window-size={width},{height}",
        "--no-first-run", "--no-default-browser-check", "--disable-background-networking", "--disable-sync",
        "--disable-features=Translate,MediaRouter", "--hide-crash-restore-bubble", "about:blank",
    ]


class Chrome:
    def __init__(self, binary, profile, width, height):
        to_r, to_w = os.pipe()
        from_r, from_w = os.pipe()
        # chrome reads 3 and writes 4. numbers from 10 up cannot be the shell's own 3 or 4
        r = fcntl.fcntl(to_r, fcntl.F_DUPFD, 10)
        w = fcntl.fcntl(from_w, fcntl.F_DUPFD, 10)
        try:
            self.proc = subprocess.Popen(
                ["sh", "-c", f'exec "$@" 3<&{r} 4>&{w}', "sh", binary, *arguments(profile, width, height)],
                pass_fds=(r, w), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True)
        finally:
            for fd in (r, w, to_r, from_w):
                os.close(fd)
        self.out = to_w
        self.inp = from_r
        os.set_blocking(self.inp, False)
        self.buf = b""
        self.last = 0
        self.then = {}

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

    def read(self):
        """the events that have arrived. answers go to the function given with their request"""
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
        for fd in (self.out, self.inp):
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            self.proc.terminate()
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        except OSError:
            pass
