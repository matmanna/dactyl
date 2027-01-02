#!/usr/bin/env python3
"""run: python3 -B clients/linux/browser/test.py
the parts of the browser that need no chromium: what the terminal sends, addresses, picture bytes"""
import hashlib
import os
import re
import shutil
import struct
import sys
import zlib

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import termio  # noqa: E402
from termio import ALT, CTRL, SHIFT  # noqa: E402

bad = 0


def check(name, got, want):
    global bad
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": {got!r}, wanted {want!r}"))
    bad += not ok


def events(*parts):
    reader, out = termio.Input(), []
    for part in parts:
        out += reader.feed(part)
    return out


check("text is one key per character", events("aé漢".encode()), [("key", "char", 0, "a"), ("key", "char", 0, "é"), ("key", "char", 0, "漢")])
check("a character split across reads waits for its end", events(b"\xe6\xbc", b"\xa2"), [("key", "char", 0, "漢")])
check("enter, tab and backspace have names", events(b"\r\t\x7f"), [("key", "enter", 0, ""), ("key", "tab", 0, ""), ("key", "backspace", 0, "")])
check("ctrl-l is the letter with ctrl", events(b"\x0c"), [("key", "char", CTRL, "l")])
check("alt-x is the letter with alt", events(b"\x1bx"), [("key", "char", ALT, "x")])
check("arrows", events(b"\x1b[A\x1bOB"), [("key", "up", 0, ""), ("key", "down", 0, "")])
check("alt-left carries its modifier", events(b"\x1b[1;3D"), [("key", "left", ALT, "")])
check("ctrl-pageup", events(b"\x1b[5;5~"), [("key", "pageup", CTRL, "")])
check("f5", events(b"\x1b[15~"), [("key", "f5", 0, "")])
check("shift-tab", events(b"\x1b[Z"), [("key", "tab", SHIFT, "")])
check("ctrl-enter", events(b"\x1b[27;5;13~"), [("key", "enter", CTRL, "")])
check("shift-enter", events(b"\x1b[27;2;13~"), [("key", "enter", SHIFT, "")])
check("a letter sent that way", events(b"\x1b[27;6;65~"), [("key", "char", CTRL | SHIFT, "A")])
check("a control code sent that way is dropped", events(b"\x1b[27;5;1~"), [])
check("ctrl-space and shift-space sent that way", events(b"\x1b[27;5;32~", b"\x1b[27;2;32~"), [("key", "char", CTRL, " "), ("key", "char", SHIFT, " ")])
check("a sequence split across reads waits", events(b"\x1b[1;", b"3D"), [("key", "left", ALT, "")])

reader = termio.Input()
check("a lone escape waits", (reader.feed(b"\x1b"), reader.pending()), ([], True))
check("and is the escape key once nothing follows", reader.flush(), [("key", "escape", 0, "")])

check("a press", events(b"\x1b[<0;12;7M"), [("mouse", "press", "left", 12, 7, 0)])
check("a release", events(b"\x1b[<0;12;7m"), [("mouse", "release", "left", 12, 7, 0)])
check("a right press with ctrl", events(b"\x1b[<18;3;4M"), [("mouse", "press", "right", 3, 4, CTRL)])
check("a drag", events(b"\x1b[<32;5;6M"), [("mouse", "move", "left", 5, 6, 0)])
check("a move with no button", events(b"\x1b[<35;5;6M"), [("mouse", "move", None, 5, 6, 0)])
check("the wheel", events(b"\x1b[<64;5;6M\x1b[<65;5;6M"), [("mouse", "wheel", (0, -1), 5, 6, 0), ("mouse", "wheel", (0, 1), 5, 6, 0)])
check("a button this does not know is dropped", events(b"\x1b[<128;5;6M"), [])

check("pasted text is one event", events(b"\x1b[200~two\nlines\x1b[201~x"), [("paste", "two\nlines"), ("key", "char", 0, "x")])
check("a paste split inside its end mark", events(b"\x1b[200~ab\x1b[20", b"1~"), [("paste", "ab")])
check("an escape inside a paste stays text", events(b"\x1b[200~a\x1b[Ab\x1b[201~"), [("paste", "a\x1b[Ab")])

check("the cell size", events(b"\x1b[6;18;8t"), [("cell", 18, 8)])
check("the area size", events(b"\x1b[4;684;1256t"), [("area", 684, 1256)])
check("a mode report", events(b"\x1b[?1016;2$y"), [("mode", 1016, 2)])
check("focus", events(b"\x1b[I\x1b[O"), [("focus", True), ("focus", False)])
check("a picture that was taken", events(b"\x1b_Gi=31;OK\x1b\\"), [("picture", 31, True)])
check("a picture that was not", events(b"\x1b_Gi=31;ENOENT:nothing\x1b\\"), [("picture", 31, False)])
check("the terminal's colours", events(b"\x1b]10;rgb:1b1b/1c1c/2020\x1b\\\x1b]11;rgb:ffff/ffff/ffff\x07a"),
      [("color", 10, (27, 28, 32)), ("color", 11, (255, 255, 255)), ("key", "char", 0, "a")])
check("another report is skipped", events(b"\x1b]52;c;aGk=\x1b\\a"), [("key", "char", 0, "a")])

for text, want in [
    ("example.com", "https://example.com"),
    ("example.com/a?b=c", "https://example.com/a?b=c"),
    ("localhost:3000", "http://localhost:3000"),
    ("127.0.0.1:8080/x", "http://127.0.0.1:8080/x"),
    ("[::1]:5173", "http://[::1]:5173"),
    ("app.localhost", "http://app.localhost"),
    ("myhost:8000/a", "https://myhost:8000/a"),
    ("http://example.com", "http://example.com"),
    ("/tmp/a.html", "file:///tmp/a.html"),
    ("about:blank", "about:blank"),
    ("javascript:alert(1)", None),
    ("two words", None),
    ("", None),
    ("a\x1b[2J", None),
]:
    check(f"typed {text!r}", termio.address(text), want)
for text, want in [("https://example.com", "https://example.com"), ("file:///tmp/a.html", "file:///tmp/a.html"),
                   ("localhost:3000", "http://localhost:3000"), ("chrome://settings", None), ("about:blank", None),
                   ("data:text/html,x", None), ("view-source:https://example.com", None)]:
    check(f"handed over {text!r}", termio.address(text, typed=False), want)

for url, width, want in [
    ("https://example.com/", 40, ("example.com", "")),
    ("http://localhost:3000/orders?id=4", 40, ("localhost:3000", "/orders?id=4")),
    ("http://localhost:3000/orders?id=4", 22, ("localhost:3000", "/orde...")),
    ("http://localhost:3000/orders?id=4", 16, ("localhost:3000", "")),
    ("https://good.example@other.example/a", 40, ("other.example", "/a")),
    ("https://good.example.other.example/", 16, ("...other.example", "")),
    ("file:///srv/pages/a.html", 40, ("", "/srv/pages/a.html")),
    ("file:///srv/pages/a.html", 10, ("", ".../a.html")),
]:
    check(f"{url} in {width} cells", termio.shown(url, width), want)

small = termio.picture(b"QUJD", 2, 80, 24)
check("a small picture is one piece", small, b"\x1b_Ga=T,f=100,q=2,C=1,i=2,p=1,c=80,r=24,m=0;QUJD\x1b\\")
big = termio.picture(b"A" * 9000, 1, 10, 5).split(b"\x1b\\")[:-1]
check("a large one is cut in pieces of 4096", [len(p.split(b";", 1)[1]) for p in big], [4096, 4096, 808])
check("only the last piece ends it", [p.split(b";", 1)[0].rsplit(b"m=", 1)[1] for p in big], [b"1", b"1", b"0"])
check("only the first piece says where it goes", [b"c=10" in p for p in big], [True, False, False])

check("the page starts some pixels down", b"r=24,Y=4,m=0" in termio.picture(b"QUJD", 2, 80, 24, 4), True)

check("a kept picture is shown nowhere", termio.keep(b"QUJD", 11), b"\x1b_Ga=t,f=100,q=2,i=11;QUJD\x1b\\")
check("and is put at the cursor, which stays", termio.put(11, 1, 2, 1), b"\x1b_Ga=p,q=2,C=1,i=11,p=1,c=2,r=1\x1b\\")

check("over the page, and only its left part", termio.put(60, 1, 5, 1, 2, 40), b"\x1b_Ga=p,q=2,C=1,i=60,p=1,c=5,r=1,z=2,w=40\x1b\\")

import base64  # noqa: E402
import draw  # noqa: E402
cover = draw.mask("back", 16, 18)
check("a button's mask has a value for every pixel", (len(cover), min(cover) == 0, 0.5 < max(cover) <= 1), (288, True, True))
check("the arrow's shaft is inked and its corner is not", (cover[9 * 16 + 8] > 0.5, cover[0]), (True, 0.0))
made = base64.b64decode(draw.icon(cover, 16, 18, (255, 255, 255), 0.85))
check("a button is a png of the size asked for", (made[:8], int.from_bytes(made[16:20], "big"), int.from_bytes(made[20:24], "big")), (b"\x89PNG\r\n\x1a\n", 16, 18))
check("every button has a shape and a letter", sorted(draw.SHAPES), ["back", "close", "devtools", "forward", "pick", "plus", "reload", "screenshot", "stop"])
check("a tint is between the two colours", draw.mix((0, 0, 0), (200, 100, 50), 0.1), (20, 10, 5))

wide, edges = draw.rim((8, 18), 40, 10, 4, 8, 1, (0, 0, 0), (90, 90, 90))
sizes = {at: struct.unpack(">II", base64.b64decode(data)[16:24]) for at, data in edges.items()}
check("the edges have the page's size", (wide, sizes[0, 0], sizes[0, 1], sizes[1, 0], sizes[2, 2], len(sizes)), (1, (8, 18), (304, 18), (8, 144), (8, 18), 8))
pixels = zlib.decompress(base64.b64decode(edges[0, 0])[41:-16])
check("a corner is the pane's colour outside and clear inside", (pixels[1:5], pixels[-4:]), (bytes((0, 0, 0, 255)), bytes((90, 90, 90, 0))))

import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402
loader = importlib.machinery.SourceFileLoader("pane", os.path.join(os.path.dirname(os.path.realpath(__file__)), "dactyl-browser"))
pane = importlib.util.module_from_spec(importlib.util.spec_from_loader("pane", loader))
loader.exec_module(pane)
check("the page's scale follows the cell", [pane.fitting(cell) for cell in (None, (7, 16), (8, 18), (10, 25), (16, 36), (24, 54))], [1, 1, 1, 1.39, 2, 2])
check("a move names the button that is down", [pane.holding(held) for held in (0, 1, 2, 4, 3)], ["none", "left", "right", "middle", "left"])
left, steps = 120, []
for _ in range(9):
    if not left:
        break
    steps.append(pane.eased(left))
    left -= steps[-1]
check("a notch is scrolled in smaller and smaller steps", (round(sum(steps), 6), steps == sorted(steps, reverse=True), 3 < len(steps) < 9), (120, True, True))
check("and the other way", pane.eased(-120), -48)

