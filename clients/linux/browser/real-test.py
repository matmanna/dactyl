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
import zlib

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import chrome  # noqa: E402

BROWSER = os.path.join(HERE, "dactyl-browser")
ROWS, COLS, CELL_W, CELL_H, GAP = 30, 100, 8, 18, 4
# chromium's first start on a new ci machine reads it from a cold disk: 2 to 20 seconds
FIRST = 60
# chromium can tell a title before the page's script has run, so a page that gets keys or presses sets its own once it listens
PAGES = {
    "/one": "<a href='/two' style='display:block;height:100vh'>next</a><script>document.title = 'one'</script>",
    "/two": "<title>two</title><p>second</p>",
    "/three": "<input autofocus onfocus='document.title = \"three\"' oninput='document.title = this.value'>",
    "/four": "<title>four</title><p>fourth</p>",
    "/slow": "<title>slow</title>" + " " * 4096,
    "/ask": "<title>ask</title><script>onload = () => setTimeout(() => { document.title = confirm('sure?') ? 'yes' : 'no' }, 50)</script>",
    "/keys": "<script>onkeydown = (e) => { document.title = (e.ctrlKey ? 'ctrl ' : '') + (e.shiftKey ? 'shift ' : '') + (e.key == ' ' ? 'Space' : e.key) }; document.title = 'keys'</script>",
    "/tools": "<body style='margin:0;font:16px monospace'><div style='height:40px'>some words to choose</div>"
              "<button style='width:300px;height:100px' onclick=\"navigator.clipboard.writeText('from the page')\">copy</button>"
              "<script>document.onselectionchange = () => { document.title = 'chose ' + getSelection() }; document.title = 'tools'</script>",
    "/dark": "<title>dark</title><script>const q = matchMedia('(prefers-color-scheme: dark)'), say = () => { document.title = (q.matches ? 'dark' : 'light') + devicePixelRatio }; q.onchange = say; say()</script>",
    "/moving": "<title>moving</title><script>let n = 0; setInterval(() => { document.documentElement.style.background = n++ % 2 ? '#fff' : '#eee' }, 30)</script>",
    "/box": "<title>box</title><body style='margin:0;overflow:hidden'><div id=b style='position:absolute;width:160px;height:160px;background:#d9643a'></div>"
            "<script>let t = 0, on = true; const step = () => { if (on) b.style.left = (++t * 7 % innerWidth) + 'px'; "
            "document.title = (on ? 'box ' : 'rest ') + (t / 20 | 0); requestAnimationFrame(step) }; step(); "
            "document.onvisibilitychange = () => { if (document.hidden) document.title = 'hidden' }; onkeydown = () => { on = !on }; "
            "const beat = () => fetch('/beat').then(beat); beat()</script>",
    "/film": "<body style='margin:0'><canvas id=c width=300 height=200></canvas><video id=v width=300 height=200></video>"
             "<script>const x = c.getContext('2d'); let t = 0; const step = () => { x.fillStyle = `hsl(${t++ % 360} 70% 50%)`; x.fillRect(0, 0, 300, 200); if (t == 3) { document.title = 'film'; parent.postMessage('waits', '*') } requestAnimationFrame(step) }; step(); "
             "v.srcObject = c.captureStream(); onkeydown = onmousedown = () => { v.muted = !v.paused; v.play().then(() => { document.title = v.muted ? 'muted' : 'plays'; parent.postMessage(document.title, '*') }) }</script>",
    "/framed": "<title>framed</title><body style='margin:0'><iframe style='border:0;width:700px;height:400px'></iframe><script>onmessage = (e) => { document.title = 'inside ' + e.data }; "
               "document.querySelector('iframe').src = location.search ? '/film' : 'http://localhost:' + location.port + '/film'</script>",
    "/pick": "<title>pick</title><body style='margin:0;font:16px/20px sans-serif'><style>.w{color:red}</style><main><table><tr><td>one<td class=w>two</table>"
             "<button id=go style='position:absolute;left:0;top:100px;width:200px;height:60px'>Go <b>now</b></button></main><div style='height:3000px'></div><p>end</p>"
             "<i data-testid='anb' style='position:absolute;left:0;top:200px;width:100px;height:40px'>1</i>"
             "<i data-testid='a&#10;b' style='position:absolute;left:200px;top:200px;width:100px;height:40px'>2</i>"
             "<script>for (const k of ['mousedown', 'mouseup', 'click', 'pointerdown', 'keydown']) addEventListener(k, () => { document.title = 'got ' + k }, true);"
             "function Row() {} const go = document.getElementById('go'); go.__reactFiber$x = { _debugSource: { fileName: 'src/Go.tsx', lineNumber: 7 }, _debugOwner: { type: Row } }</script>",
    "/field": "<title>field</title><input autofocus>",
    "/where": "<body style='margin:0;height:4000px'><script>onclick = (e) => { document.title = 'at ' + Math.round(e.clientX) + ' ' + Math.round(e.clientY) }; "
              "let far = 0; onwheel = (e) => { far += e.deltaY; document.title = 'rolled ' + Math.round(far) }; document.title = 'where'</script>",
    "/hover": "<title>hover</title><body style='margin:0'><script>let n = 0, m = 0; onmousemove = () => { document.body.style.background = m++ % 2 ? '#fff' : '#eed' }; "
              "onmousedown = (e) => { document.title = 'at ' + (++n) + ' ' + Math.round(e.clientX) + ' ' + Math.round(e.clientY) }</script>" + "<p style='text-shadow:0 0 30px #999'>a row of text that takes time to draw</p>" * 200,
    "/set": "<title>set</title>",
    "/who": "<title>none</title><script>document.title = document.cookie || 'none'</script>",
}


