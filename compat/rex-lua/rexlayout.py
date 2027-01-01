"""sessions, windows and pane trees, shared by the rex command line and dactyl-lua

a session is a herdr space, a window is a tab, a block is a terminal. the layout is the
window app's `herdr-app` document, kept in dactyl-core; terminal labels stand in for
terminals the document does not list yet
"""

import json
import os
import re
import subprocess
import sys

DOC = "herdr-app"
SPACE, TAB = "herdr.space", "herdr.tab"
L_BLOCK, L_SESSION, L_WINDOW, L_KEEP = "rex.label", "rex.session", "rex.window", "rex.keep_open"
L_WINDOW_LABEL = "rex.window.label"
L_DETACHED = "rex.detached"
L_ENDED = "rex.ended"
# dactyl-core's extra notifications, as rex's terminal events and their fields
EXTRA_EVENTS = {
    "bell": ("bell", ()),
    "notification": ("desktop_notification", ("title", "body")),
    "progress": ("progress_report", ("state", "progress")),
    "clipboard": ("clipboard_written", ("text",)),
    "status_removed": ("program_status_removed", ("ids", "reason")),
    "resume": ("program_resume_changed", ("records", "reason")),
}
AXIS = {"right": ("row", False), "left": ("row", True), "below": ("column", False), "above": ("column", True)}


class LayoutError(Exception):
    pass


def new_id(prefix):
    import uuid
    return prefix + uuid.uuid4().hex


def shell_argv(command, shell=None, interactive=False, remote=False):
    """the argv that starts command in a login shell's environment, as rex does, and whether the shell can do that"""
    command = list(command or [])
    if shell == "none" or not (command or shell or interactive):
        return command, True
    if not shell:
        import pwd
        shell = "sh" if remote else os.environ.get("SHELL") or pwd.getpwuid(os.getuid()).pw_shell or "sh"
    flags = ["-l"] + (["-i"] if interactive else [])
    kind = os.path.basename(shell)
    if not command:
        return [shell] + flags, True
    if kind == "fish":
        return [shell] + flags + ["-c", "exec $argv"] + command, True
    if kind in ("sh", "bash", "zsh", "dash", "ksh"):
        return [shell] + flags + ["-c", 'exec "$@"', shell] + command, True
    return command, False


# older dactyl-core and herdr-core do not set it, and the address is not known before the terminal is made
NAMED = 'export REX_BLOCK="block:${DC_TERMINAL_ID:-$HC_TERMINAL_ID}"; exec "$@"'


def named(argv):
    """argv with REX_BLOCK set, which programs written for rex look for"""
    return ["sh", "-c", NAMED, "sh"] + argv


# the window drops the pane of a finished terminal, so this keeps the terminal running and says on a label how the program ended.
# job control lets dactyl-core see the program in front. a program stopped with ctrl+z has nobody to continue it but this.
# when ctrl+c ends the program, bash leaves the script, so the rest is in the exit trap, and dash dies without a trap for it
HELD = """keep() {
code=$?; trap - EXIT; trap : INT QUIT
set +m; stty -echo -icanon -isig 2>/dev/null; printf '\\033[?25l'
n=0
until "$0" label "${DC_TERMINAL_ID:-$HC_TERMINAL_ID}" "rex.ended=$code $$" >/dev/null 2>&1; do
n=$((n + 1)); [ $n -lt 4 ] || exit $code; sleep $n
done
while read -r _; do :; done
exit $code
}
trap keep EXIT; [ -n "$BASH_VERSION" ] || trap : INT QUIT
set -m 2>/dev/null
"$@"; code=$?
while jobs %% >/dev/null 2>&1; do fg %% >/dev/null; code=$?; done
exit $code"""


def held(argv, dcore):
    """argv with its last screen kept in its pane when it ends, until the terminal is closed"""
    return ["sh", "-c", HELD, dcore] + argv


def unheld(argv):
    return argv[4:] if argv and argv[1:3] == ["-c", HELD] else argv


