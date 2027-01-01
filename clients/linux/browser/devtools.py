"""chromium's own devtools in a pane beside the page

the browser that draws the page also runs its devtools, as one more page of its own. the devtools pane is another process: it
joins the browser's socket, gets the pictures of that page and sends it the mouse and keys. nothing listens on a port
"""
import json
import math
import os
import selectors
import socket
import subprocess
import sys
import time

import chrome
import pagelog
import pagetools

SCHEME = "devtools://"
# a pane that was asked for and has not joined by now is not coming
OPENING = 8
USED = 10
# bytes that may wait for a devtools pane that does not read them
BEHIND = 64 << 20
# a page keeps these open
LASTING = ("EventSource", "WebSocket")
# times to leave an address that docks devtools before they are taken as they are
UNDOCKS = 3
# seconds until a way to another address counts as failed
LANDS = 3
TOO_OLD = "This browser cannot show its devtools here. A newer version of it can."
# what the devtools pane may ask of its own pages
ALLOWED = ("Page.enable", "Page.navigate", "Page.resetNavigationHistory", "Page.reload", "Page.bringToFront", "Page.startScreencast", "Page.stopScreencast", "Page.screencastFrameAck",
           "Page.captureScreenshot", "Page.handleJavaScriptDialog", "Runtime.evaluate", "Input.", "Emulation.")

# run at each load of a devtools page, and true when it is done, or false when they stay docked. its menus and its clipboard are the window's own otherwise, and there is no window.
# its address when that has can_dock: devtools then keep a place for the page beside them, and cannot go to another address themselves
SETUP = """(() => {
  const stays = /[?&]can_dock=/.test(location.search);
  if (window.%(name)s) return;
  if (%(undock)s && stays) return location.href;
  let last = "";
  const host = window.InspectorFrontendHost, copy = host.copyText, dock = host.setIsDocked;
  host.copyText = function (text) { last = String(text ?? ""); return copy.call(this, text); };
  addEventListener("copy", (e) => { last = e.clipboardData?.getData("text/plain") || last; });
  Object.defineProperty(window, "%(name)s", { value: () => { const text = last; last = ""; return text; } });
  // heard only once the devtools are all there, so it is said before whatever can open a menu
  for (const kind of ["pointerdown", "keydown", "contextmenu"]) addEventListener(kind, () => DevToolsAPI.setUseSoftMenu(true), true);
  // docked ones show nothing before they have docked
  if (!stays) import("./ui/legacy/legacy.js").then((ui) => { ui.DockController.DockController.prototype.setDockSide = () => {}; }).catch(() => {});
  // for a chromium that names these otherwise: devtools that a key docked load again, and are undocked then
  host.setIsDocked = function (docked, done) {
    dock.call(this, false, done);
    if (docked && !stays && navigator.userActivation.isActive) location.reload();
  };
  return new Promise((done) => dock.call(host, false, () => done(!stays)));
})()"""


def undocked(url):
    """the address of the same devtools without the offer of a place in the page's window"""
    head, mark, query = url.partition("?")
    return head + mark + "&".join(part for part in query.split("&") if part.partition("=")[0] != "can_dock")


class Refused(Exception):
    pass


