"""the layout document of a machine's own dactyl-core, changed from here

that core keeps its windows, and ours carries doc.get and doc.set to it, so nothing else is needed there.
ids and addresses are the machine's own, without its name in front
"""
import copy
import fcntl
import hashlib
import os
import re
import time

import rexhosts

# seconds to find out what became of a change whose answer was lost
FOLLOW = 12
# seconds to wait for the other commands of this computer, and then go on without a turn
TURN = 6
LOST = "unavailable", "unreachable", "timeout", ""


def same(one, two):
    """two documents, where the core leaves out a field that is null"""
    def plain(x):
        if isinstance(x, dict):
            return {k: plain(v) for k, v in x.items() if v is not None}
        return [plain(v) for v in x] if isinstance(x, list) else x
    return plain(one) == plain(two)


class There:
    """calls to dactyl-core as the machine itself would make them"""

    def __init__(self, main, core, name):
        self.main, self.core, self.name, self.turn = main, core, name, None

    def call(self, method, params=None, **how):
        params = dict(params or {})
        if method in ("terminal.list", "doc.get", "doc.set"):
            params["on"] = self.name
        elif "/" not in str(params.get("terminal") or "/"):
            params["terminal"] = f"{self.name}/{params['terminal']}"
        if method == "doc.set":
            return self.write(params)
        try:
            got = self.core.call(method, params, **how)
        except self.main.Fail as e:
            if getattr(e, "kind", "") == "needs_update":
                raise self.main.Fail(self.main.FAILED, f"rex: {self.name} needs a newer Dactyl for this")
            if str(e).endswith("timed out"):
                raise self.main.Fail(self.main.UNREACHABLE, f"rex: {self.name} does not answer")
            raise
        if method == "terminal.list":
            got = dict(got, terminals=[dict(t, address=t["address"].removeprefix(self.name + "/")) for t in got.get("terminals") or []])
        return got

    def write(self, params):
        end = None
        while True:
            try:
                done = self.core.call("doc.set", params)
                self.end_turn()
                return done
            except self.main.Fail as e:
                kind = getattr(e, "kind", "")
                if kind == "conflict" and end is None:
                    self.take_turn()
                    raise
                # a repeated write meets its own first one as a conflict
                if kind != "conflict" and kind not in LOST:
                    e.final = True
                    raise
            end = end or time.monotonic() + FOLLOW
            now = self.look(params["name"], end)
            if now.get("version") == params["version"]:
                continue
            if now.get("version") != params["version"] + 1:
                raise self.unsure()
            if same(now.get("value"), params["value"]):
                self.end_turn()
                return {"version": now["version"]}
            # another writer had that version, so this one was not taken
            late = self.main.Fail(self.main.FAILED, "rex: the layout changed meanwhile")
            late.kind = "conflict"
            raise late

    def take_turn(self):
        """after a conflict, one command of this computer at a time. on a slow line more than ten would run out of tries"""
        folder = os.environ.get("XDG_RUNTIME_DIR")
        if self.turn is not None or not folder:
            return
        try:
            self.turn = open(os.path.join(folder, "dactyl-layout-" + hashlib.sha256(self.name.encode()).hexdigest()[:16]), "a")
        except OSError:
            return
        end = time.monotonic() + TURN
        while time.monotonic() < end:
            try:
                return fcntl.flock(self.turn, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                time.sleep(0.05)
        # a stopped holder keeps its turn
        self.turn.close()
        self.turn = False

    def end_turn(self):
        if self.turn:
            self.turn.close()
            self.turn = None

    def look(self, name, end):
        while time.monotonic() < end:
            try:
                return self.core.call("doc.get", {"name": name, "on": self.name}, limit=max(1, end - time.monotonic()))
            except self.main.Fail:
                time.sleep(0.25)
        raise self.unsure()

    def unsure(self):
        e = self.main.Fail(self.main.UNREACHABLE, f"rex: lost {self.name}, so it is not known whether this was done")
        e.final = True
        return e

    def close(self):
        self.end_turn()
        self.core.close()


def enter(main, ctx, opts, pos):
    """from here on ctx is the machine's. returns the arguments without the machine's name in front of ids"""
    host = next((h for h in rexhosts.listed(ctx.call) if ctx.machine in (h["id"], h["label"], *h["endpoints"])), None)
    if not host:
        raise main.Fail(main.NOT_FOUND, f'Error: host "{ctx.machine}" not found')
    if host["state"] != "connected":
        raise main.Fail(main.UNREACHABLE, f"rex: {host['label']} is not connected")
    ctx.there, ctx.machine = host["label"], None
    ctx._core = There(main, ctx.core, host["label"])
    # the window and its focus are this computer's
    ctx._world, ctx._app_status, ctx._app_ls = None, False, False
    front = re.compile(r"^((?:window|session|block):|)" + re.escape(host["label"]) + "/")

    def own(x):
        return front.sub(r"\1", x) if isinstance(x, str) else x

    return {k: own(v) for k, v in opts.items()}, [own(x) for x in pos]


def outside(name, value):
    """an answer with its blocks named as `block ls` names them from here"""
    def walk(x, key=""):
        if isinstance(x, dict):
            return {k: v if k == "undo" else walk(v, k) for k, v in x.items()}
        if isinstance(x, list):
            return [walk(v, key) for v in x]
        return f"block:{name}/{x[6:]}" if key in ("block_id", "block_ids") and isinstance(x, str) and "/" not in x else x
    return walk(copy.deepcopy(value))
