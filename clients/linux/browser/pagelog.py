"""a page's console and requests for `dactyl page console` and `dactyl page network`, and how those print them

chromium keeps a page's console by itself, so that is read only when it is asked for. requests are known from when a log
starts: with devtools, or when a command reloads the page
"""
import base64
import json
import re
import time
from collections import Counter
from urllib.parse import unquote, urlsplit

import pagetools
import termio

LINES, REQUESTS = 1000, 500
# characters of one message, and of a body
LONG, BODY = 2000, 20000
# bytes of json: of an answer's rows, and of one request's headers each way. a command reads at most 4 MiB
ANSWER, HEADERS = 3 << 20, 1 << 20
HIDDEN = "(hidden)"
# headers that are one address
ADDRESSES = ("location", "content-location", "referer")
# seconds a log goes on after the last command that read it, with no devtools
KEEP = 60
# seconds: for a page that was reloaded to come to rest, and how long without a request that is
SETTLE, QUIET = 10, 0.5
MOST = 200
BUFFER = 10 << 20
LEVELS = {"error": "error", "assert": "error", "warning": "warning", "info": "info", "debug": "debug", "verbose": "debug"}
# what a page loaded, newest last: all are counted, and as many come along as a log keeps
RESOURCES = """(() => {
  const all = [...performance.getEntriesByType("navigation"), ...performance.getEntriesByType("resource")].filter((e) => /^(https?|file):/.test(e.name))
  return JSON.stringify({count: all.length, rows: all.slice(-%d).map((e) => ({
    url: e.name, type: e.initiatorType, status: e.responseStatus || null, size: e.transferSize || null, ms: Math.round(e.duration)}))})
})()""" % REQUESTS

# names that look like credentials, in lower case. HARMLESS is taken out of a name before
PRIVATE = re.compile(r"assertion|authori[sz]ation|cookie|credential|csrf|hmac|passcode|passkey|passphrase|passw(?:or)?d|saml ?(?:art|response)|secret|sessid|session|signature|token|verifier|xsrf"
                     r"|(?:access|api|auth|client|login|oob|pin|private|reset|user) ?(?:code|key)"
                     r"|(?<![a-z])(?:auth|bearer|code|jwt|key|otp|pass|pin|pwd|sess|sid|sig|ticket|totp)(?![a-z])")
HARMLESS = re.compile(r"(?<![a-z])(?:(?:area|cache|color|country|currency|error|exit|http|idempotency|language|postal|public|region|sort|status|surrogate|zip) (?:code|key)"
                      r"|(?:access control allow|digital|identity|otp|publickey) credentials)(?![a-z])")
# what divides an address. one inside another has these encoded, once more for each address around it
MARK = re.compile(r"""[/\\?#&;=@:"'<>,\s]|%(?:25)*(?:2f|5c|3f|23|26|3b|3d|40|3a|22|27|3c|3e|2c|20)""", re.I)
ROUTE = re.compile(r"(?:!|%(?:25)*21)?(?:[/\\]|%(?:25)*(?:2f|5c))", re.I)


def credential(name):
    """whether a name looks like that of something that signs a person in"""
    for _ in range(6):
        name, before = unquote(name), name
        if name == before:
            break
    else:
        return True
    steps = re.sub("(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", name)
    return any(PRIVATE.search(HARMLESS.sub(" ", re.sub("[^a-z0-9]+", " ", each.lower()))) for each in (name, steps))


def people(marks, end, whole):
    """where an address has a name and password: from its // to the last @ before its path"""
    start = last = None
    depth = 0
    for n, (kind, level, at, after) in enumerate(marks):
        if kind == "/" and at == start:
            start, depth = after, min(depth, level)
            continue
        if kind == "@":
            last = at
        if start is not None and (kind in "/?#" and level <= depth or kind == "&" and level < depth):
            if last is not None:
                yield start, last
            start = None
        if kind == "/" and start is None and n and marks[n - 1][3] == at and (marks[n - 1][0] == ":" or marks[n - 1][:2] == ("/", level)):
            start, last, depth = after, None, level
    if start is not None and (last is not None or not whole):
        yield start, last if whole else end


