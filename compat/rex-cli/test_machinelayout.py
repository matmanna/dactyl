#!/usr/bin/env python3
"""a machine's layout changed over a connection that drops, stalls or is shared with another writer"""
import os
import sys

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
check("an older core there is named", said == "rex: box needs a newer Dactyl for this", said)
print(f"passed: {passed}, failed: {failed}")
sys.exit(1 if failed else 0)
