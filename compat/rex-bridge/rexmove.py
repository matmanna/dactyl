"""moves windows and blocks between the sessions and splits of one Rex server, their programs running on

each move is one write, so a connection that drops took all of it or nothing. when the answer is lost,
the server is asked what it has. Rex has no call that gives a block a window of its own: a new window
opens with a stand-in that ends by itself, the block goes beside it and the stand-in closes
"""
import json
import math
import os
import sys
import time

import rexlink
import rexlayout

STANDIN = rexlink.STANDIN
L_WAS_TAB = "dactyl.was_tab"
# seconds to reach the server again and see what became of a move
FOLLOW = 12
# a person waits for these, so the server gets less time than a pane gives it
PATIENCE = {"FIRST_WAIT": 12, "QUIET_WAIT": 8, "ANSWER_WAIT": 10}
SIDES = {"left": ("horizontal", "before"), "right": ("horizontal", "after"), "above": ("vertical", "before"), "below": ("vertical", "after")}
NEEDS = {"session": "session.transfer_window", "split": "session.move_block"}
CHANGED = "the panes have changed since"
TORN = "its panes changed meanwhile, and the tab is in two parts now"
PLAIN = {"conflict": "the Rex server is busy with it, or the session is full", "not_found": "it was closed meanwhile",
         "block_not_found": "it was closed meanwhile", "window_not_found": "it was closed meanwhile", "session_not_found": "that session is closed"}
MISSING = "not_found", "block_not_found", "window_not_found"


class Refused(Exception):
    """nothing was changed"""


class Unsure(Exception):
    """the connection is gone, and with it the answer"""


def plain(rx, e):
    """for a person. the server's own words go to the log"""
    if not e.code:
        return rx.clean(e)
    sys.stderr.write("%s\n" % rx.clean(e))
    return PLAIN.get(e.code, "the Rex server did not allow it")


def abilities(rx, ctl):
    """which moves this server has a call for, asked once for each connection"""
    if getattr(ctl, "moves", None) is not None:
        return ctl.moves
    out = []
    for name, method in NEEDS.items():
        try:
            ctl.call(method, {})
        except rx.Fail as e:
            if ctl.ws.closed:
                raise
            if e.code == "method_not_found":
                continue
        out.append(name)
    ctl.moves = out
    return out


# ---- a window's layout, as session.view gives it: {"block_id"} or {"split": {direction, ratio, before, after}}

def leaves(node):
    return [node["block_id"]] if node.get("block_id") else leaves(node["split"]["before"]) + leaves(node["split"]["after"])


def shape(node):
    if node.get("block_id"):
        return node["block_id"]
    s = node["split"]
    return s.get("direction"), shape(s["before"]), shape(s["after"])


def part_of(node, blocks):
    """the part of a layout that holds exactly these blocks, or None"""
    if set(leaves(node)) == blocks:
        return node
    if node.get("block_id"):
        return None
    return part_of(node["split"]["before"], blocks) or part_of(node["split"]["after"], blocks)


def over(node, block):
    """the split a block is directly in, or None"""
    if node.get("block_id"):
        return None
    s = node["split"]
    return s if block in (s["before"].get("block_id"), s["after"].get("block_id")) else over(s["before"], block) or over(s["after"], block)


def without(node, block):
    if node.get("block_id"):
        return None if node["block_id"] == block else node
    before, after = without(node["split"]["before"], block), without(node["split"]["after"], block)
    return {"split": dict(node["split"], before=before, after=after)} if before and after else before or after


def only(node, blocks):
    """a layout without the blocks that are gone, or None"""
    for block in leaves(node):
        node = node and (node if block in blocks else without(node, block))
    return node


def beside(sid, block, anchor, direction, side, ratio):
    return "session.move_block", {"session_id": sid, "block_id": block, "anchor_block_id": anchor, "direction": direction, "side": side, "ratio": ratio}


def built(sid, node):
    """the calls that arrange a layout around its first block, wherever its other blocks are now. each of
    them leaves the place it had, so what is in the way is gone once the last one has come"""
    if node.get("block_id"):
        return []
    s = node["split"]
    first, other = leaves(s["before"])[0], leaves(s["after"])[0]
    return [beside(sid, other, first, s.get("direction") or "horizontal", "after", s.get("ratio") or 0.5), *built(sid, s["before"]), *built(sid, s["after"])]