served = []
panes = []


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        served.append(self.path)
        if self.path == "/beat":
            time.sleep(0.5)
        body = PAGES.get(self.path.partition("?")[0])
        self.send_response(200 if body else 404)
        self.send_header("content-type", "text/html")
        if self.path == "/set":
            self.send_header("set-cookie", "who=main; Max-Age=8640000")
        self.end_headers()
        self.wfile.write((body or "missing").encode())
        if self.path == "/slow":
            self.wfile.flush()
            time.sleep(3)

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
            os.execve(sys.executable, [sys.executable, "-B", BROWSER, *([first] if isinstance(first, str) else first)], env)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))
        self.out = b""
        self.done = 0
        self.pictures = []
        self.part = b""
        self.title = None
        self.code = None
        panes.append(self)

    def pump(self, wait=0.1):
        if select.select([self.fd], [], [], wait)[0]:
            try:
                data = os.read(self.fd, 1 << 20)
            except OSError:
                data = b""
            self.out += data
            if not data:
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
                png = self.last = base64.b64decode(self.part)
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

    def end(self):
        """stops the program. what it still writes is read, or it would wait for that and never leave"""
        if self.code is None:
            os.kill(self.pid, 15)
        while self.code is None:
            self.pump()
        if self in panes:
            panes.remove(self)

    def wait(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            self.pump(0.005)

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


def said(env, pid, request):
    """the browser's reply on its socket. its pane is read meanwhile: macos holds little of what is not read, and a browser that waits to draw cannot answer"""
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(10)
        s.connect(f"{env['XDG_RUNTIME_DIR']}/dactyl-browser/{pid}.sock")
        s.sendall(json.dumps(request).encode() + b"\n")
        end = time.time() + 10
        while time.time() < end and not select.select([s], [], [], 0)[0]:
            for pane in panes:
                if pane.pid == pid and pane.code is None:
                    pane.pump(0.02)
        return json.loads(s.makefile().readline())


def asks(env, pane, request, meanwhile=lambda: None):
    """the reply to a request that is answered later, with the pane read until it comes"""
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(f"{env['XDG_RUNTIME_DIR']}/dactyl-browser/{pane.pid}.sock")
        s.sendall(json.dumps(request).encode() + b"\n")
        end = time.time() + 1
        while time.time() < end:
            pane.pump()
        meanwhile()
        end = time.time() + 15
        while time.time() < end and not select.select([s], [], [], 0)[0]:
            pane.pump(0.02)
        s.settimeout(1)
        return json.loads(s.makefile().readline())


def rows_of(png):
    """the rows of a png with 8 bits a channel, and its bytes for a pixel"""
    at, data = 8, b""
    while at < len(png):
        size, kind = struct.unpack_from(">I4s", png, at)
        if kind == b"IHDR":
            width, _, _, colors = struct.unpack_from(">IIBB", png, at + 8)
        elif kind == b"IDAT":
            data += png[at + 8:at + 8 + size]
        at += size + 12
    step = {2: 3, 6: 4}[colors]
    data, line = zlib.decompress(data), width * step
    rows, above = [], bytes(line)
    for start in range(0, len(data), line + 1):
        how, row = data[start], bytearray(data[start + 1:start + 1 + line])
        for i in range(line) if how else ():
            left, up, corner = row[i - step] if i >= step else 0, above[i], above[i - step] if i >= step else 0
            if how == 1:
                add = left
            elif how == 2:
                add = up
            elif how == 3:
                add = (left + up) // 2
            else:
                guess = left + up - corner
                add = min((left, up, corner), key=lambda v: abs(guess - v))
            row[i] = (row[i] + add) & 255
        rows.append(bytes(row))
        above = row
    return rows, step


def coloured(png):
    rows, step = rows_of(png)
    pixel = rows[100][100 * step:100 * step + 3]
    return max(pixel) - min(pixel) > 60


def apart(one, two):
    """(how far the channels of two pictures are apart at most, how many pixels differ, the first and last of their rows),
    or with pictures of two sizes: the width, height and bytes for a pixel of each"""
    if one == two:
        return 0, 0, None
    (a, step), (b, other) = rows_of(one), rows_of(two)
    sizes = (len(a[0]) // step, len(a), step), (len(b[0]) // other, len(b), other)
    if sizes[0] != sizes[1]:
        return 255, sizes[0][0] * sizes[0][1], sizes
    most, count, where = 0, 0, []
    for n, (x, y) in enumerate(zip(a, b)):
        if x != y:
            far = [abs(p - q) for p, q in zip(x, y)]
            most, where = max(most, *far), where + [n]
            count += sum(any(far[i:i + step]) for i in range(0, len(far), step))
    return most, count, (where[0], where[-1])


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:], "big")