class Link:
    """the devtools pane's end. it is used like a chromium"""

    def __init__(self, pid):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(5)
        said = b""
        try:
            self.sock.connect(os.path.join(folder(), f"{pid}.sock"))
            self.sock.sendall(b'{"do": "devtools-pane"}\n')
            while not said.endswith(b"\n"):
                more = self.sock.recv(1)
                if not more:
                    break
                said += more
            answer = json.loads(said or b"{}")
        except (OSError, ValueError):
            raise Refused("The page these devtools were for is closed.")
        if not answer.get("ok"):
            raise Refused(answer.get("why") or "The page these devtools were for is closed.")
        self.sock.settimeout(None)
        self.inp = self.sock.fileno()
        self.buf, self.last, self.then = b"", 0, {}

    def send(self, method, params=None, session=None, then=None):
        self.last += 1
        message = {"id": self.last, "method": method, "params": params or {}}
        if session:
            message["sessionId"] = session
        if then:
            self.then[self.last] = then
        try:
            self.sock.sendall(json.dumps(message, separators=(",", ":")).encode() + b"\0")
        except OSError:
            raise chrome.Closed()

    def read(self):
        try:
            data = self.sock.recv(1 << 20, socket.MSG_DONTWAIT)
        except BlockingIOError:
            return []
        except OSError:
            raise chrome.Closed()
        if not data:
            raise chrome.Closed()
        self.buf += data
        *whole, self.buf = self.buf.split(b"\0")
        events = []
        for raw in whole:
            message = json.loads(raw)
            then = self.then.pop(message["id"], None) if "id" in message else None
            if then:
                then(message.get("result"), message.get("error"))
            elif "method" in message:
                events.append(message)
        return events

    def close(self):
        self.sock.close()


def folder():
    state = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "dactyl", "browser")
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or state, "dactyl-browser")


