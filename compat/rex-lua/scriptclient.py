"""a script that other scripts can find by its label and ask to perform an action, as rex's clients are.

each keeps a record and a socket in a folder that only its user can enter. a lock on the record says it still runs"""
import fcntl
import json
import os
import re
import secrets
import socket
import sys
import time

PREFIX = "client:lua-"
WAITING, LINE = 16, 1 << 20
CODES = ("not_supported", "refused", "internal")


def folder():
    import plugins
    path = os.path.join(plugins.runtime_dir(), "clients")
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def records():
    """what each script that still runs says about itself"""
    out, base = [], folder()
    for name in sorted(os.listdir(base)):
        if not name.endswith(".json"):
            continue
        path = os.path.join(base, name)
        try:
            with open(path) as f:
                try:
                    fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
                except OSError:
                    out.append(json.load(f))
                    continue
                # one that starts makes its file first and locks it next
                if time.time() - os.fstat(f.fileno()).st_mtime < 5:
                    continue
        except (OSError, ValueError):
            continue
        for left in (path, path[:-5] + ".sock"):
            try:
                os.unlink(left)
            except OSError:
                pass
    return out


def view(record):
    """a record as client.list gives it"""
    from clientactions import principal
    info = {"kind": "cli", "name": "dactyl-lua", "platform": sys.platform, **({"label": record["label"]} if record.get("label") else {})}
    return {"client_id": record["client_id"], "connected_at": record["connected_at"], "connection_state": "connected",
            "principal": principal(), "info": info, "session_ids": [record["session_id"]] if record.get("session_id") else []}


def label_of(text, failure):
    if not isinstance(text, str):
        raise failure("bad_request: label is a string")
    text = text.strip()
    if len(text.encode("utf-8", "surrogatepass")) > 64:
        raise failure("bad_request: a label has at most 64 bytes")
    if re.search(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff]", text):
        raise failure("bad_request: a label has no control characters")
    return text


class Request:
    """what one caller asked, over its own connection"""

    def __init__(self, conn):
        self.conn, self.buf, self.asked = conn, b"", None

    def tell(self, message):
        try:
            self.conn.setblocking(True)
            self.conn.settimeout(2)
            self.conn.sendall(json.dumps(message).encode() + b"\n")
        except OSError:
            pass


