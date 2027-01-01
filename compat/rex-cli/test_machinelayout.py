#!/usr/bin/env python3
"""a machine's layout changed over a connection that drops, stalls or is shared with another writer"""
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "rex-lua")]
import machinelayout  # noqa: E402
import rexlayout  # noqa: E402

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    if not ok:
        print(f"FAIL: {name} {detail}")


class Main:
    FAILED, UNREACHABLE = 1, 4

    class Fail(Exception):
        def __init__(self, code, message, kind=""):
            super().__init__(message)
            self.code, self.kind = code, kind


class Core:
    """lost: what becomes of each doc.set, "took" or "dropped" for an answer that never comes"""

    def __init__(self, lost=(), away=0, rival=None):
        self.value, self.version, self.lost, self.away, self.rival, self.sets = {"spaces": [], "n": 0}, 3, list(lost), away, rival, 0

    def call(self, method, params, limit=None):
        if params.get("on") != "box":
            raise AssertionError(params)
        if method == "doc.get":
            if self.away:
                self.away -= 1
                raise Main.Fail(1, "box is not reachable", "unavailable")
            return {"value": self.value, "version": self.version}
        self.sets += 1
        how = self.lost.pop(0) if self.lost else None
        if self.rival:
            self.rival, n = None, self.rival
            self.value, self.version = {"spaces": [], "n": n}, self.version + 1
        if how == "dropped":
            raise Main.Fail(1, "lost the line to box", "unavailable")
        if params["version"] != self.version:
            raise Main.Fail(1, "conflict", "conflict")
        self.value, self.version = params["value"], self.version + 1
        if how == "took":
            raise Main.Fail(4, "doc.set timed out")
        return {"version": self.version}


def change(core):
    """adds one to n, which must happen once. returns n, or the exit status"""
    there = machinelayout.There(Main, core, "box")
    try:
        rexlayout.edit(there.call, lambda doc: doc.update(n=doc["n"] + 1))
    except Main.Fail as e:
        return f"exit {e.code}"
    finally:
        there.end_turn()
    return core.value["n"]


check("a change", change(Core()) == 1)
check("an answer that is lost after the change does not make it twice", change(Core(["took"])) == 1)
check("one lost before it is sent again", change(Core(["dropped"])) == 1)
check("twice as well", change(Core(["dropped", "took"], away=0)) == 1)
check("another writer's change stays", change(Core(rival=10)) == 11)
check("also when the answer is lost", change(Core(["dropped"], rival=10)) == 11)
core = Core(["took"])
core.away = 0
first, core.call = core.call, lambda method, params, limit=None: (core.__setattr__("away", 3) if method == "doc.set" else None, first(method, params, limit))[1]
check("the connection is waited for", change(core) == 1, core.value)
machinelayout.FOLLOW = 0.6
core = Core(["took"])
second, core.call = core.call, lambda method, params, limit=None: (core.__setattr__("away", 999) if method == "doc.set" else None, second(method, params, limit))[1]
got = change(core)
check("one that stays away is not guessed about, nor asked twice", got == "exit 4" and core.sets == 1, (got, core.sets))
old = Core()
old.call = lambda method, params, limit=None: (_ for _ in ()).throw(Main.Fail(1, "box's dcore is older and has no doc.get", "needs_update"))
try:
    machinelayout.There(Main, old, "box").call("doc.get", {"name": "herdr-app"})
    said = ""
except Main.Fail as e:
    said = str(e)
old.call = lambda method, params, limit=None: (_ for _ in ()).throw(Main.Fail(4, "rex: terminal.list timed out"))
try:
    late = machinelayout.There(Main, old, "box").call("terminal.list")
except Main.Fail as e:
    late = (e.code, str(e))
check("so is one that does not answer", late == (4, "rex: box does not answer"), late)
check("an older core there is named", said == "rex: box needs a newer Dactyl for this", said)


class Slow(Core):
    """a line with a round trip, on which two commands that start together stay together"""
    gate = threading.Lock()

    def call(self, method, params, limit=None):
        time.sleep(0.02)
        with self.gate:
            got = json.loads(json.dumps(super().call(method, params, limit)))
        time.sleep(0.02)
        return got


