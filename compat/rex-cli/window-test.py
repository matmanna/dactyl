#!/usr/bin/env python3
"""runs rex's layout and focus commands against a real dactyl window on a hidden display

usage: window-test.py
needs Xvfb, xwd, herdr-app and dcore on PATH; exits 77 when one is missing.
the window, its home and its dactyl-core are all temporary.
"""
import atexit
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(ROOT, "bench"))

missing = [n for n in ("Xvfb", "xwd", "herdr-app", "dcore", "python3") if not shutil.which(n)]
if missing:
    print("skipped: needs " + ", ".join(missing))
    sys.exit(77)

import bench
import windows

REX = os.path.join(HERE, "rex")
LUA = os.path.join(ROOT, "compat", "rex-lua", "dactyl-lua")
passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print("ok   " + name)
    else:
        failed += 1
        print("FAIL " + name + " -> " + str(detail)[:900])


def wait(what, timeout=8):
    end = time.monotonic() + timeout
    while True:
        value = what()
        if value or time.monotonic() > end:
            return value
        time.sleep(0.15)


base = tempfile.mkdtemp(prefix="rw")
atexit.register(shutil.rmtree, base, ignore_errors=True)
atexit.register(windows.stop_display)
atexit.register(bench.cleanup_all)
windows.start_display()
s = windows.DactylWindow(base, {"runs": 1})
s.start()
s.verify_throwaway()
s.prepare()
assert s.env()["HOME"].startswith(base) and s.app_home.startswith(base)
ENV = {**s.env(), "REX_HERDR_APP": s.app, "DACTYL_LUA_HERDR_APP": s.app}


def run(program, *args):
    r = subprocess.run([program, *args], env=ENV, cwd=s.home, capture_output=True, text=True, timeout=60)
    return r


def rex(*args, ok=True):
    r = run(REX, *args)
    if ok and r.returncode != 0:
        check("rex " + " ".join(args), False, r.stderr or r.stdout)
    return r.stdout


def made(*args):
    out = rex(*args, "--json", "--", "sleep", "600")
    return json.loads(out)["block_ids"][0][6:]


def lua(code):
    r = run(LUA, "do", "--window", "-e", code)
    if r.returncode != 0:
        check("lua " + code, False, r.stderr)
    return r.stdout


def app(*args):
    r = s.do(*args)
    if r.returncode != 0:
        check("herdr-app " + " ".join(args), False, r.stderr or r.stdout)
    return r.stdout


def listing():
    return json.loads(s.do("ls").stdout)


def status():
    return json.loads(s.do("status").stdout)


def doc():
    return json.loads(rex("api", "call", "doc.get", '{"name":"herdr-app"}'))["value"]


def live():
    found = json.loads(rex("api", "call", "terminal.list"))["terminals"]
    return {t["address"] for t in found if t.get("state") == "live"}


def size(addr):
    t = json.loads(rex("api", "call", "terminal.get", json.dumps({"terminal": addr})))
    return t["cols"], t["rows"]


def leaves(node):
    if node.get("type") == "block":
        t = (node.get("content") or {}).get("terminal")
        return [t] if t else []
    return [x for c in node.get("children") or [] for x in leaves(c)]


def layout():
    """what the window lists: {space id: {tab id: [terminals]}}"""
    return {sp["id"]: {t["id"]: [x["terminal"] for x in t.get("terminals") or []] for t in sp.get("tabs") or []}
            for sp in listing()["spaces"]}


def document_layout():
    return {sp["id"]: {t["id"]: leaves(t["root"]) for t in sp.get("tabs") or []} for sp in doc()["spaces"]}


def flat(tree):
    return [a for tabs in tree.values() for terms in tabs.values() for a in terms]


def tab_of(addr):
    for tabs in layout().values():
        for tid, terms in tabs.items():
            if addr in terms:
                return tid


def pane_of(addr):
    for sp in listing()["spaces"]:
        for t in sp.get("tabs") or []:
            for x in t.get("terminals") or []:
                if x["terminal"] == addr:
                    return x["pane"]


