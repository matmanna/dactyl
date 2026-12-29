"""page tools: a script that runs in a page and gives json, and where that goes

a script is a function of `page`. it runs in a world of its own: it sees the page's elements, not its variables, and the
page does not see the script's. one runs at a time, until it gives a result, escape is pressed or the page goes.
while it runs the page gets no clicks or keys. the script has
  page.on("move" | "click", (x, y) => ...)  the pointer, in the page's own pixels
  page.on("end", () => ...)                 the tool is over, however it ended
  page.element = el                         the element the result is about, which adds a picture of it
"""
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from urllib.parse import urlsplit, urlunsplit

HERE = os.path.dirname(os.path.realpath(__file__))
DACTYL = os.path.normpath(os.path.join(HERE, "..", "..", "..", "compat", "rex-cli", "dactyl"))
BUILT_IN = ("pick", "screenshot")
NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
# chromium draws no picture with a longer side
LONGEST = 16384
KEPT = 20
SHOWN = 2.5

RUN = """(() => {
  globalThis.dactylTool?.end();
  const on = {};
  const page = { element: null, on(kind, act) { on[kind] = act; } };
  let over = false, leave;
  const left = new Promise((done) => { leave = done; });
  const tool = {
    tell(kind, x, y) { if (!over) on[kind]?.(x, y); },
    end() { if (!over) { over = true; leave(null); on.end?.(); } },
  };
  globalThis.dactylTool = tool;
  return Promise.race([left, (async () => (%s
)(page))()]).then((made) => {
    tool.element = page.element instanceof Element ? page.element : null;
    const text = JSON.stringify(made ?? null);
    if (text.length > 200000) throw new Error("the result is longer than 200000 characters");
    return text;
  }).finally(() => tool.end());
})()"""

BOX = """function () {
  const box = this.getBoundingClientRect();
  return [box.x + scrollX, box.y + scrollY, box.width, box.height,
    box.x >= 0 && box.y >= 0 && box.right <= innerWidth && box.bottom <= innerHeight];
}"""

# react's development build keeps the component and the place it was written on each element, where only the page's own
# world sees them. react 18 has a file and line, react 19 a stack whose lines are those of the built file
ORIGIN = r"""function () {
  const key = Object.keys(this).find((k) => k.startsWith("__reactFiber$"));
  const fiber = key && this[key];
  if (!fiber) return null;
  const called = (type) => typeof type === "function" ? type.displayName || type.name
    : type && typeof type === "object" ? type.displayName || called(type.render ?? type.type) : "";
  const found = {};
  for (let at = fiber._debugOwner ?? fiber.return; at && !found.component; at = at._debugOwner ?? at.return) found.component = called(at.type);
  const place = fiber._debugSource;
  if (place?.fileName) found.file = place.fileName + (place.lineNumber ? ":" + place.lineNumber : "");
  else {
    for (const line of String(fiber._debugStack?.stack ?? "").split("\n")) {
      const path = line.match(/((?:https?|file|webpack-internal|rsc|about):[^\s()]*?|\([^()]*\)[^\s()]*?)(?:\?[^:]*)?:\d+:\d+\)?$/)?.[1] ?? "";
      const file = path.replace(/^[a-z-]+:\/\/[^/]*\//, "").replace(/^.*\/\.\//, "");
      if (/node_modules|\.vite\//.test(file)) continue;
      if (/\.[jt]sx$|(^|\/)src\/.*\.[mc]?[jt]s$/.test(file)) { found.file = decodeURIComponent(file); break; }
    }
  }
  return found;
}"""


def folder():
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "dactyl", "page-tools")


def own():
    """the person's own tools, by name. a file cannot take the name of a built-in tool"""
    try:
        return {n[:-3]: os.path.join(folder(), n) for n in sorted(os.listdir(folder())) if n.endswith(".js") and n[:-3] not in BUILT_IN and NAME.fullmatch(n[:-3])}
    except OSError:
        return {}