def page_tools(env, site):
    """picking and pictures, at one, one and a quarter and two pixels for a page pixel"""
    os.makedirs(env["XDG_CONFIG_HOME"] + "/dactyl/page-tools")
    for name, text in (("cells", "async (page) => [...document.querySelectorAll('td')].map((c) => c.textContent);"), ("broken", "(page) => { nope() }"),
                       ("peek", "(page) => [typeof Row, typeof globalThis.dactylTool]")):
        with open(env["XDG_CONFIG_HOME"] + f"/dactyl/page-tools/{name}.js", "w") as f:
            f.write(text)
    for width, height, scale in ((8, 18, 1), (10, 25, 1.39), (16, 36, 2)):
        pane = Pane(env, f"{site}/pick", (width, height))
        try:
            pane.until(f"a page at {scale}", lambda: pane.title == "pick" and pane.pictures)
            # the middle of a page pixel's place, in cells
            place = lambda x, y: (int(x * scale / width) + 1, int((y * scale + round(GAP * max(height / CELL_H, 1))) / height) + 2)
            end = time.time() + 2
            while time.time() < end:
                pane.pump()
            start, clean = time.time(), pane.last
            got = asks(env, pane, {"do": "pick"}, lambda: pane.press(*place(150, 130)))
            assert got["ok"] and (got["tag"], got["selector"], got["text"], got["box"]) == ("button", "#go", "Go now", {"x": 0, "y": 100, "width": 200, "height": 60}), got
            assert (got["component"], got["file"], got["url"]) == ("Row", "src/Go.tsx:7", f"http://{site}/pick"), got
            assert max(abs(a - b * scale) for a, b in zip(png_size(got["picture"]), (200, 60))) <= 1.5, (png_size(got["picture"]), scale)
            assert os.stat(got["picture"]).st_mode & 0o777 == 0o600
            still = [time.time(), pane.last]

            def settled():
                if pane.last is not still[1]:
                    still[:] = time.time(), pane.last
                return pane.last == clean or time.time() - still[0] > 2

            pane.until("the pane shows the page again", settled)
            far = apart(clean, pane.last)
            assert far[0] < 16, f"the outline is still in the pane: {far}"
            print(f"ok   the outline is gone from the pane {far}")
            got = asks(env, pane, {"do": "pick"}, lambda: pane.press(*place(45, 12)))
            assert got["selector"] == "td.w" and got["text"] == "two" and "component" not in got, got
            assert "Row" not in json.dumps(got) and "position:fixed" not in got["html"], got
            got = asks(env, pane, {"do": "pick"}, lambda: pane.press(*place(250, 220)))
            assert got["text"] == "2" and got["selector"] == 'i[data-testid="a\\a b"]', got
            got = asks(env, pane, {"do": "pick"}, lambda: pane.keys(b"\x1b"))
            assert got == {"ok": False, "why": "cancelled"}, got
            pane.pump(0.5)
            assert pane.title == "pick", pane.title
            print(f"ok   a pick gives the element and its picture, escape ends one, and the page sees no click or key ({time.time() - start:.1f} s)")
            shot = asks(env, pane, {"do": "screenshot", "keep": False})
            want = (COLS * width, (ROWS - 1) * height - round(GAP * max(height / CELL_H, 1)))
            assert max(abs(a - b) for a, b in zip(png_size(shot["path"]), want)) <= 2 and "/state/dactyl/browser/picked/" in shot["path"], (png_size(shot["path"]), want, shot)
            full = asks(env, pane, {"do": "screenshot", "full": True})
            assert png_size(full["path"])[1] > 3000 * scale and not full["cut"] and full["path"].startswith(env["HOME"] + "/Pictures/Dactyl/127.0.0.1-"), full
            print("ok   a screenshot has the visible page, or all of it")
            pane.pictures.clear()
            pane.keys(b"\x0c")
            pane.keys(f"{site}/two\r".encode())
            pane.until("and the next page has the pane's size", lambda: pane.title == "two" and pane.pictures and abs(pane.pictures[-1]["width"] - want[0]) <= 2)
            pane.keys(b"\x1b,")
            pane.until("and back", lambda: pane.title == "pick")
            if scale == 2:
                got = asks(env, pane, {"do": "tool", "name": "cells"})
                assert got == {"ok": True, "tool": "cells", "url": f"http://{site}/pick", "result": ["one", "two"]}, got
                assert asks(env, pane, {"do": "tool", "name": "peek"})["result"] == ["undefined", "object"]
                got = asks(env, pane, {"do": "tool", "name": "broken"})
                assert not got["ok"] and "nope is not defined" in got["why"], got
                assert said(env, pane.pid, {"do": "tool", "name": "../pick"}) == {"ok": False, "why": "there is no page tool ../pick"}
                print("ok   one's own tool gives its result, away from the page's own script, and says what is wrong with it")
                assert said(env, pane.pid, {"do": "pick", "send": True}) == {"ok": True}
                pane.until("the address row says how to leave", lambda: b"Click an element" in pane.out and b"esc: cancel" in pane.out)
                assert said(env, pane.pid, {"do": "pick"}) == {"ok": False, "why": "pick is already on"}
                pane.wait(1)
                pane.press(*place(150, 130))
                pane.until("with no agent the element is copied", lambda: re.search(rb"\x1b\]52;c;([A-Za-z0-9+/=]+)\x1b\\", pane.out)
                           and base64.b64decode(re.findall(rb"\x1b\]52;c;([A-Za-z0-9+/=]+)\x1b\\", pane.out)[-1]).startswith(b"<button> on http://"))
                pane.until("and it says so", lambda: b"No agent is beside this pane. The element is copied" in pane.out)
                got = asks(env, pane, {"do": "pick"}, lambda: pane.keys(b"\x0c\x1bC"))
                assert got["why"] == "cancelled", got
                gone = asks(env, pane, {"do": "pick"}, lambda: said(env, pane.pid, {"do": "reload"}))
                assert gone == {"ok": False, "why": "the page went away"}, gone
                pane.until("a page that goes ends a pick", lambda: pane.title == "pick")
                with socket.socket(socket.AF_UNIX) as s:
                    s.connect(f"{env['XDG_RUNTIME_DIR']}/dactyl-browser/{pane.pid}.sock")
                    s.sendall(b'{"do": "pick"}\n')
                    for _ in range(10):
                        pane.pump()
                for _ in range(10):
                    pane.pump()
                pane.press(*place(150, 130))
                pane.until("a command that stops waiting ends it too, and clicks go to the page again", lambda: (pane.title or "").startswith("got "))
        finally:
            pane.end()
    shutil.rmtree(env["XDG_CONFIG_HOME"])


