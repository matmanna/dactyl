#!/usr/bin/env python3
"""runs dactyl-browser in a pseudo-terminal against a real chromium and pages served from this process
    real-test.py    exits 0 with "skipped" when no chromium is installed
nothing is read from or written to the user's own profile: state and runtime folders are scratch ones
"""
import base64
import fcntl
import http.server
import json
import os
import pty
import re
import select
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import termios
import threading
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import chrome  # noqa: E402

BROWSER = os.path.join(HERE, "dactyl-browser")
ROWS, COLS, CELL_W, CELL_H, GAP = 30, 100, 8, 18, 4
PAGES = {
    "/one": "<title>one</title><a href='/two' style='display:block;height:100vh'>next</a>",
    "/two": "<title>two</title><p>second</p>",
    "/three": "<title>three</title><input autofocus oninput='document.title = this.value'>",
    "/four": "<title>four</title><p>fourth</p>",
    "/ask": "<title>ask</title><script>onload = () => setTimeout(() => { document.title = confirm('sure?') ? 'yes' : 'no' }, 50)</script>",
    "/keys": "<title>keys</title><script>onkeydown = (e) => { document.title = (e.ctrlKey ? 'ctrl ' : '') + (e.shiftKey ? 'shift ' : '') + (e.key == ' ' ? 'Space' : e.key) }</script>",
    "/tools": "<title>tools</title><body style='margin:0;font:16px monospace'><div style='height:40px'>some words to choose</div>"
              "<button style='width:300px;height:100px' onclick=\"navigator.clipboard.writeText('from the page')\">copy</button>"
              "<script>document.onselectionchange = () => { document.title = 'chose ' + getSelection() }</script>",
    "/dark": "<title>dark</title><script>const q = matchMedia('(prefers-color-scheme: dark)'), say = () => { document.title = (q.matches ? 'dark' : 'light') + devicePixelRatio }; q.onchange = say; say()</script>",
    "/moving": "<title>moving</title><script>let n = 0; setInterval(() => { document.documentElement.style.background = n++ % 2 ? '#fff' : '#eee' }, 30)</script>",
    "/field": "<title>field</title><input autofocus>",
    "/where": "<title>where</title><body style='margin:0;height:4000px'><script>onclick = (e) => { document.title = 'at ' + Math.round(e.clientX) + ' ' + Math.round(e.clientY) }; "
              "let far = 0; onwheel = (e) => { far += e.deltaY; document.title = 'rolled ' + Math.round(far) }</script>",
    "/set": "<title>set</title>",
    "/who": "<title>none</title><script>document.title = document.cookie || 'none'</script>",
}


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGES.get(self.path)
        self.send_response(200 if body else 404)
        self.send_header("content-type", "text/html")
        if self.path == "/set":
            self.send_header("set-cookie", "who=main; Max-Age=8640000")
        self.end_headers()
        self.wfile.write((body or "missing").encode())

    def log_message(self, *args):
        pass