class Script:
    """this script, as a client"""

    def __init__(self, host):
        from clientactions import stamp
        self.host, self.failure = host, host.failure
        self.ident = PREFIX + secrets.token_hex(6)
        self.path = os.path.join(folder(), self.ident.partition(":")[2])
        self.record = {"client_id": self.ident, "label": "", "connected_at": stamp(time.time() * 1000), "session_id": host.session_id}
        self.lock = os.open(self.path + ".json", os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        self.server = socket.socket(socket.AF_UNIX)
        self.server.bind(self.path + ".sock")
        self.server.listen(WAITING)
        self.server.setblocking(False)
        host.sel.register(self.server, 1, self.accept)
        self.waiting, self.active, self.calls = [], None, 0
        self.save()

    def save(self):
        # in place: the lock belongs to this file, and a new one would look like a script that ended
        text = json.dumps(self.record).encode()
        os.pwrite(self.lock, text.ljust(os.fstat(self.lock).st_size), 0)
        os.utime(folder())

    def close(self):
        for request in self.waiting + ([self.active] if self.active else []):
            request.tell({"error": {"code": "client_unavailable", "message": "the script ended"}})
        for end in (".sock", ".json"):
            try:
                os.unlink(self.path + end)
            except OSError:
                pass

    def accept(self):
        try:
            conn, _ = self.server.accept()
        except OSError:
            return
        conn.setblocking(False)
        request = Request(conn)
        self.host.sel.register(conn, 1, lambda: self.hear(request))

    def hear(self, request):
        try:
            data = request.conn.recv(65536)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if not data:
            return self.gone(request)
        if request.asked is not None:
            return
        request.buf += data
        if len(request.buf) > LINE:
            return self.gone(request)
        if b"\n" not in request.buf:
            return
        try:
            request.asked = json.loads(request.buf)
            if not isinstance(request.asked.get("action"), str):
                raise ValueError("no action")
        except (ValueError, AttributeError):
            return self.gone(request)
        known = self.record.get("actions")
        if known is not None and request.asked.get("action") not in known:
            request.tell({"error": {"code": "not_supported", "message": "it has no action %s" % request.asked.get("action")}})
        elif len(self.waiting) >= WAITING:
            request.tell({"error": {"code": "client_unavailable", "message": "too many requests wait for it"}})
        else:
            self.waiting.append(request)
            self.next()

    def gone(self, request):
        """the caller went away, or was answered"""
        self.host.sel.unregister(request.conn)
        request.conn.close()
        if request in self.waiting:
            self.waiting.remove(request)
        if request is self.active:
            self.ended(request, "client_disconnected")

    def ended(self, request, outcome):
        self.active = None
        self.host.emit("client_performed", {"client_id": self.ident, "action": request.asked["action"], "outcome": outcome,
                                            "requester": request.asked.get("requester") or {}}, server=True)
        self.next()

    def next(self):
        if self.active or not self.waiting:
            return
        self.active = request = self.waiting.pop(0)
        self.calls += 1
        request.call = "call:%s-%d" % (self.path[-12:], self.calls)
        request.tell({"front": True})
        asked = request.asked
        payload = {k: asked[k] for k in ("action", "args", "origin", "block_id", "requester") if asked.get(k) is not None}
        session = str(asked.get("session_id") or "").partition(":")[2] or None
        self.host.emit("client_perform_requested", {"call_id": request.call, **payload}, space=session, server=True)

    def reply(self, args):
        request = self.active
        if ("result" in args) == (args.get("error") is not None):
            raise self.failure("bad_request: a reply has a result or an error")
        if not request or args.get("call_id") != request.call:
            raise self.failure("not_found: nothing waits for the call %s" % args.get("call_id"))
        if "result" in args:
            request.tell({"result": args["result"]})
            self.ended(request, "performed")
        else:
            error = args["error"] if isinstance(args["error"], dict) else {"message": str(args["error"])}
            code = error.get("code") if error.get("code") in CODES else "internal"
            request.tell({"error": {"code": code, "message": str(error.get("message") or "")[:4096]}})
            self.ended(request, code)
        return {}


def perform(host, args):
    """client.perform on a script"""
    failure, ident = host.failure, args["client_id"]
    action, given, wait = args.get("action"), args.get("args"), args.get("timeout_ms")
    given = {} if given is None else given
    if not isinstance(action, str) or not action or len(action.encode()) > 256:
        raise failure("bad_request: action is the name of an action, at most 256 bytes")
    if not isinstance(given, dict):
        raise failure("bad_request: args must be an object")
    if wait is not None and (isinstance(wait, bool) or not isinstance(wait, (int, float)) or wait < 0):
        raise failure("bad_request: timeout_ms is a number of 0 or more")
    if host.script and host.script.ident == ident:
        raise failure("conflict: a script cannot ask itself")
    if not any(r["client_id"] == ident for r in records()):
        raise failure("not_found: no client " + ident)
    asked = {"action": action, "args": given, "origin": args.get("origin") or "api", "session_id": args.get("session_id"),
             "block_id": args.get("block_id"), "requester": {"client_id": host.script.ident if host.script else "client:pid-%d" % os.getpid()}}
    line = json.dumps(asked).encode() + b"\n"
    if len(line) > LINE:
        raise failure("bad_request: a request has at most %d bytes" % LINE)
    conn, got = socket.socket(socket.AF_UNIX), {"buf": b"", "done": None, "front": False}
    each = min((wait or 10000) / 1000, 30)
    # behind other requests it waits longer, but not without end
    end = time.monotonic() + 60

    def read():
        nonlocal end
        try:
            data = conn.recv(65536)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        got["buf"] += data
        while b"\n" in got["buf"]:
            text, got["buf"] = got["buf"].split(b"\n", 1)
            message = json.loads(text)
            if message.get("front"):
                end = time.monotonic() + each
            else:
                got["done"] = message
        if not data and got["done"] is None:
            got["done"] = {"error": {"code": "client_unavailable", "message": "the script ended"}}

    try:
        conn.settimeout(2)
        conn.connect(os.path.join(folder(), ident.partition(":")[2] + ".sock"))
        conn.sendall(line)
        conn.setblocking(False)
        host.sel.register(conn, 1, read)
        while got["done"] is None:
            left = end - time.monotonic()
            if left <= 0:
                raise failure("timeout: %s did not answer" % ident)
            host.pump(left)
    except OSError as e:
        raise failure("client_unavailable: %s" % e)
    finally:
        try:
            host.sel.unregister(conn)
        except (KeyError, ValueError):
            pass
        conn.close()
    if got["done"].get("error"):
        raise failure("%s: %s" % (got["done"]["error"]["code"], got["done"]["error"]["message"] or "the script gave no reason"))
    return {"performed_by": ident, "result": got["done"].get("result")}