with tempfile.TemporaryDirectory() as run:
    os.environ["XDG_RUNTIME_DIR"] = run
    core, got = Slow(), []
    each = [threading.Thread(target=lambda: got.append(change(core))) for _ in range(16)]
    [t.start() for t in each]
    [t.join() for t in each]
    check("sixteen at once over a slow line all land", core.value["n"] == 16 and not [g for g in got if isinstance(g, str)], (core.value, got))
    name = os.path.join(run, "dactyl-layout-" + hashlib.sha256(b"box").hexdigest()[:16])
    holder = subprocess.Popen([sys.executable, "-c", "import fcntl, sys, time; f = open(sys.argv[1], 'a'); fcntl.flock(f, 2); print(flush=True); time.sleep(60)", name], stdout=subprocess.PIPE)
    holder.stdout.readline()
    holder.send_signal(signal.SIGSTOP)
    machinelayout.TURN, began = 0.3, time.monotonic()
    got = change(Core(rival=10))
    check("a stopped command that has the turn holds nobody up for long", got == 11 and 0.3 <= time.monotonic() - began < 2, got)
    holder.kill()
    holder.wait()
    machinelayout.TURN, began = 30, time.monotonic()
    got = change(Core(rival=10))
    check("one that is killed gives it back", got == 11 and time.monotonic() - began < 2, got)

loader = importlib.machinery.SourceFileLoader("rexcli", os.path.join(os.path.dirname(os.path.abspath(__file__)), "rex"))
rexcli = importlib.util.module_from_spec(importlib.util.spec_from_loader("rexcli", loader))
loader.exec_module(rexcli)


def labelled(answers):
    asked = []

    def call(method, params, **how):
        asked.append(params["terminal"])
        code = answers.get(params["terminal"])
        if code:
            raise rexcli.Fail(code, "no")
    ctx = type("Ctx", (), {"core": type("Core", (), {"call": staticmethod(call)}), "there": "box", "mute": False})()
    for some in (["t1", "t2"], ["t3", "t4"]):
        rexcli.settle_labels(ctx, {addr: {} for addr in some})
    return asked


check("after one label without an answer no other is waited for", labelled({"t1": rexcli.UNREACHABLE}) == ["t1"], labelled({"t1": rexcli.UNREACHABLE}))
check("a terminal that is gone does not stop the labels", labelled({"t1": rexcli.NOT_FOUND}) == ["t1", "t2", "t3", "t4"])


def moved_away(silent):
    """a move of a tab with two panes and two floating ones. silent(number) gives True for a label that gets no answer"""
    asked, set_ = [], {}

    def call(method, params, limit=None):
        asked.append((params["terminal"], limit))
        if silent(len(asked)):
            raise rexcli.Fail(rexcli.UNREACHABLE, "no")
        set_.update({params["terminal"]: params["labels"]})
    tab = {"id": "tb", "root": {"type": "row", "children": [{"type": "block", "content": {"terminal": a}} for a in ("t1", "t2")]}}
    doc = {"spaces": [{"id": "sp2", "name": "new", "tabs": [tab]}]}
    floating = [{"addr": a, "window": None, "visible": True, "rec": {"labels": {"rex.layer": json.dumps({"id": "ly", "window": "tb"})}}} for a in ("f1", "f2")]
    ctx = type("Ctx", (), {"core": type("Core", (), {"call": staticmethod(call)}), "there": "box", "mute": False,
                           "world": type("World", (), {"blocks": floating}), "place": lambda self, doc, *s: None,
                           "relayout": lambda self, change: (change(doc), 1)})()
    rexcli.relocate(ctx, (), lambda doc: None, lambda _: ["tb"])
    return asked, set_


asked, labels = moved_away(lambda n: False)
check("floating panes are filed under the new session first", [a for a, _ in asked] == ["f1", "f2", "t1", "t2"] and labels["f1"] == {"rex.detached": "sp2"}, asked)
asked, labels = moved_away(lambda n: n == 1)
check("one label without an answer leaves no floating pane behind", labels.get("f1") == labels.get("f2") == {"rex.detached": "sp2"}, (asked, labels))
asked, _ = moved_away(lambda n: True)
check("a machine that stays silent is waited for no longer than for one label", len(asked) == 2 and sum(limit for _, limit in asked) <= rexcli.LABEL_WAIT, asked)
print(f"passed: {passed}, failed: {failed}")
sys.exit(1 if failed else 0)