def ended(record):
    """the exit code of a held program that ended, else None. the pid tells a label that outlived its terminal's program"""
    code, _, pid = str((record.get("labels") or {}).get(L_ENDED) or "").partition(" ")
    return int(code) if code.isdigit() and record.get("state") == "live" and pid == str(record.get("pid") or pid) else None


def settled(record):
    """a terminal's record, finished when all that is left of it is what held() keeps"""
    argv, code = unheld(record.get("argv")), ended(record)
    if argv is not record.get("argv"):
        record = dict(record, argv=argv)
    return record if code is None else dict(record, state="finished", exit_code=code, foreground=None)


def settle(result):
    """what terminal.get, terminal.list or events.subscribe answered, with settled records"""
    if isinstance(result, dict) and isinstance(result.get("terminals"), list):
        return dict(result, terminals=[settled(t) if isinstance(t, dict) else t for t in result["terminals"]])
    return settled(result) if isinstance(result, dict) and "labels" in result else result


def unwrapped(argv):
    """the command shell_argv was given, for an argv it made"""
    if argv and argv[1:3] == ["-c", NAMED]:
        argv = argv[4:]
    argv = unheld(argv)
    for run, skip in (('exec "$@"', 2), ("exec $argv", 1)):
        if argv and argv[1:2] == ["-l"] and run in argv[2:5]:
            return argv[argv.index(run) + skip:]
    return argv


def terminal_of(node):
    return (node.get("content") or {}).get("terminal") if isinstance(node, dict) else None


def leaves(node, out=None):
    out = [] if out is None else out
    if isinstance(node, dict):
        if terminal_of(node):
            out.append(terminal_of(node))
        for child in node.get("children") or []:
            leaves(child, out)
    return out


class World:
    def __init__(self, call, machine=None):
        params = {"all": True}
        if machine:
            params["on"] = machine
        listing = call("terminal.list", params)
        try:
            got = call("doc.get", {"name": DOC, **({"on": machine} if machine else {})}) or {}
        except Exception:
            got = {}
        doc = got.get("value") if isinstance(got.get("value"), dict) else {}
        self.doc_spaces = {s.get("id"): s for s in doc.get("spaces") or [] if isinstance(s, dict)}
        self.doc_tabs, placed = {}, {}
        for sid, s in self.doc_spaces.items():
            for t in s.get("tabs") or []:
                self.doc_tabs[t.get("id")] = t
                for i, term in enumerate(leaves(t.get("root"))):
                    placed[f"{machine}/{term}" if machine and "/" not in term else term] = (sid, t.get("id"), i)
        space_rank = {sid: i for i, sid in enumerate(self.doc_spaces)}
        tab_rank = {tid: i for i, tid in enumerate(self.doc_tabs)}

        self.records = {t["address"]: t for t in listing.get("terminals", [])}
        # dactyl-core lists nothing of a machine it has lost. its blocks keep their places, as in rex
        lost = {m.get("name") for m in listing.get("machines") or [] if m.get("state") != "connected"} if not machine else ()
        for term, (sid, tid, _) in placed.items():
            if term not in self.records and term.partition("/")[0] in lost and "/" in term:
                self.records[term] = {"address": term, "state": "live", "away": True, "labels": {SPACE: sid, TAB: tid}}
        self.blocks = []
        for rec in sorted(self.records.values(), key=lambda r: r.get("created_ms") or 0):
            labels = rec.get("labels") or {}
            live = rec.get("state") == "live"
            where = placed.get(rec["address"])
            self.blocks.append({
                "id": "block:" + rec["address"], "addr": rec["address"],
                "label": labels.get(L_BLOCK) or rec.get("name") or "",
                "space": where[0] if where else labels.get(SPACE),
                "tab": where[1] if where else labels.get(TAB),
                "order": where[2] if where else 1 << 30, "live": live, "rec": rec,
                "visible": live or labels.get(L_KEEP) == "1", "session": None, "window": None,
            })

        sessions = {}
        for b in self.blocks:
            if not b["visible"] or not b["space"]:
                continue
            s = sessions.setdefault(b["space"], {"id": "session:" + b["space"], "raw": b["space"],
                                                 "windows": {}, "blocks": [], "created": b["rec"].get("created_ms") or 0})
            s["blocks"].append(b)
            tab = b["tab"] or b["space"]
            w = s["windows"].setdefault(tab, {"id": "window:" + tab, "raw": tab, "blocks": [],
                                              "session": s, "created": b["rec"].get("created_ms") or 0})
            w["blocks"].append(b)
            b["session"], b["window"] = s, w
        for s in sessions.values():
            named = (self.doc_spaces.get(s["raw"]) or {}).get("name")
            first = s["blocks"][0]
            s["managed"] = s["raw"] in self.doc_spaces
            s["label"] = (named or _label(s["blocks"], L_SESSION)
                          or os.path.basename((first["rec"].get("cwd") or "").rstrip("/")) or "~")
            windows = sorted(s["windows"].values(), key=lambda w: (tab_rank.get(w["raw"], 1 << 30), w["created"]))
            for w in windows:
                named = (self.doc_tabs.get(w["raw"]) or {}).get("name")
                w["managed"] = w["raw"] in self.doc_tabs
                w["label"] = named or _label(w["blocks"], L_WINDOW_LABEL) or _label(w["blocks"], L_WINDOW) or ""
                w["blocks"].sort(key=lambda b: (b["order"], b["rec"].get("created_ms") or 0))
            s["windows"] = windows
        self.sessions = sorted(sessions.values(), key=lambda s: (space_rank.get(s["raw"], 1 << 30), s["created"]))

    def windows(self):
        return [w for s in self.sessions for w in s["windows"]]

    def visible_blocks(self):
        return [b for b in self.blocks if b["visible"]]


