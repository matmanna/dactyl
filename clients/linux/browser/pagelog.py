"""a page's console and requests for `dactyl page console` and `dactyl page network`, and how those print them

chromium keeps a page's console by itself, so that is read only when it is asked for. requests are known from when a log
starts: with devtools, or when a command reloads the page
"""
import base64
import json
import re
import time
from urllib.parse import unquote_plus, urlsplit, urlunsplit

import pagetools
import termio

LINES, REQUESTS = 1000, 500
# characters of one message, and of a body
LONG, BODY = 2000, 20000
# bytes of json: of an answer's rows, and of one request's headers each way. a command reads at most 4 MiB
ANSWER, HEADERS = 3 << 20, 1 << 20
HIDDEN = "(hidden)"
# seconds a log goes on after the last command that read it, with no devtools
KEEP = 60
# seconds: for a page that was reloaded to come to rest, and how long without a request that is
SETTLE, QUIET = 10, 0.5
MOST = 200
BUFFER = 10 << 20
LEVELS = {"error": "error", "assert": "error", "warning": "warning", "info": "info", "debug": "debug", "verbose": "debug"}
PRIVATE = re.compile(r"cookie|authori[sz]ation|token|secret|passw(?:or)?d|passphrase|passcode|session|(?:api|access|private|auth)[-_]?key|credential|signature|assertion|samlresponse"
                     r"|(?<![a-z])(?:auth|bearer|code|jwt|key|otp|pass|pin|pwd|sid|sig|ticket)(?![a-z])", re.I)
RESOURCES = """JSON.stringify([...performance.getEntriesByType("navigation"), ...performance.getEntriesByType("resource")].slice(-%d).map((e) => ({
  url: e.name, type: e.initiatorType, status: e.responseStatus || null, size: e.transferSize || null, ms: Math.round(e.duration)})))"""


def pair(text):
    """a name=value of an address, without the value when the name says it signs someone in, or an address in the value does"""
    name, equals, value = text.partition("=")
    if not value:
        return text
    if not PRIVATE.search(unquote_plus(name)):
        inner = value
        # one address in another is encoded once more each time
        for _ in range(3):
            if re.search("//[^/?#]*@", inner) or any(each and PRIVATE.search(n) for n, _, each in (p.partition("=") for p in re.split("[?&#;]", inner))):
                break
            inner, before = unquote_plus(inner), inner
            if inner == before:
                return text
        else:
            return text
    return name + equals + HIDDEN


def pairs(text):
    return re.sub("[^&;]+", lambda m: pair(m[0]), text)


def address(url, private=False):
    """an address for a command to print. what signs someone in is left out: the name and password, the values of
    parameters that are named after it, and what follows the # unless that is a route of the page"""
    if private:
        return url
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    who, at, host = parts.netloc.rpartition("@")
    path, semicolon, more = parts.path.partition(";")
    route, question, asked = parts.fragment.partition("?")
    if parts.fragment and not (route.startswith(("/", "!/")) and "=" not in route):
        after = HIDDEN
    else:
        after = route + question + pairs(asked)
    return urlunsplit(parts._replace(netloc=HIDDEN + at + host if at else host, path=path + semicolon + pairs(more), query=pairs(parts.query), fragment=after))


def addresses(text):
    """a header's value, with the addresses in it as above"""
    return re.sub(r"""(?:[a-z][a-z0-9+.-]*:/)?/[^\s<>"']*[?#;@][^\s<>"']*""", lambda m: address(m[0]), text, flags=re.I)


def place(url, line, column, private=False):
    """where in the page's source: the counts start at 1, and chromium's at 0"""
    if not url:
        return ""
    return address(url, private) + (f":{line + 1}" + (f":{column + 1}" if column is not None else "") if line is not None else "")


def short(value, inside=False):
    """a value of the page as one would type it"""
    kind = value.get("type")
    if kind == "string":
        return json.dumps(value.get("value", ""), ensure_ascii=False) if inside else value.get("value", "")
    if "unserializableValue" in value:
        return value["unserializableValue"]
    if "value" in value and kind != "object":
        return "undefined" if kind == "undefined" else json.dumps(value["value"])
    if kind == "undefined":
        return "undefined"
    if value.get("subtype") == "null":
        return "null"
    if value.get("preview") and value.get("subtype") not in ("error", "date", "regexp", "node"):
        return previewed(value["preview"])
    return value.get("description") or value.get("className") or kind or ""