class Mover:
    def __init__(self, rx, ctl, dial=None):
        self.rx, self.ctl, self.dial = rx, ctl, dial
        self.took = 0
        self.look()

    def look(self):
        began = time.monotonic()
        self.views = self.rx.views_of(self.ctl)
        self.took = time.monotonic() - began

    # what is where

    def window(self, wid):
        """(session, its windows, the window), or a refusal"""
        for sid, view in self.views.items():
            windows = view.get("windows") or []
            for w in windows:
                if w["window_id"] == wid:
                    return sid, windows, w
        return None, [], None

    def holder(self, block):
        """(session, window, layer) of a block"""
        for sid, view in self.views.items():
            for w, layer, b in self.rx.blocks_of(view):
                if b["block_id"] == block:
                    return sid, w, layer
        return None, None, None

    def tiled(self, w):
        return next((layer.get("layout") for layer in w.get("layers") or [] if layer.get("kind") == "tiled"), None)

    def floats(self, w):
        return any(layer.get("kind") != "tiled" for layer in w.get("layers") or [])

    def next_to(self, wid):
        _, windows, w = self.window(wid)
        at = windows.index(w) + 1
        return windows[at]["window_id"] if at < len(windows) else None

    def session(self, sid):
        if sid not in self.views:
            raise Refused("that session is closed")
        return self.views[sid]

    def at(self, sid, before):
        """a place that is still there"""
        known = [w["window_id"] for w in self.session(sid).get("windows") or []]
        return {"before_window_id": before} if before in known else {}

    def can(self, name):
        if name not in abilities(self.rx, self.ctl):
            raise Refused("this Rex server cannot move tabs between sessions" if name == "session" else "this Rex server cannot move panes")

    # a move, made once and looked up when its answer is lost

    def make(self, calls, done):
        """calls() gives what is left to do. done() says whether the server has it"""
        end = None
        while True:
            try:
                left = calls()
                answers = self.ctl.together(left) if left else []
                wrong = next((a for a in answers if isinstance(a, self.rx.Fail)), None)
                self.look()
                if wrong and not done():
                    raise wrong
                return answers
            except (self.rx.Fail, OSError):
                if not self.ctl.ws.closed:
                    raise
            end = end or time.monotonic() + FOLLOW
            self.again(end)
            if done():
                return []

    def again(self, end):
        while self.dial and time.monotonic() < end:
            try:
                self.ctl = self.dial()
                self.look()
                return
            except (self.rx.Fail, OSError):
                time.sleep(0.3)
        raise Unsure("the connection was lost, so it is not known whether this was done")

    def relook(self):
        """look(), on a new connection when this one is gone"""
        try:
            if not self.ctl.ws.closed:
                return self.look()
        except (self.rx.Fail, OSError):
            if not self.ctl.ws.closed:
                raise
        self.again(time.monotonic() + FOLLOW)

    def there(self, blocks=(), windows=()):
        """whether all of these are still open, in whatever session"""
        self.relook()
        return all(self.holder(b)[1] for b in blocks) and all(self.window(w)[0] for w in windows)

    def missing(self, what, blocks=(), windows=()):
        """for what is not where it was"""
        self.relook()
        found = any(self.holder(b)[1] for b in blocks) or any(self.window(w)[0] for w in windows)
        return Refused("that %s %s" % (what, "was moved meanwhile" if found else "is closed"))

    def refused(self, e, blocks=(), windows=()):
        why = plain(self.rx, e)
        if e.code in MISSING and (blocks or windows) and self.there(blocks, windows):
            why = "it was moved meanwhile"
        return Refused(why)

    def ours(self, wid, blocks):
        """the blocks among these that are in this window"""
        w = self.window(wid)[2]
        here = {b["block_id"] for layer in w.get("layers") or [] for b in layer.get("blocks") or []} if w else set()
        return [b for b in blocks if b in here]

    def alone(self, block):
        w = self.holder(block)[1]
        return bool(w) and leaves(self.tiled(w) or {"block_id": ""}) == [block]

    def alive(self, home, blocks):
        return [b for b in blocks if self.holder(b)[0] == home]

    def gather(self, home, layout, wid):
        """what could not move as a whole stands in one window again, or it is said that it does not"""
        self.relook()
        for turn in range(4):
            live = self.alive(home, leaves(layout))
            stayed = self.ours(wid, live)
            if not stayed or len(stayed) == len(live):
                return
            if turn == 3:
                raise Refused(TORN)
            tree = only(layout, live)
            first = leaves(tree)[0]
            try:
                self.ctl.together([*([] if first in stayed else [beside(home, first, stayed[0], "horizontal", "before", 0.5)]), *built(home, tree)])
                self.look()
            except (self.rx.Fail, OSError):
                self.relook()

    # the moves. each returns what undo() needs

    def transfer(self, wid, to, before=None):
        home, _, w = self.window(wid)
        if not w:
            raise self.missing("tab", windows=[wid])
        self.session(to)
        if home == to:
            raise Refused("it is in that session already")
        self.can("session")
        undo = {"kind": "transfer", "window": wid, "from": home, "to": to, "before": self.next_to(wid)}
        self.carry(wid, to, before)
        return {"window": wid, "session": to, "undo": undo}

    def carry(self, wid, to, before):
        def calls():
            now = self.window(wid)[0]
            if not now:
                raise self.missing("tab", windows=[wid])
            return [] if now == to else [("session.transfer_window", {"session_id": now, "window_id": wid, "to_session_id": to, **self.at(to, before)})]
        try:
            self.make(calls, lambda: self.window(wid)[0] == to)
        except self.rx.Fail as e:
            raise self.refused(e, windows=[wid])

    def join(self, wid, way, anchor, ratio=0.5):
        """ratio is the share of the window that moves"""
        home, _, w = self.window(wid)
        sid, there, layer = self.holder(anchor)
        if not w or not there:
            raise self.missing("tab", windows=[wid]) if not w else self.missing("pane", [anchor])
        if there is w:
            raise Refused("a tab cannot go beside its own pane")
        if sid != home:
            raise Refused("both must be in one session")
        if layer.get("kind") != "tiled" or self.floats(w) or not self.tiled(w):
            raise Refused("a floating pane cannot share a split")
        self.can("split")
        moved, (direction, side) = self.tiled(w), SIDES[way]
        blocks, target = leaves(moved), there["window_id"]
        undo = {"kind": "join", "was": wid, "session": home, "window": target, "moved": blocks, "label": w.get("label") or "", "before": self.next_to(wid)}

        def calls():
            live = self.alive(home, blocks)
            if not live:
                raise self.missing("tab", blocks)
            if self.holder(anchor)[0] != home or self.holder(anchor)[1]["window_id"] != target:
                raise self.missing("pane", [anchor])
            layout = only(moved, live)
            return [beside(home, leaves(layout)[0], anchor, direction, side, ratio if side == "before" else 1 - ratio), *built(home, layout)]

        def done():
            live = self.alive(home, blocks)
            return bool(live) and len(self.ours(target, live)) == len(live)

        for turn in range(3):
            try:
                self.make(calls, done)
                break
            except (self.rx.Fail, Refused) as e:
                self.relook()
                # a pane that closed meanwhile is left out of the next try
                if turn < 2 and isinstance(e, self.rx.Fail) and e.code == "not_found":
                    continue
                self.gather(home, moved, wid)
                raise e if isinstance(e, Refused) else self.refused(e, [*blocks, anchor])
        blocks = [b for b in blocks if self.holder(b)[1]]
        if not blocks:
            raise Refused("that tab is closed")
        # someone else can have moved or closed it since
        sid, now, _ = self.holder(blocks[0])
        undo.update(moved=blocks, after=shape(self.tiled(now)) if now["window_id"] == target and self.tiled(now) else None)
        return {"window": now["window_id"], "session": sid, "undo": undo}

    def own_window(self, home, layout, label, then):
        """a window for blocks that share one now. then(window) gives the calls that put it in its place"""
        blocks = leaves(layout)
        was = self.holder(blocks[0])[1]["window_id"]
        lasts = [max(1, min(5, math.ceil(self.took * 3)))]
        mark = STANDIN + "-" + os.urandom(4).hex()
        # the windows that a stand-in was made in
        opened = set()

        def held(w):
            return [b for layer in w.get("layers") or [] for b in layer.get("blocks") or []]

        def found():
            """the new one holds nothing but these blocks and the stand-in, or is the stand-in's and holds all of them"""
            live = {b for b in blocks if self.holder(b)[1]}
            for view in self.views.values():
                for w in view.get("windows") or []:
                    ids = [b["block_id"] for b in held(w) if b.get("label") != mark]
                    if w["window_id"] != was and ids and (set(ids) <= set(blocks) or w["window_id"] in opened and live and live <= set(ids)):
                        return w["window_id"]
            return None

        def standin():
            return next(((b["block_id"], w["window_id"]) for w, _, b in self.rx.blocks_of(self.session(home)) if b.get("label") == mark), (None, None))

        def calls():
            live = [b for b in blocks if self.holder(b)[1]]
            new = found()
            extra, window = standin()
            opened.update([window] if window else [])
            away = [("block.close", {"session_id": home, "block_id": extra})] if extra else []
            if new and self.window(new)[0] != home:
                return then(new)
            live = self.alive(home, live)
            if not live:
                raise self.missing("pane", blocks)
            tree = only(layout, live)
            first = leaves(tree)[0]
            if new:
                near = self.ours(new, live)
                return [*([] if first in near else [beside(home, first, near[0], "horizontal", "before", 0.5)]), *away, *built(home, tree), *then(new)]
            # the answer to an earlier try can have been lost
            if not extra:
                block = {"flavor": self.rx.SHELL_FLAVOR, "label": mark, "options": {"shell": "none", "command": ["sleep", str(lasts[0])]}}
                lasts[0] = 5
                made = self.ctl.call("session.new_window", {"session_id": home, "layout": {"block": block}, "focus": False,
                                                            **({"window_label": label[:128]} if label else {})})
                extra, window = made["block_ids"][0], made["window_id"]
                opened.add(window)
            return [beside(home, first, extra, "horizontal", "after", 0.5), ("block.close", {"session_id": home, "block_id": extra}),
                    *built(home, tree), *then(window)]

        def done():
            new, live = found(), [b for b in blocks if self.holder(b)[1]]
            return bool(new) and len(self.ours(new, live)) == len(live) and then(new) == []

        for turn in range(3):
            try:
                self.make(calls, done)
                new = found()
                if new:
                    return new
                raise Refused(CHANGED)
            except self.rx.Fail as e:
                self.relook()
                # a slow line can outlast the stand-in, and a block can close meanwhile
                if turn < 2 and e.code == "not_found" and any(self.holder(b)[1] for b in blocks):
                    continue
                raise

    def part(self, block, to=None, before=None, label=""):
        home, w, layer = self.holder(block)
        if not w:
            raise self.missing("pane", [block])
        if layer.get("kind") != "tiled":
            raise Refused("a floating pane cannot have a tab of its own")
        tree = self.tiled(w)
        if len(leaves(tree)) < 2:
            raise Refused("the pane already has a tab of its own")
        to = to or home
        self.session(to)
        self.can("split")
        if to != home:
            self.can("session")
        undo = {"kind": "part", "session": home, "window": w["window_id"], "block": block, "layout": tree}

        def then(wid):
            sid, windows, _ = self.window(wid)
            if to != home:
                return [] if sid == to else [("session.transfer_window", {"session_id": home, "window_id": wid, "to_session_id": to, **self.at(to, before)})]
            place = self.at(home, before)
            if sid and (self.next_to(wid) == place.get("before_window_id")):
                return []
            return [("session.move_window", {"session_id": home, "window_id": wid, **place})]

        try:
            made = self.own_window(home, {"block_id": block}, label, then)
        except (self.rx.Fail, Refused) as e:
            self.relook()
            sid, mine, _ = self.holder(block)
            if sid == to and mine["window_id"] != w["window_id"] and self.alone(block):
                return {"window": mine["window_id"], "session": to, "undo": undo}
            self.back(undo)
            raise e if isinstance(e, Refused) else self.refused(e, [block])
        return {"window": made, "session": to, "undo": undo}

    def back(self, undo):
        """a pane that got its window and not its place goes back"""
        if self.holder(undo["block"])[1] and self.holder(undo["block"])[1]["window_id"] != undo["window"]:
            try:
                self.undo(undo)
            except (Refused, self.rx.Fail):
                if self.alone(undo["block"]):
                    raise Refused("it stays in a tab of its own, as its old tab has changed")

    def undo(self, was):
        return {"transfer": self.undo_transfer, "join": self.undo_join, "part": self.undo_part}[was["kind"]](was)

    def undo_transfer(self, was):
        if self.window(was["window"])[0] != was["to"]:
            raise Refused(CHANGED)
        if was["from"] not in self.views:
            raise Refused("its session is closed")
        self.carry(was["window"], was["from"], was["before"])

    def undo_join(self, was):
        sid, _, w = self.window(was["window"])
        tree = w and self.tiled(w)
        if sid != was["session"] or not tree or json.dumps(shape(tree)) != json.dumps(was["after"]):
            raise Refused(CHANGED)
        layout = part_of(tree, set(was["moved"]))
        if not layout:
            raise Refused(CHANGED)

        def then(wid):
            place = self.at(sid, was["before"])
            at = self.window(wid)[2] and self.next_to(wid) == place.get("before_window_id")
            return [] if at else [("session.move_window", {"session_id": sid, "window_id": wid, **place})]

        try:
            return {was["was"]: self.own_window(sid, layout, was["label"], then)}
        except (self.rx.Fail, Refused) as e:
            self.gather(sid, layout, was["window"])
            raise e if isinstance(e, Refused) else self.refused(e, leaves(layout))

    def undo_part(self, was):
        block, home = was["block"], was["session"]
        sid, mine, _ = self.holder(block)
        there, _, w = self.window(was["window"])
        tree = w and self.tiled(w)
        if not mine or [b for layer in mine["layers"] for b in layer.get("blocks") or [] if b["block_id"] != block and not (b.get("label") or "").startswith(STANDIN)] \
                or there != home or not tree or shape(tree) != shape(without(was["layout"], block)):
            raise Refused(CHANGED)
        wid, before = mine["window_id"], self.next_to(mine["window_id"])

        def calls():
            """beside what is left of its neighbors"""
            tree = self.tiled(self.window(was["window"])[2] or {})
            now = self.holder(block)[0]
            if not now:
                raise Refused("that pane is closed")
            layout = tree and only(was["layout"], [*leaves(tree), block])
            split = layout and over(layout, block)
            first = split and split["before"].get("block_id") == block
            near = split and part_of(tree, set(leaves(split["after" if first else "before"])))
            if not near:
                raise Refused(CHANGED)
            return [*([("session.transfer_window", {"session_id": now, "window_id": wid, "to_session_id": home})] if now != home else []),
                    beside(home, block, leaves(near)[0], split.get("direction") or "horizontal", "before" if first else "after", split.get("ratio") or 0.5),
                    *built(home, near)]

        for turn in range(3):
            try:
                return self.make(calls, lambda: (self.holder(block)[1] or {}).get("window_id") == was["window"]) and None
            except (self.rx.Fail, Refused) as e:
                self.relook()
                if turn < 2 and isinstance(e, self.rx.Fail) and e.code == "not_found":
                    continue
                if sid != home and self.window(wid)[0] == home:
                    self.carry(wid, sid, before)
                raise e if isinstance(e, Refused) else self.refused(e, [block])