def _label(blocks, key):
    return next((b["rec"]["labels"][key] for b in blocks if (b["rec"].get("labels") or {}).get(key)), None)


# the longest wait before each further try, 0.62 s in all: a lua host does nothing else meanwhile
WAITS = (0.02, 0.04) + (0.08,) * 7


def edit(call, change, name=DOC):
    """apply change(document) and write it back, again if someone else wrote first"""
    import copy, random, time
    for attempt in range(len(WAITS) + 1):
        got = call("doc.get", {"name": name}) or {}
        value = got.get("value") if isinstance(got.get("value"), dict) else {}
        before = json.dumps(value, sort_keys=True)
        value = copy.deepcopy(value)
        if name == DOC:
            value.setdefault("spaces", [])
        result = change(value)
        if json.dumps(value, sort_keys=True) == before:
            return result, got.get("version") or 0
        try:
            done = call("doc.set", {"name": name, "value": value, "version": got.get("version") or 0})
        except Exception as e:
            late = getattr(e, "kind", None) == "conflict"
            # final: it is known not to be another writer
            if attempt == (len(WAITS) if late else 5) or getattr(e, "final", False):
                raise
            # writers that start together would meet again
            if late:
                time.sleep(random.uniform(0, WAITS[attempt]))
            continue
        return result, (done or {}).get("version") or (got.get("version") or 0) + 1


def find_space(doc, sid):
    return next((s for s in doc["spaces"] if s.get("id") == sid), None)


def find_tab(doc, tid):
    for s in doc["spaces"]:
        for t in s.get("tabs") or []:
            if t.get("id") == tid:
                return s, t
    return None, None


def materialize(doc, session):
    """add to the document whatever it does not yet list of a session"""
    space = find_space(doc, session["raw"])
    if space is None:
        folder = session["blocks"][0]["rec"].get("cwd") or os.path.expanduser("~")
        space = {"id": session["raw"], "name": session["label"], "folder": folder, "machine": None, "tabs": []}
        doc["spaces"].append(space)
    listed = {term for s in doc["spaces"] for t in s.get("tabs") or [] for term in leaves(t.get("root"))}
    for w in session["windows"]:
        _, tab = find_tab(doc, w["raw"])
        missing = [b["addr"] for b in w["blocks"] if b["addr"] not in listed and "/" not in b["addr"]]
        if tab is None:
            if not missing:
                continue
            tab = {"id": w["raw"], "name": w["label"], "root": {"id": w["raw"], "type": "row", "children": []}}
            space.setdefault("tabs", []).append(tab)
        if missing and terminal_of(tab["root"]):
            tab["root"] = {"id": w["raw"], "type": "row", "children": [tab["root"]]}
        for addr in missing:
            tab["root"].setdefault("children", []).append(_leaf(addr))