def intact(name):
    """every live terminal sits in exactly one pane, in the window and in the document"""
    def agree():
        have, shown, written = live(), flat(layout()), flat(document_layout())
        return sorted(shown) == sorted(have) and sorted(written) == sorted(have)
    check(name + ": no pane lost or doubled", wait(agree),
          {"live": sorted(live()), "window": layout(), "document": document_layout()})


def focused(addr):
    return wait(lambda: status().get("focused_pane") == pane_of(addr), 5)


def zoomed():
    try:
        with open(os.path.join(s.app_home, "view.json")) as f:
            tabs = json.load(f).get("tabs") or {}
    except (OSError, ValueError):
        return None
    return (tabs.get(status().get("tab")) or {}).get("zoomed")


s.open()
try:
    s.first_start()
    time.sleep(2)

    # sessions and splits
    A = made("new", "alpha", "--window", "one")
    check("new session is in the window", wait(lambda: A in flat(layout())), layout())
    # a terminal starts at a default size, then takes the window's
    default = size(A)
    rex("focus", "block:" + A)
    check("a shown terminal takes the window's size", wait(lambda: size(A) != default), (default, size(A)))
    time.sleep(1)
    wide, tall = size(A)
    B = made("split", "-b", "block:" + A, "--split=below", "--ratio", "30")
    check("split below: the window resizes the anchor", wait(lambda: size(A)[1] < tall - 5), (size(A), tall))
    check("split below with --ratio 30", wait(lambda: 0.2 < size(B)[1] / (size(A)[1] + size(B)[1]) < 0.4), (size(A), size(B)))
    check("split focuses the new block", focused(B), status())
    C = made("split", "-b", "block:" + A, "--split=left", "--focus=false")
    check("split left: the window halves the width", wait(lambda: size(A)[0] < wide * 0.6 and size(C)[0] < wide * 0.6), (size(A), size(C)))
    check("--focus=false keeps the focus", status().get("focused_pane") == pane_of(B), status())
    intact("after splits")

    # focus
    rex("focus", "block:" + A)
    check("focus BLOCK", focused(A), status())
    rex("focus", "left")
    check("focus left", focused(C), status())
    rex("focus", "left")
    check("focus left stops at the edge", focused(C), status())
    rex("focus", "right", "--wrap")
    check("focus right", focused(A), status())
    rex("focus", "right", "--wrap")
    check("focus right --wrap", focused(C), status())
    order = flat({"x": {"y": document_layout()[status()["space"]][status()["tab"]]}})
    rex("focus", "next")
    check("focus next", focused(order[1]), (order, status()))
    rex("focus", "prev")
    rex("focus", "prev")
    check("focus prev stops at the start", focused(order[0]), (order, status()))
    rex("focus", "prev", "--wrap")
    check("focus prev --wrap", focused(order[-1]), (order, status()))
    lua("rex.session.focus_block{ block_id = 'block:%s' }" % A)
    check("lua focus_block", focused(A), status())
    lua("rex.session.focus_next_pane{}")
    check("lua focus_next_pane", focused(order[order.index(A) + 1]), status())
    lua("rex.session.focus_previous_pane{}")
    check("lua focus_previous_pane", focused(A), status())
    lua("rex.session.focus_direction{ direction = 'below' }")
    check("lua focus_direction", focused(B), status())
    lua("rex.session.focus_direction{ direction = 'below', wrap = true }")
    check("lua focus_direction wrap", wait(lambda: status().get("focused_pane") in (pane_of(A), pane_of(C))), status())

    # zoom
    rex("zoom", "block:" + A, "--on")
    check("zoom --on", wait(lambda: zoomed() == pane_of(A) and size(A)[0] > wide * 0.9), (zoomed(), size(A)))
    rex("zoom", "block:" + A, "--on")
    time.sleep(0.5)
    check("zoom --on twice stays zoomed", zoomed() == pane_of(A), zoomed())
    rex("zoom", "block:" + A, "--off")
    check("zoom --off", wait(lambda: zoomed() != pane_of(A) and size(A)[0] < wide * 0.6), (zoomed(), size(A)))
    lua("rex.session.zoom_block{ block_id = 'block:%s', zoom = true }" % B)
    check("lua zoom_block", wait(lambda: zoomed() == pane_of(B)), zoomed())
    lua("rex.session.zoom_block{ block_id = 'block:%s', zoom = false }" % B)
    check("lua zoom_block off", wait(lambda: zoomed() != pane_of(B)), zoomed())

    # move, swap, resize
    rex("move", "block:" + C, "below", "block:" + B, "--ratio", "50")
    check("move", wait(lambda: size(C)[0] > wide * 0.9 and abs(size(C)[1] - size(B)[1]) <= 1 and size(C)[1] < size(A)[1] / 2),
          (size(A), size(B), size(C)))
    intact("after move")
    before = size(A), size(C)
    rex("swap", "block:" + A, "block:" + C)
    check("swap in one window", wait(lambda: abs(size(C)[1] - before[0][1]) <= 1 and abs(size(A)[1] - before[1][1]) <= 1),
          (before, size(A), size(C)))
    intact("after swap")
    lua("rex.session.resize_pane{ direction = 'vertical', before_block_id = 'block:%s', after_block_id = 'block:%s', ratio = 0.8 }" % (C, B))
    check("lua resize_pane", wait(lambda: size(C)[1] > size(B)[1] * 2.5), (size(C), size(B)))
    intact("after resize")

    # windows and sessions
    D = made("window", "new", "-s", "alpha", "two")
    check("window new shows the window", wait(lambda: status().get("tab") == tab_of(D)), (status(), layout()))
    one, two = tab_of(A), tab_of(D)
    rex("window", "focus", "prev")
    check("window focus prev", wait(lambda: status().get("tab") == one), status())
    rex("window", "focus", "prev")
    time.sleep(0.5)
    check("window focus prev stops at the start", status().get("tab") == one, status())
    rex("window", "focus", "prev", "--wrap")
    check("window focus --wrap", wait(lambda: status().get("tab") == two), status())
    rex("window", "focus", "next", "--wrap")
    check("window focus next --wrap", wait(lambda: status().get("tab") == one), status())
    rex("window", "focus", "-s", "alpha", "two")
    check("window focus WINDOW", wait(lambda: status().get("tab") == two), status())
    lua("rex.session.focus_previous_window{}")
    check("lua focus_previous_window", wait(lambda: status().get("tab") == one), status())
    lua("rex.session.focus_next_window{}")
    check("lua focus_next_window", wait(lambda: status().get("tab") == two), status())

    rex("swap", "block:" + C, "block:" + D)
    check("swap across windows", wait(lambda: tab_of(C) == two and tab_of(D) == one), layout())
    intact("after swap across windows")
    rex("window", "move", "-s", "alpha", "two", "--index", "1")
    check("window move --index", wait(lambda: list(layout()[status()["space"]])[0] == two), layout())
    E = made("new", "beta", "--window", "solo")
    wait(lambda: E in flat(layout()))
    rex("window", "move", "-s", "alpha", "two", "--to", "beta")
    beta = [k for k, v in layout().items() if any(E in t for t in v.values())][0]
    check("window move --to", wait(lambda: two in layout()[beta]), layout())
    intact("after window move --to")
    names = lambda: [x["name"] for x in listing()["spaces"] if x["name"] in ("alpha", "beta")]
    rex("session", "move", "beta", "--before", "alpha")
    check("session move", wait(lambda: names() == ["beta", "alpha"]), names())
    rex("session", "rename", "beta", "gamma")
    check("session rename", wait(lambda: "gamma" in [x["name"] for x in listing()["spaces"]]), listing())
    intact("after session changes")

    # the remaining short forms, flags and window calls
    tab_name = lambda t: [x["name"] for sp in listing()["spaces"] for x in sp["tabs"] if x["id"] == t]
    rex("block", "focus", "block:" + A)
    check("block focus", focused(A), status())
    home = status()["tab"]
    rex("block", "focus", "-s", "gamma", "-w", tab_of(E), "block:" + E)
    check("block focus -s -w in another session", focused(E), status())
    alpha = next(x["id"] for x in listing()["spaces"] if x["name"] == "alpha")
    F = made("window", "new", "-s", "alpha", "extra")
    wait(lambda: F in flat(layout()))
    second = tab_of(F)
    rex("focus", "-s", "alpha", "window:" + second)
    check("focus -s WINDOW", wait(lambda: status().get("tab") == second), status())
    rex("focus", "-s", "alpha", "-w", home, "block:" + A)
    check("focus -s -w BLOCK", focused(A), status())
    rex("block", "zoom", "-s", "alpha", "-w", home, "-b", "block:" + A)
    check("block zoom toggles on", wait(lambda: zoomed() == pane_of(A)), zoomed())
    rex("zoom", "-b", "block:" + A)
    check("zoom toggles off", wait(lambda: zoomed() != pane_of(A)), zoomed())
    pair = leaves(next(t["root"] for sp in doc()["spaces"] for t in sp["tabs"] if t["id"] == home))
    other = next(x for x in pair if x != A)
    before = size(A), size(other)
    rex("block", "swap", "-s", "alpha", "-w", home, "block:" + A, "block:" + other)
    check("block swap", wait(lambda: abs(size(A)[0] - before[1][0]) <= 1 and abs(size(A)[1] - before[1][1]) <= 1),
          (before, size(A), size(other)))
    intact("after block swap")
    rex("window", "rename", "-s", "alpha", home, "renamed")
    check("window rename reaches the window", wait(lambda: tab_name(home) == ["renamed"]), tab_name(home))
    rex("window", "move", "-s", "alpha", home, "--index", "1", "--focus")
    check("window move --focus", wait(lambda: status().get("tab") == home), status())
    rex("session", "move", "alpha", "--index", "1")
    check("session move --index", wait(lambda: listing()["spaces"].index(next(x for x in listing()["spaces"] if x["name"] == "alpha"))
                                       < listing()["spaces"].index(next(x for x in listing()["spaces"] if x["name"] == "gamma"))),
          [x["name"] for x in listing()["spaces"]])
    rex("session", "move", "alpha", "--after", "gamma")
    order = lambda: [x["name"] for x in listing()["spaces"] if x["name"] in ("alpha", "gamma")]
    check("session move --after", wait(lambda: order() == ["gamma", "alpha"]), order())
    check("client ls", json.loads(rex("client", "ls", "--json"))["clients"][0]["client_id"] == "client:dactyl-window")
    check("client inspect", "pane.zoom" in rex("client", "inspect", "--json"))
    rex("do", "pane.zoom", "-b", "block:" + A)
    check("do window command -b", wait(lambda: zoomed() == pane_of(A)), zoomed())
    rex("do", "pane.zoom", "-b", "block:" + A)
    check("do window command again", wait(lambda: zoomed() != pane_of(A)), zoomed())
    # a new block in a session the window is not showing leaves it where it is
    gamma = next(x["id"] for x in listing()["spaces"] if x["name"] == "gamma")
    opened = []

    def stays(name, make):
        rex("focus", "block:" + A)
        focused(A)
        addr = make()
        opened.append(addr)
        wait(lambda: addr in flat(layout()))
        time.sleep(1)
        now = status()
        check(name, (now.get("tab"), now.get("focused_pane")) == (home, pane_of(A)), (now.get("tab"), now.get("focused_pane")))

    stays("split -s another session stays put", lambda: made("split", "-s", "gamma"))
    stays("run -s another session stays put", lambda: made("run", "-s", "gamma"))
    stays("window new -s another session stays put", lambda: made("window", "new", "-s", "gamma", "away"))
    stays("block new -b in another session stays put",
          lambda: json.loads(rex("block", "new", "-b", "block:" + E, "--json", "com.superlogical.terminal.shell",
                                 '{"argv":["sleep","600"]}'))["block_ids"][0][6:])
    stays("lua new_window in another session stays put",
          lambda: json.loads(lua("return rex.session.new_window{ session_id = 'session:%s', layout = rex.layout.block{ "
                                 "flavor = 'com.superlogical.terminal.shell', options = { command = { 'sleep', '600' } } } }"
                                 % gamma))["block_ids"][0][6:])
    stays("new session stays put", lambda: made("new", "delta"))
    opened.append(made("split", "-b", "block:" + E, "--focus"))
    check("--focus switches to another session", focused(opened[-1]), status())
    rex("focus", "block:" + A)
    focused(A)
    opened.append(made("run"))
    check("run in the shown session opens a focused tab", focused(opened[-1]) and tab_of(opened[-1]) != home,
          (status(), layout()))
    for addr in opened:
        rex("block", "close", "block:" + addr, ok=False)
    rex("focus", "block:" + A)
    focused(A)

    window_of_c = "window:" + second
    lua("rex.session.focus_window{ window_id = '%s' }" % window_of_c)
    check("lua focus_window", wait(lambda: status().get("tab") == window_of_c[7:]), status())
    # a window with one pane has nothing to zoom
    window_of_c = "window:" + home
    rex("focus", "block:" + A)
    lua("rex.session.zoom_block{ window_id = '%s', zoom = true }" % window_of_c)
    check("lua zoom_block by window", wait(lambda: zoomed() is not None), zoomed())
    lua("rex.session.zoom_block{ window_id = '%s', zoom = false }" % window_of_c)
    check("lua zoom_block by window off", wait(lambda: zoomed() is None), zoomed())
    check("lua list_clients", "client:dactyl-window" in lua("return rex.session.list_clients{}"))

    rex("do", "-e", "rex.session.focus_block{ block_id = 'block:%s' }" % other)
    check("rex do reaches the window without a flag", focused(other), status())

    # two edits at once
    rex("focus", "block:" + A)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        for round_ in range(3):
            count = len(live())
            got = list(pool.map(lambda d: made("split", "-b", "block:" + A, "--split=" + d, "--focus=false"),
                                ("right", "below")))
            check("two splits at once, round %d" % (round_ + 1), wait(lambda: set(got) <= set(flat(layout()))), (got, layout()))
            intact("after two splits at once, round %d" % (round_ + 1))
            for addr in got:
                rex("block", "close", "block:" + addr)
    # one edit straight after another, with no time for the window to answer
    X = made("split", "-b", "block:" + A, "--split=right", "--focus=false")
    rex("move", "block:" + X, "below", "block:" + A)
    rex("swap", "block:" + X, "block:" + B)
    intact("after three edits in a row")

    # edits while the window itself rewrites the document
    def window_edits():
        app("do", "tab.new")
        app("do", "pane.split", '{"direction":"right"}')
        app("do", "pane.split", '{"direction":"down"}')

    for round_ in range(3):
        count = len(live())
        spaces = set(layout())
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            theirs = pool.submit(window_edits)
            got = []
            for d in ("right", "below"):
                got.append(made("split", "-b", "block:" + A, "--split=" + d, "--focus=false"))
                rex("swap", "block:" + got[-1], "block:" + B)
                rex("move", "block:" + got[-1], "left", "block:" + A)
            theirs.result()
        check("window edits and rex edits at once, round %d: all started" % (round_ + 1),
              wait(lambda: len(live()) == count + 5), (count, len(live())))
        intact("window edits and rex edits at once, round %d" % (round_ + 1))
        def kept():
            order = leaves(next(t["root"] for sp in doc()["spaces"] for t in sp["tabs"] if A in leaves(t["root"])))
            return set(got) <= set(order) and order.index(got[-1]) == order.index(A) - 1
        check("rex's last move survives, round %d" % (round_ + 1), wait(kept), (got, A, document_layout()))
        check("no session lost, round %d" % (round_ + 1), spaces <= set(layout()), (spaces, layout()))
    installed = run(os.path.join(s.app_home, "dactyl", "lua", "dactyl-lua"), "do", "-e", "return rex.session.list{}")
    check("the installed lua runner works", installed.returncode == 0 and "alpha" in installed.stdout, installed.stderr)
    errors = status().get("errors")
    check("the window reports no errors", not errors, errors)
finally:
    print("passed: %d, failed: %d" % (passed, failed))
    s.close()
sys.exit(1 if failed else 0)
