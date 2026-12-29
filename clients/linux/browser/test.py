#!/usr/bin/env python3
"""run: python3 -B clients/linux/browser/test.py
the parts of the browser that need no chromium: what the terminal sends, addresses, picture bytes"""
import os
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
check("every button has a shape and a letter", sorted(draw.SHAPES), ["back", "close", "forward", "pick", "plus", "reload", "screenshot", "stop"])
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
    made.__dict__.update({"rate": 0, "using": 0.0, "looked": 0.0, "elsewhere": False, "owed": 0, "acked": 0.0, "due": 0.0, "one": False,
                          "moving": 0, "last": None, "hidden": False, "away": False, "shot": False, "tools": SimpleNamespace(busy=False, now=None), "agent": None, "secret": "_x", "bg": None, "cell": None, "at": None, "redraw": False, "edit": None, "tabs": [], **more})
    return made


tab = pane.Tab("T1")
tab.first = "http://a.dev/"
browser().attached(tab, {"sessionId": "S"})
check("a page is asked for once chromium tells of pages", ("Page.navigate" in sent, tab.loading), (False, True))
waits["Page.enable"]({}, None)
check("and then it is", (sent[-1], tab.frame), ("Page.navigate", "T1"))
check("a reload before the page can be asked is refused", browser(tabs=[pane.Tab("T2")], at="T2").asked_to({"do": "reload"}, None), {"ok": False})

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
check("with no other it is drawn, and the size is given again", (slow.picture, "Emulation.setDeviceMetricsOverride" in sent, slow.fitted),
      (frame(800, 479)["params"]["data"].encode(), True, given))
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
check("frames are asked for again when none came, also over an older picture", (drawn, early, sent, bool(slow.picture)), ([], [], ["Page.startScreencast"], True))
for _ in range(5):
    slow.missed(slow.cast + 2)
check("and not for ever", sent.count("Page.startScreencast"), 3)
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

print("passed" if not bad else f"{bad} failed")
sys.exit(1 if bad else 0)