check("wide characters take two cells", termio.cells("a漢"), 3)
check("a title that fits is kept", termio.clip("hello", 5), "hello")
check("a long one is cut with dots", termio.clip("hello world", 8), "hello...")
check("a wide one is cut on a character", termio.clip("漢漢漢漢", 6), "漢...")
check("a title cannot move the cursor", termio.plain("a\x1b[2Jb\nc\x07"), "a[2Jb c")

import tempfile  # noqa: E402
import pagetools  # noqa: E402
found = {"tag": "td", "selector": "tr > td.w", "text": "Deposit due", "html": "<td class=\"w\">Deposit due</td>", "box": {"x": 1, "y": 2, "width": 90, "height": 40},
         "url": "http://localhost:5173/bookings", "component": "Row", "file": "src/Row.tsx"}
check("an agent is told what was picked", pagetools.told("pick", found).splitlines(),
      ["<td> on http://localhost:5173/bookings", "selector: tr > td.w", "react: Row in src/Row.tsx", "text: Deposit due", "size: 90 x 40", "html:", "<td class=\"w\">Deposit due</td>"])
check("and what one's own tool gave", pagetools.told("missing-alt", {"url": "http://a", "result": ["b.png"]}), 'Missing alt on http://a\n[\n  "b.png"\n]')
check("characters that do not show are left out", pagetools.readable({"a": ["x\x1b[2J\u200b\u202ey\n\U000e0041z", 1]}), {"a": ["x[2Jy\nz", 1]})
check("an address loses its password", pagetools.address("https://me:secret@a.dev:8/x?y#z"), "https://a.dev:8/x?y#z")
with tempfile.TemporaryDirectory() as d:
    os.environ["XDG_CONFIG_HOME"] = d
    os.environ.pop("XDG_PICTURES_DIR", None)
    check("no folder means no tools", pagetools.own(), {})
    os.makedirs(pagetools.folder())
    for name in ("links.js", "Bad.js", "notes.txt", "-x.js"):
        with open(os.path.join(pagetools.folder(), name), "w") as f:
            f.write("(page) => 1;\n")
    for name in pagetools.BUILT_IN:
        open(os.path.join(pagetools.folder(), name + ".js"), "w").close()
    check("a tool is a .js file with a plain name, and not a built-in one", list(pagetools.own()), ["links"])
    check("its last semicolon is taken off", pagetools.script("links"), "(page) => 1")
    with open(d + "/user-dirs.dirs", "w") as f:
        f.write('XDG_PICTURES_DIR="$HOME/Bilder"\n')
    check("pictures go where the desktop keeps them", pagetools.pictures(), os.path.expanduser("~/Bilder/Dactyl"))
    names = [os.path.basename(pagetools.saved(d + "/p", "http://me:x@LocalHost:5173/../a", b"x")) for _ in range(2)]
    check("named after the host and the time", [names[0][:15], names[0][-4:], "me" in names[0], names[0] != names[1]], ["localhost-5173-", ".png", False, True])
    check("for this user only", [os.stat(d + "/p").st_mode & 0o777, os.stat(d + "/p/" + names[0]).st_mode & 0o777], [0o700, 0o600])
    for _ in range(22):
        pagetools.saved(d + "/p", "http://b", b"x")
    pagetools.prune(d + "/p")
    check("the newest are kept", len(os.listdir(d + "/p")), pagetools.KEPT)

from types import SimpleNamespace  # noqa: E402
sent, waits = [], {}


def browser(**more):
    """a pane program with no chromium, that keeps what it would have sent"""
    made = object.__new__(pane.Browser)
    made.send = lambda method, params=None, tab=None, then=None: (sent.append(method), waits.update({method: then}))
    made.devtools = pane.devtools.Devtools(made)
    made.__dict__.update({"rate": 0, "using": 0.0, "looked": 0.0, "elsewhere": False, "owed": 0, "acked": 0.0, "due": 0.0, "one": False,
                          "moving": 0, "last": None, "hidden": False, "away": False, "shot": False, "tools": SimpleNamespace(busy=False, now=None), "agent": None, "secret": "_x", "bg": None, "cell": None, "rows": 24, "at": None, "redraw": False, "edit": None, "tabs": [], **more})
    return made


tab = pane.Tab("T1")
tab.first = "http://a.dev/"
browser().attached(tab, {"sessionId": "S"})
check("a page is asked for once chromium tells of pages", ("Page.navigate" in sent, tab.loading), (False, True))
waits["Page.enable"]({}, None)
check("and then it is", (sent[-1], tab.frame), ("Page.navigate", "T1"))
check("a reload before the page can be asked is refused", browser(tabs=[pane.Tab("T2")], at="T2").asked_to({"do": "reload"}, None), {"ok": False})


def low(rows, **more):
    """the program in a pane of that many rows"""
    made = browser(cell=(8, 18), write=lambda data: wrote.append(data), **more)
    kept, pane.fcntl.ioctl = pane.fcntl.ioctl, lambda *_: pane.struct.pack("HHHH", rows, 100, 0, 0)
    try:
        made.measure()
    finally:
        pane.fcntl.ioctl = kept
    return made


wrote, short = [], pane.Tab("T3")
short.session = "S"
check("the rows of a low pane are not rounded up", [low(1).rows, low(2).rows], [1, 2])
asked = []
made = low(3, tabs=[short], at="T3")
made.send = lambda method, params=None, tab=None, then=None: asked.append(params)
made.size(short)
check("a low page is as high as its rows, so the picture is not squashed", asked[0]["height"], made.page_size()[3])
wrote.clear()
low(1, picture=b"x", shown=0, repaint=True, tabs=[short], at="T3").paint()
check("a pane of one row is the toolbar alone, with no picture over it", [w for w in wrote if b"\x1b_G" in w], [])

import base64  # noqa: E402
import struct  # noqa: E402


def frame(width, height):
    data = base64.b64encode(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + struct.pack(">II", width, height) + bytes(9)).decode()
    return {"method": "Page.screencastFrame", "sessionId": "S", "params": {"data": data, "sessionId": 1}}


sized = pane.Tab("T4")
sized.session = "S"
slow = browser(tabs=[sized], at="T4", cell=(8, 18), scale=1.0, zoom=1.0, away=False, shot=False, asking=0.0, picture=None, early=None,
               known=[], moves=[], plain=None, sharp=False, busy=False, touched=0.0, ack=None, sizing=0.0, fitted=0.0, cast=0.0, framed=True, reasked=0,
               page_size=lambda: (100, 29, 800, 518))
slow.fit(sized)
slow.event(frame(800, 479))
kept = slow.picture
slow.late(slow.fitted + 0.1)
check("a first frame of another size is not drawn", (kept, slow.picture), (None, None))
slow.event(frame(800, 518))
check("the one of the right size is", (slow.picture, slow.early), (frame(800, 518)["params"]["data"].encode(), None))
slow.picture, given = None, slow.fitted
slow.event(frame(800, 479))
sent.clear()
slow.late(given + 0.6)
check("with no other it is drawn, and the size and a frame are asked for again", (slow.picture, "Emulation.setDeviceMetricsOverride" in sent, sent[-1], slow.fitted),
      (frame(800, 479)["params"]["data"].encode(), True, "Page.startScreencast", given))
slow.picture, sized.fits, slow.fitted = None, False, slow.fitted - 2
slow.event(frame(800, 479))
held, first = (slow.picture, bool(slow.early)), slow.early[2]
slow.event(frame(800, 479))
check("more of them do not put off when it is drawn after all", slow.early[2], first)
slow.event(frame(800, 518))
check("on a slow machine the first frame comes late, and is still kept back until one fits", (held, slow.picture, slow.early, sized.fits),
      ((None, True), frame(800, 518)["params"]["data"].encode(), None, True))
sent.clear()
slow.missed(slow.cast + 2)
drawn = list(sent)
slow.fit(sized)
sent.clear()
slow.missed(slow.cast + 0.5)
early = list(sent)
slow.missed(slow.cast + 2)
check("frames are asked for again when none came, also over an older picture", (drawn, early, sent[-1:], bool(slow.picture)), ([], [], ["Page.startScreencast"], True))
soon = len(sent)
slow.missed(slow.cast + 1.9)
check("with more time each time", len(sent), soon)
for _ in range(9):
    slow.missed(slow.cast + 40)
check("and not for ever", (sent.count("Page.startScreencast"), sent.count("Emulation.setDeviceMetricsOverride")), (pane.AGAIN, pane.AGAIN))
slow.reasked = 0
slow.event(frame(800, 479))
sent.clear()
slow.missed(slow.cast + 2)
check("a frame of another size does not end that", sent[-1:], ["Page.startScreencast"])
slow.event(frame(800, 518))
sent.clear()
slow.missed(slow.cast + 2)
check("nor once one came", sent, [])

def still(**more):
    return browser(tabs=[pane.Tab("T6")], at="T6", **more)


check("a page in use gets every picture, one that was used fewer, and one left alone the fewest",
      [still(using=110, looked=100).pace(now) for now in (105, 111, 219, 221)], [0, pane.WATCHED, pane.WATCHED, pane.LEFT])
check("with the person in another pane it is left alone at once", still(looked=100, elsewhere=True).pace(101), pane.LEFT)
films = still(looked=100, elsewhere=True)
films.filmed(films.tab, films.tab, True)
check("a video with sound goes on for longer, also beside another pane",
      [films.pace(now) for now in (400, 701)], [pane.WATCHED, pane.LEFT])
check("a page tool gets every picture", still(tools=SimpleNamespace(busy=True)).pace(9999), 0)
loads = still()
loads.tab.loading, loads.tab.began = True, 9990
check("and so does a page that loads, for a while", [loads.pace(now) for now in (9995, 10001)], [0, pane.LEFT])

asked = lambda: [m.partition(".")[2] for m in sent if "creencast" in m]  # noqa: E731
holds = still()
holds.tab.session = "S6"
holds.event({"method": "Target.attachedToTarget", "sessionId": "S6", "params": {"sessionId": "F1", "targetInfo": {"targetId": "I1"}}})
holds.event({"method": "Target.attachedToTarget", "sessionId": "F1", "params": {"sessionId": "F2", "targetInfo": {"targetId": "I2"}}})
holds.looked, inner = 100, holds.tab.inside["F2"]
holds.filmed(holds.tab, inner, True)
plays = holds.pace(400)
holds.event({"method": "Target.detachedFromTarget", "sessionId": "F1", "params": {"sessionId": "F2"}})
gone = holds.pace(400)
holds.filmed(holds.tab, inner, True)
check("a video in a frame of another site counts too, until the frame is gone", (plays, gone, holds.pace(400)), (pane.WATCHED, pane.LEFT, pane.LEFT))
clock = [1000.0]
real_time, pane.time = pane.time, SimpleNamespace(monotonic=lambda: clock[0])
animated = pane.Tab("T7")
animated.session = "S"
alone = browser(tabs=[animated], at="T7", cell=(8, 18), scale=1.0, zoom=1.0, asking=0.0, picture=None, early=None, known=[], moves=[], plain=None,
                sharp=False, busy=False, touched=0.0, ack=None, sizing=0.0, fitted=0.0, cast=0.0, framed=True, reasked=0, held=0, page_size=lambda: (100, 29, 800, 518))