def values(text, marks, header):
    """where the value of a name that looks like a credential is, and what follows a # that is not a route of the page.
    either goes on to the next & of the same address or of one around it"""
    start, limit = None, 0
    part, inside, bracket = "path", False, False
    for n, (kind, level, at, after) in enumerate(marks):
        turn = not header and level == 0 and (kind == "?" and part == "path" or kind == "#" and part != "fragment")
        if start is not None:
            if not (turn or kind == "&" and level <= limit or kind == ">" and bracket and level == 0):
                continue
            yield start, at
            start = None
        if turn:
            part = "query" if kind == "?" else "fragment"
        if kind in "<>" and level == 0:
            bracket = header and kind == "<"
        elif kind == "?" and turn or kind == "&" and level == 0 and not header:
            inside = False
        elif kind in "/?":
            # a path may have an encoded # in it, such as /tags/c%23/2
            inside = inside or level > 0 or header or part != "path"
        elif kind == "#" and (turn or inside):
            if not ROUTE.match(text, after):
                start, limit = after, level - 1
        elif kind in "=:":
            quoted = n > 0 and marks[n - 1][0] in "\"'" and marks[n - 1][3] == at
            if kind == "=" or quoted:
                name = text[marks[n - 1 - quoted][3] if n > quoted else 0:marks[n - 1][2] if quoted else at]
                if credential(name):
                    # a value in quotes can have an & of its own
                    quotes = quoted or n + 1 < len(marks) and marks[n + 1][0] in "\"'" and marks[n + 1][2] == after
                    start, limit = after, level - 1 if quotes else level
    if start is not None:
        yield start, len(text)


def hide(text, header=False):
    """an address, or a header's value with addresses in it, without what looks like it signs a person in"""
    whole = len(text) <= LONG
    left = "" if whole else cut(text, LONG)[LONG:]
    text = text[:LONG]
    marks = []
    for m in MARK.finditer(text):
        kind = m[0] if len(m[0]) == 1 else chr(int(m[0][-2:], 16))
        marks.append(("/" if kind == "\\" else kind, len(m[0]) // 2, m.start(), m.end()))
    out, done = [], 0
    for start, end in sorted([*people(marks, len(text), whole), *values(text, marks, header)]):
        if start < end and end > done:
            if start >= done:
                out += [text[done:start], HIDDEN]
            done = end
    return "".join(out) + text[done:] + left


def address(url, private=False):
    return cut(url, LONG) if private else hide(url)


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
        # headers can come before the request they are of: chromium sends the two from different processes
        self.early = {}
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
            "status": None, "said": "", "mime": "", "got": {}, "size": 0, "done": None, "wrong": None, "cached": False, **self.early.pop(ident, {})}
        self.changed = time.monotonic()
        if len(self.requests) > REQUESTS:
            self.requests.pop(next(iter(self.requests)))
            self.lost += 1

    def of(self, p):
        self.changed = time.monotonic()
        return self.requests.get(p["requestId"])

    def fuller(self, p, name):
        """the headers as they went over the network, with the cookies"""
        r = self.of(p)
        if r is None:
            r = self.early.setdefault(p["requestId"], {})
            if len(self.early) > REQUESTS:
                self.early.pop(next(iter(self.early)))
        if "headers" in p:
            r[name] = p["headers"]

    def on_Network_requestWillBeSentExtraInfo(self, p):
        self.fuller(p, "sent")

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
        # a browser's cache answers with what it kept, and the server's own answer is a 304
        self.fuller(p, "got")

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

    def network(self, asked, reply, before=(), more=0):
        """the newest requests. before are rows from before the log began, and more is how many there were besides"""
        self.until = time.monotonic() + KEEP
        rows = [r for r in self.requests.values() if not asked.get("failed") or r["wrong"] or (r["status"] or 0) >= 400]
        rows.sort(key=lambda r: r["number"])
        most = amount(asked)
        fit = fitting([*before, *(self.row(r) for r in rows[-most:])][-most:])
        reply({"ok": True, "url": shown_address(self.tab.url), "requests": fit, "older": len(before) + more + len(rows) - len(fit) + self.lost, "whole": self.whole})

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
    return pagetools.readable(address(url, private))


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
        name, value = pagetools.readable(str(name))[:200], pagetools.readable(str(value))
        if private:
            value = cut(value, LONG)
        else:
            value = HIDDEN if credential(name) else hide(value, name.lower() not in ADDRESSES)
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


def from_page(text, logged=()):
    """a page's own list of what it loaded, without the addresses in logged, and how many more it has"""
    found = json.loads(text or "{}")
    known = Counter(url.partition("#")[0] for url in logged)
    rows = []
    for e in reversed(found.get("rows", [])):
        url = e["url"].partition("#")[0]
        if known[url]:
            known[url] -= 1
            continue
        web = urlsplit(e["url"]).scheme in ("http", "https", "file")
        if web and isinstance(e.get("ms"), (int, float)):
            rows.append({"number": None, "method": None, "status": e.get("status") if isinstance(e.get("status"), int) else None, "type": pagetools.readable(str(e.get("type") or ""))[:30],
                         "size": e.get("size") if isinstance(e.get("size"), int) else 0, "ms": e["ms"], "failed": None, "cached": False,
                         "url": shown_address(e["url"])})
    count = found.get("count")
    return rows[::-1], max(count - len(found.get("rows", [])), 0) if type(count) is int else 0