def place(doc, world, *sessions):
    """materialize() sessions as a fresh world has them: what has closed since they were looked up must not come back"""
    raws = [s["raw"] for s in sessions if s]
    for s in world.sessions:
        if s["raw"] in raws:
            materialize(doc, s)
    return world


def still(world, addr):
    if addr not in world.records:
        raise LayoutError("the block is closed")


def _leaf(addr):
    return {"id": "adopt:p:" + addr, "type": "block", "content": {"terminal": addr}}


def _find(node, addr, parent=None):
    if terminal_of(node) == addr or addr.startswith("split:") and node.get("id") == addr[6:]:
        return node, parent
    for child in node.get("children") or []:
        got = _find(child, addr, node)
        if got:
            return got
    return None


def locate(doc, addr):
    for s in doc["spaces"]:
        for t in s.get("tabs") or []:
            got = _find(t.get("root") or {}, addr)
            if got:
                return s, t, got[0], got[1]
    return None


def _weight(node):
    return (node.get("size") or {}).get("weight", 1)


def _collapse(node, root=False):
    """a row or column left with one child becomes that child, in its place"""
    if "children" not in node:
        return
    for child in node["children"]:
        _collapse(child)
    node["children"] = [c for c in node["children"] if c.get("children", True) != []]
    if len(node["children"]) != 1:
        return
    only = node["children"][0]
    if not root:
        size = node.get("size")
        node.clear()
        node.update(only)
        node.pop("size", None)
        if size:
            node["size"] = size
    elif "children" in only:
        node["type"], node["children"] = only.get("type"), only["children"]


def remove(doc, addr, keep_tab=None):
    """take a terminal's pane out of the document; an emptied tab and session go with it"""
    got = locate(doc, addr)
    if not got:
        return None
    space, tab, node, parent = got
    root = tab["root"]
    taken = dict(node)
    if parent is None:
        root.pop("content", None)
        root.update({"type": "row", "children": []})
        taken["id"] = "adopt:p:" + addr
    else:
        parent["children"].remove(node)
    _collapse(root, root=True)
    if not root.get("children") and tab.get("id") != keep_tab:
        space["tabs"].remove(tab)
        if not space["tabs"]:
            doc["spaces"].remove(space)
    return taken


def insert(doc, anchor, addr, direction, share=0.5):
    """put addr beside anchor, giving it `share` of the anchor's room; returns the split's id"""
    if addr == anchor:
        raise LayoutError("a block cannot be placed beside itself")
    held = locate(doc, anchor)
    if not held:
        raise LayoutError("the anchor has no place in the layout")
    return _beside(doc, anchor, remove(doc, addr, keep_tab=held[1].get("id")) or _leaf(addr), direction, share)


def _beside(doc, anchor, node, direction, share):
    kind, before = AXIS[direction]
    _, tab, target, parent = locate(doc, anchor)
    new = dict(node)
    if parent is not None and parent.get("type") == kind:
        siblings = parent["children"]
        total = sum(_weight(c) for c in siblings)
        for c in siblings:
            c["size"] = {"weight": _weight(c) / total}
        room = target["size"]["weight"]
        new["size"], target["size"] = {"weight": room * share}, {"weight": room * (1 - share)}
        siblings.insert(siblings.index(target) + (0 if before else 1), new)
        return parent.get("id")
    inner = dict(target)
    if parent is None and "children" in inner:
        inner["id"] = new_id("s")
    inner["size"], new["size"] = {"weight": 1 - share}, {"weight": share}
    pair = [new, inner] if before else [inner, new]
    if parent is tab["root"] and len(parent["children"]) == 1:
        parent["type"], parent["children"] = kind, pair
        return parent.get("id")
    size = target.get("size")
    split_id = tab.get("id") if parent is None else new_id("s")
    target.clear()
    target.update({"id": split_id, "type": kind, "children": pair})
    if size:
        target["size"] = size
    return split_id