def comes(n, wait=0.02):
    """a frame that looks like number n, a moment later, and the turn of the loop after it"""
    clock[0] += wait
    one = frame(800, 518)
    one["params"]["data"] += f"{n:04}"
    alone.event(one)
    alone.step(clock[0])
    alone.release(clock[0])


alone.fit(animated)
alone.using = clock[0] + 1
alone.step(clock[0])
sent.clear()
for n in range(5):
    comes(n)
check("while a page is used each picture is followed by the next", asked(), ["screencastFrameAck"] * 5)
alone.using, alone.looked = 0.0, clock[0]
alone.step(clock[0])
sent.clear()
comes(6)
held_back = asked()
alone.release(clock[0] + 1 / pane.WATCHED)
check("while it is watched the next one waits for its turn", (held_back, asked()), ([], ["screencastFrameAck"]))
alone.looked = 0.0
alone.step(clock[0])
sent.clear()
comes(7)
check("left alone, a page that keeps moving is drawn and its frames stop", (asked(), alone.due > clock[0]), (["stopScreencast"], True))
sent.clear()
comes(8)
check("one more that was on its way is not drawn", (asked(), alone.picture[-4:]), ([], b"0007"))
clock[0] += 1 / pane.LEFT
alone.step(clock[0])
comes(9)
check("then one is asked for at a time", (asked(), alone.picture[-4:]), (["startScreencast", "stopScreencast"], b"0009"))
sent.clear()
alone.touch(("key", "char", 0, "a"), clock[0])
check("a key turns them on again before it reaches the page", (asked(), alone.rate), (["startScreencast"], 0))
alone.using = alone.looked = 0.0
alone.step(clock[0])
for n in range(10, 14):
    comes(n)
clock[0] += 1 / pane.LEFT
alone.step(clock[0])
sent.clear()
last = alone.last
comes(13)
check("a page that came to rest keeps its frames on, for the next change", (asked(), alone.due, alone.last == last), (["screencastFrameAck"], 0.0, True))
clock[0] += 5
sent.clear()
comes(14)
check("and that change is drawn at once", (asked(), alone.picture[-4:]), (["screencastFrameAck"], b"0014"))
sent.clear()
alone.hide(True)
waits["Browser.getWindowForTarget"]({"windowId": 1}, None)
alone.hide(True)
check("a page no window shows is hidden once", sent, ["Browser.getWindowForTarget", "Browser.setWindowBounds"])
pane.time = real_time

ended = []
one = pane.Tab("T3")
one.session = "S"
last = browser(tabs=[one], at="T3", tab_rows=0, tools=SimpleNamespace(now=SimpleNamespace(tab=one), end=lambda why, quiet=False: ended.append(why)))
last.event({"method": "Target.targetDestroyed", "params": {"targetId": "T3"}})
check("a tool in the last tab is ended before the pane leaves", (ended, last.running), (["the page went away"], False))

wrote = []
clip = browser(write=wrote.append).clip
check("a text that is too long is not copied, and that is said", (clip("a"), clip("a" * 200000), len(wrote)), (True, False, 1))
told = []
hand = pagetools.Tools(SimpleNamespace(clip=lambda text: len(text) < 9, redraw=False), None)
hand.say = told.append
hand.keep("links", "0123456789", None, "No agent")
check("in the address row", told, ["No agent. The result is too long to copy"])

import time  # noqa: E402
LONG = "https://a.dev/boats/list?page=2&sort=name"


def row(url=LONG, cols=100):
    """a pane with one page, whose address row takes real keys and presses, and the texts it copied"""
    tab, copied = pane.Tab("T8"), []
    tab.url, tab.session = url, "S"
    made = browser(tabs=[tab], at="T8", fg=None, cols=cols, rows=30, cell=(8, 18), scale=1.0, zoom=1.0, pixels=False, held=0, over=None, hits=[], clicks=(0.0, None, -1, -1, 0), notes=[], touched=0.0,
                   pictures=None, rimmed=False, shown=0, tools=SimpleNamespace(busy=False, notice=None, now=None), ack=None, moves=[], hover=None, rolling=None, sharp=False, asking=0.0)
    made.write = lambda data: copied.append(base64.b64decode(data[7:-2]).decode()) if data.startswith(b"\x1b]52;c;") else None
    made.touch = lambda e, now: None
    return made, copied


def drawn(made):
    """the row as it is shown: where the address starts, its text with the selection in brackets, and the cursor's cell"""
    text, hits, _, cursor, _ = made.tool_row()
    made.hits = [(made.top - 1, a, b, what) for a, b, what in hits]
    left = next(a for a, _, what in hits if what == ("address",)) + 1
    field = text.replace("\x1b[7m", "[").replace("\x1b[27m", "]")
    return left, re.sub(r"\x1b[^m]*m", "", field)[left:].split("  ")[0], None if cursor is None else cursor - left


def types(made, *parts):
    for part in parts:
        drawn(made)
        made.typed(events(part))


def at_cell(made, cell, kind="M", button=0):
    return b"\x1b[<%d;%d;1%s" % (button, drawn(made)[0] + cell + 1, kind.encode())


def click(made, cell, times=1):
    for _ in range(times):
        types(made, at_cell(made, cell), at_cell(made, cell, "m"))


def drag(made, start, *cells, rest=True):
    if rest:
        made.clicks = (0.0, None, -1, -1, 0)
    types(made, at_cell(made, start))
    for cell in cells:
        types(made, at_cell(made, cell, button=32))
    types(made, at_cell(made, cells[-1], "m"))


CTRL_C, CTRL_L, CTRL_X = b"\x03", b"\x0c", b"\x18"
bar, copied = row()
types(bar, CTRL_L, CTRL_C)
check("ctrl-c copies the whole address and leaves it selected", (copied, drawn(bar)[1]), ([LONG], f"[{LONG}]"))
bar, copied = row()
types(bar, CTRL_L, b"\x1b[2;5~")
check("so does ctrl-insert", (copied, drawn(bar)[1]), ([LONG], f"[{LONG}]"))
bar, copied = row(cols=34)
types(bar, CTRL_L, CTRL_C)
check("also the part that does not fit in the row", (copied, len(drawn(bar)[1]) < len(LONG)), ([LONG], True))
bar, copied = row()
types(bar, CTRL_L, b"\x1b[H", CTRL_C, CTRL_X)
check("with nothing selected ctrl-c and ctrl-x do nothing", (copied, drawn(bar)[1:]), ([], (LONG, 0)))
types(bar, b"\x16")
check("ctrl-v, which brings no text, changes nothing", (copied, drawn(bar)[1]), ([], LONG))
bar, copied = row()
types(bar, CTRL_L, CTRL_X)
check("ctrl-x cuts", (copied, bar.edit.text, bar.edit.at), ([LONG], "", 0))
bar, copied = row("data:text/html," + "a" * 200000)
types(bar, CTRL_L, CTRL_X)
check("an address too long to copy is not cut", (copied, len(bar.edit.text)), ([], 200015))
began = time.perf_counter()
types(bar, b"\x1b[D", b"\x1b[F", b"\x1bb", b"\x1bf", b"\x17", b"\x15")
check("the keys take no time in a long one", (time.perf_counter() - began < 1, bar.edit.text), (True, ""))
bar, copied = row("http://a.dev/\x1b]0;x\x07\x9b1m")
types(bar, CTRL_L, CTRL_C)
check("no control characters are copied", copied, ["http://a.dev/]0;x1m"])

bar, copied = row()
types(bar, CTRL_L, b"\x1b[F", b"\x1b[1;2D" * 4)
check("shift-left selects from the end", drawn(bar)[1], LONG[:-4] + "[name]")
types(bar, b"\x1b[1;2C", CTRL_C)
check("and shift-right gives back, ctrl-c copies that part", (copied, drawn(bar)[1]), (["ame"], LONG[:-3] + "[ame]"))
types(bar, b"\x1b[D")
check("an arrow alone goes to the selection's end on its side", drawn(bar)[1:], (LONG, len(LONG) - 3))
types(bar, b"\x1b[1;2H")
check("shift-home selects to the start", drawn(bar)[1], f"[{LONG[:-3]}]ame")
types(bar, b"\x1b[C", b"\x1b[1;2F")
check("shift-end to the end", drawn(bar)[1], LONG[:-3] + "[ame]")
types(bar, b"\x1b[F", b"\x1b[1;6D", b"\x1b[1;6D")
check("ctrl-shift-left selects by word", drawn(bar)[1], LONG[:-9] + "[sort=name]")
types(bar, b"\x1b[H", b"\x1b[1;6C", b"\x1b[1;4C")
check("ctrl-shift-right too, and alt-shift-right", drawn(bar)[1], "[https://a].dev/boats/list?page=2&sort=name")
types(bar, b"\x1b[F", b"\x1bb")
word = drawn(bar)[2]
types(bar, b"\x1bb", b"\x1bf")
check("what the window sends for ctrl-left and ctrl-right moves by word", (word, drawn(bar)[1:]), (len(LONG) - 4, (LONG, len(LONG) - 5)))
types(bar, b"\x01", b"\x1b[D")
check("left after all was selected goes to the start", drawn(bar)[1:], (LONG, 0))
types(bar, b"\x1b[1;2C" * 5, b"ftp")
check("typing replaces what is selected", drawn(bar)[1], "ftp" + LONG[5:])
types(bar, b"\x1b[1;2D" * 3, b"\x7f")
check("backspace deletes it", drawn(bar)[1:], (LONG[5:], 0))

bar, copied = row()
click(bar, 9)
check("the first press selects all", drawn(bar)[1:], (f"[{LONG}]", None))
bar.clicks = (0.0, None, -1, -1, 0)
click(bar, 9)
check("the next one places the cursor", drawn(bar)[1:], (LONG, 9))
click(bar, 11, 2)
check("a double click selects a word", drawn(bar)[1], "https://a.[dev]/boats/list?page=2&sort=name")
click(bar, 11)
check("a third press all of it", drawn(bar)[1], f"[{LONG}]")
bar, copied = row()
click(bar, 7, 2)
check("a double click on a resting address takes the word that was under it", drawn(bar)[1], "https://a.dev/[boats]/list?page=2&sort=name")
bar, copied = row()
click(bar, 6, 2)
check("also from its first character", drawn(bar)[1], "https://a.dev/[boats]/list?page=2&sort=name")
bar, copied = row()
types(bar, CTRL_L)
drag(bar, 14, 15, 19)
types(bar, CTRL_C)
check("a drag selects, and ctrl-c copies it", (drawn(bar)[1], copied), ("https://a.dev/[boats]/list?page=2&sort=name", ["boats"]))
drag(bar, 19, 17, 14)
check("also to the left", (drawn(bar)[1], bar.edit.at), ("https://a.dev/[boats]/list?page=2&sort=name", 14))
drag(bar, 19, 25, 200)
check("and past the end of the row", drawn(bar)[1], LONG[:19] + f"[{LONG[19:]}]")
types(bar, at_cell(bar, 4), at_cell(bar, 30, button=35), at_cell(bar, 20, button=32))
check("a move with no button held ends a drag", drawn(bar)[1:], (LONG, 4))
bar, copied = row()
types(bar, at_cell(bar, 9), b"\x1b[<32;%d;9M" % (drawn(bar)[0] + 15), b"\x1b[<0;%d;9m" % (drawn(bar)[0] + 15))
check("a drag that leaves the row stays in the address, and the page hears nothing of it", (drawn(bar)[1], bar.held, bar.edit.pull), ("https://a.dev/boa[ts/li]st?page=2&sort=name", 0, None))
bar, copied = row(cols=34)
types(bar, CTRL_L)
drag(bar, 5, -1, -2, -3)
types(bar, CTRL_C)
check("a drag over the left end moves a long address", (LONG.find(copied[0]) < LONG.find(drawn(bar)[1].replace("[", "").replace("]", "")) + 1, len(copied[0])), (True, 8))