def after_a_restart(env, site):
    """the tabs of before, first with no window"""
    pane = Pane(env, ["resume", "2", *(f"http://{site}/{page}" for page in ("one", "box", "four"))])
    pane.shows = False
    try:
        pane.until("the tab that was in front is there again", lambda: (pane.title or "").startswith("box") and b"four" not in pane.out)
        pane.wait(18)
        pane.pictures.clear()
        pane.wait(2)
        assert pane.title == "hidden" and not pane.pictures, (pane.title, len(pane.pictures))
        print("ok   and stops drawing while there is no window")
        pane.shows = True
        pane.until("then it does", lambda: pane.title.startswith("box") and pane.pictures and pane.pictures[-1]["rows"] == ROWS - 2, 5)
        pane.keys(b"\x1b[5;3~")
        pane.until("the tab before it", lambda: pane.title == "one")
        pane.keys(b"\x1b[5;3~")
        pane.until("and the last one", lambda: pane.title == "four")
        pane.keys(b"\x11")
        pane.until("ctrl-q leaves them", lambda: pane.code is not None, 10)
    finally:
        pane.end()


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
            pane.end()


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
        # the words are drawn before the title is set
        pane.until("and its title is the place", lambda: pane.title == f"localhost:{closed}", 5)
        pane.keys(b"\x1b,")
        pane.until("and back leaves it", lambda: (pane.title or "").startswith(("tools", "chose")))
        pane.keys(b"\x17")
        pane.until("ctrl-w on the last tab leaves", lambda: pane.code is not None, 10)
    finally:
        pane.end()