def _spread(node):
    """a row in a row, or a column in a column, as one"""
    kids = []
    for child in node.get("children") or []:
        _spread(child)
        inner = child.get("children")
        if not inner or child.get("type") != node.get("type"):
            kids.append(child)
            continue
        total = sum(_weight(c) for c in inner) or 1
        kids += [dict(c, size={"weight": _weight(child) * _weight(c) / total}) for c in inner]
    if kids:
        node["children"] = kids


def _place_of(space, tab):
    import copy
    return {"space": space.get("id"), "index": space["tabs"].index(tab), "tab": copy.deepcopy(tab)}


def _undo(before, doc, beside, *tabs):
    """what restore() needs: the tabs as they were and as they are now, and a pane that took or gave the room"""
    import copy
    return {"before": before, "after": {tid: copy.deepcopy(find_tab(doc, tid)[1]["root"]) for tid in tabs}, "beside": beside}


def _what(node):
    """a pane by its terminal, or by its mod"""
    content = node.get("content") or {}
    return terminal_of(node) or "mod " + str(content.get("mod") or sorted(content))


def _inside(node):
    return [x for c in node["children"] for x in _inside(c)] if node.get("children") else [_what(node)]


def _solid(node):
    while len(node.get("children") or []) == 1:
        node = node["children"][0]
    return node


def _pairs(one, two):
    """the nodes of two trees side by side, None when the panes or their arrangement differ"""
    one, two = _solid(one), _solid(two)
    kids, others = one.get("children") or [], two.get("children") or []
    if len(kids) != len(others) or (one.get("type") == "column") != (two.get("type") == "column") or not kids and _what(one) != _what(two):
        return None
    out = [(one, two)]
    for x, y in zip(kids, others):
        got = _pairs(x, y)
        if got is None:
            return None
        out += got
    return out


def _shares(node, groups, beside):
    """how much of a row each group of panes has. a pane of no group counts for the one it was put beside"""
    out = [0.0] * len(groups)
    for child in node["children"]:
        held = _inside(child)
        at = [i for i, g in enumerate(groups) if any(x in held for x in g)] or [i for i, g in enumerate(groups) if beside in g]
        if len(at) > 1:
            return None
        if at:
            out[at[0]] += _weight(child)
    total = sum(out) or 1
    return [x / total for x in out]


def _keep_sizes(node, then, now, beside):
    """a border moved since the undo was made stays where it is"""
    kids = node["children"]
    groups = [_inside(c) for c in kids]
    old, new = _shares(then, groups, beside), _shares(now, groups, beside)
    if not old or not new or all(abs(a - b) < 0.002 for a, b in zip(old, new)):
        return
    for i, c in enumerate(kids):
        if new[i]:
            continue
        heir = next((k for k, g in enumerate(groups) if beside in g and new[k]), None)
        if heir is None:
            return
        both = new[heir]
        new[i] = both * _weight(c) / (_weight(c) + _weight(kids[heir]))
        new[heir] = both - new[i]
    for c, share in zip(kids, new):
        c["size"] = {"weight": share}


def _keep(node, pairs, beside):
    """put on an old tree what was changed since: the names of its panes and the sizes"""
    kids = node.get("children") or []
    if not kids:
        for then, now in pairs:
            if _what(then) == _what(node) and (terminal_of(node) or then.get("id") == node.get("id")):
                mine = {k: node[k] for k in ("id", "size") if k in node}
                node.clear()
                node.update({k: v for k, v in now.items() if k not in ("id", "size")}, **mine)
        return
    for child in kids:
        _keep(child, pairs, beside)
    mine = set(_inside(node))
    # the split that divides them now can have another id, or more panes
    over = [(len(mine & held), -len(held), then, now) for then, now in pairs for held in [set(_inside(then))] if then.get("type") == node.get("type") and len(mine & held) > 1]
    if over:
        then, now = max(over, key=lambda o: o[:2])[2:]
        _keep_sizes(node, then, now, beside)