class Pane:
    """the terminal's side: answers what dactyl-browser asks and keeps what it drew"""

    def __init__(self, env, first, cell=(CELL_W, CELL_H)):
        self.cell = cell
        self.ground = "1717/1818/1b1b"
        self.shows = True
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.execve(sys.executable, [sys.executable, "-B", BROWSER, first], env)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))
        self.out = b""
        self.done = 0
        self.pictures = []
        self.part = b""
        self.title = None
        self.code = None

    def pump(self, wait=0.1):
        if select.select([self.fd], [], [], wait)[0]:
            try:
                self.out += os.read(self.fd, 1 << 20)
            except OSError:
                self.code = os.waitpid(self.pid, 0)[1]
                return
        while True:
            start = self.out.find(b"\x1b", self.done)
            if start < 0:
                self.done = len(self.out)
                return
            kind = self.out[start + 1:start + 2]
            if kind in (b"_", b"]"):
                end = self.out.find(b"\x1b\\", start + 2)
                if end < 0:
                    self.done = start
                    return
                body = self.out[start + 2:end]
                self.done = end + 2
                if kind == b"]" and body.startswith(b"2;"):
                    self.title = body[2:].decode()
                elif kind == b"]" and body.startswith(b"1") and body.endswith(b";?"):
                    os.write(self.fd, b"\x1b]%s;rgb:%s\x1b\\" % (body[:2], (self.ground if body[:2] == b"11" else "8080/8080/8080").encode()))
                elif kind == b"_" and body.startswith(b"G"):
                    self.picture(body[1:])
            elif kind == b"[":
                found = re.compile(rb"\x1b\[[?]?[0-9;]*[$]?[a-zA-Z~]").match(self.out, start)
                if not found:
                    self.done = start
                    return
                self.done = found.end()
                if found.group() == b"\x1b[16t":
                    os.write(self.fd, b"\x1b[6;%d;%dt" % (self.cell[1], self.cell[0]))
                elif found.group() == b"\x1b[?1016$p":
                    os.write(self.fd, b"\x1b[?1016;2$y")
            elif not kind:
                self.done = start
                return
            else:
                self.done = start + 2

    def picture(self, body):
        head, _, data = body.partition(b";")
        keys = dict(p.split(b"=") for p in head.split(b",") if b"=" in p)
        if keys.get(b"a") == b"q":
            if self.shows:
                os.write(self.fd, b"\x1b_Gi=%s;OK\x1b\\" % keys[b"i"])
            return
        if keys.get(b"a") == b"T":
            self.now = keys
        if keys.get(b"a") in (b"T", None):
            self.part += data
            if keys.get(b"m") != b"1":
                png = base64.b64decode(self.part)
                self.pictures.append({"png": png[:8] == b"\x89PNG\r\n\x1a\n", "width": int.from_bytes(png[16:20], "big"),
                                      "height": int.from_bytes(png[20:24], "big"), "cols": int(self.now[b"c"]), "rows": int(self.now[b"r"])})
                self.part = b""

    def until(self, what, test, seconds=20):
        end = time.time() + seconds
        while time.time() < end and self.code is None:
            self.pump()
            if test():
                print("ok  ", what)
                return
        shown = re.sub(rb"\x1b(_[^\x1b]*\x1b\\|\][^\x1b\x07]*(\x1b\\|\x07)|\[[?]?[0-9;]*[$]?[a-zA-Z~])", b"", self.out)
        print("the pane showed:", shown.decode("utf-8", "replace").strip()[-900:] or "nothing")
        sys.exit(f"FAIL {what}: title {self.title!r}, pictures {len(self.pictures)}, exit {self.code}")

    def run(self, env, *args):
        """dactyl-browser's exit status. the pane is read meanwhile, as a terminal would: a browser that cannot draw cannot answer"""
        child = subprocess.Popen([sys.executable, "-B", BROWSER, *args], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.time() + 20
        while child.poll() is None and time.time() < end:
            self.pump()
        if child.poll() is None:
            child.kill()
        return child.wait()

    def keys(self, data):
        os.write(self.fd, data)

    def press(self, col, row):
        self.keys(b"\x1b[<0;%d;%dM\x1b[<0;%d;%dm" % (col, row, col, row))


def main_browser(binary, folder, port):
    """a profile with a cookie for 127.0.0.1 and one for localhost, standing in for the person's main browser"""
    run = chrome.Chrome(binary, folder, 800, 600)
    loaded, end = 0, time.time() + 20
    run.send("Target.setDiscoverTargets", {"discover": True})
    for host in ("127.0.0.1", "localhost"):
        run.send("Target.createTarget", {"url": f"http://{host}:{port}/set"})
    while loaded < 2 and time.time() < end:
        loaded += sum(e["method"] == "Target.targetInfoChanged" and e["params"]["targetInfo"]["title"] == "set" for e in run.read())
        time.sleep(0.02)
    run.send("Browser.close")
    run.proc.wait(10)
    run.close()


def keeps_logins(env, port):
    """a cookie set just before the pane closes is there in the next pane"""
    for page, title in (("set", "set"), ("who", "who=main")):
        pane = Pane(env, f"127.0.0.1:{port}/{page}")
        try:
            pane.until(f"the next pane shows {title}", lambda: pane.title == title)
            pane.keys(b"\x11")
            pane.until("and leaves", lambda: pane.code is not None, 10)
        finally:
            if pane.code is None:
                os.kill(pane.pid, 15)
                os.waitpid(pane.pid, 0)


def looks_and_works(env, site):
    """a terminal with cells twice as large, that changes its theme and goes away"""
    cell = (CELL_W * 2, CELL_H * 2)
    pane = Pane(env, f"{site}/dark", cell)
    size = (COLS * cell[0], (ROWS - 1) * cell[1] - 2 * GAP)
    try:
        pane.until("a dark terminal's page is dark, with two pixels for one", lambda: pane.title == "dark2")
        pane.until("a still page has every pixel", lambda: pane.pictures and (pane.pictures[-1]["width"], pane.pictures[-1]["height"]) == size)
        pane.ground = "ffff/ffff/ffff"
        pane.until("and turns light with the terminal", lambda: pane.title == "light2")
        pane.keys(b"\x0c")
        pane.keys(f"{site}/moving\r".encode())
        pane.until("a page that moves is drawn with one pixel for one", lambda: pane.title == "moving" and pane.pictures[-1]["width"] == size[0] // 2)
        pane.keys(b"\x0c")
        pane.keys(f"{site}/field\r".encode())
        pane.until("a page with a caret is drawn sharp", lambda: pane.title == "field" and pane.pictures[-1]["width"] == size[0])
        for wait in (1.5, 3):
            pane.pictures.clear()
            end = time.time() + wait
            while time.time() < end:
                pane.pump()
        assert {p["width"] for p in pane.pictures} <= {size[0]}, pane.pictures
        print("ok   and stays sharp while the caret blinks")
        pane.keys(b"\x0c")
        pane.keys(f"{site}/moving\r".encode())
        pane.until("back to the page that moves", lambda: pane.title == "moving")
        pane.shows = False
        for wait in (3.5, 1):
            pane.pictures.clear()
            end = time.time() + wait
            while time.time() < end:
                pane.pump()
        assert not pane.pictures, len(pane.pictures)
        print("ok   with no window to show it no frames are drawn")
        pane.shows = True
        pane.until("and a window that comes back gets the page", lambda: pane.pictures)
        pane.keys(b"\x0c")
        pane.keys(f"{site}/keys\r".encode())
        pane.until("the next page", lambda: pane.title == "keys")
        pane.keys(b"\x1b[27;5;13~")
        pane.until("ctrl-enter reaches the page", lambda: pane.title == "ctrl Enter")
        pane.keys(b"\x1b[27;5;32~")
        pane.until("and ctrl-space", lambda: pane.title == "ctrl Space")
        pane.keys(b"\x0c")
        pane.keys(f"{site}/tools\r".encode())
        pane.until("a page with a button", lambda: pane.title == "tools")
        time.sleep(0.5)
        pane.keys(b"\x1b[<0;1;2M")
        for col in (4, 8, 12):
            pane.keys(b"\x1b[<32;%d;2M" % col)
            pane.pump(0.1)
        pane.keys(b"\x1b[<0;12;2m")
        pane.until("a drag chooses text", lambda: (pane.title or "").startswith("chose som"))
        pane.press(8, 5)
        pane.until("a page's copy button fills the clipboard", lambda: b"\x1b]52;c;" + base64.b64encode(b"from the page") in pane.out)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            closed = s.getsockname()[1]
        pane.keys(b"\x0c")
        pane.keys(f"localhost:{closed}/a\r".encode())
        pane.until("an address nothing listens at is said in words", lambda: f"Nothing is listening at localhost:{closed}.".encode() in pane.out)
        assert pane.title == f"localhost:{closed}", pane.title
        pane.keys(b"\x1b,")
        pane.until("and back leaves it", lambda: (pane.title or "").startswith(("tools", "chose")))
        pane.keys(b"\x17")
        pane.until("ctrl-w on the last tab leaves", lambda: pane.code is not None, 10)
    finally:
        if pane.code is None:
            os.kill(pane.pid, 15)
            os.waitpid(pane.pid, 0)


def between_sizes(env, site):
    """cells a little larger than usual, where chromium's frames are stretched: presses and the wheel still land where they point"""
    cell = (10, 25)
    scale = round(cell[1] / CELL_H, 2)
    pane = Pane(env, f"{site}/where", cell)
    try:
        pane.until("a page in a terminal with larger cells", lambda: pane.title == "where" and pane.pictures)
        col, row = 30, 11
        pane.press(col, row)
        pane.until("a press says where it landed", lambda: (pane.title or "").startswith("at "))
        x, y = map(int, pane.title.split()[1:])
        want = ((col - 0.5) * cell[0] / scale, ((row - 0.5) * cell[1] - cell[1] - round(GAP * cell[1] / CELL_H)) / scale)
        assert abs(x - want[0]) <= cell[0] and abs(y - want[1]) <= cell[1], (x, y, want)
        print("ok   and it is the place under the pointer")
        pane.keys(b"\x1b[<65;%d;%dM" % (col, row))
        pane.until("the wheel turns the page", lambda: (pane.title or "").startswith("rolled "))
        time.sleep(0.6)
        pane.pump(0.2)
        far = int(pane.title.split()[1])
        assert far == 40, far
        print("ok   by the same distance as in a terminal with usual cells")
    finally:
        if pane.code is None:
            os.kill(pane.pid, 15)
            os.waitpid(pane.pid, 0)


def with_main_browser(env, port):
    folder = env["HOME"] + "/main"
    main_browser(chrome.find(), folder, port)
    before = sorted((e.path, e.stat().st_mtime_ns) for e in os.scandir(folder + "/Default"))
    os.makedirs(env["XDG_CONFIG_HOME"] + "/dactyl")
    with open(env["XDG_CONFIG_HOME"] + "/dactyl/browser.json", "w") as f:
        json.dump({"profile": "primary", "primary_profile": folder, "sites": ["127.0.0.1"], "colour": 1}, f)
    pane = Pane(env, f"127.0.0.1:{port}/who")
    try:
        pane.until("a listed site has the main browser's cookie", lambda: pane.title == "who=main")
        pane.until("a key browser.json does not have is named", lambda: b'"colour" is not a setting' in pane.out)
        pane.keys(b"\r\x0c")
        pane.keys(f"localhost:{port}/who\r".encode())
        pane.until("a site that is not listed has none", lambda: pane.title == "none")
        pane.keys(b"\x11")
        pane.until("ctrl-q leaves", lambda: pane.code is not None, 10)
        assert before == sorted((e.path, e.stat().st_mtime_ns) for e in os.scandir(folder + "/Default"))
        kept = env["XDG_STATE_HOME"] + "/dactyl/browser/primary"
        assert os.stat(kept).st_mode & 0o777 == 0o700 and os.stat(kept + "/Default/Cookies").st_mode & 0o777 == 0o600
        assert not [n for n in os.listdir(env["XDG_RUNTIME_DIR"] + "/dactyl-browser") if n.startswith("cookies-")]
        print("ok   the main browser's folder is untouched, the copy is private")
    finally:
        if pane.code is None:
            os.kill(pane.pid, 15)
            os.waitpid(pane.pid, 0)


def main():
    if not chrome.find():
        print("skipped: no chromium is installed")
        return 0
    scratch = tempfile.mkdtemp(prefix="dactyl-browser-test-")
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f"127.0.0.1:{server.server_address[1]}"
    env = {"PATH": os.environ["PATH"], "HOME": scratch, "XDG_CONFIG_HOME": scratch + "/config", "XDG_STATE_HOME": scratch + "/state", "XDG_RUNTIME_DIR": scratch + "/run",
           "TERM": "xterm-256color", "LANG": "C.UTF-8"}
    for name in ("DACTYL_BROWSER_CHROME", "CHROME"):
        if os.environ.get(name):
            env[name] = os.environ[name]
    os.makedirs(env["XDG_RUNTIME_DIR"], mode=0o700)
    # without the session's bus a browser started here cannot reach the person's keyring
    os.environ.clear()
    os.environ.update(env)
    pane = Pane(env, f"{site}/one")
    try:
        pane.until("the first page is drawn", lambda: pane.title == "one" and pane.pictures)
        shot = pane.pictures[-1]
        assert shot["png"] and (shot["width"], shot["height"]) == (COLS * CELL_W, (ROWS - 1) * CELL_H - GAP), shot
        assert (shot["cols"], shot["rows"]) == (COLS, ROWS - 1), shot
        print("ok   the picture is a png of the pane's size, one row and a small gap below the top")
        pane.press(50, 15)
        pane.until("a press on the page follows its link", lambda: pane.title == "two")
        pane.keys(b"\x0c")
        pane.keys(f"{site}/three\r".encode())
        pane.until("an address typed after ctrl-l is opened", lambda: pane.title == "three")
        time.sleep(0.5)
        pane.keys(b"hey")
        pane.until("keys reach the page", lambda: pane.title == "hey")
        pane.keys(b"\x1b[1;3D")
        pane.until("alt-left goes back", lambda: pane.title == "two")
        pane.keys(b"\x1b.")
        pane.until("alt-period goes forward", lambda: pane.title in ("three", "hey"))
        pane.keys(b"\x1b,")
        pane.until("alt-comma goes back", lambda: pane.title == "two")
        took = pane.run(env, "open", f"http://{site}/four")
        assert took == 0, took
        pane.until("open hands an address to the running browser, in a new tab", lambda: pane.title == "four")
        pane.until("with two tabs the page is one row shorter", lambda: pane.pictures[-1]["rows"] == ROWS - 2 and pane.pictures[-1]["height"] == (ROWS - 2) * CELL_H - GAP)
        pane.keys(b"\x1b[5;3~")
        pane.until("alt-pageup shows the tab before", lambda: pane.title == "two")
        pane.keys(b"\x1b[6;3~")
        pane.until("alt-pagedown the one after", lambda: pane.title == "four")
        other = pane.run(env, "open", "--to", "1", f"http://{site}/one")
        assert other == 3, other
        mine = pane.run(env, "open", "--to", str(pane.pid), f"http://{site}/four")
        assert mine == 0, mine
        print("ok   open --to reaches only the browser with that process id")
        pane.until("and that browser opens it", lambda: pane.pictures[-1]["rows"] == ROWS - 2 and pane.title == "four")
        pane.keys(b"\x17")
        pane.until("ctrl-w closes that tab", lambda: pane.title == "four" and pane.pictures[-1]["rows"] == ROWS - 2)
        refused = pane.run(env, "open", "chrome://settings")
        assert refused == 2, refused
        print("ok   open takes only web pages and files")
        pane.keys(b"\x17")
        pane.until("ctrl-w closes the tab", lambda: pane.title == "two" and pane.pictures[-1]["rows"] == ROWS - 1)
        pane.keys(b"\x0c")
        pane.keys(f"{site}/ask\r".encode())
        pane.until("a page's question waits", lambda: pane.title == "ask" and b"sure?" in pane.out)
        pane.keys(b"\x1b")
        pane.until("esc answers no", lambda: pane.title == "no")
        pane.keys(b"\x11")
        pane.until("ctrl-q leaves", lambda: pane.code is not None, 10)
        assert pane.code == 0, pane.code
        assert pane.out.rstrip().endswith(b"\x1b[?1049l"), pane.out[-40:]
        assert not [n for n in os.listdir(env["XDG_RUNTIME_DIR"] + "/dactyl-browser") if n.endswith(".sock")]
        print("ok   the terminal is put back and the socket is gone")
        looks_and_works(env, site)
        between_sizes(env, site)
        keeps_logins(env, server.server_address[1])
        with_main_browser(env, server.server_address[1])
    finally:
        if pane.code is None:
            os.kill(pane.pid, 15)
            os.waitpid(pane.pid, 0)
        server.shutdown()
        shutil.rmtree(scratch, ignore_errors=True)
    print("passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