paste = lambda text: b"\x1b[200~" + text + b"\x1b[201~"  # noqa: E731
for name, text in (("a line break at its end", b"b.dev/x\r"), ("spaces around it", b"  b.dev/x \n"), ("several lines", b"b.dev\r\n  /x\n")):
    bar, copied = row()
    sent.clear()
    types(bar, CTRL_L, paste(text))
    check(f"a paste with {name} replaces the selection and opens nothing", (drawn(bar)[1:], sent), (("b.dev/x", 7), []))
types(bar, b"\r")
check("until enter", (bar.edit, bar.tab.url), (None, "https://b.dev/x"))
bar, copied = row()
types(bar, CTRL_L, paste(b"\n"))
check("a paste of nothing leaves the address", drawn(bar)[1], f"[{LONG}]")
bar.key("escape", 0, "")
check("escape leaves the row as it was", (bar.edit, bar.tab.url), (None, LONG))
check("where a resting address begins in the whole one",
      [url[termio.begins(url, 40):] for url in ("https://me@a.dev/b", "https://a.dev/b", "file:///home/b", "about:version", "https://a.dev/")],
      ["a.dev/b", "a.dev/b", "/home/b", "about:version", "a.dev/"])

for url, cols, start, cell, want in ((LONG, 100, 6, 11, "boats"), (LONG, 40, 2, 5, "dev"), ("https://me:word@a.dev/boats", 100, 6, 11, "boats"), ("file:///srv/boats", 100, 5, 10, "boats")):
    bar, copied = row(url, cols=cols)
    left, before, _ = drawn(bar)
    types(bar, at_cell(bar, start), at_cell(bar, cell, button=32))
    held = drawn(bar)[1].replace("[", "").replace("]", "")
    types(bar, at_cell(bar, cell, "m"), CTRL_C)
    check(f"a drag on a resting address takes what was under it ({url}, {cols} wide)", (before[start:cell], copied, held[:8]), (want, [want], before[:8]))
check("and the whole of it is in view after", drawn(bar)[1], "file:///srv/[boats]")
bar, copied = row(cols=40)
resting = drawn(bar)[1]
click(bar, 3, 2)
text = drawn(bar)[1]
check("a double click on a resting address longer than the row shows its word, where it was", (text.replace("[", "").replace("]", "")[:10], text[:7]), (resting[:10], "a.[dev]"))
types(bar, b"x")
check("and typing replaces that word", bar.edit.text, LONG.replace("dev", "x"))
bar, copied = row("https://a.dev/" + "0123456789" * 30, cols=40)
click(bar, 8, 2)
check("a word wider than the row shows its start", (drawn(bar)[1].startswith("a.dev/[0123456789"), len(bar.edit.chosen())), (True, 300))
bar, copied = row()
bar.pixels = True
left = drawn(bar)[0] * 8
press = lambda x, kind="M", button=0: b"\x1b[<%d;%d;5%s" % (button, left + x + 1, kind.encode())  # noqa: E731
types(bar, press(52), press(57, button=32), press(59, button=32), press(59, "m"))
check("a first click that moves by less than a cell still selects all", drawn(bar)[1], f"[{LONG}]")
bar, copied = row()
bar.pixels = True
types(bar, press(48), press(56, button=32), press(88, button=32), press(88, "m"))
check("with a whole cell it is a drag", bar.edit.chosen(), "boats")
bar, copied = row("https://a.dev/" + "0123456789" * 30, cols=40)
types(bar, CTRL_L, b"\x1b[H")
drag(bar, 2, 60, 61, 62)
check("a drag past the right end moves the address one character at a time", bar.edit.start, 3)

for name, key, want in (("ctrl-x", CTRL_X, ""), ("ctrl-u", b"\x15", ""), ("a letter", b"q", "q"), ("a paste", paste(b"b.dev"), "b.dev")):
    bar, copied = row()
    click(bar, 20, 2)
    types(bar, at_cell(bar, 20), key, at_cell(bar, 23, button=32), at_cell(bar, 23, "m"))
    check(f"{name} with the button held ends the drag", (bar.edit.text, bar.edit.at, bar.edit.chosen()), (want, len(want), ""))
bar, copied = row()
types(bar, CTRL_L)
types(bar, at_cell(bar, 14), at_cell(bar, 30, button=32), b"\x1b[D", at_cell(bar, 35, button=32))
check("so does an arrow", (bar.edit.at, bar.edit.chosen()), (14, ""))
bar, copied = row()
types(bar, CTRL_L, b"\x1b[D")
bar.tab.dialog = {"kind": "confirm", "message": "sure?"}
sent.clear()
bar.typed(events(paste(b"b.dev")))
check("a paste while a page asks something goes nowhere", (bar.edit.text, sent), (LONG, []))

import random  # noqa: E402
dice, wrong = random.Random(1), []
KEYS = [b"\x1b[D", b"\x1b[C", b"\x1b[1;2D", b"\x1b[1;2C", b"\x1b[1;6D", b"\x1b[1;6C", b"\x1b[H", b"\x1b[F", b"\x1b[1;2H", b"\x1b[1;2F", CTRL_X, CTRL_C,
        b"\x01", b"\x15", b"\x17", b"\x7f", b"\x1b[3~", b"q", "\u6f22".encode(), paste("b\u6f22/c\n".encode()), b"\x1bb", b"\x1bf"]
for n in range(150):
    bar, copied = row(dice.choice([LONG, "", "https://\u6f22\u5b57.dev/e\u0301x", "a"]), cols=dice.choice([5, 12, 34, 60, 100]))
    if dice.random() < 0.5:
        types(bar, CTRL_L)
    down = False
    for _ in range(25):
        cell = dice.choice([3, 3, dice.randint(-2, 50)])
        if dice.random() < 0.45:
            part = dice.choice(KEYS) if bar.edit else CTRL_L
        elif down and dice.random() < 0.7:
            part = at_cell(bar, cell, button=32)
        else:
            drawn(bar)
            wide = next(b - a - 2 for _, a, b, what in bar.hits if what == ("address",))
            part, down = at_cell(bar, cell if down else min(max(cell, 0), wide - 1), "m" if down else "M"), not down
        try:
            types(bar, part)
            drawn(bar)
            edit = bar.edit
            drawn(bar)
            if edit and not (0 <= edit.at <= len(edit.text) and 0 <= (edit.mark or 0) <= len(edit.text)):
                wrong.append((n, part, edit.at, edit.mark, len(edit.text)))
            if edit:
                wide = next(b - a - 2 for _, a, b, what in bar.hits if what == ("address",))
                before, picked, after, cursor = edit.view(wide)
                if termio.cells(before + picked + after) > wide or cursor >= wide and not picked:
                    wrong.append((n, part, "wide", cursor))
                chosen, double = edit.chosen(), part[-1:] == b"M" and bar.clicks[4] == 2
                if chosen and not picked or double and termio.cells(chosen) < wide and picked != chosen:
                    wrong.append((n, part, "out of view", picked, chosen))
        except Exception as e:
            wrong.append((n, part, repr(e)))
            break
check("any keys and presses, in any order, keep the cursor and the selection in the text", (len(wrong), wrong[:2]), (0, []))

wide = pagetools.Tools(SimpleNamespace(scale=2, shooting=lambda on: None), lambda: tempfile.gettempdir())
steps = wide.shoot(None, True, True)
next(steps)
ask = steps.send({"cssContentSize": {"width": 9000, "height": 100}})[1]
check("a wide page is cut", (ask["clip"]["width"], steps.gi_frame.f_locals["cut"]), (8192, True))

import subprocess  # noqa: E402
import time  # noqa: E402
os.environ["DC_TERMINAL_ID"] = "t1"
words, run = [], subprocess.run
pane.subprocess.run = lambda argv, **_: words.append(argv[-1])
state = pane.PageState()
state.on = True
state.say("loading")
state.say("ready")
time.sleep(0.6)
state.say("loading")
time.sleep(0.6)
pane.subprocess.run = run
check("a first load that ends at once does not turn the spinner", words, ["ready", "loading"])

went = []
quick = pane.Tab("T5")
quick.session = "S"
held = browser(tabs=[quick], at="T5", grabbing=1.0, shot=False, kept=[], ask_copy=0.0, chrome=SimpleNamespace(send=lambda method, *_: went.append(method)))
del held.send
held.send("Input.dispatchMouseEvent", {}, quick)
held.send("Input.dispatchKeyEvent", {}, quick)
held.send("Runtime.evaluate", {}, quick, held.copied)
held.send("Page.reload", {}, quick)
before = list(went)
held.grabbing = 0.0
held.let_go()
check("input waits while a picture is made, and keeps its order, with the copy that follows its keys", (before, went[1:], held.kept),
      (["Page.reload"], ["Input.dispatchMouseEvent", "Input.dispatchKeyEvent", "Runtime.evaluate"], []))

check("a terminal says its theme changed", termio.Input().feed(b"\x1b[?997;1n"), [("theme",)])

import json  # noqa: E402
import random  # noqa: E402
import socket  # noqa: E402
from urllib.parse import quote  # noqa: E402
import selectors  # noqa: E402
import devtools  # noqa: E402
import pagelog  # noqa: E402
sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../compat/rex-cli"))
import weblinks  # noqa: E402

asked_of = []


def recorded():
    """a log whose chromium only notes what it was asked"""
    asked_of.clear()
    log = pagelog.Log(SimpleNamespace(send=lambda *a, **k: None, chrome=SimpleNamespace(handed={}, send=lambda method, params, session, then=None: asked_of.append((method, then)))),
                      SimpleNamespace(target="T", frame="F", url="http://127.0.0.1:3000/"))
    log.attached({"sessionId": "S"}, None)
    log.begun(None, None)
    return log


def hears(log, method, **params):
    log.hear(json.dumps({"method": method, "params": params, "sessionId": "S"}).encode())


def answer(act, **asked):
    got = []
    act(asked, got.append)
    return got[0]