def join(doc, tid, anchor, direction, share=0.5):
    """put a whole tab beside anchor in another tab of its session, its panes arranged as they were"""
    space, tab = find_tab(doc, tid)
    held = locate(doc, anchor)
    if tab is None or not held:
        raise LayoutError("the window or the anchor has no place in the layout")
    if held[1] is tab:
        raise LayoutError("a window cannot be placed beside its own block")
    if held[0] is not space:
        raise LayoutError("both must be in one session")
    was = [_place_of(space, tab), _place_of(space, held[1])]
    space["tabs"].remove(tab)
    node = tab["root"]
    _collapse(node, root=True)
    if len(node.get("children") or []) == 1:
        node = node["children"][0]
    node = dict(node, id="adopt:p:" + terminal_of(node) if terminal_of(node) else new_id("s"))
    node.pop("size", None)
    _beside(doc, anchor, node, direction, share)
    _spread(held[1]["root"])
    return _undo(was, doc, anchor, held[1]["id"])


def part(doc, addr, tid, name, index=None, beside=None, to=None):
    """give a pane of a split a tab of its own, at a position (0 based, None: after the tab it leaves).
    its room goes to the pane it was put beside, or to the one before it. `to` is another session for the tab, where None is the end"""
    held = locate(doc, addr)
    if not held:
        raise LayoutError("the block has no place in the layout")
    space, tab, _, parent = held
    if parent is None or len(_inside(tab["root"])) < 2:
        raise LayoutError("the block already has a window of its own")
    there = space if to is None else find_space(doc, to)
    if there is None:
        raise LayoutError("the session is closed")
    was = [_place_of(space, tab)]
    if index is None:
        index = len(there["tabs"]) if to else space["tabs"].index(tab) + 1
    kids = parent["children"]
    at = kids.index(held[2])
    heir = next((c for c in kids if c is not held[2] and beside in leaves(c)), kids[at - 1] if at else kids[1] if len(kids) > 1 else None)
    if heir:
        heir["size"] = dict(heir.get("size") or {}, weight=_weight(heir) + _weight(held[2]))
    node = remove(doc, addr)
    node.pop("size", None)
    there["tabs"].insert(index, {"id": tid, "name": name, "root": {"id": tid, "type": "row", "children": [node]}})
    return _undo(was, doc, heir and _inside(heir)[0], tab["id"], tid)


def send(doc, tid, sid, index=None):
    """a whole tab to another session, at a position (0 based, None: the end). returns what restore() needs.
    a session that gives its last tab goes, and restore() makes it again"""
    space, tab = find_tab(doc, tid)
    target = find_space(doc, sid)
    if tab is None:
        raise LayoutError("the window is closed")
    if target is None:
        raise LayoutError("the session is closed")
    if target is space:
        raise LayoutError("the window is already in that session")
    was = {"tab": tid, "space": space.get("id"), "index": space["tabs"].index(tab), "to": sid, "at": doc["spaces"].index(space), "last": None}
    if len(space["tabs"]) == 1:
        was["last"] = {k: v for k, v in space.items() if k != "tabs"}
    move_tab(doc, tid, sid, index)
    return {"sent": was}


def _send_back(doc, was):
    here, tab = find_tab(doc, was["tab"])
    home = find_space(doc, was["space"])
    if tab is None or here.get("id") != was["to"]:
        raise LayoutError("the panes have changed since")
    if home is None and not was["last"]:
        raise LayoutError("the session is closed")
    if home is None:
        home = dict(was["last"], tabs=[])
        doc["spaces"].insert(was["at"], home)
    here["tabs"].remove(tab)
    home["tabs"].insert(was["index"], tab)
    if not here["tabs"]:
        doc["spaces"].remove(here)
        return {"closed": [here.get("name") or ""]}
    return {"closed": []}


