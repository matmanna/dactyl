#!/usr/bin/env python3
"""how fast the browser pane starts, answers input and draws, and what it costs to keep open

runs clients/linux/browser/dactyl-browser in a pseudo-terminal against a real chromium and pages served from this
process. the script stands in for the window: it answers what the browser asks and reads every picture, but does not
decode or draw one. stdlib only, linux only. see bench/README.md
"""
import argparse
import fcntl
import http.server
import os
import pty
import select
import shutil
import statistics
import struct
import sys
import tempfile
import termios
import threading
import time

import record

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.join(ROOT, "clients", "linux", "browser")
BROWSER = os.path.join(HOME, "dactyl-browser")
sys.path.insert(0, HOME)
import chrome  # noqa: E402

FLIP = "<script>let n = 0; addEventListener('%s', () => { document.body.style.background = ++n %% 2 ? '#204080' : '#ffffff' })</script>"
PAGES = {
    "/still": "<title>still</title><h1>still</h1><p>nothing on this page changes</p>",
    "/key": "<title>key</title><body>" + FLIP % "keydown",
    "/press": "<title>press</title><body>" + FLIP % "mousedown",
    # a box that crosses the page, and text, so a frame is not one flat colour
    "/moving": """<title>moving</title><body style="margin:0;overflow:hidden;font:16px sans-serif">
<div id=b style="position:absolute;width:160px;height:160px;background:#d9643a"></div>
<p style="padding:24px;columns:3">%s</p>
<script>const b = document.getElementById('b'); let t = 0;
const step = () => { t += 1; b.style.left = (t * 7 %% innerWidth) + 'px'; b.style.top = (t * 3 %% innerHeight) + 'px'; requestAnimationFrame(step) };
step()</script>""" % " ".join("the quick brown fox jumps over the lazy dog" for _ in range(60)),
}
SIZES = {"small": (30, 100), "large": (60, 200)}
CELL_W, CELL_H = 8, 18
PICTURE, END = b"\x1b_G", b"\x1b\\"


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGES.get(self.path)
        self.send_response(200 if body else 404)
        self.send_header("content-type", "text/html")
        self.end_headers()
        self.wfile.write((body or "missing").encode())

    def log_message(self, *args):
        pass