def left_alone(env, site, cell):
    """a page that keeps moving: many pictures while it is used, a few when it is not, and none of its own work with no window"""
    pane = Pane(env, f"{site}/box", cell)
    count = lambda seconds: (pane.pictures.clear(), pane.wait(seconds), len(pane.pictures))[2] / seconds  # noqa: E731
    try:
        pane.until("a page that keeps moving", lambda: (pane.title or "").startswith("box") and pane.pictures)
        pane.keys(b"\x1b[<35;50;12M")
        pane.wait(0.5)
        used = count(1)
        pane.keys(b"\x1b[O")
        pane.wait(1)
        left = count(3)
        assert 2 <= left <= 6 and used > 2 * left, (used, left)
        print(f"ok   {used:.0f} pictures a second under the pointer, {left:.1f} once the person is in another pane")
        pane.keys(b"\x1b[<65;50;12M")
        back = count(1)
        assert back > 2 * left, (back, left)
        print(f"ok   and {back:.0f} as soon as the wheel turns")
        pane.keys(b"k\x1b[O")
        pane.until("it comes to rest", lambda: pane.title.startswith("rest"))
        pane.wait(5)
        calm = count(2)
        assert calm == 0, calm
        print("ok   and then no more are drawn")
        pane.keys(b"k\x1b[O")
        pane.until("it moves again", lambda: pane.title.startswith("box"))
        pane.shows = False
        pane.wait(15)
        assert pane.title == "hidden", pane.title
        beats = served.count("/beat")
        pane.wait(3)
        assert pane.title == "hidden", pane.title
        assert served.count("/beat") - beats >= 2, served.count("/beat") - beats
        print("ok   with no window for a while the page draws nothing, and still hears from its server")
        shot = asks(env, pane, {"do": "screenshot", "keep": False})
        assert shot.get("ok") and png_size(shot["path"])[0] >= COLS * cell[0] - 2, shot
        print("ok   a screenshot can still be made")
        assert said(env, pane.pid, {"open": f"http://{site}/two"}) == {"ok": True}
        pane.until("and a page opened", lambda: pane.title == "two")
        pane.wait(12)
        pane.pictures.clear()
        pane.shows = True
        pane.until("a window that comes back gets that page", lambda: pane.pictures, 5)
        pane.keys(b"\x17")
        pane.until("and once it is closed the one before", lambda: len(pane.pictures) > 3 and pane.pictures[-1]["rows"] == ROWS - 1, 5)
        pane.until("and it moves on", lambda: pane.title.startswith("box"), 5)
        size = (pane.pictures[-1]["width"], pane.pictures[-1]["height"])
        assert size == (COLS * CELL_W, (ROWS - 1) * CELL_H - GAP), size
        print("ok   at the size it had")
    finally:
        pane.end()