def previewed(found):
    """chromium's short form of an object"""
    listed = found.get("subtype") in ("array", "typedarray")
    parts = []
    for p in found.get("properties", []):
        text = p.get("value", "")
        text = json.dumps(text, ensure_ascii=False) if p.get("type") == "string" else text or p.get("type", "")
        parts.append(text if listed and p["name"].isdigit() else f"{p['name']}: {text}")
    for e in found.get("entries", []):
        key = previewed_or_named(e["key"]) + " => " if "key" in e else ""
        parts.append(key + previewed_or_named(e["value"]))
    if found.get("overflow"):
        parts.append("...")
    name = found.get("description", "")
    inside = ", ".join(parts)
    if listed:
        return f"[{inside}]"
    return (f"{name} " if name and name != "Object" else "") + "{" + inside + "}"


def previewed_or_named(found):
    return json.dumps(found.get("description", ""), ensure_ascii=False) if found.get("type") == "string" else found.get("description") or found.get("type", "")


def formatted(args):
    """the text of a console call, with the marks its first argument may hold filled in"""
    rest = list(args)
    out = []
    if rest and rest[0].get("type") == "string" and len(rest) > 1:
        def fill(m):
            if m[0] == "%%":
                return "%"
            if not rest:
                return m[0]
            value = rest.pop(0)
            return "" if m[0] == "%c" else short(value)
        text = rest.pop(0).get("value", "")
        out.append(re.sub("%[sdifoOc%]", fill, text))
    return " ".join(out + [short(v) for v in rest])


def cut(text, most):
    return text if len(text) <= most else text[:most] + f"... ({len(text) - most} more characters)"