text = lambda value: {"type": "string", "value": value}
check("marks in a console message are filled in", pagelog.formatted([text("%s of %d, 100%% %cdone"), text("two"), {"type": "number", "value": 3, "description": "3"}, text("color: red"), text("more")]), "two of 3, 100% done more")
check("values read as they are typed", [pagelog.short(v) for v in ({"type": "undefined"}, {"type": "object", "subtype": "null", "value": None}, {"type": "number", "unserializableValue": "-0"}, {"type": "boolean", "value": True})],
      ["undefined", "null", "-0", "true"])
log = recorded()
call = {"stackTrace": {"callFrames": [{"url": "http://127.0.0.1:3000/a.js", "lineNumber": 4, "columnNumber": 2}]}}
hears(log, "Runtime.consoleAPICalled", type="log", args=[text("fine\x1b]0;owned\x07\nerror   forged\r\u202e")], **call)
hears(log, "Runtime.consoleAPICalled", type="error", args=[text("wrong")])
hears(log, "Runtime.consoleAPICalled", type="error", args=[text("wrong")])
shown = pagelog.console_text(answer(log.console))
check("a page's message has no control characters, and its lines are indented", (any(ord(c) < 32 and c != "\n" or c == "\u202e" for c in shown), [line[:8] for line in shown.split("\n")]), (False, ["log     ", " " * 8, "error   "]))
check("a message has its place, and equal ones are counted", ("(http://127.0.0.1:3000/a.js:5:3)" in shown, shown.endswith("wrong  (x2)")), (True, True))
check("only errors, and only as many as asked for", [len(answer(log.console, errors=True)["messages"]), answer(log.console, count=1)["older"]], [2, 2])
hears(log, "Log.entryAdded", entry={"level": "error", "text": "first", "timestamp": -1})
check("messages are in the order they were written", answer(log.console)["messages"][0]["text"], "first")
for n in range(pagelog.LINES + 5):
    hears(log, "Runtime.consoleAPICalled", type="log", args=[text("x" * 5000)])
many = answer(log.console, count=100000)
check("what a page writes is bounded", (len(log.lines), len(many["messages"]) <= pagelog.MOST, len(many["messages"][0]["text"]) < pagelog.LONG + 50, len(json.dumps(many)) < pagelog.ANSWER * 2), (pagelog.LINES, True, True, True))
hears(log, "Runtime.consoleAPICalled", type="clear", args=[])
check("console.clear() clears it", answer(log.console)["messages"], [])


def requested(log, ident, url, **more):
    hears(log, "Network.requestWillBeSent", requestId=ident, timestamp=1.0, type=more.pop("type", "Fetch"), request={"url": url, "method": "POST", "headers": {"Authorization": "Bearer one", "Accept": "text/plain"}, "hasPostData": True, "postData": "pin=1234"}, **more)


log = recorded()
hears(log, "Network.requestWillBeSentExtraInfo", requestId="E", headers={"Cookie": "a=1"})
hears(log, "Network.responseReceivedExtraInfo", requestId="E", headers={"Set-Cookie": "b=2"})
requested(log, "E", "http://127.0.0.1:3000/early")
hears(log, "Network.responseReceived", requestId="E", type="Fetch", response={"status": 200, "headers": {"Accept": "x"}})
check("headers that come before their request are kept", ([log.requests["E"][k] for k in ("sent", "got")], log.early), ([{"Cookie": "a=1"}, {"Set-Cookie": "b=2"}], {}))
log = recorded()
requested(log, "D", "http://127.0.0.1:3000/", type="Document", frameId="F", loaderId="D")
requested(log, "R", "http://127.0.0.1:3000/api")
hears(log, "Network.responseReceived", requestId="R", type="Fetch", response={"status": 500, "statusText": "Broken", "mimeType": "text/plain", "headers": {"Set-Cookie": "sid=two", "X-Trace": "a\x1b[2J\nstatus: 200"}})
hears(log, "Network.loadingFinished", requestId="R", timestamp=1.25, encodedDataLength=1500)
found = answer(log.network, failed=True)
check("a failed request, with its time and size", [(r["number"], r["status"], r["ms"], r["size"]) for r in found["requests"]], [(2, 500, 250, 1500)])
check("the table of it", pagelog.network_text(found).split("\n")[1].split(), ["2", "POST", "500", "fetch", "1.5", "kB", "250", "ms", "http://127.0.0.1:3000/api"])


def one(private):
    got = []
    log.request({"number": 2, "private": private}, got.append)
    next(then for method, then in asked_of[::-1] if method == "Network.getResponseBody")({"body": "no\x1b[31m room"}, None)
    return pagelog.request_text(got[0]["request"])


said = one(False)
check("what signs a person in stays hidden, and so does what they sent", [part in said for part in ("Bearer one", "sid=two", "pin=1234", "Authorization: (hidden)", "Set-Cookie: (hidden)", "request body: (hidden)", "Accept: text/plain")],
      [False, False, False, True, True, True, True])
check("a header cannot add a line of its own or a control character", ("\nstatus: 200" in said, "\x1b" in said), (False, False))
check("until it is asked for", [part in one(True) for part in ("Bearer one", "sid=two", "pin=1234")], [True, True, True])
check("a request that is not there", answer(log.request, number=9), {"ok": False, "why": "there is no request 9"})
for n in range(pagelog.REQUESTS + 5):
    requested(log, f"N{n}", "http://127.0.0.1:3000/n")
check("the requests that are kept are bounded", (len(log.requests), answer(log.network, count=1)["older"]), (pagelog.REQUESTS, pagelog.REQUESTS + 6))
check("another page's requests start anew", (requested(log, "E", "http://127.0.0.1:3000/b", type="Document", frameId="F", loaderId="E"), [r["number"] for r in answer(log.network)["requests"]])[1], [1])
secrets = {
    "http://a/x?access_token=one&page=2": "http://a/x?access_token=(hidden)&page=2",
    "http://a/cb?code=one&state=ok;sig=two": "http://a/cb?code=(hidden)&state=ok;sig=(hidden)",
    "http://a/x?user%5Bpass%77ord%5D=one": "http://a/x?user%5Bpass%77ord%5D=(hidden)",
    "http://me:one@a/x": "http://(hidden)@a/x",
    "http://a/x#id_token=one": "http://a/x#(hidden)",
    "http://a/x#one": "http://a/x#(hidden)",
    "http://a/#/rooms?key=one&day=2": "http://a/#/rooms?key=(hidden)&day=2",
    "http://a/x;jsessionid=one?b=1": "http://a/x;jsessionid=(hidden)?b=1",
    "http://a/x?next=http%3A%2F%2Fb%2Fcb%3Fcode%3Done%26day%3D2&page=2": "http://a/x?next=http%3A%2F%2Fb%2Fcb%3Fcode%3D(hidden)%26day%3D2&page=2",
    "http://a/x?next=http%253A%252F%252Fme%253Aone%2540b": "http://a/x?next=http%253A%252F%252F(hidden)%2540b",
    **{f"http://a/x?{name}=one&page=2": f"http://a/x?{name}=(hidden)&page=2" for name in (
        "oobCode", "authCode", "accessCode", "userKey", "oauth_verifier", "PHPSESSID", "sessid", "passkey", "totp", "hmac", "TOKEN", "token[]", "APIKey", "key1", "%2574oken", "X-Amz-Signature")},
    "http://a/x?password=ab;one&page=2": "http://a/x?password=(hidden)&page=2",
    "http://a/x?tags=pin;pass=one": "http://a/x?tags=pin;pass=(hidden)",
    "http://a/x?password='ab&one'": "http://a/x?password=(hidden)",
    "http://a/x?input=%7B%22id%22%3A2%2C%22token%22%3A%22one%22%7D&page=2": "http://a/x?input=%7B%22id%22%3A2%2C%22token%22%3A(hidden)&page=2",
    "http://a/x;token=ab/one": "http://a/x;token=(hidden)",
    "http://me:ab%2Fone@a/x": "http://(hidden)@a/x",
    "http://me:token=ab;one@a/x": "http://(hidden)",
    "https://p.io/?https%3A%2F%2Fapi.x%2F%3Ftoken%3Done": "https://p.io/?https%3A%2F%2Fapi.x%2F%3Ftoken%3D(hidden)",
    "https://p.io/?https://me:one@b/": "https://p.io/?https://(hidden)@b/",
    "https://p/https%3A%2F%2Fapi.x%2F%3Ftoken%3Done?page=2": "https://p/https%3A%2F%2Fapi.x%2F%3Ftoken%3D(hidden)?page=2",
    "https://p/https%3A%2F%2Fme%3Aone%40b%2F": "https://p/https%3A%2F%2F(hidden)%40b%2F",
    "https://p/https://me:one@b/x": "https://p/https://(hidden)@b/x",
    "https://p/https:/me:one@b/x": "https://p/https:/(hidden)@b/x",
    "http://a/x?next=http%3A%2F%2Fb%2F%23one": "http://a/x?next=http%3A%2F%2Fb%2F%23(hidden)",
    "http://a/#/cb?day=2#one": "http://a/#/cb?day=2#(hidden)",
    "http://a/#/cb%3Ftoken%3Done": "http://a/#/cb%3Ftoken%3D(hidden)",
    "/cb?code=one": "/cb?code=(hidden)",
    "cb?code=one": "cb?code=(hidden)",
    "?code=one": "?code=(hidden)",
    "#access_token=one": "#(hidden)"}
check("what signs a person in stays out of an address", [pagelog.address(url) for url in secrets], list(secrets.values()))
plain = ["http://a/keys/x?sort_by=author&monkey=1&zip=%C3%A9&a=b=c", "http://a/#/rooms/2", "http://a/x?q=http%3A%2F%2Fb%2F%40me", "data:text/plain;base64,aGk=",
         "http://a/x?error_code=42&status_code=404&country_code=US&zip_code=1&sort_key=name&cache_key=2&errorCode=42", "http://a/x?q=http%3A%2F%2Fb%2F%23%2Frooms%2F2", "http://a/x?email=me@b.c&color=%23fff",
         "http://a/tags/c%23/page/2", "http://a//b/@scope/pkg@1.2/x.js?import", "https://a/css2?family=Inter:wght@400;700&display=swap", "http://a/x?design=1&keyword=x&code"]
check("the rest of an address is as it was", [pagelog.address(url) for url in plain], plain)
check("and all of it with --private", [pagelog.address(url, True) for url in secrets], list(secrets))
check("the page's own list has none either", [r["url"] for r in pagelog.from_page(json.dumps({"rows": [{"url": url, "ms": 1} for url in secrets if url[:4] == "http"]}))[0]], [url for url in secrets.values() if url[:4] == "http"])


def header(name, value):
    return pagelog.headers({name: value}, False)[name]


