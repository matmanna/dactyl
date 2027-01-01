#!/usr/bin/env python3
"""runs a page and its devtools in two pseudo-terminals, against a real chromium and pages served from this process
    real-devtools-test.py    exits 0 with "skipped" when no chromium is installed, or one without devtools for a pane
"""
import http.server
import importlib.machinery
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import chrome  # noqa: E402
import devtools  # noqa: E402
import pagelog  # noqa: E402
sys.path.insert(0, os.path.join(HERE, "../../../compat/rex-cli"))
import weblinks  # noqa: E402

loader = importlib.machinery.SourceFileLoader("real", os.path.join(HERE, "real-test.py"))
real = importlib.util.module_from_spec(importlib.util.spec_from_loader("real", loader))
loader.exec_module(real)

SCRIPT = """console.log("ready", {rooms: 2, open: ["a", "b"]});
console.warn("slow \\u001b[31mred\\u001b[0m\\nerror   forged line");
fetch("/api/rooms?floor=2").then((r) => r.json());
fetch("/api/login", {method: "POST", body: "password=hunter2", headers: {Authorization: "Bearer zzz", "X-Trace": "t1"}});
fetch("/api/none");
setTimeout(function late() { null.name; }, 30);
"""
PAGE = "<!doctype html><title>%s</title><link rel=icon href=data:,><h1>rooms</h1><script src=/app.js></script>"


class Site(http.server.BaseHTTPRequestHandler):
    def give(self, code, kind, body, **more):
        self.send_response(code)
        for name, value in {"Content-Type": kind, "Content-Length": str(len(body.encode())), **{k.replace("_", "-"): v for k, v in more.items()}}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body.encode())

    def do_GET(self):
        path = self.path.partition("?")[0]
        if path in ("/a", "/b"):
            self.give(200, "text/html", PAGE % path[1:])
        elif path == "/app.js":
            self.give(200, "text/javascript", SCRIPT)
        elif path == "/api/rooms":
            self.give(200, "application/json", json.dumps([{"room": n} for n in range(3)]))
        else:
            self.give(404, "text/plain", "nothing here")

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.give(200, "application/json", '{"in": true}', Set_Cookie="sid=s3cret")

    def log_message(self, *args):
        pass


# the devtools pane's program, which also writes down what its devtools are at. they can have trouble to leave the address that docks them:
# twice and always end at it again, never gets no answer, badly gets an error
WATCHED = """import json, os, runpy, sys, time
sys.dont_write_bytecode = True
sys.path.insert(0, %r)
import devtools
trouble, seen = os.environ["TROUBLE"], os.environ["SEEN"]
right, send, poll, went = devtools.undocked, devtools.Link.send, devtools.Devtools.poll, []


def undocked(url):
    went.append(url)
    if trouble == "always" or trouble == "twice" and len(went) < 3:
        return url
    return right(url)


def note(result, error):
    value = ((result or {}).get("result") or {}).get("value")
    if value:
        with open(seen + ".new", "w") as f:
            json.dump({**value, "went": len(went)}, f)
        os.replace(seen + ".new", seen)


def watch(self, now):
    poll(self, now)
    pane = self.browser
    if pane.tab and pane.tab.session and now - getattr(self, "noted", 0) > 0.1:
        self.noted = now
        send(pane.chrome, "Runtime.evaluate", {"expression": %r, "awaitPromise": True, "returnByValue": True}, pane.tab.session, note)
        pane.later.append((now + 0.1, lambda: None))


devtools.undocked, devtools.Devtools.poll = undocked, watch


def fails(self, method, params=None, session=None, then=None):
    if method != "Page.navigate":
        send(self, method, params, session, then)
    elif trouble == "badly":
        then({"errorText": "net::ERR_ABORTED"}, None)


if trouble in ("never", "badly"):
    devtools.Link.send = fails
runpy.run_path(%r, run_name="__main__")
"""
STATE = """(async () => {
  const all = [];
  const go = (root) => { for (const e of root.querySelectorAll("*")) { all.push(e); if (e.shadowRoot) go(e.shadowRoot); } };
  go(document);
  if (!all.some((e) => e.matches(".close-devtools"))) return;
  const ui = await import("./ui/legacy/legacy.js");
  let at = document.activeElement;
  while (at?.shadowRoot?.activeElement) at = at.shadowRoot.activeElement;
  const tab = all.find((e) => e.getAttribute("role") === "tab" && e.getBoundingClientRect().width > 0)?.getBoundingClientRect();
  return {
    tab: tab && [(tab.x + tab.width / 2) / innerWidth, (tab.y + tab.height / 2) / innerHeight], docked: location.search.includes("can_dock"), ready: /userActivation/.test(InspectorFrontendHost.setIsDocked), soft: ui.ContextMenu.ContextMenu.useSoftMenu,
    menu: all.filter((e) => e.getAttribute("role")?.startsWith("menuitem")).length, close: all.some((e) => e.matches(".close-devtools") && e.getBoundingClientRect().width > 0),
    types: at?.getAttribute("aria-label") ?? "", found: all.find((e) => e.matches(".filtered-list-widget-item.selected"))?.textContent ?? "",
  };
})()"""