def restore(doc, undo):
    """take back a send, or a join or a part unless a pane of those tabs was opened, closed or moved since.
    returns the names of the sessions that gave their last tab and closed"""
    import copy
    if undo.get("sent"):
        return _send_back(doc, undo["sent"])
    before, since = copy.deepcopy(undo["before"]), []
    for tid, root in undo["after"].items():
        _, tab = find_tab(doc, tid)
        pairs = tab and _pairs(root, tab["root"])
        if not pairs:
            raise LayoutError("the panes have changed since")
        since += pairs
    for was in before:
        if find_space(doc, was["space"]) is None:
            raise LayoutError("the session is closed")
        if was["tab"]["id"] not in undo["after"] and find_tab(doc, was["tab"]["id"])[1]:
            raise LayoutError("the panes have changed since")
    kept, closed = {was["tab"]["id"] for was in before}, []
    for tid in undo["after"]:
        if tid not in kept:
            space, tab = find_tab(doc, tid)
            space["tabs"].remove(tab)
            if not space["tabs"]:
                doc["spaces"].remove(space)
                closed.append(space.get("name") or "")
    for was in before:
        _, tab = find_tab(doc, was["tab"]["id"])
        _keep(was["tab"]["root"], since, undo.get("beside"))
        if tab:
            tab["root"] = was["tab"]["root"]
        else:
            find_space(doc, was["space"])["tabs"].insert(was["index"], was["tab"])
    return {"closed": closed}


def drop(call, addr):
    """take a machine's block out of its place, or it would be listed again once the machine is lost"""
    edit(call, lambda doc: remove(doc, addr) and None)


def swap(doc, a, b):
    first, second = locate(doc, a), locate(doc, b)
    if not first or not second:
        raise LayoutError("the block has no place in the layout")
    x, y = first[2], second[2]
    keep_x, keep_y = x.get("size"), y.get("size")
    x_copy, y_copy = dict(x), dict(y)
    for node, source, size in ((x, y_copy, keep_x), (y, x_copy, keep_y)):
        node.clear()
        node.update(source)
        node.pop("size", None)
        if size:
            node["size"] = size


def set_ratio(doc, before, after, axis, ratio):
    """move the border between two blocks so `before`'s side has `ratio` of the pair"""
    one, two = locate(doc, before), locate(doc, after)
    if not one or not two or one[1] is not two[1]:
        raise LayoutError("the two blocks are not in one window")

    def path(node, addr):
        if terminal_of(node) == addr:
            return [node]
        for child in node.get("children") or []:
            got = path(child, addr)
            if got:
                return [node] + got
        return None

    left, right = path(one[1]["root"], before), path(one[1]["root"], after)
    depth = next(i for i, (x, y) in enumerate(zip(left, right)) if x is not y)
    parent = left[depth - 1]
    if parent.get("type") != ("row" if axis == "horizontal" else "column"):
        raise LayoutError("there is no " + axis + " border between the two blocks")
    x, y = left[depth], right[depth]
    children = parent["children"]
    if children.index(y) - children.index(x) != 1:
        raise LayoutError("the two blocks do not share a border")
    total = _weight(x) + _weight(y)
    for c in children:
        c["size"] = {"weight": _weight(c)}
    x["size"], y["size"] = {"weight": total * ratio}, {"weight": total * (1 - ratio)}


def move_tab(doc, tid, sid, index=None):
    """move a tab to a position (0 based, None: the end) in a space"""
    space, tab = find_tab(doc, tid)
    target = find_space(doc, sid)
    if tab is None or target is None:
        raise LayoutError("the window or the session has no place in the layout")
    space["tabs"].remove(tab)
    target["tabs"].insert(len(target["tabs"]) if index is None else index, tab)
    if not space["tabs"]:
        doc["spaces"].remove(space)


def rects(node, x=0.0, y=0.0, w=1.0, h=1.0, out=None):
    out = {} if out is None else out
    if terminal_of(node):
        out[terminal_of(node)] = (x, y, w, h)
        return out
    children = node.get("children") or []
    total = sum(_weight(c) for c in children) or 1
    offset = 0.0
    for c in children:
        part = _weight(c) / total
        if node.get("type") == "column":
            rects(c, x, y + offset * h, w, h * part, out)
        else:
            rects(c, x + offset * w, y, w * part, h, out)
        offset += part
    return out