def video_beside(env, site):
    """a video that is not muted keeps more pictures while the person is in another pane"""
    pane = Pane(env, f"{site}/film")
    try:
        pane.until("a page with a video", lambda: pane.title == "film" and pane.pictures)
        rates = {}
        for word in ("plays", "muted"):
            pane.keys(b"k\x1b[O")
            pane.until(f"the video is said to be: {word}", lambda: pane.title == word)
            pane.wait(2.5)
            pane.pictures.clear()
            pane.wait(3)
            rates[word] = len(pane.pictures) / 3
        assert 15 < rates["plays"] < 40 and rates["muted"] <= 6, rates
        print(f"ok   {rates['plays']:.0f} pictures a second, and {rates['muted']:.1f} once it is muted")
    finally:
        pane.end()


def video_in_a_frame(env, site):
    """the same for a video in a frame of this site and of another one"""
    for page, whose in (("framed?own", "the page's own"), ("framed", "another site's")):
        pane = Pane(env, f"{site}/{page}")
        try:
            pane.until(f"a page with a video in {whose} frame", lambda: pane.title == "inside waits" and pane.pictures)
            # a press goes to the frame once chromium has drawn it: its canvas is the only colour
            pane.until("and the frame is drawn", lambda: coloured(pane.last))
            rates = {}
            for word in ("plays", "muted"):
                pane.press(10, 8)
                pane.until(f"the video is said to be: {word}", lambda: pane.title == "inside " + word)
                pane.keys(b"\x1b[O")
                pane.wait(2.5)
                pane.pictures.clear()
                pane.wait(3)
                rates[word] = len(pane.pictures) / 3
            assert 15 < rates["plays"] < 40 and rates["muted"] <= 6, rates
            print(f"ok   {rates['plays']:.0f} pictures a second, and {rates['muted']:.1f} once it is muted")
        finally:
            pane.end()