def watched(env, page, trouble=""):
    """a devtools pane and a function for what its devtools are at"""
    program, seen = env["HOME"] + "/watched.py", f"{env['HOME']}/seen-{trouble}"
    with open(program, "w") as f:
        f.write(WATCHED % (HERE, STATE, real.BROWSER))
    plain, real.BROWSER = real.BROWSER, program
    pane = real.Pane({**env, "TROUBLE": trouble, "SEEN": seen}, ["devtools", str(page.pid)])
    real.BROWSER = plain

    def at(name):
        try:
            with open(seen) as f:
                return json.load(f)[name]
        except FileNotFoundError:
            return None
    return pane, at


def palette(tools, at, page):
    """asks for the command menu until it is there: devtools hear no keys at first"""
    asked = [0.0]

    def there():
        if at("types") == "Quick open prompt":
            return True
        if time.time() - asked[0] > 2:
            asked[0] = time.time()
            tools.keys(b"\x1b[27;6;80~")
    until("the command menu opens", there, page, tools)


def right_click(tools, at, page):
    until("the devtools have tabs", lambda: at("tab"), page, tools)
    x, y = at("tab")
    tools.keys(b"\x1b[<2;%d;%dM\x1b[<2;%d;%dm" % ((x * real.COLS + 1, y * real.ROWS + 1) * 2))
    until("a right click shows a menu", lambda: at("menu") and at("soft"), page, tools)
    tools.keys(b"\x1b")
    until("and escape closes it", lambda: at("menu") == 0, page, tools)