# ---- the window's side: its own ids, which the bridge of the server remembers

class Names:
    def __init__(self, link):
        self.link = link
        self.sessions = {v: k for k, v in (link.known.get("spaces") or {}).items()}
        self.windows = {v: k for k, v in (link.known.get("tabs") or {}).items()}

    def session(self, space):
        return self.known(self.sessions, space, "that session is closed")

    def window(self, tab):
        return self.known(self.windows, tab, "that tab is closed")

    def known(self, among, ident, why):
        if ident not in among:
            raise Refused(why)
        return among[ident]


def told(core, address):
    try:
        was = json.loads((core.call("terminal.get", {"terminal": address}).get("labels") or {}).get(L_WAS_TAB) or "{}")
        return {"name": str(was["name"]), "index": max(0, int(was["index"]))}
    except (ValueError, KeyError, TypeError, OSError, rexlayout.LayoutError):
        return {}


def note(core, address, was):
    try:
        core.call("terminal.label", {"terminal": address, "labels": {L_WAS_TAB: json.dumps(was) if was else ""}})
    except (OSError, rexlayout.LayoutError):
        pass


def main(rx, args):
    """one job of the window, from stdin: {"do": "move"|"join"|"part"|"undo", ...} in the window's ids"""
    for name, seconds in PATIENCE.items():
        setattr(rx, name, seconds)
    job = json.load(sys.stdin)
    state = rexlink.state_dir(args)
    entry = rexlink.Registry(state).find(args.target)
    if not entry:
        raise rx.Fail("no remembered server matches " + args.target)
    link = rexlink.Link(rx, state, entry["id"])
    rexlink.os.environ["DACTYL_REX_SSH_CONTROL"] = rexlink.control_path(state, entry["id"])
    names, core = Names(link), link.core

    def dial():
        ctl = rx.Control(entry["target"], entry.get("rex") or "rex")
        ctl.call("session.attach_all", {"event_scope": "session"})
        return ctl

    try:
        mover = Mover(rx, dial(), dial)
        print(json.dumps(carry_out(job, mover, names, link, core)))
        mover.ctl.ws.close()
        return 0
    except Refused as e:
        raise rx.Fail(str(e))
    except rx.Fail as e:
        raise rx.Fail(plain(rx, e))
    except OSError:
        raise rx.Fail("the connection was lost before anything changed")
    except Unsure as e:
        sys.stderr.write("dactyl-rex: %s\n" % e)
        return 4
    finally:
        core.close()