class Log:
    """what one page wrote to its console and asked the network for, read apart from what the pane does with the page"""

    def __init__(self, browser, tab):
        self.browser = browser
        self.tab = tab
        self.session = None
        self.ready = self.over = False
        self.lines, self.dropped = [], 0
        self.requests, self.count, self.lost = {}, 0, 0
        # false for a log that started on a page that was there already
        self.whole = False
        self.changed = 0.0
        self.until = time.monotonic() + KEEP
        self.waiting = []
        browser.send("Target.attachToTarget", {"targetId": tab.target, "flatten": True}, then=self.attached)

    def attached(self, result, error):
        if not result or self.over:
            if result:
                self.browser.send("Target.detachFromTarget", {"sessionId": result["sessionId"]})
            return self.end()
        self.session = result["sessionId"]
        self.browser.chrome.handed[self.session] = self.hear
        self.ask("Runtime.enable")
        self.ask("Log.enable")
        # chromium sends what the console has before it answers
        self.ask("Network.enable", {"maxTotalBufferSize": BUFFER, "maxResourceBufferSize": BUFFER // 2}, self.begun)

    def ask(self, method, params=None, then=None):
        self.browser.chrome.send(method, params, self.session, then)

    def begun(self, result, error):
        self.ready = True
        waiting, self.waiting = self.waiting, []
        for each in waiting:
            each()

    def when_ready(self, act):
        if self.ready or self.over:
            act()
        else:
            self.waiting.append(act)

    def end(self):
        """stops reading. what waits for the log gets what there is"""
        if self.over:
            return
        self.over = True
        if self.session:
            self.browser.chrome.handed.pop(self.session, None)
            self.browser.send("Target.detachFromTarget", {"sessionId": self.session})
        self.begun(None, None)

    # what the page does

    def hear(self, raw):
        e = json.loads(raw)
        act = getattr(self, "on_" + e["method"].replace(".", "_"), None)
        if act:
            act(e.get("params", {}))

    def add(self, level, text, at="", args=None, when=0):
        self.lines.append({"level": level, "text": text, "at": at, "args": args, "time": when})
        if len(self.lines) > LINES:
            del self.lines[0]
            self.dropped += 1

    def on_Runtime_executionContextsCleared(self, p):
        # another page. what the console had belonged to the one before
        self.lines, self.dropped = [], 0

    def on_Runtime_consoleAPICalled(self, p):
        kind = p.get("type", "log")
        if kind == "clear":
            self.lines, self.dropped = [], 0
            return
        if kind == "endGroup":
            return
        frame = next(iter((p.get("stackTrace") or {}).get("callFrames") or []), {})
        self.add(LEVELS.get(kind, "log"), None, place(frame.get("url"), frame.get("lineNumber"), frame.get("columnNumber")), p.get("args", []), p.get("timestamp", 0))

    def on_Runtime_exceptionThrown(self, p):
        wrong = p["exceptionDetails"]
        thrown = wrong.get("exception") or {}
        text = " ".join(filter(None, (wrong.get("text"), short(thrown) if thrown else "")))
        frame = next(iter((wrong.get("stackTrace") or {}).get("callFrames") or []), wrong)
        self.add("error", text, place(frame.get("url"), frame.get("lineNumber"), frame.get("columnNumber")), None, p.get("timestamp", 0))

    def on_Log_entryAdded(self, p):
        entry = p["entry"]
        self.add(LEVELS.get(entry.get("level"), "log"), entry.get("text", ""), place(entry.get("url"), entry.get("lineNumber"), None), None, entry.get("timestamp", 0))

    def on_Network_requestWillBeSent(self, p):
        ident, asked = p["requestId"], p["request"]
        was = self.requests.pop(ident, None)
        if was and p.get("redirectResponse"):
            self.answered(was, p["redirectResponse"])
            was["done"] = p["timestamp"]
            # chromium gives the request a redirect leads to the same id
            self.requests[f"{ident}:{was['number']}"] = {**was, "gone": True}
        elif p.get("type") == "Document" and p.get("frameId") == self.tab.frame and p.get("loaderId") == ident:
            self.requests, self.count, self.lost, self.whole = {}, 0, 0, True
        self.count += 1
        initiator = p.get("initiator") or {}
        frame = next(iter((initiator.get("stack") or {}).get("callFrames") or []), None)
        started = (frame["url"], frame.get("lineNumber"), frame.get("columnNumber")) if frame else (initiator.get("url"), initiator.get("lineNumber"), None)
        self.requests[ident] = {
            "number": self.count, "id": ident, "url": asked["url"] + asked.get("urlFragment", ""), "method": asked.get("method", ""), "type": p.get("type", ""),
            "started_by": started, "began": p["timestamp"], "sent": asked.get("headers", {}), "posts": bool(asked.get("hasPostData")), "post": asked.get("postData"),
            "status": None, "said": "", "mime": "", "got": {}, "size": 0, "done": None, "wrong": None, "cached": False}
        self.changed = time.monotonic()
        if len(self.requests) > REQUESTS:
            self.requests.pop(next(iter(self.requests)))
            self.lost += 1

    def of(self, p):
        self.changed = time.monotonic()
        return self.requests.get(p["requestId"])

    def on_Network_requestWillBeSentExtraInfo(self, p):
        r = self.of(p)
        if r:
            r["sent"] = p.get("headers", r["sent"])

    def answered(self, r, response):
        r["status"], r["said"] = response.get("status"), response.get("statusText", "")
        r["mime"], r["size"] = response.get("mimeType", ""), response.get("encodedDataLength", 0)
        r["got"] = r["got"] or response.get("headers", {})
        r["cached"] = bool(response.get("fromDiskCache") or response.get("fromPrefetchCache"))

    def on_Network_responseReceived(self, p):
        r = self.of(p)
        if r:
            self.answered(r, p["response"])
            r["type"] = p.get("type") or r["type"]

    def on_Network_responseReceivedExtraInfo(self, p):
        r = self.of(p)
        if r:
            # a browser's cache answers with what it kept, and the server's own answer is a 304
            r["got"] = p.get("headers", r["got"])

    def on_Network_requestServedFromCache(self, p):
        r = self.of(p)
        if r:
            r["cached"] = True

    def on_Network_loadingFinished(self, p):
        r = self.of(p)
        if r:
            r["done"], r["size"] = p["timestamp"], p.get("encodedDataLength", r["size"])

    def on_Network_loadingFailed(self, p):
        r = self.of(p)
        if r:
            r["done"], r["wrong"] = p["timestamp"], p.get("blockedReason") and f"blocked: {p['blockedReason']}" or p.get("errorText") or "failed"

    # what a command gets

    def console(self, asked, reply):
        """the newest messages, with objects written out"""
        self.until = time.monotonic() + KEEP
        # what was there before the log comes sorted by where chromium kept it
        lines = [line for line in sorted(self.lines, key=lambda line: line["time"]) if not asked.get("errors") or line["level"] in ("error", "warning")]
        kept = lines[-amount(asked):]
        out, left = [], 1

        def named(value):
            def got(result, error):
                nonlocal left
                if result:
                    value["preview"] = own_properties(value, result.get("result", []))
                left -= 1
                done()
            return got

        def done():
            if left:
                return
            for line in kept:
                if line["args"] is not None:
                    line["text"], line["args"] = formatted(line["args"]), None
                out.append({"level": line["level"], "text": cut(pagetools.readable(line["text"]), LONG), "at": pagetools.readable(line["at"])[:500], "time": round(line["time"])})
            fit = fitting(out)
            reply({"ok": True, "url": shown_address(self.tab.url), "messages": fit, "older": len(lines) - len(fit) + self.dropped})

        for line in kept:
            for value in line["args"] or ():
                # one that was logged before the log began comes without its properties
                if value.get("type") == "object" and value.get("objectId") and not value.get("preview") and value.get("subtype") in (None, "array") and not self.over and left < 100:
                    left += 1
                    self.ask("Runtime.getProperties", {"objectId": value["objectId"], "ownProperties": True}, named(value))
        left -= 1
        done()

    def network(self, asked, reply):
        self.until = time.monotonic() + KEEP
        rows = [r for r in self.requests.values() if not asked.get("failed") or r["wrong"] or (r["status"] or 0) >= 400]
        rows.sort(key=lambda r: r["number"])
        kept = rows[-amount(asked):]
        fit = fitting([self.row(r) for r in kept])
        reply({"ok": True, "url": shown_address(self.tab.url), "requests": fit, "older": len(rows) - len(fit) + self.lost, "whole": self.whole})

    def row(self, r, private=False):
        return {"number": r["number"], "method": pagetools.readable(r["method"])[:20], "status": r["status"], "type": r["type"].lower(), "size": round(r["size"]),
                "ms": round((r["done"] - r["began"]) * 1000) if r["done"] else None, "failed": pagetools.readable(r["wrong"]) if r["wrong"] else None,
                "cached": r["cached"], "url": shown_address(r["url"], private)}

    def request(self, asked, reply):
        """one request. what signs the person in is left out, and says so, unless it was asked for"""
        self.until = time.monotonic() + KEEP
        r = next((r for r in self.requests.values() if r["number"] == asked.get("number")), None)
        if not r:
            return reply({"ok": False, "why": f"there is no request {asked.get('number')}"})
        private = asked.get("private") is True
        found = {**self.row(r, private), "said": pagetools.readable(r["said"])[:200], "mime": pagetools.readable(r["mime"])[:200], "started_by": pagetools.readable(place(*r["started_by"], private))[:500],
                 "request_headers": headers(r["sent"], private), "response_headers": headers(r["got"], private),
                 "request_body": None, "response_body": None, "hidden": not private}

        def finish():
            reply({"ok": True, "request": found})

        def answer(result, error):
            if result:
                text = result.get("body", "")
                if result.get("base64Encoded"):
                    try:
                        text = base64.b64decode(text).decode("utf-8")
                    except (ValueError, UnicodeDecodeError):
                        text = None
                        found["binary"] = True
                if text is not None:
                    found["response_body"] = cut(pagetools.readable(text), BODY)
            finish()

        def body(result=None, error=None):
            if result:
                r["post"] = result.get("postData")
            if r["post"] is not None:
                found["request_body"] = cut(pagetools.readable(r["post"]), BODY)
            if self.over or r["wrong"] or r.get("gone") or not r["done"]:
                return finish()
            self.ask("Network.getResponseBody", {"requestId": r["id"]}, answer)

        if r["posts"] and not private:
            found["request_body_hidden"] = True
        if r["posts"] and private and r["post"] is None and not self.over:
            self.ask("Network.getRequestPostData", {"requestId": r["id"]}, body)
        else:
            held, r["post"] = r["post"], r["post"] if private else None
            body()
            r["post"] = held


def own_properties(value, found):
    listed = value.get("subtype") == "array"
    names = [p for p in found if p.get("enumerable") and "value" in p]
    made = []
    for p in names[:5 if not listed else 20]:
        inner = p["value"]
        kind = inner.get("type")
        text = inner.get("value") if kind == "string" else short(inner)
        made.append({"name": p["name"], "type": kind, "value": cut(str(text), 100)})
    return {"description": value.get("description", ""), "subtype": value.get("subtype"), "properties": made, "overflow": len(names) > len(made)}


def amount(asked):
    count = asked.get("count")
    return min(max(count, 1), MOST) if type(count) is int else 50


def shown_address(url, private=False):
    return pagetools.readable(cut(address(url, private), LONG))


def weight(value):
    """bytes on the socket, where a character can take twelve"""
    return len(json.dumps(value))


def fitting(rows):
    """the newest of them that fit in one answer"""
    left = ANSWER
    for n in range(len(rows) - 1, -1, -1):
        left -= weight(rows[n]) + 2
        if left < 0:
            return rows[n + 1:]
    return rows


def headers(found, private):
    out, left = {}, HEADERS
    for n, (name, value) in enumerate(found.items()):
        name, value = pagetools.readable(str(name))[:200], cut(pagetools.readable(str(value)), LONG)
        if not private:
            value = HIDDEN if PRIVATE.search(name) else addresses(value)
        left -= weight(name) + weight(value) + 4
        if left < 0 or n == 100:
            out["..."] = f"{len(found) - n} more headers"
            break
        out[name] = value
    return out


# how a command prints it

def one_line(text):
    return termio.plain(pagetools.readable(str(text)))


def under(text, space):
    """a page's text cannot start a line of its own, so it cannot pass for another message"""
    return ("\n" + space).join(termio.plain(line) for line in pagetools.readable(str(text)).split("\n"))


def size(n):
    return f"{n} B" if n < 1000 else f"{n / 1000:.1f} kB" if n < 1e6 else f"{n / 1e6:.1f} MB"


def console_text(found):
    out = []
    for m in found["messages"]:
        text = f"{one_line(m['level']):8}{under(m['text'], ' ' * 8)}" + (f"  ({one_line(m['at'])})" if m["at"] else "")
        if out and out[-1][0] == text:
            out[-1][1] += 1
        else:
            out.append([text, 1])
    return "\n".join(text + (f"  (x{times})" if times > 1 else "") for text, times in out)


def network_text(found):
    rows = [["#", "METHOD", "STATUS", "TYPE", "SIZE", "TIME", "URL"]]
    for r in found["requests"]:
        rows.append([one_line(r.get("number") or "-"), one_line(r.get("method") or "-"), one_line(r["failed"]) if r.get("failed") else str(r["status"] or ("-" if r.get("ms") is not None else "waiting")),
                     one_line(r["type"] or "-"), "cached" if r.get("cached") else size(r["size"] or 0), "-" if r["ms"] is None else f"{r['ms']} ms", one_line(r["url"])])
    wide = [max(termio.cells(row[n]) for row in rows) for n in range(6)]
    return "\n".join("  ".join([cell + " " * (w - termio.cells(cell)) for cell, w in zip(row, wide)] + [row[6]]) for row in rows)


def request_text(r):
    state = r["failed"] or (f"{r['status']} {r['said']}".strip() if r["status"] else "waiting")
    out = [f"{one_line(r['method'])} {one_line(r['url'])}", f"status: {one_line(state)}", f"type: {one_line(', '.join(filter(None, (r['type'], r['mime']))))}",
           f"size: {'from the cache' if r['cached'] else size(r['size'])}", f"time: {'-' if r['ms'] is None else str(r['ms']) + ' ms'}"]
    if r["started_by"]:
        out.append(f"started by: {one_line(r['started_by'])}")
    for title, key in (("request headers", "request_headers"), ("response headers", "response_headers")):
        out.append(f"{title}:")
        out += [f"  {one_line(k)}: {under(v, '    ')}" for k, v in sorted(r[key].items())]
    if r.get("request_body_hidden"):
        out.append("request body: (hidden)")
    for title, key in (("request body", "request_body"), ("response body", "response_body")):
        if r[key] is not None:
            out += [f"{title}:", "  " + under(r[key], "  ")]
    if r.get("binary"):
        out.append("response body: (not text)")
    return "\n".join(out)


def from_page(text):
    """the rows of a page's own list of what it loaded, for when nothing recorded its requests"""
    rows = []
    for e in json.loads(text or "[]"):
        web = urlsplit(e["url"]).scheme in ("http", "https", "file")
        if web and isinstance(e.get("ms"), (int, float)):
            rows.append({"number": None, "method": None, "status": e.get("status") if isinstance(e.get("status"), int) else None, "type": pagetools.readable(str(e.get("type") or ""))[:30],
                         "size": e.get("size") if isinstance(e.get("size"), int) else 0, "ms": e["ms"], "failed": None, "cached": False,
                         "url": shown_address(e["url"])})
    return rows