def titled(name):
    return re.sub("[-_]+", " ", name).capitalize()


def script(name):
    """the source of a tool. ValueError says why there is none"""
    path = os.path.join(HERE, "pick.js") if name == "pick" else own().get(name)
    if not path:
        raise ValueError(f"there is no page tool {name}")
    try:
        with open(path, encoding="utf-8") as f:
            return f.read(1 << 20).strip().rstrip(";")
    except (OSError, UnicodeError):
        raise ValueError(f"{path} cannot be read")


def readable(value):
    """what a page gave, without characters that do not show"""
    if isinstance(value, str):
        return "".join(c for c in value if c in "\n\t\u200c\u200d" or unicodedata.category(c) not in ("Cc", "Cf", "Co", "Cs"))
    if isinstance(value, list):
        return [readable(v) for v in value]
    if isinstance(value, dict):
        return {readable(k): readable(v) for k, v in value.items()}
    return value


def address(url):
    """a page's address without a name and password"""
    try:
        parts = urlsplit(url)
        return urlunsplit(parts._replace(netloc=parts.netloc.rpartition("@")[2]))
    except ValueError:
        return ""


def told(name, found):
    """the text an agent gets for a result"""
    at = found["url"]
    if name != "pick":
        made = found["result"]
        return f"{titled(name)} on {at}\n" + (made if isinstance(made, str) else json.dumps(made, indent=2, ensure_ascii=False))
    lines = [f"<{found['tag']}> on {at}", f"selector: {found['selector']}"]
    if found.get("component") or found.get("file"):
        lines.append("react: " + " in ".join(filter(None, (found.get("component"), found.get("file")))))
    if found["text"]:
        lines.append(f"text: {found['text']}")
    lines += [f"size: {found['box']['width']} x {found['box']['height']}", "html:", found["html"]]
    return "\n".join(lines)


def pictures():
    """the person's pictures folder, as the desktop names it"""
    named = os.environ.get("XDG_PICTURES_DIR")
    if not named:
        try:
            with open(os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "user-dirs.dirs"), encoding="utf-8") as f:
                line = re.search(r'^\s*XDG_PICTURES_DIR="(.*)"', f.read(), re.M)
            named = line and line[1].replace("$HOME", os.path.expanduser("~"))
        except (OSError, UnicodeError):
            pass
    return os.path.join(named if named and os.path.isabs(named) else os.path.expanduser("~/Pictures"), "Dactyl")


def saved(where, url, data):
    """writes a png named after the page's host and the time, and returns its path"""
    os.makedirs(where, mode=0o700, exist_ok=True)
    try:
        host = urlsplit(url).netloc.rpartition("@")[2] or "file"
    except ValueError:
        host = "page"
    base = os.path.join(where, re.sub(r"[^a-z0-9.-]+", "-", host.lower()).strip("-.")[:80] + time.strftime("-%Y-%m-%d-%H%M%S"))
    for n in range(100):
        path = base + (f"-{n + 1}" if n else "") + ".png"
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            continue
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        return path
    raise OSError("too many pictures at once")


def prune(where):
    """the pictures made for an agent or a command are kept until newer ones come"""
    try:
        for name in sorted((n for n in os.listdir(where) if n.endswith(".png")), key=lambda n: os.path.getmtime(os.path.join(where, n)))[:-KEPT]:
            os.unlink(os.path.join(where, name))
    except OSError:
        pass


class Run:
    """one tool at work. conn is the command that waits for the result, None when the agent beside the pane gets it"""

    def __init__(self, name, tab, conn):
        self.name = name
        self.tab = tab
        self.conn = conn
        self.url = tab.url
        self.context = None