def carry_out(job, mover, names, link, core):
    do = job["do"]
    if do == "undo":
        renamed = mover.undo(job["undo"])
        for address, was in (job["undo"].get("notes") or {}).items():
            note(core, address, was)
        # a tab that comes back out of a split is a new window there, and older undos name the old one
        renamed = renamed or {}
        return {"renamed": renamed, "tabs": {link.tab_id(a): link.tab_id(b) for a, b in renamed.items()}}
    if do == "move":
        got = mover.transfer(names.window(job["tab"]), names.session(job["to"]))
    elif do == "join":
        wid = names.window(job["tab"])
        windows = mover.window(wid)[1]
        mine = {t["labels"][rexlink.L_BLOCK]: a for a, t in link.mine(link.records()).items() if t.get("state") == "live"}
        got = mover.join(wid, job["way"], job["beside"])
        moved = got["undo"]["moved"]
        if len(moved) == 1 and moved[0] in mine:
            at = [w["window_id"] for w in windows].index(wid)
            note(core, mine[moved[0]], {"id": job["tab"], "name": names_label(got["undo"]["label"]), "index": at, "beside": mine.get(job["beside"])})
            got["undo"]["notes"] = {mine[moved[0]]: None}
    else:
        home, w, _ = mover.holder(job["block"])
        if not w:
            raise mover.missing("pane", [job["block"]])
        to, was = names.session(job["to"]) if job.get("to") else None, told(core, job["terminal"])
        windows = [x["window_id"] for x in mover.session(home)["windows"]]
        before = None
        if not to:
            if "after" in job:
                at = windows.index(names.window(job["after"])) + 1 if job["after"] else 0
            else:
                at = was.get("index", windows.index(w["window_id"]) + 1)
            before = windows[at] if at < len(windows) else None
        got = mover.part(job["block"], to, before, job.get("label") or was.get("name") or "")
        if was:
            got["undo"]["notes"] = {job["terminal"]: dict(was, id=None, beside=None)}
            note(core, job["terminal"], None)
    return {"window_id": "window:" + link.tab_id(got["window"]), "undo": dict(got["undo"], sent={"to": link.space_id(got["session"])})}


def names_label(label):
    import re
    return "" if re.fullmatch(r"Window [0-9a-f]{8}", label) else label