def press_while_sharp(env, site):
    """a press at any moment after the pointer stopped, also while chromium makes the picture with every pixel"""
    cell = (CELL_W * 2, CELL_H * 2)
    pane = Pane(env, f"{site}/hover", cell)
    try:
        pane.until("a page that changes under the pointer", lambda: pane.title == "hover" and pane.pictures)
        pane.wait(2.5)
        count, wrong = 0, []
        for wait in [0.26 + 0.01 * n for n in range(20)]:
            col, row = 60 + count % 7, 20
            pane.keys(b"\x1b[<35;%d;%dM" % (col - 3, row))
            pane.wait(0.05)
            pane.keys(b"\x1b[<35;%d;%dM" % (col, row))
            pane.wait(wait)
            pane.press(col, row)
            count += 1
            end = time.time() + 10
            while time.time() < end and not (pane.title or "").startswith(f"at {count} "):
                pane.pump(0.005)
            assert pane.title.startswith(f"at {count} "), (wait, count, pane.title)
            x, y = map(int, pane.title.split()[2:])
            if abs(x - (col - 0.5) * CELL_W) > CELL_W or abs(y - ((row - 1.5) * CELL_H - GAP)) > CELL_H:
                wrong.append((round(wait, 2), x, y))
            pane.wait(0.8)
        assert not wrong, wrong
        print("ok   every press lands under the pointer while the page is made sharp")
    finally:
        pane.end()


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
        pane.end()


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
        pane.end()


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
    began = time.time()
    try:
        # a slow machine may be shown the page at chromium's own size for a moment first
        pane.until("the first page is drawn", lambda: pane.title == "one" and pane.pictures and pane.pictures[-1]["height"] == (ROWS - 1) * CELL_H - GAP, FIRST)
        print(f"     {time.time() - began:.1f} s after the start")
        shot = pane.pictures[-1]
        assert shot["png"] and (shot["width"], shot["height"]) == (COLS * CELL_W, (ROWS - 1) * CELL_H - GAP), shot
        assert (shot["cols"], shot["rows"]) == (COLS, ROWS - 1), shot
        print("ok   the picture is a png of the pane's size, one row and a small gap below the top")
        pane.press(50, 15)
        pane.until("a press on the page follows its link", lambda: pane.title == "two")
        pane.keys(b"\x0c")
        pane.keys(f"{site}/three\r".encode())
        pane.until("an address typed after ctrl-l is opened", lambda: pane.title == "three")
        pane.keys(b"hey")
        pane.until("keys reach the page", lambda: pane.title == "hey")
        pane.keys(b"\x0c\x03")
        pane.until("ctrl-c copies the whole address", lambda: b"\x1b]52;c;" + base64.b64encode(f"http://{site}/three".encode()) + b"\x1b\\" in pane.out)
        before = served.count("/four")
        pane.keys(f"\x1b[200~ {site}/four \n\x1b[201~".encode())
        pane.wait(0.5)
        assert served.count("/four") == before and pane.title == "hey", pane.title
        pane.keys(b"\x1b")
        pane.wait(0.3)
        print("ok   a pasted address waits for enter")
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
        before = served.count("/four")
        mine = pane.run(env, "open", "--to", str(pane.pid), f"http://{site}/four")
        assert mine == 0, mine
        print("ok   open --to reaches only the browser with that process id")
        pane.until("and that browser opens it", lambda: served.count("/four") > before and pane.title == "four")
        assert said(env, pane.pid, {"do": "address"}) == {"ok": True, "address": f"http://{site}/four"}
        before = served.count("/four")
        assert said(env, pane.pid, {"do": "reload"}) == {"ok": True}
        pane.until("the socket gives the address, and reload asks for the page again", lambda: served.count("/four") > before)
        assert said(env, pane.pid, {"do": "dance"}) == {"ok": False}
        pane.wait(0.5)
        drawn = len(pane.pictures)
        pane.keys(b"\x17")
        pane.until("ctrl-w closes that tab", lambda: len(pane.pictures) > drawn and pane.title == "four" and pane.pictures[-1]["rows"] == ROWS - 2)
        refused = pane.run(env, "open", "chrome://settings")
        assert refused == 2, refused
        print("ok   open takes only web pages and files")
        pane.keys(b"\x17")
        pane.until("ctrl-w closes the tab", lambda: pane.title == "two" and pane.pictures[-1]["rows"] == ROWS - 1)
        mark = len(pane.out)
        assert said(env, pane.pid, {"open": f"http://{site}/slow"}) == {"ok": True}
        placed = lambda name: re.search(rb"\x1b_G(?=[^;\x1b]*a=p)[^;\x1b]*i=%d\b" % name, pane.out[mark:])
        pane.until("a page handed over is loading from the start", lambda: placed(14), 2.5)
        mark = len(pane.out)
        pane.until("and stops when it is there", lambda: placed(13), 10)
        pane.keys(b"\x17")
        pane.until("ctrl-w closes it", lambda: pane.title == "two" and pane.pictures[-1]["rows"] == ROWS - 1)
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
        left_alone(env, site, (CELL_W, CELL_H))
        left_alone(env, site, (CELL_W * 2, CELL_H * 2))
        video_beside(env, site)
        video_in_a_frame(env, site)
        press_while_sharp(env, site)
        between_sizes(env, site)
        after_a_restart(env, site)
        page_tools(env, site)
        keeps_logins(env, server.server_address[1])
        with_main_browser(env, server.server_address[1])
    finally:
        pane.end()
        server.shutdown()
        shutil.rmtree(scratch, ignore_errors=True)
    print("passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