class Devtools:
    """the page's end: opens devtools for the page in front, and passes on what the pane may ask of them"""

    def __init__(self, browser):
        self.browser = browser
        self.conn = None
        self.out = b""
        self.buf = b""
        # by page: the devtools page made for it, None while chromium makes it
        self.fronts = {}
        self.sessions, self.windows = set(), set()
        # pages whose devtools chromium did not make
        self.failed = set()
        self.logs = {}
        self.told = None
        # when a pane was asked for that has not joined yet, and the commands that wait for it. a clock can start at zero
        self.opening, self.waiting = None, []
        self.used = -math.inf
        self.starting = None

    @property
    def on(self):
        return self.conn is not None

    def watched(self, now):
        """whether the person works in the devtools, so the page beside them is looked at too"""
        return self.on and now - self.used < USED

    # opening and closing

    def ask(self):
        """a key or the button: the command that splits panes asks back here, as it does for the palette"""
        if self.on:
            return self.close()
        ident = os.environ.get("DC_TERMINAL_ID")
        if not ident or not os.path.isfile(pagetools.DACTYL):
            return self.browser.tools.say("Devtools need a pane of a Dactyl window")
        if self.starting and self.starting.poll() is None:
            return
        try:
            self.starting = subprocess.Popen([sys.executable, "-B", pagetools.DACTYL, "page", "devtools", "--focus", ident],
                                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        except OSError:
            self.browser.tools.say("Devtools could not be opened")

    def toggle(self, reply):
        """the answer to the command that opens and closes them, None while another one opens them: reply gets it then"""
        if self.on:
            self.close()
            return {"ok": True, "open": False}
        if self.opening is not None:
            self.waiting.append(reply)
            return None
        self.opening = time.monotonic()
        return {"ok": True, "open": True}

    def settled(self, answer):
        """the pane that was asked for is there, or is not coming"""
        self.opening = None
        waiting, self.waiting = self.waiting, []
        for reply in waiting:
            reply(answer)

    def join(self, conn):
        """a devtools pane came. False when there is one"""
        if self.on:
            return False
        conn.sendall(b'{"ok": true}\n')
        self.conn, self.out, self.buf, self.told = conn, b"", b"", None
        conn.setblocking(False)
        self.browser.sel.register(conn, selectors.EVENT_READ, self.ready)
        self.browser.hide(False)
        self.browser.redraw = True
        self.settled({"ok": True, "open": False})
        self.poll(time.monotonic())
        return True

    def close(self):
        conn, self.conn = self.conn, None
        if not conn:
            return
        self.out = self.buf = b""
        self.browser.sel.unregister(conn)
        conn.close()
        for session in self.sessions:
            self.browser.chrome.handed.pop(session, None)
        fronts, self.fronts = self.fronts, {}
        self.failed = set()
        self.sessions, self.windows = set(), set()
        for front in filter(None, fronts.values()):
            self.browser.send("Target.closeTarget", {"targetId": front})
        for log in self.logs.values():
            log.end()
        self.logs = {}
        self.browser.redraw = True

    def poll(self, now):
        """follows the page in front. with no devtools and no log there is nothing here to do"""
        if self.starting and self.starting.poll() is not None:
            proc, self.starting = self.starting, None
            said = proc.communicate()[1].decode("utf-8", "replace").strip().splitlines()
            if proc.returncode and not self.on:
                self.settled({"ok": False, "why": "devtools did not open"})
                self.browser.tools.say("Devtools did not open: " + pagetools.readable(said[-1])[:200].removeprefix("Error: ") if said else "Devtools did not open")
        if self.opening is not None and now - self.opening >= OPENING:
            self.settled({"ok": False, "why": "devtools did not open"})
        if not self.on:
            for target, log in list(self.logs.items()):
                if now > log.until:
                    log.end()
                    del self.logs[target]
            return
        tab = self.browser.tab
        if not tab or not tab.session:
            return
        if tab.target not in self.fronts:
            self.open_for(tab)
        front = self.fronts.get(tab.target)
        state = {"front": front, "all": [f for f in self.fronts.values() if f], "title": tab.title or pagetools.address(tab.url).replace("about:blank", "")}
        if tab.target in self.failed:
            state = {"front": None, "why": TOO_OLD}
            if state != self.told:
                self.told = state
                self.tell({"method": "Dactyl.failed", "params": {"why": TOO_OLD}})
        elif front and state != self.told:
            self.told = state
            self.tell({"method": "Dactyl.show", "params": state})

    def open_for(self, tab):
        self.fronts[tab.target] = None
        self.log(tab)

        def opened(result, error):
            wanted = self.on and tab.target in self.fronts
            if result and wanted:
                self.failed.discard(tab.target)
                self.fronts[tab.target] = result["targetId"]
            elif result:
                self.browser.send("Target.closeTarget", {"targetId": result["targetId"]})
            elif wanted:
                self.failed.add(tab.target)
        self.browser.send("Target.openDevTools", {"targetId": tab.target}, then=opened)

    def gone(self, target):
        """a page of the browser closed: the devtools go with their page, and the pane with devtools that closed themselves"""
        log = self.logs.pop(target, None)
        if log:
            log.end()
        self.failed.discard(target)
        if target in self.fronts:
            self.fronts.pop(target)
        elif target in self.fronts.values():
            self.fronts = {page: front for page, front in self.fronts.items() if front != target}
            if self.told and self.told["front"] == target and any(t.target == self.browser.at for t in self.browser.tabs):
                self.close()

    # the pane's side

    def tell(self, message):
        self.pass_on(json.dumps(message, separators=(",", ":")).encode())

    def pass_on(self, raw):
        if self.conn and len(self.out) > BEHIND:
            self.close()
        elif self.conn:
            self.out += raw + b"\0"
            self.flush()

    def flush(self):
        """the page must not wait for the devtools pane, so what does not fit now goes later"""
        if not self.conn:
            return
        waited = bool(self.out)
        try:
            while self.out:
                self.out = self.out[self.conn.send(self.out[:1 << 20]):]
        except BlockingIOError:
            pass
        except OSError:
            return self.close()
        if waited:
            self.browser.sel.modify(self.conn, selectors.EVENT_READ | (selectors.EVENT_WRITE if self.out else 0), self.ready)

    def ready(self):
        # the pane can be closed between the turn's look at its connection and this
        if self.conn and self.out:
            self.flush()
        if not self.conn:
            return
        try:
            data = self.conn.recv(1 << 18)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if not data:
            return self.close()
        self.buf += data
        *whole, self.buf = self.buf.split(b"\0")
        try:
            for raw in whole:
                self.asked(json.loads(raw))
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            self.close()
        if len(self.buf) > BEHIND:
            self.close()

    def asked(self, message):
        """a request of the pane goes to its own devtools pages and nowhere else"""
        ident, method, params, session = message["id"], message["method"], message.get("params") or {}, message.get("sessionId")
        fronts = [f for f in self.fronts.values() if f]

        def answer(result, error):
            if method == "Target.attachToTarget" and result and self.conn:
                self.sessions.add(result["sessionId"])
                self.browser.chrome.handed[result["sessionId"]] = self.pass_on
            elif method == "Browser.getWindowForTarget" and result:
                self.windows.add(result["windowId"])
            self.tell({"id": ident, **({"error": error} if error else {"result": result})})

        if session:
            allowed = session in self.sessions and method.startswith(ALLOWED) and (method != "Page.navigate" or str(params.get("url")).startswith(SCHEME))
        elif method in ("Target.attachToTarget", "Browser.getWindowForTarget"):
            allowed = params.get("targetId") in fronts
        else:
            allowed = method == "Browser.setWindowBounds" and params.get("windowId") in self.windows
        if not allowed:
            return self.tell({"id": ident, "error": {"code": -32000, "message": "not allowed"}})
        if method.startswith("Input."):
            self.used = time.monotonic()
        self.browser.chrome.send(method, params, session, answer)

    # for an agent

    def log(self, tab):
        log = self.logs.get(tab.target)
        if not log or log.over:
            log = self.logs[tab.target] = pagelog.Log(self.browser, tab)
        return log

    def read(self, asked, reply):
        """what a command asked of the page in front. the answer comes when chromium has given it"""
        what, tab = asked["do"], self.browser.tab
        if not tab or not tab.session or tab.url in ("", "about:blank"):
            return reply({"ok": False, "why": "no page is loaded"})
        log = self.logs.get(tab.target)
        if what == "console":
            log = self.log(tab)
            return log.when_ready(lambda: log.console(asked, reply))
        if what == "request":
            return log.when_ready(lambda: log.request(asked, reply)) if log else reply({"ok": False, "why": "nothing recorded the requests of this page"})
        if asked.get("reload") is True:
            log = self.log(tab)
            log.when_ready(lambda: self.reload(tab, log, asked, reply))
        elif log and log.whole:
            log.when_ready(lambda: log.network(asked, reply))
        else:
            self.browser.send("Runtime.evaluate", {"expression": pagelog.RESOURCES, "returnByValue": True}, tab,
                              lambda result, error: self.listed(tab, log, asked, result, reply))

    def listed(self, tab, log, asked, result, reply):
        """what the page itself knows about what it loaded before anything recorded it, then what was recorded since"""
        def got():
            try:
                rows, more = pagelog.from_page(((result or {}).get("result") or {}).get("value"), [r["url"] for r in log.requests.values()] if log else ())
            except (ValueError, TypeError, KeyError, AttributeError):
                rows, more = [], 0
            if asked.get("failed"):
                rows = [r for r in rows if (r["status"] or 0) >= 400]
            if log:
                return log.network(asked, reply, rows, more)
            fit = pagelog.fitting(rows[-pagelog.amount(asked):])
            reply({"ok": True, "url": pagelog.shown_address(tab.url), "requests": fit, "older": len(rows) - len(fit) + more, "whole": False})
        log.when_ready(got) if log else got()

    def reload(self, tab, log, asked, reply):
        """loads the page again and answers once it is at rest"""
        began = time.monotonic()
        log.whole = False
        self.browser.again(tab)

        def look():
            now = time.monotonic()
            busy = tab.loading or not log.whole or now - log.changed < pagelog.QUIET or any(r["done"] is None and r["type"] not in LASTING for r in log.requests.values())
            if log.over or not busy or now - began > pagelog.SETTLE:
                return log.network(asked, reply)
            self.browser.later.append((now + 0.1, look))
        self.browser.later.append((began + 0.3, look))