class Tools:
    def __init__(self, browser, state):
        self.browser = browser
        self.state = state
        self.now = None
        self.sending = None
        self.notice = None

    @property
    def busy(self):
        """whether the page is not to get clicks and keys"""
        return bool(self.now and self.now.name != "screenshot")

    def label(self):
        return "Click an element" if self.now.name == "pick" else titled(self.now.name)

    # one at a time

    def start(self, name, conn=None, full=False, keep=True):
        """None once it runs, else why it does not"""
        tab = self.browser.tab
        if self.now:
            return f"{titled(self.now.name).lower()} is already on"
        if not tab or not tab.session or tab.problem or tab.url in ("", "about:blank"):
            return "no page is loaded"
        if tab.dialog:
            return "the page waits for an answer"
        try:
            source = None if name == "screenshot" else script(name)
        except ValueError as e:
            return str(e)
        self.now = run = Run(name, tab, conn)
        self.notice = None
        self.follow(run, self.shoot(run, full, keep) if source is None else self.work(run, source))
        self.browser.redraw = True
        return None

    def follow(self, run, steps):
        """sends each request a generator makes, and gives it the answer. an ended run is left where it is"""
        def go(result=None, error=None):
            if run is not self.now:
                return
            try:
                self.browser.send(*steps.send(result), run.tab, go)
            except StopIteration:
                pass
            except (KeyError, TypeError, ValueError, OSError) as e:
                self.end(f"{run.name} failed: {e.strerror if isinstance(e, OSError) else 'the page gave no answer'}")
        go()

    def tell(self, kind, at):
        if self.now and self.now.context:
            self.browser.send("Runtime.evaluate", {"contextId": self.now.context, "expression": f"dactylTool.tell({json.dumps(kind)}, {float(at['x'])}, {float(at['y'])})"}, self.now.tab)

    def cancel(self, why="cancelled"):
        if self.now:
            if self.now.context:
                self.browser.send("Runtime.evaluate", {"contextId": self.now.context, "expression": "dactylTool.end()"}, self.now.tab)
            self.end(why, quiet=True)

    def end(self, why=None, answer=None, quiet=False):
        run, self.now = self.now, None
        self.browser.shooting(False)
        self.browser.redraw = True
        if run.conn:
            self.browser.reply(run.conn, answer or {"ok": False, "why": why})
        elif why and not quiet:
            self.say(why[:1].upper() + why[1:])

    def say(self, text):
        self.notice = (text, time.monotonic() + SHOWN + len(text) / 25)
        self.browser.redraw = True

    # what they do

    def work(self, run, source):
        made = yield "Page.createIsolatedWorld", {"frameId": run.tab.frame, "worldName": "dactyl-tools"}
        if not made:
            return self.end("the page cannot be read")
        run.context = made["executionContextId"]
        made = yield "Runtime.evaluate", {"contextId": run.context, "expression": RUN % source, "awaitPromise": True, "returnByValue": True}
        if not made:
            return self.end("the page went away")
        if "exceptionDetails" in made:
            wrong = made["exceptionDetails"]
            said = (wrong.get("exception") or {}).get("description") or wrong.get("text") or "it failed"
            return self.end(f"{run.name}: {readable(said).splitlines()[0][:200]}")
        result = readable(json.loads(made["result"]["value"]))
        found = {**result, "url": address(run.url)} if run.name == "pick" else {"tool": run.name, "url": address(run.url), "result": result}
        path = None
        element = yield "Runtime.evaluate", {"contextId": run.context, "expression": "dactylTool.element"}
        ident = ((element or {}).get("result") or {}).get("objectId")
        if ident:
            node = yield "DOM.describeNode", {"objectId": ident}
            outer = yield "DOM.resolveNode", {"backendNodeId": node["node"]["backendNodeId"]}
            if run.name == "pick" and outer:
                origin = yield "Runtime.callFunctionOn", {"objectId": outer["object"]["objectId"], "functionDeclaration": ORIGIN, "returnByValue": True}
                origin = ((origin or {}).get("result") or {}).get("value")
                for key in ("component", "file"):
                    if isinstance(origin, dict) and isinstance(origin.get(key), str) and origin[key]:
                        found[key] = " ".join(readable(origin[key]).split())[:300]
            box = yield "Runtime.callFunctionOn", {"objectId": ident, "functionDeclaration": BOX, "returnByValue": True}
            x, y, width, height, inside = box["result"]["value"]
            if width >= 1 and height >= 1:
                most = LONGEST / max(self.browser.scale, 1)
                self.browser.shooting(True)
                shot = yield "Page.captureScreenshot", {"format": "png", "captureBeyondViewport": not inside, "clip": {
                    "x": x, "y": y, "width": min(width, most), "height": min(height, most), "scale": 1}}
                if shot:
                    where = os.path.join(self.state(), "picked")
                    path = found["picture"] = saved(where, run.url, base64.b64decode(shot["data"]))
                    prune(where)
        self.done(run, found, told(run.name, found), path)

    def shoot(self, run, full, keep):
        ask = {"format": "png"}
        cut = False
        if full:
            size = yield "Page.getLayoutMetrics", {}
            page = size["cssContentSize"]
            tall, dots = max(page["height"], 1), max(self.browser.scale, 1)
            # a long page is drawn with fewer pixels before it is cut
            share = min(1, max(LONGEST / (tall * dots), 1 / dots))
            cut = tall * dots * share > LONGEST + 1 or page["width"] * dots > LONGEST + 1
            ask.update(captureBeyondViewport=True, clip={
                "x": 0, "y": 0, "width": min(page["width"], LONGEST / dots), "height": min(tall, LONGEST / dots / share), "scale": share})
        self.browser.shooting(True)
        shot = yield "Page.captureScreenshot", ask
        if not shot:
            return self.end("the page gave no picture")
        where = pictures() if keep else os.path.join(self.state(), "picked")
        path = saved(where, run.url, base64.b64decode(shot["data"]))
        if not keep:
            prune(where)
        self.done(run, {"path": path, "cut": cut}, f"screenshot of {address(run.url)}", path)

    def done(self, run, found, text, path):
        if run.conn:
            return self.end(answer={"ok": True, **found})
        self.end()
        self.hand(run.name, text, path)

    # to the agent beside the pane

    def hand(self, name, text, path):
        argv = [sys.executable, "-B", DACTYL, "send-to-agent", "--agents-only"] + (["--image", path] if path else [])
        proc = None
        if os.environ.get("DC_TERMINAL_ID") and os.path.isfile(DACTYL):
            with tempfile.TemporaryFile() as said:
                said.write((text + ("\npicture:" if path else "")).encode("utf-8", "replace"))
                said.seek(0)
                try:
                    proc = subprocess.Popen(argv, stdin=said, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                except OSError:
                    pass
        if proc:
            self.sending = (proc, time.monotonic() + 15, name, text, path)
        else:
            self.keep(name, text, path, "No agent is beside this pane")

    def poll(self, now):
        """whether something here is waited for"""
        if self.notice and now >= self.notice[1]:
            self.notice, self.browser.redraw = None, True
        if self.sending:
            proc, until, name, text, path = self.sending
            if proc.poll() is None and now < until:
                return True
            late = proc.poll() is None
            if late:
                proc.kill()
            said = proc.communicate()[1].decode("utf-8", "replace").strip().splitlines()
            self.sending = None
            if late or proc.returncode:
                why = "" if late or not said else readable(re.sub("^(rex|Error): ", "", said[-1]))
                self.keep(name, text, path, "No agent is beside this pane" if proc.returncode == 3 else why[:1].upper() + why[1:] or "The agent did not take it")
        return bool(self.notice)

    def keep(self, name, text, path, why):
        if name == "screenshot":
            self.browser.clip(path)
            self.say(f"{why}. The picture's path is copied")
        else:
            copied = self.browser.clip(text + (f"\npicture: {path}" if path else ""))
            self.say(f"{why}. The {'element' if name == 'pick' else 'result'} is {'copied' if copied else 'too long to copy'}")