secrets = {
    ("Location", "cb?code=one"): "cb?code=(hidden)",
    ("location", "#access_token=one"): "#(hidden)",
    ("Location", "/cb?token=ab 'one"): "/cb?token=(hidden)",
    ("Content-Location", "?code=one"): "?code=(hidden)",
    ("Refresh", "0;url=cb?token=one"): "0;url=cb?token=(hidden)",
    ("Link", "<cb?token=one>; rel=next, </b.css>; rel=preload"): "<cb?token=(hidden)>; rel=next, </b.css>; rel=preload",
    ("Link", "</a#one>; rel=next"): "</a#(hidden)>; rel=next",
    ("X-To", "https://a/x,https://me:one@b/y"): "https://a/x,https://(hidden)@b/y",
    ("X-To", "https://a/x;https://me:one@b/y"): "https://a/x;https://(hidden)@b/y",
    ("X-To", "/cb?token=ab one"): "/cb?token=(hidden)",
    ("X-To", "/cb?token=ab'one"): "/cb?token=(hidden)",
    ("X-To", '/cb?token=ab"one'): "/cb?token=(hidden)",
    ("X-To", '{"id": 2, "token": "ab&one"}'): '{"id": 2, "token":(hidden)',
    ("X-To", "/" + "x" * (pagelog.LONG - 15) + " https://me:one@b/y"): "/" + "x" * (pagelog.LONG - 15) + " https://(hidden)... (5 more characters)",
    ("X-Oob-Code", "one"): "(hidden)",
    ("X-UserKey", "one"): "(hidden)"}
check("and out of a header", [header(*each) for each in secrets], list(secrets.values()))
plain = [("X-Error-Code", "E42"), ("Surrogate-Key", "home"), ("Idempotency-Key", "1"), ("Access-Control-Allow-Credentials", "true"), ("Accept", "text/html,application/xml;q=0.9,*/*;q=0.8"),
         ("Content-Security-Policy", "default-src 'self'; script-src https://a.com https://b.com/x; report-uri /csp?day=1"), ("Alt-Svc", 'h3=":443"; ma=86400'), ("ETag", 'W/"ab;c"'), ("Vary", "Cookie"),
         ("WWW-Authenticate", 'Bearer realm="a", error="invalid_token", error_description="it is too old"'), ("Permissions-Policy", 'identity-credentials-get=(self "https://a.com"), otp-credentials=(), geolocation=()')]
check("one without any stays as it was", [header(*each) for each in plain], [value for _, value in plain])

dice = random.Random(7)
MARKED = "SEKRIT"


def ordinary(depth, marked):
    """an address with others in it, up to that deep. with marked, the innermost has it as what signs a person in"""
    host = dice.choice(["http://a.b", "https://a.b:8080", "//a.b", "/x/y", "x"])
    path, asked, after = dice.choice(["/", "/docs/2", "/a.b/@c/d@1.2/e.js"]), [f"{dice.choice(['page', 'sort_key', 'q', 'errorCode', 'a%5B%5D'])}={dice.choice(['2', 'x%20y', 'a;b', 'caf%C3%A9'])}" for _ in range(dice.randrange(3))], ""
    if depth:
        inner = ordinary(depth - 1, marked)
        how = dice.randrange(5)
        if how == 0:
            path = path.rstrip("/") + "/" + quote(inner, safe="")
        elif how == 1:
            asked = [quote(inner, safe="")]
        elif how == 2:
            after = "#/rooms?next=" + quote(inner, safe="")
        else:
            asked.insert(dice.randrange(len(asked) + 1), "next=" + quote(inner, safe="" if how == 3 else "/:"))
    elif marked:
        name = dice.choice(["token", "access_token", "oobCode", "userKey", "X-Amz-Signature", "PHPSESSID", "user[password]", "code", "p%61ss"])
        value = dice.choice(["", "ab;", "ab'", "ab,", "ab/", "ab%26", "ab=", "ab%2F", "ab:", "a@"]) + MARKED
        how = dice.randrange(5)
        if how == 0:
            host = f"https://me:{value.replace('/', '')}@a.b"
        elif how == 1:
            path += f";{name}={value}"
        elif how == 2:
            after = dice.choice([f"#{name}={value}", f"#/rooms?{name}={value}", f"#{MARKED}"])
            path = "/x"
            host = "http://a.b"
        else:
            asked.insert(dice.randrange(len(asked) + 1), f"{name}={value}")
    return host + path + ("?" + "&".join(asked) if asked else "") + after


told_of, changed = [], []
for n in range(3000):
    url = ordinary(n % 5, True)
    told_of += [url for shown in (pagelog.address(url), header("Location", url), header("Link", f"</a>; rel=x, <{url}>; rel=next"), header("X-To", f"/a,{url}"), header("Refresh", f"0;url={url}")) if MARKED in shown]
    url = ordinary(n % 5, False)
    changed += [url for shown in (pagelog.address(url), header("Link", f"</a>; rel=x, <{url}>; rel=next")) if pagelog.HIDDEN in shown]
check("wherever it is, up to four addresses deep", (len(told_of), told_of[:3]), (0, []))
check("and an address without any stays readable", (len(changed), changed[:3]), (0, []))
took = []
for bit in ("x", "/", "//", ":/", "%25", "%2f", "token=", "//a@", "&", "<", "aB"):
    began = time.perf_counter()
    pagelog.address(bit * 500000)
    took.append(time.perf_counter() - began)
check("a long address takes no time", max(took) < 0.1, True)

log = recorded()
log.tab.url = "http://127.0.0.1:3000/?token=one"
requested(log, "Q", "http://127.0.0.1:3000/go?token=one", initiator={"url": "http://127.0.0.1:3000/a.js?key=one", "lineNumber": 1})
requested(log, "Q", "http://127.0.0.1:3000/cb?code=one", redirectResponse={"status": 302, "headers": {"Location": "/cb?code=one", "Link": "</a.css?sig=one>; rel=preload", "X-Auth-Key": "one", "Vary": "*/*;q=1"}})
hears(log, "Runtime.consoleAPICalled", type="log", args=[text("hello")], stackTrace={"callFrames": [{"url": "http://127.0.0.1:3000/a.js?key=one", "lineNumber": 4, "columnNumber": 2}]})
check("nor do the lists, a redirect and the page's address", "one" in json.dumps([answer(log.network), answer(log.console)]), False)
check("nor one request, until it is asked for", [json.dumps(answer(log.request, number=1, private=private)).count("one") for private in (False, True)], [0, 6])
check("a header that is no address stays", answer(log.request, number=1)["request"]["response_headers"]["Vary"], "*/*;q=1")

check("a command reads all that an answer may have", (weblinks.MOST > pagelog.ANSWER + (1 << 16), weblinks.MOST > 2 * pagelog.HEADERS + 24 * pagelog.BODY + (1 << 17)), (True, True))
log = recorded()
for n in range(pagelog.MOST):
    hears(log, "Runtime.consoleAPICalled", type="log", args=[text("\U0001f6a2" * 5000)])
many = answer(log.console, count=pagelog.MOST)
check("and an answer is bounded by its bytes", (len(json.dumps(many)) < weblinks.MOST, len(many["messages"]) + many["older"], many["older"] > 0), (True, pagelog.MOST, True))
wide = pagelog.headers({f"h{n}": "\U0001f6a2" * 5000 for n in range(100)}, False)
check("so are headers, which say how many are left out", (len(json.dumps(wide)) <= pagelog.HEADERS + 100, wide["..."]), (True, f"{101 - len(wide)} more headers"))
kept = []
tools = devtools.Devtools(None)
tools.listed(SimpleNamespace(url="http://a/"), None, {"count": pagelog.MOST}, {"result": {"value": json.dumps({"count": 900, "rows": [{"url": "http://a/" + "\U0001f6a2" * 5000, "ms": 1}] * pagelog.REQUESTS})}}, kept.append)
check("and the page's own list", (len(json.dumps(kept[0])) < weblinks.MOST, len(kept[0]["requests"]) + kept[0]["older"]), (True, 900))
log = recorded()
for n in range(100):
    requested(log, f"R{n}", f"http://a/{n}")


def merged(first, count):
    """what is printed of a page's own list from this number on, with a log that has 0 to 99"""
    got = []
    rows = [{"url": f"http://a/{n}", "ms": 1} for n in range(first, 100)]
    tools.listed(SimpleNamespace(url="http://a/"), log, {"count": count}, {"result": {"value": json.dumps({"count": len(rows), "rows": rows[-pagelog.REQUESTS:]})}}, got.append)
    return [r["url"] for r in got[0]["requests"]][:1], len(got[0]["requests"]), got[0]["older"]


check("a request in both lists counts once", [merged(0, 50), merged(0, 200), merged(-20, 50), merged(-20, 110), merged(-600, 200)],
      [(["http://a/50"], 50, 50), (["http://a/0"], 100, 0), (["http://a/50"], 50, 70), (["http://a/-10"], 110, 10), (["http://a/-100"], 200, 500)])

check("a page's own list is not taken at its word", pagelog.from_page(json.dumps({"count": "9", "rows": [{"url": "javascript:x", "ms": 1}, {"url": "http://a/\x1b[2J", "type": "img\x07", "status": "200", "size": {}, "ms": 2}]})),
      ([{"number": None, "method": None, "status": None, "type": "img", "size": 0, "ms": 2, "failed": None, "cached": False, "url": "http://a/[2J"}], 0))

passed, shut = [], []
host = SimpleNamespace(sel=SimpleNamespace(register=lambda *a: None, unregister=lambda *a: None, modify=lambda *a: None), hide=lambda on: None, tab=None, tabs=[], at=None, redraw=False,
                       send=lambda method, params=None, *a, **k: shut.append((method, params)), chrome=SimpleNamespace(handed={}, send=lambda method, params, session, then: passed.append((method, session))))
tools = devtools.Devtools(host)
fresh = pane.Browser(None, pane.config.Config())
check("on a clock that starts at zero nobody has pressed a key yet", [0.0 - at for at in (fresh.pressed, fresh.touched, fresh.asked, fresh.named, fresh.devtools.used)], [float("inf")] * 5)
later, clock = [], time.monotonic
time.monotonic = lambda: 0.0
check("the command opens once, also with a clock that starts at zero", (tools.toggle(later.append), tools.toggle(later.append), tools.toggle(later.append), later), ({"ok": True, "open": True}, None, None, []))
tools.poll(devtools.OPENING - 0.1)
early = list(later)
tools.poll(devtools.OPENING)
check("one that comes meanwhile hears that no pane came", (early, later), ([], [{"ok": False, "why": "devtools did not open"}] * 2))
later.clear()
check("and the next one opens", (tools.toggle(later.append), tools.toggle(later.append)), ({"ok": True, "open": True}, None))
time.monotonic = clock
ours, theirs = socket.socketpair()
check("one pane joins, a second does not", (tools.join(ours), tools.join(ours), theirs.recv(100)), (True, False, b'{"ok": true}\n'))
check("and one that waited hears that they are open", later, [{"ok": True, "open": False}])
tools.fronts, tools.sessions, host.chrome.handed = {"PAGE": "FRONT"}, {"DS"}, {"DS": tools.pass_on, "OTHER": print}
wants = [("Input.dispatchKeyEvent", {}, "DS"), ("Page.navigate", {"url": "devtools://devtools/x"}, "DS"), ("Target.attachToTarget", {"targetId": "FRONT"}, None),
         ("Input.dispatchKeyEvent", {}, "PAGESESSION"), ("Page.navigate", {"url": "file:///etc/hosts"}, "DS"), ("Target.attachToTarget", {"targetId": "PAGE"}, None),
         ("Network.getCookies", {}, "DS"), ("Browser.close", {}, None), ("Browser.setWindowBounds", {"windowId": 1}, None)]
