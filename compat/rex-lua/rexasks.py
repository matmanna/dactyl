"""rex.ui.pick and rex.ui.input: a question the window asks, and its answer.

The question goes to the window as a file, and the answer comes back as one beside it."""
import fcntl
import json
import os
import secrets
import subprocess
import sys
import time

MOST_ITEMS = 2000
DEFAULT_WAIT, LONGEST_WAIT = 300, 3600
# a window that has not drawn the question by then is not going to
OPENS_WITHIN = 10
ICONS = ("document", "folder", "branch", "terminal", "code", "server", "database", "package", "globe", "link", "person",
         "tag", "clock", "star", "gear", "plus")


def app_home():
    return os.environ.get("HERDR_APP_HOME") or os.path.expanduser("~/.herdr-app-dactyl")


def question(kind, spec):
    """(what the window needs to ask, warnings). a mistake in the call is a ValueError"""
    name = "rex.ui." + kind
    if not isinstance(spec, dict):
        raise ValueError(name + ": expected a table")
    out, warned = {"kind": kind}, []
    for key in ("title", "placeholder", "value", "confirm"):
        value = spec.get(key)
        if value is None:
            continue
        if not isinstance(value, str):
            raise ValueError(f"{name}: {key} must be a string")
        out[key] = value
    if not out.get("title", "").strip():
        raise ValueError(name + ": title is required")
    wait = spec.get("timeout", DEFAULT_WAIT)
    if isinstance(wait, bool) or not isinstance(wait, (int, float)) or not 0 < wait <= LONGEST_WAIT:
        raise ValueError(f"{name}: timeout must be more than 0 and at most {LONGEST_WAIT} seconds")
    out["timeout"] = wait
    if kind == "input":
        return out, warned
    for key in ("multiple", "allow_other"):
        if spec.get(key) not in (None, True, False):
            raise ValueError(f"{name}: {key} must be true or false")
        out[key] = bool(spec.get(key))
    if out["multiple"] and out["allow_other"]:
        raise ValueError(name + ": multiple and allow_other cannot be used together")
    items = spec.get("items")
    if items == {}:
        items = []
    if not isinstance(items, list):
        raise ValueError(name + ": items must be a list")
    if len(items) > MOST_ITEMS:
        raise ValueError(f"{name}: at most {MOST_ITEMS} items, got {len(items)}")
    out["items"], seen = [], set()
    for i, item in enumerate(items, 1):
        item = {"id": item} if isinstance(item, str) else item
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise ValueError(f"{name}: item {i} needs an id")
        if item["id"] in seen:
            raise ValueError(f"{name}: two items have the id {item['id']!r}")
        seen.add(item["id"])
        row = {"id": item["id"], "title": item.get("title", item["id"])}
        for key in ("title", "subtitle", "detail", "icon"):
            if item.get(key) is None:
                continue
            if not isinstance(item[key], str):
                raise ValueError(f"{name}: item {i}: {key} must be a string")
            row[key] = item[key]
        if row.get("icon") and row["icon"] not in ICONS:
            warned.append(f"{name}: no icon named {row.pop('icon')}")
        if item.get("selected") is True and out["multiple"]:
            row["selected"] = True
        out["items"].append(row)
    return out, sorted(set(warned))


def read(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


class Asks:
    """for a Host: self.window, self.herdr, self.pump and self.limit"""

    def ask_window(self, kind, spec):
        """ask the person at the window, and wait. kind is pick or input, spec is what rex.ui takes.

        {"text": ...} for typed text, {"id": ...} or {"ids": [...]} for items, and otherwise
        {"reason": cancelled|timeout|no_client|busy|failed, "detail": ... or None}"""
        try:
            asked, warned = question(kind, spec)
        except ValueError as e:
            raise self.failure(str(e))
        for text in warned:
            sys.stderr.write("warning: " + text + "\n")
        if not self.window:
            return {"reason": "no_client", "detail": None}
        folder = os.path.join(app_home(), "dactyl", "asks")
        try:
            os.makedirs(folder, mode=0o700, exist_ok=True)
            lock = open(os.path.join(folder, "lock"), "w")
        except OSError as e:
            return {"reason": "failed", "detail": f"the window's folder cannot be written: {e.strerror}"}
        with lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return {"reason": "busy", "detail": None}
            # what a run that was killed left behind
            for name in os.listdir(folder):
                if name != "lock":
                    os.unlink(os.path.join(folder, name))
            limit, began = self.limit, time.monotonic()
            self.limit = None
            try:
                return self.wait_for_answer(folder, asked)
            finally:
                if limit:
                    self.limit = (limit[0] + time.monotonic() - began, limit[1])

    def wait_for_answer(self, folder, asked):
        ident = secrets.token_hex(8)
        base = os.path.join(folder, ident)
        fd = os.open(base + ".json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(asked, f)
        try:
            try:
                self.herdr(["do", "dactyl-topbar.rex_ask-" + ident])
            except Exception:
                return {"reason": "no_client", "detail": None}
            began = time.monotonic()
            while True:
                answer = read(base + ".answer.json")
                if isinstance(answer, dict):
                    return self.checked(asked, answer)
                now = time.monotonic() - began
                if now >= asked["timeout"]:
                    return {"reason": "timeout", "detail": None}
                if now >= OPENS_WITHIN and not os.path.exists(base + ".open.json"):
                    return {"reason": "failed", "detail": "the window did not show the question"}
                self.pump(0.05)
        finally:
            # the window closes a question whose file is gone
            for end in (".json", ".open.json", ".answer.json"):
                try:
                    os.unlink(base + end)
                except OSError:
                    pass

    @staticmethod
    def checked(asked, answer):
        known = [i["id"] for i in asked.get("items") or []]
        if isinstance(answer.get("text"), str) and (asked["kind"] == "input" or asked["allow_other"]):
            return {"text": answer["text"]}
        if asked["kind"] == "pick":
            if asked["multiple"] and isinstance(answer.get("ids"), list):
                chosen = set(i for i in answer["ids"] if isinstance(i, str))
                return {"ids": [i for i in known if i in chosen]}
            if not asked["multiple"] and answer.get("id") in known:
                return {"id": answer["id"]}
        return {"reason": "cancelled", "detail": None}

    def op_ask(self, req):
        return self.ask_window(req.get("kind"), req.get("spec"))

    def run_action(self, name, args):
        """run an action of the configuration for another program, and give back its result"""
        host = os.path.join(os.path.dirname(os.path.realpath(__file__)), "dactyl-lua")
        argv = [sys.executable, "-B", host, "do", name, "--args", json.dumps(args or {}), "--window"]
        block = getattr(self, "boot", {}).get("block_id")
        r = subprocess.run(argv + (["--block", block] if block else []), capture_output=True, text=True)
        if r.returncode != 0:
            raise self.failure((r.stderr.strip().splitlines() or ["the action failed"])[0].removeprefix("Error: "), False)
        # what the action prints comes before its result
        for line in reversed(r.stdout.splitlines()):
            try:
                return {"result": json.loads(line)}
            except ValueError:
                break
        return {}