def tree(node, blocks, split_id, rect=(0, 0, 1, 1), nested=False):
    """rows and columns of any width as rex's two-way splits. blocks maps terminals to block ids, the rest are left out"""
    term = terminal_of(node)
    if term:
        return {"rect": list(rect), "block_id": blocks[term]} if term in blocks else None
    kids = [c for c in node.get("children") or [] if any(t in blocks for t in leaves(c))]
    if not kids:
        return None
    if len(kids) == 1:
        return tree(kids[0], blocks, split_id, rect)
    weights = [_weight(c) for c in kids]
    ratio = weights[0] / (sum(weights) or 1)
    across = node.get("type") != "column"
    x, y, w, h = rect
    first = (x, y, w * ratio, h) if across else (x, y, w, h * ratio)
    second = (x + w * ratio, y, w * (1 - ratio), h) if across else (x, y + h * ratio, w, h * (1 - ratio))
    rest = {"id": node.get("id"), "type": node.get("type"), "children": kids[1:]}
    return {"rect": list(rect), "split": {
        "split_id": split_id(node.get("id"), len(kids), nested),
        "direction": "horizontal" if across else "vertical", "ratio": round(ratio, 6),
        "before": tree(kids[0], blocks, split_id, first), "after": tree(rest, blocks, split_id, second, True)}}


def order_of(layout):
    if layout.get("block_id"):
        return [layout["block_id"]]
    return order_of(layout["split"]["before"]) + order_of(layout["split"]["after"])


def neighbor(root, addr, direction, wrap=False):
    """the block in a direction (left, right, above, below), or None at the edge"""
    found = rects(root)
    if addr not in found:
        return None
    x, y, w, h = found[addr]
    axis = 0 if direction in ("left", "right") else 1
    sign = -1 if direction in ("left", "above") else 1

    def span(r, a):
        return r[a], r[a] + r[a + 2]

    start, end = span(found[addr], axis)
    low, high = span(found[addr], 1 - axis)
    lined = []
    for other, r in found.items():
        if other == addr:
            continue
        o_low, o_high = span(r, 1 - axis)
        if min(high, o_high) - max(low, o_low) > 1e-9:
            lined.append((other, span(r, axis), o_low))
    ahead = [(o, s, c) for o, s, c in lined if (s[0] >= end - 1e-9 if sign > 0 else s[1] <= start + 1e-9)]
    if ahead:
        return min(ahead, key=lambda e: (e[1][0] if sign > 0 else -e[1][1], abs(e[2] - low)))[0]
    if wrap and lined:
        return min(lined, key=lambda e: (e[1][0] if sign > 0 else -e[1][1], abs(e[2] - low)))[0]
    return None


def mac_ports(family):
    """macos has no ss"""
    try:
        out = subprocess.run(["/usr/sbin/lsof", "-nP", "-a", "-p", ",".join(map(str, family)), "-iTCP", "-sTCP:LISTEN", "-Fn"],
                             capture_output=True, text=True).stdout
    except OSError:
        raise LayoutError("finding ports needs the lsof program")
    return sorted({int(p) for p in re.findall(r"^n.*:(\d+)$", out, re.M)})


def listening_ports(pid):
    from sandbox import descendants
    family = {pid, *descendants(pid)}
    if sys.platform == "darwin":
        return mac_ports(family)
    try:
        out = subprocess.run(["ss", "-Hltnp"], capture_output=True, text=True).stdout
    except OSError:
        raise LayoutError("finding ports needs the ss program")
    ports = []
    for line in out.splitlines():
        pids = {int(p) for p in re.findall(r"pid=(\d+)", line)}
        fields = line.split()
        if pids & family and len(fields) > 3 and fields[3].rsplit(":", 1)[-1].isdigit():
            ports.append(int(fields[3].rsplit(":", 1)[-1]))
    return sorted(set(ports))