for n, (method, params, session) in enumerate(wants):
    tools.asked({"id": n, "method": method, "params": params, **({"sessionId": session} if session else {})})
check("a devtools pane reaches its own pages and nothing else", passed, [("Input.dispatchKeyEvent", "DS"), ("Page.navigate", "DS"), ("Target.attachToTarget", None)])
theirs.setblocking(False)
check("and is told so", [json.loads(m)["id"] for m in theirs.recv(1 << 16).split(b"\0") if m], [3, 4, 5, 6, 7, 8])
check("the command closes them, with what drew them", (tools.toggle(None), shut, tools.on, list(host.chrome.handed)), ({"ok": True, "open": False}, [("Target.closeTarget", {"targetId": "FRONT"})], False, ["OTHER"]))
ours, theirs = socket.socketpair()
tools.join(ours)
theirs.recv(100)
host.send = lambda method, params=None, *a, then=None, **k: then and then(None, {"message": "'Target.openDevTools' wasn't found"})
theirs.setblocking(False)


def told(page):
    """what the pane hears when this page comes to the front"""
    host.tab, host.at = page, page.target
    tools.poll(1.0)
    tools.poll(2.0)
    try:
        return [json.loads(m) for m in theirs.recv(1 << 16).split(b"\0") if m]
    except BlockingIOError:
        return []


old, new = (SimpleNamespace(target=name, session="S", frame="F", url="http://a/", title=name) for name in ("OLD", "NEW"))
wrong = {"method": "Dactyl.failed", "params": {"why": devtools.TOO_OLD}}
told(old)
check("a chromium that cannot show them says so in the pane", (tools.failed, tools.told), ({"OLD"}, {"front": None, "why": devtools.TOO_OLD}))
host.send = lambda method, params=None, *a, then=None, **k: then and then({"targetId": "FRONT2"} if method == "Target.openDevTools" else None, None)
works = told(new)
check("only for the page it was about", ([m["method"] for m in works], told(old), told(new)), (["Dactyl.show"], [wrong], works))
beside = browser(rimmed=True, framed=True, shown=1, sharp=False, why=None, about="", tools=SimpleNamespace(cancel=lambda why: None), fit=lambda tab: None, clear_page=lambda: sent.append("cleared"))
beside.__class__ = pane.DevtoolsPane
beside.event(works[0])
beside.event(wrong)
failing = (beside.why, beside.tab)
sent.clear()
beside.event(works[0])
shows = pane.Tab("FRONT2")
shows.session, shows.sized = "S", (800, 540, 1, 1)
beside.tabs, fitted = [shows], []
beside.fit = lambda tab: fitted.append(tab.sized)
beside.event({"method": "Page.loadEventFired", "sessionId": "S", "params": {}})
waits["Runtime.evaluate"]({"result": {"type": "undefined"}}, None)
again = list(fitted)
waits["Runtime.evaluate"]({"result": {"type": "boolean", "value": True}}, None)
check("devtools get their size once they have a window of their own", (again, fitted), ([], [None]))
DOCKED = "devtools://devtools/bundled/devtools_app.html?remoteBase=https://x/@1/&targetType=tab&can_dock=true"
check("an address that docks devtools, wherever it says so", [devtools.undocked(u) for u in (DOCKED, "devtools://d/a.html?can_dock=true&targetType=tab", "devtools://d/a.html?can_dock=true", "devtools://d/a.html?a=1&can_dock=&b=can_dock", "devtools://d/a.html")],
      [DOCKED[:-len("&can_dock=true")], "devtools://d/a.html?targetType=tab", "devtools://d/a.html?", "devtools://d/a.html?a=1&b=can_dock", "devtools://d/a.html"])
AWAY = DOCKED[:-len("&can_dock=true")]


class Loads:
    """the devtools pane's own set-up, against devtools that are at an address and go to others as told"""

    def __init__(self, at=DOCKED, goes=lambda url: url):
        self.at, self.goes, self.ready, self.went, self.cleared, self.asks = at, goes, False, [], 0, []
        self.pane = browser(later=[], fit=lambda tab: None)
        self.pane.__class__ = pane.DevtoolsPane
        self.tab = pane.Tab("FRONT")
        self.tab.session, self.tab.sized = "S", (800, 540, 1, 1)
        self.pane.tabs, self.pane.send = [self.tab], self.sent

    def sent(self, method, params=None, tab=None, then=None):
        if method == "Page.navigate":
            self.went.append(params["url"])
            to = self.goes(params["url"])
            if to is not None:
                self.at, self.ready = to or self.at, False
                self.asks.append(lambda: then and then({"errorText": "no"} if to == "" else {}, None))
        elif method == "Page.resetNavigationHistory":
            self.cleared += 1
        elif method == "Runtime.evaluate":
            self.asks.append(lambda: then(*self.answer(params["expression"])))

    def answer(self, setup):
        docked = "can_dock" in self.at
        if self.ready:
            return {"result": {"type": "undefined"}}, None
        if docked and "if (true && stays)" in setup:
            return {"result": {"value": self.at}}, None
        self.ready = True
        return {"result": {"value": not docked}}, None

    def load(self, times=1):
        for _ in range(times):
            self.ready = False
            for event in ("Page.domContentEventFired", "Page.loadEventFired"):
                self.pane.event({"method": event, "sessionId": "S", "params": {}})
                while self.asks:
                    self.asks.pop(0)()
        return self

    def late(self):
        """the clock passes the time an answer may take"""
        due, self.pane.later = self.pane.later, []
        for _, act in due:
            act()
        while self.asks:
            self.asks.pop(0)()
        return self


made = Loads().load(2)
check("devtools at a docked address are sent away once", (made.went, made.ready, made.tab.undocks, made.tab.sized), ([AWAY], True, 0, None))
check("with no way back to it", made.cleared > 0, True)
made.at, made.went = DOCKED, []
check("one they get back to later is left again", (made.load(2).went, made.ready), ([AWAY], True))
made = Loads(goes=lambda url: DOCKED).load(50)
check("an address that stays docked is left a few times, and then they are set up there", (len(made.went), made.ready, made.cleared), (devtools.UNDOCKS, True, 0))
made.at, made.goes = AWAY, lambda url: url
made.load()
made.at = DOCKED
check("and is left again once another one was fine", (len(made.load(2).went), made.at), (devtools.UNDOCKS + 1, AWAY))
made = Loads(goes=lambda url: None).load()
check("a way that is never answered is waited for", (made.went, made.ready), ([AWAY], False))
check("tried once more", (made.late().went, made.ready), ([AWAY] * 2, False))
check("and then they are set up where they are", (made.late().went, made.at, made.ready, made.late().went), ([AWAY] * 2, DOCKED, True, [AWAY] * 2))
made = Loads()
made.pane.set_up(made.tab)
made.asks.pop(0)()
answer = made.asks.pop(0)
made.load()
check("devtools that are there before the answer that says so are left alone", (made.late().went, made.ready, answer(), made.went, made.tab.undocks), ([AWAY], True, None, [AWAY], 0))
made = Loads(goes=lambda url: "").load()
check("the same for one that fails", (made.went, made.at, made.ready), ([AWAY] * 2, DOCKED, True))
made = Loads()
made.pane.event({"method": "Page.loadEventFired", "sessionId": "GONE", "params": {}})
check("devtools that are gone are not asked", made.asks, [])
check("and the text goes when devtools show again", (failing, beside.why, beside.at, "cleared" in sent), ((devtools.TOO_OLD, None), None, "FRONT2", True))
answers = []
host.send = lambda method, params=None, *a, then=None, **k: method == "Target.openDevTools" and answers.append(then)
tools.close()
ours, theirs = socket.socketpair()
host.tab = old
tools.join(ours)
tools.close()
answers.pop()(None, {"message": "closed"})
ours, theirs = socket.socketpair()
tools.join(ours)
theirs.recv(100)
theirs.setblocking(False)
late = set(tools.failed)
answers[-1](None, {"message": "not yet"})
answers.pop()({"targetId": "FRONT3"}, None)
check("an answer from before they were closed is not about these", (late, tools.failed, [m["method"] for m in told(old)]), (set(), set(), ["Dactyl.show"]))


def leaving(say, *, meanwhile=b""):
    """the devtools pane goes while the page's program is at it. what that raised, whether a pane is there, and what is left to send"""
    loop = selectors.DefaultSelector()
    page = SimpleNamespace(sel=loop, chrome=SimpleNamespace(handed={}, send=lambda *a: None), hide=lambda on: None, tab=None, tabs=[], at=None, redraw=False, send=lambda *a, **k: None)
    page.devtools = devtools.Devtools(page)
    ours, theirs = socket.socketpair()
    # a mac's holds 8 KB, and nobody reads while a test writes
    theirs.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1 << 18)
    ours.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 18)
    try:
        page.devtools.join(ours)
        say(page.devtools, theirs)
        theirs.close()
        turn = [key for key, _ in loop.select(1)]
        if meanwhile:
            page.devtools.pass_on(meanwhile)
        for key in turn:
            key.data()
        return None, page.devtools.on, page.devtools.out
    except Exception as e:
        return repr(e), page.devtools.on, page.devtools.out


gone = (None, False, b"")
check("a pane that goes with pictures on their way to it", leaving(lambda tools, pane: tools.pass_on(b"x" * (4 << 20)), meanwhile=b"y"), gone)
check("with nothing on its way", leaving(lambda tools, pane: None), gone)
check("after something that is no request", leaving(lambda tools, pane: pane.sendall(b"[" * 100000 + b"\0")), gone)
near, far = socket.socketpair()
far.close()
early_pane = devtools.Devtools(SimpleNamespace(sel=selectors.DefaultSelector(), hide=lambda on: None, tab=None))
try:
    early_pane.join(near)
except OSError:
    near.close()
check("and one that is gone before it has joined", (early_pane.on, early_pane.close()), (False, None))
near, far = socket.socketpair()
waiting = browser(sel=selectors.DefaultSelector())
waiting.sel.register(near, selectors.EVENT_READ, "waits")
waiting.reply(near, {"ok": True})
waiting.stopped(near)
check("a command that leaves in the turn its answer goes out", near.fileno(), -1)
near, far = socket.socketpair()
far.sendall(b"{}\n")


def too_deep(text):
    raise RecursionError


# a newer python reads 8192 brackets, an older one does not
loads, json.loads = json.loads, too_deep
try:
    browser().taken(near)
except RecursionError:
    pass
json.loads = loads
check("a command that is no request", near.fileno(), -1)
theirs.sendall(b"{}\0")
tools.ready()
check("a pane that says nonsense is let go", tools.on, False)