def fills(pane):
    """whether devtools begin in the corner of their pane. docked ones leave it empty"""
    if not pane.pictures:
        return False
    rows, step = real.rows_of(pane.last)
    return len({bytes(row[x:x + step]) for row in rows[:len(rows) // 12] for x in range(0, len(row) // 5 // step * step, step)}) > 8


def both(*panes):
    """reads the terminals of all the panes, or the one that is not read would stop"""
    for pane in panes:
        if pane.code is None:
            pane.pump(0.01)


def until(what, test, *panes, seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        both(*panes)
        if test():
            print("ok  ", what)
            return
    sys.exit(f"FAIL {what}: titles {[p.title for p in panes]}, pictures {[[(d['width'], d['height']) for d in p.pictures[-6:]] for p in panes]}, exits {[p.code for p in panes]}")


def wait(seconds, *panes):
    end = time.time() + seconds
    while time.time() < end:
        both(*panes)


def check(what, got, want):
    if got != want:
        sys.exit(f"FAIL {what}: {got!r}, wanted {want!r}")
    print("ok  ", what)


def ask(env, page, request, *others):
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(f"{env['XDG_RUNTIME_DIR']}/dactyl-browser/{page.pid}.sock")
        s.sendall(json.dumps(request).encode() + b"\n")
        s.setblocking(False)
        said, end = b"", time.time() + 20
        while not said.endswith(b"\n") and time.time() < end:
            both(page, *others)
            try:
                more = s.recv(1 << 16)
                if not more:
                    break
                said += more
            except BlockingIOError:
                pass
    return json.loads(said or b"null")


def processes(profile):
    out = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout
    return sum(profile in line and "--type=renderer" in line for line in out.splitlines())


def listening(pid):
    """the tcp ports a process and its children listen on"""
    try:
        said = subprocess.run(["ss", "-Hltnp"], capture_output=True, text=True).stdout
    except FileNotFoundError:
        return None
    tree, grown = {pid}, True
    rows = [tuple(map(int, line.split())) for line in subprocess.run(["ps", "-eo", "pid=,ppid="], capture_output=True, text=True).stdout.splitlines()]
    while grown:
        more = {p for p, parent in rows if parent in tree} - tree
        grown = bool(more)
        tree |= more
    return [line for line in said.splitlines() if any(f"pid={p}," in line for p in tree)]


def main():
    if not chrome.find():
        print("skipped: no chromium is installed")
        return 0
    scratch = tempfile.mkdtemp(prefix="dactyl-browser-test-")
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f"http://127.0.0.1:{server.server_address[1]}"
    env = {"PATH": os.environ["PATH"], "HOME": scratch, "XDG_CONFIG_HOME": scratch + "/config", "XDG_STATE_HOME": scratch + "/state", "XDG_RUNTIME_DIR": scratch + "/run",
           "TERM": "xterm-256color", "LANG": "C.UTF-8"}
    for name in ("DACTYL_BROWSER_CHROME", "CHROME"):
        if os.environ.get(name):
            env[name] = os.environ[name]
    os.makedirs(env["XDG_RUNTIME_DIR"], mode=0o700)
    os.environ.clear()
    os.environ.update(env)
    page, tools = real.Pane(env, site + "/a"), None
    try:
        until("the page is there", lambda: page.title == "a" and page.pictures, page)
        profile = env["XDG_STATE_HOME"] + "/dactyl/browser/profile"
        wait(1, page)
        plain = processes(profile)

        # with no devtools
        said = ask(env, page, {"do": "console"})
        texts = [(m["level"], m["text"]) for m in said["messages"]]
        check("the console is there without devtools, with objects written out", texts[0], ("log", 'ready {rooms: 2, open: Array(2)}'))
        check("and an error with its place in the source", [(m["level"], m["text"].splitlines()[0], m["at"]) for m in said["messages"] if "TypeError" in m["text"]],
              [("error", "Uncaught TypeError: Cannot read properties of null (reading 'name')", f"{site}/app.js:6:35")])
        shown = pagelog.console_text(said)
        check("a page cannot write to the terminal or forge a line", ("\x1b" in shown, [line for line in shown.splitlines() if line.startswith("error   forged")]), (False, []))
        said = ask(env, page, {"do": "console", "errors": True, "count": 1})
        check("only the newest error", (len(said["messages"]), said["older"] > 0), (1, True))
        said = ask(env, page, {"do": "network"})
        check("requests from before anything recorded them have no number", ({r["number"] for r in said["requests"]}, said["whole"], f"{site}/api/rooms?floor=2" in [r["url"] for r in said["requests"]]), ({None}, False, True))
        check("one request needs a recording", ask(env, page, {"do": "request", "number": 99})["ok"], False)
        said = ask(env, page, {"do": "network", "reload": True})
        rows = {r["url"].removeprefix(site): r for r in said["requests"]}
        check("a reload records all of them", (said["whole"], sorted(rows), rows["/api/none"]["status"], rows["/api/login"]["method"]),
              (True, ["/a", "/api/login", "/api/none", "/api/rooms?floor=2", "/app.js"], 404, "POST"))
        check("only the failed ones", [r["url"].removeprefix(site) for r in ask(env, page, {"do": "network", "failed": True})["requests"]], ["/api/none"])
        login = {"do": "request", "number": rows["/api/login"]["number"]}
        found = ask(env, page, login)["request"]
        text = json.dumps(found) + pagelog.request_text(found)
        check("what signs a person in is left out", [word in text for word in ("zzz", "hunter2", "s3cret", "t1", '{"in": true}')], [False, False, False, True, True])
        text = pagelog.request_text(ask(env, page, {**login, "private": True})["request"])
        check("until it is asked for", [word in text for word in ("Bearer zzz", "password=hunter2", "sid=s3cret")], [True, True, True])
        check("and nothing else was started for that", processes(profile), plain)

        # the pane
        check("a command is told to open them", ask(env, page, {"do": "devtools"}), {"ok": True, "open": True})
        second = threading.Thread(target=lambda: answers.append(weblinks.ask(f"{env['XDG_RUNTIME_DIR']}/dactyl-browser/{page.pid}.sock", {"do": "devtools"}, 20)))
        answers = []
        second.start()
        wait(1.5, page)
        check("another that comes meanwhile waits", answers, [])
        tools, at = watched(env, page)
        refused = devtools.TOO_OLD[:12].encode()
        until("devtools fill their own pane, or say why not", lambda: refused in tools.out or tools.pictures and tools.pictures[-1]["rows"] == real.ROWS and (tools.pictures[-1]["width"], tools.pictures[-1]["height"]) == (real.COLS * real.CELL_W, real.ROWS * real.CELL_H), page, tools)
        if refused in tools.out:
            print("skipped the rest: this chromium does not show its devtools")
            return 0
        until("which answers the one that waited", lambda: answers, page, tools)
        check("with nothing left to open", answers, [{"ok": True, "open": False}])
        until("and are named after the page", lambda: tools.title == "DevTools - a", page, tools)
        ports = listening(os.getpid())
        if ports is None:
            print("skipped: ss is not installed, so open ports are not looked for")
        else:
            check("no port is open but the one these pages come from", [f"{site[7:]} " in line for line in ports], [True])
        check("the socket is for this user only", os.stat(f"{env['XDG_RUNTIME_DIR']}/dactyl-browser/{page.pid}.sock").st_mode & 0o777, 0o600)
        check("a second pane is refused", ask(env, page, {"do": "devtools-pane"}, tools)["ok"], False)
        until("they fill it from its corner", lambda: fills(tools), page, tools)
        until("and are set up", lambda: at("ready"), page, tools)
        palette(tools, at, page)
        tools.keys(b"\x1b")
        until("and closes", lambda: at("types") not in (None, "Quick open prompt"), page, tools)
        right_click(tools, at, page)
        tools.keys(b"\x1b[27;6;68~")
        palette(tools, at, page)
        check("the key that docks them gives them no button to close", (at("close"), at("docked")), (False, False))
        tools.keys(b"Show Console")
        until("which finds the console", lambda: at("found").startswith("Show Console"), page, tools)
        tools.keys(b"\r")
        until("and goes to its prompt", lambda: at("types") == "Console prompt", page, tools)
        tools.keys(b"document.title = 'typed ' + document.querySelector('h1').textContent\r")
        until("an expression typed in the console runs in the page", lambda: page.title == "typed rooms", page, tools)
        until("and the devtools follow its title", lambda: tools.title == "DevTools - typed rooms", page, tools)
        tools.keys(b"copy('from the console')\r")
        until("copy() fills the clipboard", lambda: b"\x1b]52;c;ZnJvbSB0aGUgY29uc29sZQ==" in tools.out, page, tools)
        tools.keys(b"\x12")
        until("ctrl-r in the devtools loads the page again", lambda: page.title == "a", page, tools)

        def recorded():
            said = ask(env, page, {"do": "network"}, tools)
            return said["whole"] and len(said["requests"]) == 5
        until("with devtools the requests are recorded", recorded, page, tools)
        page.keys(b"\x0c")
        page.keys(f"{site}/b\r".encode())
        until("they follow the page to another address", lambda: page.title == "b" and tools.title == "DevTools - b", page, tools)
        check("whose console starts anew", [m["text"].split()[0] for m in ask(env, page, {"do": "console"}, tools)["messages"]].count("ready"), 1)
        ask(env, page, {"open": site + "/a"}, tools)
        until("and to another tab", lambda: page.title == "a" and tools.title == "DevTools - a", page, tools)
        until("which are set up too", lambda: at("ready") and fills(tools), page, tools)
        drawn = len(tools.pictures)
        page.keys(b"\x1b[5;3~")
        until("and back", lambda: page.title == "b" and tools.title == "DevTools - b" and len(tools.pictures) > drawn, page, tools)
        page.keys(b"\x17")
        until("a tab that closes takes its own along", lambda: page.title == "a" and tools.title == "DevTools - a", page, tools)
        page.keys(b"\x1b[24~")
        until("f12 in the page closes the pane", lambda: tools.code is not None, page, tools)
        check("with no complaint", (tools.code, tools.out.rstrip().endswith(b"\x1b[?1049l")), (0, True))
        until("and ends what drew them", lambda: processes(profile) <= plain, page)
        page.keys(b"\x1b[24~")
        until("with no window to split, f12 says so", lambda: b"Devtools need a pane of a Dactyl window" in page.out, page)

        tools = real.Pane(env, ["devtools", str(page.pid)])
        until("they open again", lambda: tools.title == "DevTools - a" and tools.pictures, page, tools)
        until("in all of the pane", lambda: fills(tools), page, tools)
        tools.keys(b"\x1b[24~")
        until("f12 in the devtools closes them too", lambda: tools.code is not None, page, tools)
        tools = real.Pane(env, ["devtools", str(page.pid)])
        until("and again", lambda: tools.title == "DevTools - a" and tools.pictures, page, tools)
        tools.keys(b"\x1b[24~")
        until("and close", lambda: tools.code is not None, page, tools)
        for trouble, docked, went in (("twice", False, devtools.UNDOCKS), ("always", True, devtools.UNDOCKS), ("never", True, 2), ("badly", True, 2)):
            tools, at = watched(env, page, trouble)
            until(f"devtools that leave a docked address {trouble} are set up", lambda: at("ready"), page, tools)
            check("where they should be", (at("docked"), at("went")), (docked, went))
            right_click(tools, at, page)
            if not docked:
                until("and fill their pane", lambda: fills(tools), page, tools)
            tools.keys(b"\x1b[24~")
            until("and close", lambda: tools.code is not None, page, tools)
            check("once and for all", at("went"), went)
        tools = real.Pane(env, ["devtools", str(page.pid)])
        until("they open once more", lambda: tools.title == "DevTools - a" and tools.pictures, page, tools)
        page.keys(b"\x11")
        until("they go with the page's pane", lambda: tools.code is not None and page.code is not None, page, tools)
        tools = real.Pane(env, ["devtools", str(page.pid)])
        until("devtools for a page that is gone say so", lambda: b"The page these devtools were for is closed." in tools.out, tools)
        tools.keys(b"x")
        until("and a key closes them", lambda: tools.code is not None, tools)
    finally:
        for pane in filter(None, (tools, page)):
            pane.end()
        server.shutdown()
        shutil.rmtree(scratch, ignore_errors=True)
    print("passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