class Pane:
    """the terminal's side. pictures holds (when its last byte was read, its size in bytes) for each one"""

    def __init__(self, env, url, rows, cols):
        self.started = time.monotonic()
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.execve(sys.executable, [sys.executable, "-B", BROWSER, url], env)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        self.buf = b""
        self.pictures = []
        self.size = 0
        self.closed = False
        self.shows = True

    def pump(self, wait=0.05):
        if self.closed or not select.select([self.fd], [], [], wait)[0]:
            return
        try:
            data = os.read(self.fd, 1 << 20)
        except OSError:
            data = b""
        if not data:
            self.closed = True
            return
        now = time.monotonic()
        self.buf += data
        while True:
            start = self.buf.find(PICTURE)
            text = self.buf if start < 0 else self.buf[:start]
            if b"\x1b[16t" in text:
                os.write(self.fd, b"\x1b[6;%d;%dt" % (CELL_H, CELL_W))
            if b"\x1b[?1016$p" in text:
                os.write(self.fd, b"\x1b[?1016;2$y")
            if start < 0:
                # the end of the text may be the start of a picture or of a question
                self.buf = self.buf[-12:] if not any(q in self.buf[-12:] for q in (b"\x1b[16t", b"\x1b[?1016$p")) else b""
                return
            end = self.buf.find(END, start)
            if end < 0:
                self.buf = self.buf[start:]
                return
            head, _, body = self.buf[start + 3:end].partition(b";")
            self.buf = self.buf[end + 2:]
            keys = dict(p.split(b"=", 1) for p in head.split(b",") if b"=" in p)
            if keys.get(b"a") == b"q":
                if self.shows:
                    os.write(self.fd, b"\x1b_Gi=%s;OK\x1b\\" % keys[b"i"])
            elif keys.get(b"a") in (b"T", None):
                self.size += len(body)
                if keys.get(b"m") != b"1":
                    self.pictures.append((now, self.size))
                    self.size = 0

    def wait_for(self, count, seconds=30):
        """when picture number count arrived, None if it did not"""
        end = time.monotonic() + seconds
        while len(self.pictures) < count and time.monotonic() < end and not self.closed:
            self.pump()
        return self.pictures[count - 1][0] if len(self.pictures) >= count else None

    def settle(self, quiet=0.4, seconds=10):
        """reads until no picture has arrived for a while"""
        end = time.monotonic() + seconds
        last = time.monotonic()
        seen = len(self.pictures)
        while time.monotonic() < end and time.monotonic() - last < quiet:
            self.pump()
            if len(self.pictures) != seen:
                seen, last = len(self.pictures), time.monotonic()

    def run_for(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end and not self.closed:
            self.pump()

    def family(self):
        """the browser, the chromium it started and every process below that"""
        parents = {}
        for name in os.listdir("/proc"):
            if name.isdigit():
                try:
                    with open(f"/proc/{name}/stat") as f:
                        parents[int(name)] = int(f.read().rsplit(")", 1)[1].split()[1])
                except (OSError, ValueError, IndexError):
                    pass
        found, grew = {self.pid}, True
        while grew:
            more = {pid for pid, parent in parents.items() if parent in found} - found
            found |= more
            grew = bool(more)
        return found

    def memory(self):
        """(proportional set size of the python part, of the chromium part), in MB"""
        mine = other = 0
        for pid in self.family():
            try:
                with open(f"/proc/{pid}/smaps_rollup") as f:
                    kb = next(int(line.split()[1]) for line in f if line.startswith("Pss:"))
            except (OSError, StopIteration):
                continue
            if pid == self.pid:
                mine += kb
            else:
                other += kb
        return mine / 1024, other / 1024

    def cpu(self):
        """seconds of processor time the family has used so far"""
        ticks = 0
        for pid in self.family():
            try:
                with open(f"/proc/{pid}/stat") as f:
                    fields = f.read().rsplit(")", 1)[1].split()
                ticks += int(fields[11]) + int(fields[12])
            except (OSError, ValueError, IndexError):
                pass
        return ticks / os.sysconf("SC_CLK_TCK")

    def keys(self, data):
        os.write(self.fd, data)

    def close(self):
        if not self.closed:
            try:
                os.write(self.fd, b"\x11")
            except OSError:
                pass
        end = time.monotonic() + 10
        while time.monotonic() < end:
            self.pump(0.05)
            done, _ = os.waitpid(self.pid, os.WNOHANG)
            if done:
                break
        else:
            os.kill(self.pid, 15)
            os.waitpid(self.pid, 0)
        os.close(self.fd)


def percentile(samples, share):
    ordered = sorted(samples)
    return ordered[min(int(len(ordered) * share), len(ordered) - 1)]


def answers(pane, send, times, warmup):
    """ms from an input being written until the picture it caused has been read"""
    samples = []
    for i in range(times + warmup):
        pane.settle(quiet=0.15, seconds=3)
        # not in step with the browser's frames
        pane.run_for(0.02 + (i % 7) * 0.006)
        seen = len(pane.pictures)
        sent = time.monotonic()
        pane.keys(send)
        got = pane.wait_for(seen + 1, 5)
        if got is None:
            sys.exit("no picture followed an input")
        if i >= warmup:
            samples.append((got - sent) * 1000)
    return samples


def watched(pane, seconds, keep=None):
    """pictures, bytes and processor time over some seconds. keep is written every second"""
    seen, used, began = len(pane.pictures), pane.cpu(), time.monotonic()
    while (left := began + seconds - time.monotonic()) > 0 and not pane.closed:
        if keep:
            pane.keys(keep)
        pane.run_for(min(left, 1))
    took = time.monotonic() - began
    drawn = pane.pictures[seen:]
    return {"pictures_per_s": len(drawn) / took, "mb_per_s": sum(size for _, size in drawn) / took / 1e6,
            "picture_bytes": statistics.median(size for _, size in drawn) if drawn else 0, "cpu_percent": (pane.cpu() - used) / took * 100}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--starts", type=int, default=5, help="starts timed for the first picture, with a new and with a used profile")
    ap.add_argument("--times", type=int, default=100, help="measured keys and presses")
    ap.add_argument("--warmup", type=int, default=10)
    ap.add_argument("--seconds", type=float, default=8, help="how long the moving page and the still page are watched")
    ap.add_argument("--out", help="json path (default: bench/results/<time>-browser-<mode>.json)")
    args = ap.parse_args()
    binary = chrome.find()
    if not binary:
        sys.exit("no chromium is installed")

    base = os.path.join(os.path.expanduser("~"), ".cache")
    os.makedirs(base, exist_ok=True)
    folder = tempfile.mkdtemp(prefix="dbrowser-", dir=base)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f"127.0.0.1:{server.server_address[1]}"
    full = args.starts >= 5 and args.times >= 100 and args.seconds >= 8
    report = record.start("browser", "full" if full else "quick", {
        "starts": args.starts, "times": args.times, "warmup": args.warmup, "seconds": args.seconds,
        "cell": [CELL_W, CELL_H], "sizes": {name: [cols, rows] for name, (rows, cols) in SIZES.items()}})
    report["versions"] = {"browser": record.scripts(HOME), "chromium": record.binary(binary)}

    def env(name):
        home = os.path.join(folder, name)
        os.makedirs(os.path.join(home, "run"), mode=0o700, exist_ok=True)
        return {"PATH": os.environ["PATH"], "HOME": home, "XDG_STATE_HOME": home + "/state", "XDG_RUNTIME_DIR": home + "/run",
                "TERM": "xterm-256color", "LANG": "C.UTF-8", "DACTYL_BROWSER_CHROME": binary}

    result = {}
    try:
        new, used = [], []
        for n in range(args.starts):
            for into in (new, used):
                pane = Pane(env(f"start{n}"), f"{site}/still", *SIZES["small"])
                got = pane.wait_for(1)
                pane.close()
                if got is None:
                    sys.exit("the first picture did not arrive")
                into.append((got - pane.started) * 1000)
            print("start %d  new profile %5.0f ms  used profile %5.0f ms" % (n + 1, new[-1], used[-1]), file=sys.stderr)
        result["first_picture_ms"] = {"new_profile": statistics.median(new), "used_profile": statistics.median(used)}

        result["sizes"] = {}
        for name, (rows, cols) in SIZES.items():
            row = {"page_pixels": [cols * CELL_W, (rows - 1) * CELL_H]}
            # a press in the middle of the pane, and its release
            press = b"\x1b[<0;%d;%dM\x1b[<0;%d;%dm" % (cols // 2, rows // 2, cols // 2, rows // 2)
            for what, page, send in (("key", "/key", b"a"), ("press", "/press", press)):
                pane = Pane(env("work"), site + page, rows, cols)
                pane.wait_for(1)
                samples = answers(pane, send, args.times, args.warmup)
                sizes = [size for _, size in pane.pictures[-args.times:]]
                pane.close()
                row[what] = {"median_ms": statistics.median(samples), "p95_ms": percentile(samples, 0.95), "picture_bytes": statistics.median(sizes)}
                print("%-5s %-5s %6.1f ms  p95 %6.1f ms" % (name, what, row[what]["median_ms"], row[what]["p95_ms"]), file=sys.stderr)

            pane = Pane(env("work"), f"{site}/moving", rows, cols)
            pane.wait_for(1)
            pane.run_for(1.5)
            row["moving"] = watched(pane, args.seconds, b"\x1b[<35;%d;%dM" % (cols // 2, rows // 2))
            # longer than a page counts as in use after the pointer moved, and than its first seconds
            pane.run_for(12)
            row["moving_watched"] = watched(pane, args.seconds)
            pane.keys(b"\x1b[O")
            pane.run_for(2)
            row["moving_left"] = watched(pane, args.seconds)
            pane.shows = False
            # the page is hidden after some 13 s, and chromium has work of its own about a minute after it starts
            pane.run_for(30)
            row["moving_no_window"] = watched(pane, args.seconds)
            pane.close()
            for what in ("moving", "moving_watched", "moving_left", "moving_no_window"):
                print("%-5s %-16s %5.1f pictures/s  %5.1f MB/s  cpu %4.0f%%" % (name, what, row[what]["pictures_per_s"], row[what]["mb_per_s"],
                                                                              row[what]["cpu_percent"]), file=sys.stderr)

            pane = Pane(env("work"), f"{site}/still", rows, cols)
            pane.wait_for(1)
            pane.settle()
            pane.run_for(3)
            seen, used_cpu, began = len(pane.pictures), pane.cpu(), time.monotonic()
            pane.run_for(args.seconds)
            took = time.monotonic() - began
            mine, other = pane.memory()
            row["still"] = {"cpu_percent": (pane.cpu() - used_cpu) / took * 100, "pictures": len(pane.pictures) - seen,
                            "memory_mb": {"dactyl_browser": mine, "chromium": other}}
            pane.close()
            print("%-5s still  cpu %4.1f%%  memory %3.0f + %4.0f MB" % (name, row["still"]["cpu_percent"], mine, other), file=sys.stderr)
            result["sizes"][name] = row
    finally:
        server.shutdown()
        shutil.rmtree(folder, ignore_errors=True)

    print("| | %s |\n| --- | %s |" % (" | ".join("%dx%d page" % tuple(r["page_pixels"]) for r in result["sizes"].values()),
                                    " | ".join("---" for _ in result["sizes"])))
    line = lambda label, show: print("| %s | %s |" % (label, " | ".join(show(r) for r in result["sizes"].values())))  # noqa: E731
    line("key to picture, ms (median, p95)", lambda r: "%.0f, %.0f" % (r["key"]["median_ms"], r["key"]["p95_ms"]))
    line("press to picture, ms (median, p95)", lambda r: "%.0f, %.0f" % (r["press"]["median_ms"], r["press"]["p95_ms"]))
    for what, said in (("moving", "moving page under the pointer"), ("moving_watched", "moving page nobody touches"),
                       ("moving_left", "moving page, person in another pane"), ("moving_no_window", "moving page, no window")):
        line(said + ", pictures per second", lambda r: "%.0f" % r[what]["pictures_per_s"])
        line(said + ", MB per second to the terminal", lambda r: "%.1f" % r[what]["mb_per_s"])
        line(said + ", cpu (% of one core)", lambda r: "%.0f" % r[what]["cpu_percent"])
    line("still page, cpu (% of one core)", lambda r: "%.1f" % r["still"]["cpu_percent"])
    line("still page, memory of dactyl-browser, MB", lambda r: "%.0f" % r["still"]["memory_mb"]["dactyl_browser"])
    line("still page, memory of chromium, MB", lambda r: "%.0f" % r["still"]["memory_mb"]["chromium"])
    print("\nfirst picture: %.0f ms with a new profile, %.0f ms with a used one" % (result["first_picture_ms"]["new_profile"],
                                                                                 result["first_picture_ms"]["used_profile"]))
    report.update(result)
    print("json: " + record.write(report, args.out))


if __name__ == "__main__":
    main()