import comeback  # noqa: E402
for url, want in [
    ("http://localhost:3000/#/rooms/12", "http://localhost:3000/#/rooms/12"),
    ("https://a.dev/w/Terminal_emulator?page=2#History", "https://a.dev/w/Terminal_emulator?page=2#History"),
    ("https://a.dev/docs/HTMLCanvasElement/toDataURL", "https://a.dev/docs/HTMLCanvasElement/toDataURL"),
    ("https://a.dev/chat/0f8fad5b-d9cb-469f-a165-70867728950e", "https://a.dev/chat/0f8fad5b-d9cb-469f-a165-70867728950e"),
    ("https://a.dev/commit/0123456789abcdef0123456789abcdef01234567", "https://a.dev/commit/0123456789abcdef0123456789abcdef01234567"),
    ("https://a.dev/s?q=how+to+install+ubuntu+22+04+on+my+laptop", "https://a.dev/s?q=how%20to%20install%20ubuntu%2022%2004%20on%20my%20laptop"),
    ("file:///home/me/a%20b.html?token=1#z", "file:///home/me/a%20b.html"),
    ("", "about:blank"),
    ("https://me:hunter2@a.dev:8/x", "https://a.dev:8/x"),
    ("https://a.dev/x?p=1&access_token=hunter2", "https://a.dev/x"),
    ("https://a.dev/x?p=1&author=hunter2", "https://a.dev/x"),
    ("https://a.dev/x?p=1&X-Amz-Signature=hunter2", "https://a.dev/x"),
    ("https://a.dev/x?p=1&to%6ben=hunter2", "https://a.dev/x"),
    ("https://a.dev/x?p=1&next=https%3A%2F%2Fb.dev%2F%3Ftoken%3Dhunter2", "https://a.dev/x?p=1"),
    ("https://a.dev/x?p=1&x=kJ8s-9dLq_2xBz-77QpLw", "https://a.dev/x?p=1"),
    ("https://a.dev/x?p=1&x=0123456789abcdef0123456789abcdef", "https://a.dev/x?p=1"),
    ("https://a.dev/x?kJ8s9dLq2xBz77QpLw", "https://a.dev/x"),
    ("https://a.dev/cb?code=hunter2&state=x", "https://a.dev/cb"),
    ("https://a.dev/x#access_token=hunter2", "https://a.dev/x"),
    ("https://a.dev/x#kJ8s-9dLq_2xBz-77QpLw", "https://a.dev/x"),
    ("https://a.dev/x#/reset/hunter2", "https://a.dev/x"),
    ("https://a.dev/account/reset/hunter2", "https://a.dev/"),
    ("https://a.dev/invite/hunter2/", "https://a.dev/"),
    ("https://a.dev/reset_password/hunter2", "https://a.dev/"),
    ("https://a.dev/t/team/shared_invite/zt-hunter2", "https://a.dev/"),
    ("https://a.dev/confirm-email/hunter2", "https://a.dev/"),
    ("https://a.dev/login/hunter2", "https://a.dev/"), ("https://a.dev/otp/123456", "https://a.dev/"),
    ("https://a.dev/x?pw=hunter2", "https://a.dev/x"), ("https://a.dev/x?verify=hunter2", "https://a.dev/x"),
    ("https://a.dev/docs/auth/providers", "https://a.dev/docs/auth/providers"),
    ("https://a.dev/x;jsessionid=hunter2", "https://a.dev/"),
    ("https://a.dev/w/https%3A%2F%2Fme%3Ahunter2%40b.dev/", "https://a.dev/"),
    ("https://a.dev/bot12345:AAEhunter2kJ8s9dLq2xBz77QpLw/x", "https://a.dev/"),
    ("https://a.dev/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789/edit", "https://a.dev/"),
    ("https://a.dev/" + "a/" * 1500, "https://a.dev/"),
    ("data:text/html,hunter2", None), ("view-source:https://a.dev/", None), ("chrome://version", None), ("blob:https://a.dev/1", None),
    ("file://host/x", None), ("https://a.dev\\@b.dev/", None), ("https://[a.dev/", None), ("https://a.dev/\x1b[2J", None),
]:
    check(f"what is saved of {url[:60]!r}", comeback.kept(url), want)
check("the tabs, and which is in front", comeback.command("/b", ["https://a.dev/", "", "https://b.dev/x?token=1"], 2, ["--pane"]),
      ["/b", "resume", "--pane", "3", "https://a.dev/", "about:blank", "https://b.dev/x"])
check("a tab that is not saved leaves the one beside it in front", comeback.command("/b", ["https://a.dev/", "https://b.dev/", "data:,x"], 2),
      ["/b", "resume", "2", "https://a.dev/", "https://b.dev/"])
check("with none left the browser is empty", comeback.command("/b", ["data:,x"], 0), ["/b", "resume", "1", "about:blank"])
os.environ["OSC7577_TOKEN"] = "token"
for made, least in ((lambda n: f"https://a.dev/{n}", 50), (lambda n: f"https://a.dev/{n}/" + "ab-" * 400, 3)):
    many = comeback.command("/b", [made(n) for n in range(100)], 70)
    check("as many as fit in a report, around the one in front",
          (len(many) <= 64, len(comeback.report(many)) <= 8192, len(many) - 3 >= least, many[2 + int(many[2])]), (True, True, True, comeback.kept(made(70))))
check("a tab too long for a report leaves the others", comeback.command("/b", ["https://a.dev/1", "file:///" + "%E3%81%82" * 700, "https://a.dev/3"], 1),
      ["/b", "resume", "1", "https://a.dev/1", "https://a.dev/3"])
check("a file's address is read only when it can fit", comeback.kept("file:///" + "a:=" * 20000), None)
check("the report is signed", re.fullmatch(rb"\x1b\]7577;(pid=\d+:time=\d+:argv=L2I=,YQ==):mac=(.*)\x1b\\", comeback.report(["/b", "a"])).group(2).decode(),
      hashlib.sha256(re.search(rb"pid.*?(?=:mac)", comeback.report(["/b", "a"])).group() + b":token").hexdigest())
check("a name that is not utf-8 is not reported", comeback.report(["/\udcff"]), b"")
check("resume takes back what was saved", comeback.read(["--pane", "2", "https://a.dev/", "about:blank", "chrome://gpu"]),
      (["https://a.dev/", "about:blank", "about:blank"], 1, ["--pane"]))
check("and nothing else", [comeback.read(w) for w in ([], ["1"], ["x", "https://a.dev"], ["--other", "1", "https://a.dev"])], [None] * 4)

clock, wrote = [100.0], []
kept_time, pane.time = pane.time, SimpleNamespace(monotonic=lambda: clock[0])
tabs = [pane.Tab("A", "https://a.dev/"), pane.Tab("B", "https://b.dev/")]
keeps = browser(tabs=tabs, at="A", first=None, flags=[], saved=None, told=(0.0, None), write=wrote.append)


def turn(seconds):
    clock[0] += seconds
    keeps.remember(clock[0])
    return len(wrote)


first = turn(0), turn(60)
keeps.at = "B"
second = turn(1)
for n in range(20):
    tabs[1].url = f"https://b.dev/{n}"
    turn(0.1)
check("it reports once, again for another tab, and not for each of many changes", (first, second, len(wrote)), ((1, 1), 2, 2))
check("the last of them goes out later", (turn(3), keeps.told[1][2:]), (3, ["2", "https://a.dev/", "https://b.dev/19"]))
tabs[1].url += "?token=hunter2"
check("a change in what is not saved is not reported", turn(60), 3)
del os.environ["OSC7577_TOKEN"]
check("no token, no report", comeback.report(["/b"]), b"")
pane.time = kept_time

sent.clear()
back = browser(first="https://a.dev/", rest=["https://b.dev/", "about:blank"], front=1, notes=[], gone=0.0, hidden=False, resized=lambda: None, tell=lambda tab: None,
               fit=lambda tab: None, clear_page=lambda: None)
back.tools.cancel = lambda why: None
for n in range(3):
    back.event({"method": "Target.targetCreated", "params": {"targetInfo": {"targetId": f"R{n}", "type": "page", "url": "about:blank"}}})
check("tabs come back in their order with the same one in front",
      ([t.url for t in back.tabs], back.at, [t.asleep for t in back.tabs], sent.count("Target.createTarget"), back.front),
      (["https://a.dev/", "https://b.dev/", "about:blank"], "R1", [True, False, False], 2, None))
sent.clear()
back.attached(back.tabs[0], {"sessionId": "S0"})
waits["Page.enable"]({}, None)
asleep = "Page.navigate" in sent
back.event({"method": "Page.frameNavigated", "sessionId": "S0", "params": {"frame": {"id": "R0", "url": "about:blank"}}})
back.show("R0")
check("one at the back loads its page once it is shown", (asleep, sent.count("Page.navigate"), back.tab.url), (False, 1, "https://a.dev/"))

import pty  # noqa: E402
import select  # noqa: E402
import signal  # noqa: E402
import time  # noqa: E402


def stopped_pane(**env):
    """a pane made for a browser that cannot start: what it says, and what dcore is told after a key"""
    with tempfile.TemporaryDirectory() as d:
        told = os.path.join(d, "told")
        with open(os.path.join(d, "dcore"), "w") as f:
            f.write(f'#!/bin/sh\necho "$@" >>"{told}"\n')
        os.chmod(os.path.join(d, "dcore"), 0o755)
        env = {"HOME": d, "PATH": d + ":" + os.environ["PATH"], "DC_TERMINAL_ID": "t9", "XDG_CONFIG_HOME": d, "XDG_STATE_HOME": d, **env}
        pid, fd = pty.fork()
        if not pid:
            os.execve("/bin/sh", ["sh", "-c", '"$@"; exec sleep 60', "sh", os.path.join(os.path.dirname(os.path.realpath(__file__)), "dactyl-browser")], env)
        said, pressed, end = b"", False, time.monotonic() + 30
        try:
            while time.monotonic() < end and not os.path.exists(told):
                if select.select([fd], [], [], 0.1)[0]:
                    said += os.read(fd, 65536)
                if not pressed and b"Press a key" in said:
                    os.write(fd, b"x")
                    pressed = True
        finally:
            os.kill(pid, signal.SIGKILL)
            os.close(fd)
            os.waitpid(pid, 0)
        return said.decode("utf-8", "replace"), open(told).read() if os.path.exists(told) else ""


said, told = stopped_pane(DACTYL_BROWSER_CHROME="/nonexistent")
check("with no browser the pane names the ones that work", "Chrome, Chromium, Brave, Edge or Helium, and none was found." in said, True)
check("and closes after a key", told, "kill t9\n")
said, told = stopped_pane(DACTYL_BROWSER_CHROME=shutil.which("false"))
check("a browser that stops at once is said", "stopped before it showed a page" in said, True)
check("and its pane closes after a key", told, "kill t9\n")
said, told = stopped_pane(DACTYL_BROWSER_CHROME=shutil.which("false"), XDG_RUNTIME_DIR="/dev/null")
check("one that cannot start says why", "The browser could not start:" in said, True)
check("and closes too", told, "kill t9\n")

print("passed" if not bad else f"{bad} failed")
sys.exit(1 if bad else 0)
