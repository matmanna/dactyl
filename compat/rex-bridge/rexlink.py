"""keeps a Rex server's sessions in the Dactyl window: one background process per server

a Rex session is a space, a window is a tab, a block is a terminal running `dactyl-rex attach
--follow`. changes on either side are compared with what both last agreed on, so the side that
moved is followed. ids come from the server and from labels, so a restart finds what it made
"""
import fcntl
import hashlib
import json
import os
import re
import select
import shutil
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
for folder in ("rex-lua", "lua"):
    sys.path.insert(0, os.path.join(HERE, "..", folder))
import coreconn  # noqa: E402
import hostos  # noqa: E402
import rexlayout  # noqa: E402
import sandbox  # noqa: E402

# the window names its core session HC_SESSION; compat/herdr-app/hc renames it the same way
if os.environ.get("HC_SESSION") and not os.environ.get("DC_SESSION"):
    os.environ["DC_SESSION"] = os.environ["HC_SESSION"]

BACKOFF = (1, 2, 4, 8, 15, 30)
SHELLS = ("sh", "bash", "zsh", "fish", "dash", "ksh", "nu", "tcsh")
L_SERVER, L_SESSION, L_WINDOW, L_BLOCK = "rex.server", "rex.session", "rex.window", "rex.block"
NEAR = 0.015
# pauses before the sessions are read again, when a block that was there is missing
LOOKS = 0.03, 0.06, 0.12
# what a move puts in a new window until the pane is there, see rexmove.py
STANDIN = "dactyl-stand-in"


# ---- what is remembered: hosts and ids, never a password or a key

def state_dir(args, make=True):
    """one folder per dactyl-core session: two windows on one core must share one bridge"""
    path = args.state
    if not path:
        base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
        session = re.sub(r"[^A-Za-z0-9_-]", "_", os.environ.get("DC_SESSION") or "")
        path = os.path.join(base, "dactyl", "rex", *(["session-" + session] if session else []))
    if make:
        os.makedirs(path, mode=0o700, exist_ok=True)
    return os.path.abspath(path)


def read_json(path, fallback):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return fallback


def write_json(path, value):
    new = "%s.%d" % (path, os.getpid())
    with open(new, "w") as f:
        json.dump(value, f)
    os.replace(new, path)


class Registry:
    def __init__(self, state):
        self.state, self.path = state, os.path.join(state, "servers.json")

    def all(self):
        return read_json(self.path, {}).get("servers") or []

    def get(self, ident):
        return next((s for s in self.all() if s["id"] == ident), None)

    def find(self, word):
        return next((s for s in self.all() if word in (s["id"], s["target"], s["name"])), None)

    def change(self, apply):
        with open(os.path.join(self.state, "servers.lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            servers = self.all()
            result = apply(servers)
            write_json(self.path, {"servers": servers})
            return result

    def update(self, ident, **values):
        def apply(servers):
            for s in servers:
                if s["id"] == ident:
                    s.update(values)

        self.change(apply)


def set_status(state, ident, word, reason="", **more):
    path = os.path.join(state, ident + ".status.json")
    old = read_json(path, {})
    new = dict({"state": word, "reason": reason, "pid": os.getpid()}, **more)
    if {k: old.get(k) for k in new} != new:
        write_json(path, dict(new, at=int(time.time() * 1000)))


def lock_of(state, ident):
    """the lock a running bridge holds; None when another process has it"""
    f = open(os.path.join(state, ident + ".lock"), "a+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def running(state, ident):
    """the pid of the bridge for a server, or 0"""
    lock = lock_of(state, ident)
    if lock:
        lock.close()
        return 0
    try:
        with open(os.path.join(state, ident + ".lock")) as f:
            return int(f.read().strip() or 0)
    except (OSError, ValueError):
        return 0


def control_path(state, ident):
    """one ssh connection per server: the bridge holds it and the panes go through it"""
    base = os.path.join(hostos.given_runtime(os.environ) or state, "dactyl-rex")
    path = os.path.join(base, "ssh-" + hashlib.sha1((state + ident).encode()).hexdigest()[:12])
    # ssh adds a suffix, and a unix socket path has to stay short
    if len(path) > 85:
        return ""
    try:
        coreconn.private_dir(base)
    except OSError as e:
        sys.stderr.write("each pane makes its own ssh connection: %s\n" % e)
        return ""
    return path


# ---- dactyl-core, or herdr-core

class Core:
    def __init__(self, binary):
        self.binary, self.proc, self.buf, self.n = binary, None, b"", 0

    def open(self):
        if not self.proc or self.proc.poll() is not None:
            self.close()
            self.proc = coreconn.connect(self.binary, stderr=subprocess.DEVNULL, bufsize=0)

    def lines(self, timeout):
        end = time.monotonic() + timeout
        while True:
            while b"\n" in self.buf:
                line, self.buf = self.buf.split(b"\n", 1)
                yield json.loads(line)
            left = max(0.0, end - time.monotonic())
            if not select.select([self.proc.stdout], [], [], left)[0]:
                return
            chunk = os.read(self.proc.stdout.fileno(), 65536)
            if not chunk:
                self.close()
                raise OSError("dactyl-core closed the connection")
            self.buf += chunk

    def call(self, method, params=None):
        self.open()
        self.n += 1
        self.proc.stdin.write((json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method,
                                           "params": params or {}}) + "\n").encode())
        for got in self.lines(20):
            if got.get("id") == self.n:
                if "error" in got:
                    raise rexlayout.LayoutError(str(got["error"].get("message")))
                return got.get("result") or {}
        self.close()
        raise OSError("dactyl-core did not answer")

    def close(self):
        if self.proc:
            self.proc.kill()
            self.proc.wait()
        self.proc, self.buf = None, b""


def core_binary(given):
    if given or os.environ.get("DACTYL_CORE"):
        return given or os.environ["DACTYL_CORE"]
    for name in ("dcore", "dactyl-core"):
        found = shutil.which(name) or os.path.expanduser("~/.local/bin/" + name)
        if os.access(found, os.X_OK):
            return found
    return ""


# ---- trees: {"b": block, "w": weight} or {"t": "row"|"column", "c": [...], "w": weight}

def flatten(node):
    """rows inside rows become one row; weights add up to 1 at every level"""
    if "b" in node:
        return node
    kids = []
    for child in node["c"]:
        child = flatten(child)
        if child.get("t") == node["t"]:
            kids += [dict(g, w=g["w"] * child["w"]) for g in child["c"]]
        else:
            kids.append(child)
    if len(kids) == 1:
        return dict(kids[0], w=node["w"])
    total = sum(k["w"] for k in kids) or 1
    return {"t": node["t"], "w": node["w"], "c": [dict(k, w=round(k["w"] / total, 4)) for k in kids]}


def from_layout(node, keep, weight=1.0):
    """Rex's two-way splits, without the blocks that have no terminal"""
    if not node:
        return None
    if node.get("block_id"):
        return {"b": node["block_id"], "w": weight} if node["block_id"] in keep else None
    split = node["split"]
    ratio = split.get("ratio") or 0.5
    kids = [k for k in (from_layout(split["before"], keep, ratio), from_layout(split["after"], keep, 1 - ratio)) if k]
    if not kids:
        return None
    if len(kids) == 1:
        return dict(kids[0], w=weight)
    return {"t": "column" if split.get("direction") == "vertical" else "row", "w": weight, "c": kids}


def from_doc(node, blocks, others, weight=1.0):
    """a tab's root as a tree of blocks; anything else in it is collected in `others`"""
    term = rexlayout.terminal_of(node)
    if term in blocks:
        return {"b": blocks[term], "w": weight}
    if not node.get("children"):
        if node.get("content"):
            others.append(node)
        return None
    kids = []
    for child in node["children"]:
        got = from_doc(child, blocks, others, (child.get("size") or {}).get("weight", 1))
        if got:
            kids.append(got)
    if not kids:
        return None
    if len(kids) == 1:
        return dict(kids[0], w=weight)
    return {"t": "column" if node.get("type") == "column" else "row", "w": weight, "c": kids}


def leaves(tree, out=None):
    out = [] if out is None else out
    if tree:
        if "b" in tree:
            out.append(tree["b"])
        for child in tree.get("c") or []:
            leaves(child, out)
    return out


def shape(tree, names=True):
    if not tree:
        return None
    if "b" in tree:
        return tree["b"] if names else "."
    return (tree["t"],) + tuple(shape(c, names) for c in tree["c"])


def without(tree, block):
    """the shape left when one block is taken out"""
    if "b" in tree:
        return None if tree["b"] == block else tree
    kids = [k for k in (without(c, block) for c in tree["c"]) if k]
    return flatten({"t": tree["t"], "w": tree["w"], "c": kids}) if kids else None


def rects(tree, x=0.0, y=0.0, w=1.0, h=1.0, out=None):
    out = {} if out is None else out
    if "b" in tree:
        out[tree["b"]] = (x, y, w, h)
        return out
    total, at = sum(c["w"] for c in tree["c"]) or 1, 0.0
    for c in tree["c"]:
        part = c["w"] / total
        if tree["t"] == "column":
            rects(c, x, y + at * h, w, h * part, out)
        else:
            rects(c, x + at * w, y, w * part, h, out)
        at += part
    return out


def same(a, b):
    """same blocks in the same places, sizes within what a pixel moves"""
    if shape(a) != shape(b):
        return False
    one, two = rects(a) if a else {}, rects(b) if b else {}
    return all(abs(x - y) < NEAR for k in one for x, y in zip(one[k], two[k]))


def doc_node(tree, addresses, ident, weight=None):
    if "b" in tree:
        addr = addresses[tree["b"]]
        node = {"id": "adopt:p:" + addr, "type": "block", "content": {"terminal": addr}}
    else:
        node = {"id": ident, "type": tree["t"],
                "children": [doc_node(c, addresses, "%s.%d" % (ident, i), c["w"]) for i, c in enumerate(tree["c"])]}
    if weight is not None:
        node["size"] = {"weight": weight}
    return node


def doc_root(tree, addresses, others, tid):
    if "b" in tree:
        root = {"id": tid, "type": "row", "children": [doc_node(tree, addresses, tid + ".0", 1)]}
    else:
        root = doc_node(tree, addresses, tid)
    if others:
        mine = dict(root, id=tid + ".rex", size={"weight": 0.6})
        root = {"id": tid, "type": "row",
                "children": [mine] + [dict(o, size={"weight": 0.4 / len(others)}) for o in others]}
    return root


# ---- the bridge

def order_moves(have, want):
    """[(id, the one it goes before, or None for last)] that turn one order into the other"""
    have, moves = list(have), []
    while have != want:
        one = [w for w in want if [x for x in have if x != w] == [x for x in want if x != w]]
        w = one[0] if one else next(b for a, b in zip(reversed(have), reversed(want)) if a != b)
        at = want.index(w) + 1
        before = want[at] if at < len(want) else None
        have.remove(w)
        have.insert(have.index(before) if before else len(have), w)
        moves.append((w, before))
    return moves


class Stop(Exception):
    pass


class Link:
    def __init__(self, rx, state, ident):
        self.rx, self.state, self.ident = rx, state, ident
        self.registry = Registry(state)
        self.entry = self.registry.get(ident) or {}
        self.core = Core(core_binary(self.entry.get("core")))
        self.ctl = None
        self.sync_path = os.path.join(state, ident + ".sync.json")
        self.known = read_json(self.sync_path, {})
        self.respawns = {}

    # names in the layout document, all traceable to this server

    def space_id(self, session):
        return self.known.get("spaces", {}).get(session) or "rx%s-%s" % (self.ident, session.split(":")[-1].replace("-", ""))

    def tab_id(self, window):
        return self.known.get("tabs", {}).get(window) or "rxt%s-%s" % (self.ident, window.split(":")[-1].replace("-", ""))

    def ours(self, space):
        return space.get("id", "").startswith("rx%s-" % self.ident)

    # the server

    def connect(self):
        self.ctl = self.rx.Control(self.entry["target"], self.entry.get("rex") or "rex")
        self.ctl.call("session.attach_all", {"event_scope": "session"})
        import rexmove
        self.moves = rexmove.abilities(self.rx, self.ctl)

    def remote(self):
        out = {}
        for sid, view in self.rx.views_of(self.ctl).items():
            windows = []
            for w in view.get("windows") or []:
                trees, names = [], {}
                for layer in w.get("layers") or []:
                    keep = {b["block_id"] for b in layer.get("blocks") or []
                            if self.ctl.kind(b) and not (b.get("label") or "").startswith(STANDIN)}
                    names.update({b["block_id"]: b.get("label") or "" for b in layer.get("blocks") or []})
                    tree = from_layout(layer.get("layout"), keep)
                    if tree:
                        trees.append(tree)
                if not trees:
                    continue
                # floating layers have no place in a tab: they sit beside the tiled blocks
                tree = trees[0] if len(trees) == 1 else {"t": "row", "w": 1, "c": [
                    dict(t, w=0.7 if i == 0 else 0.3 / (len(trees) - 1)) for i, t in enumerate(trees)]}
                label = self.rx.clean(w.get("label") or "")
                if re.fullmatch(r"Window [0-9a-f]{8}", label):
                    label = ""
                windows.append({"id": w["window_id"], "label": label, "tree": flatten(tree), "layout": w["layers"][0].get("layout")})
            out[sid] = {"label": self.rx.clean(view.get("label") or ""), "windows": windows}
        return out

    def settled(self):
        """the sessions, read again while a block with a pane is in none or in two, as it is for a moment on its way"""
        last = {b for s in (self.known.get("remote") or {}).values() for w in s["windows"] for b in leaves(w["tree"])}
        for wait in (*LOOKS, None):
            remote = self.remote()
            there = [b for s in remote.values() for w in s["windows"] for b in leaves(w["tree"])]
            away = last - set(there)
            if away:
                away &= {t["labels"].get(L_BLOCK) for t in self.mine(self.records()).values() if t.get("state") == "live"}
            if wait is None or not away and len(there) == len(set(there)):
                return remote
            time.sleep(wait)

    def rex(self, method, payload):
        """a change asked of the server. a refusal is logged and the server's state wins"""
        try:
            return self.ctl.call(method, payload)
        except self.rx.Fail as e:
            if self.ctl.ws.closed:
                raise
            sys.stderr.write("%s\n" % self.rx.clean(e))
            return None

    # the core

    def records(self):
        found = self.core.call("terminal.list", {"all": True}).get("terminals") or []
        return {t["address"]: t for t in found}

    def mine(self, records):
        return {a: t for a, t in records.items() if (t.get("labels") or {}).get(L_SERVER) == self.ident}

    def end(self, address):
        """end a local terminal of ours, without it counting as a person closing it"""
        self.known.setdefault("dropped", [])
        self.known["dropped"] = (self.known["dropped"] + [address])[-200:]
        write_json(self.sync_path, self.known)
        try:
            self.core.call("terminal.kill", {"terminal": address})
        except rexlayout.LayoutError:
            pass
        for _ in range(40):
            try:
                self.core.call("terminal.rm", {"terminal": address})
                return
            except rexlayout.LayoutError as e:
                if "no terminal" in str(e):
                    return
                time.sleep(0.05)

    def spawn(self, session, window, block, space, tab):
        target = self.entry["target"]
        argv = [sys.executable, "-B", os.path.join(HERE, "dactyl-rex"), "attach", "-S", target,
                "--rex", self.entry.get("rex") or "rex", "--follow", "--state", self.state,
                "--server-id", self.ident, block]
        env = {"DACTYL_REX_SSH_CONTROL": control_path(self.state, self.ident)}
        labels = {L_SERVER: self.ident, L_SESSION: session, L_WINDOW: window, L_BLOCK: block,
                  rexlayout.SPACE: space, rexlayout.TAB: tab}
        return self.core.call("terminal.run", {"argv": argv, "labels": labels, "env": env, "keep": True,
                                               "no_parent": True, "cwd": os.path.expanduser("~")})["address"]

    def app(self, *args):
        program = self.entry.get("app") or shutil.which("herdr-app")
        if not program or not os.access(program, os.X_OK):
            return False
        try:
            env = dict(os.environ)
            if self.entry.get("home"):
                env["HERDR_APP_HOME"] = self.entry["home"]
            return subprocess.run([program, "do", *args], capture_output=True, timeout=10, env=env).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    def document(self):
        got = self.core.call("doc.get", {"name": rexlayout.DOC}).get("value")
        return got if isinstance(got, dict) else {}

    # a person's changes in the window, sent to the server

    def push_closes(self, remote, records):
        where = {b: (sid, w["id"]) for sid, s in remote.items() for w in s["windows"] for b in leaves(w["tree"])}
        dropped, sent, emptied = set(self.known.get("dropped") or []), False, set()
        for address, t in self.mine(records).items():
            if t.get("state") != "finished":
                continue
            block = t["labels"].get(L_BLOCK)
            if t.get("reason") == "killed" and address not in dropped and block in where:
                if self.rex("block.close", {"session_id": where[block][0], "block_id": block}) is not None:
                    sent = True
                    emptied.add(where[block][0])
            try:
                self.core.call("terminal.rm", {"terminal": address})
            except rexlayout.LayoutError:
                pass
        # a space closed here took every terminal with it: the empty session goes too
        spaces = {s.get("id") for s in self.document().get("spaces") or []} if emptied else set()
        for sid in emptied:
            if self.space_id(sid) not in spaces:
                view = self.ctl.call("session.view", {"session_id": sid})
                if not view.get("windows"):
                    self.rex("session.destroy", {"session_id": sid})
        return sent

    def push_edits(self, remote, doc, panes):
        """names, sizes, swaps and moves made here, where the server's side held still"""
        last = self.known.get("remote") or {}
        spaces = {s.get("id"): s for s in doc.get("spaces") or []}
        sent = False
        for sid, session in remote.items():
            was = last.get(sid)
            space = spaces.get(self.space_id(sid))
            if not was or not space:
                continue
            name = space.get("name") or ""
            if name and name != was["label"] and session["label"] == was["label"]:
                sent |= self.rex("session.set_label", {"session_id": sid, "label": name[:128]}) is not None
            tabs = {t.get("id"): t for t in space.get("tabs") or []}
            before = {w["id"]: w for w in was["windows"]}
            sent |= self.push_order(sid, [w["id"] for w in was["windows"]], [w["id"] for w in session["windows"]], list(tabs))
            for window in session["windows"]:
                old, tab = before.get(window["id"]), tabs.get(self.tab_id(window["id"]))
                if not old or not tab:
                    continue
                label = tab.get("name") or ""
                if label and label != old["label"] and window["label"] == old["label"]:
                    sent |= self.rex("session.set_window_label", {"session_id": sid, "window_id": window["id"],
                                                                  "label": label[:128]}) is not None
                local = from_doc(tab.get("root") or {}, panes, [])
                if not local or not same(window["tree"], old["tree"]):
                    continue
                local = flatten(local)
                if sorted(leaves(local)) == sorted(leaves(old["tree"])) and not same(local, old["tree"]):
                    sent |= self.arrange(sid, window, local)
        return sent

    def push_order(self, sid, was, windows, tabs):
        """tabs put in another order here, where the server's order held still"""
        place = {t: i for i, t in enumerate(tabs)}
        if was != windows or not all(self.tab_id(w) in place for w in windows):
            return False
        sent = False
        for window, before in order_moves(windows, sorted(windows, key=lambda w: place[self.tab_id(w)])):
            payload = {"session_id": sid, "window_id": window}
            if before:
                payload["before_window_id"] = before
            if self.rex("session.move_window", payload) is None:
                break
            sent = True
        return sent

    def arrange(self, sid, window, local):
        old = window["tree"]
        if shape(local) == shape(old):
            return self.resize(sid, window["layout"], rects(local))
        if shape(local, False) == shape(old, False):
            have, want, sent = leaves(old), leaves(local), False
            for i, block in enumerate(want):
                if have[i] != block:
                    sent |= self.rex("session.swap_blocks", {"session_id": sid, "block_id": have[i],
                                                             "other_block_id": block}) is not None
                    j = have.index(block)
                    have[i], have[j] = have[j], have[i]
            return sent
        for block in leaves(local):
            a, b = without(local, block), without(old, block)
            beside = self.beside(local, block)
            if a and b and shape(a) == shape(b) and beside:
                anchor, direction, side = beside
                return self.rex("session.move_block", {"session_id": sid, "block_id": block, "anchor_block_id": anchor,
                                                       "direction": direction, "side": side}) is not None
        return False

    def beside(self, tree, block):
        """(neighbor, direction, side) that says where a block sits"""
        for i, child in enumerate(tree.get("c") or []):
            if child.get("b") == block:
                direction = "vertical" if tree["t"] == "column" else "horizontal"
                if i:
                    return leaves(tree["c"][i - 1])[-1], direction, "after"
                return leaves(tree["c"][i + 1])[0], direction, "before"
            got = self.beside(child, block)
            if got:
                return got
        return None

    def resize(self, sid, node, places):
        if not node or not node.get("split"):
            return False
        split, sent = node["split"], False
        before, after = (self.ids(split[k]) for k in ("before", "after"))
        vertical = split.get("direction") == "vertical"
        axis = 1 if vertical else 0

        def extent(blocks):
            found = [places[b] for b in blocks if b in places]
            return (max(r[axis] + r[axis + 2] for r in found) - min(r[axis] for r in found)) if found else 0

        first, second = extent(before), extent(after)
        if first and second:
            ratio = first / (first + second)
            if abs(ratio - (split.get("ratio") or 0.5)) > NEAR:
                sent = self.rex("session.resize_pane", {
                    "session_id": sid, "direction": split.get("direction") or "horizontal", "ratio": round(ratio, 4),
                    "before_block_id": [b for b in before if b in places][-1],
                    "after_block_id": [b for b in after if b in places][0]}) is not None
        return self.resize(sid, split["before"], places) | self.resize(sid, split["after"], places) | sent

    def ids(self, node):
        if node.get("block_id"):
            return [node["block_id"]]
        return self.ids(node["split"]["before"]) + self.ids(node["split"]["after"])

    def push_new(self, remote, doc, records):
        """a shell opened here inside one of this server's spaces becomes a terminal over there"""
        sessions = {self.space_id(sid): sid for sid in remote}
        panes = {a: t["labels"][L_BLOCK] for a, t in self.mine(records).items() if t.get("state") == "live"}
        sent = False
        for space in doc.get("spaces") or []:
            sid = sessions.get(space.get("id"))
            if not sid:
                continue
            windows = {self.tab_id(w["id"]): w["id"] for w in remote[sid]["windows"]}
            for tab in space.get("tabs") or []:
                for address in rexlayout.leaves(tab.get("root") or {}):
                    t = records.get(address)
                    if not t or address in panes or not self.plain_shell(t) or not self.idle(t):
                        continue
                    sent |= self.adopt(sid, windows.get(tab.get("id")), space["id"], tab, address, panes)
        return sent

    def plain_shell(self, t):
        argv = t.get("argv") or []
        labels = t.get("labels") or {}
        return (t.get("state") == "live" and L_SERVER not in labels and not t.get("parent") and bool(argv)
                and os.path.basename(argv[0]).lstrip("-") in SHELLS
                and all(a in ("-l", "-i", "--login") for a in argv[1:]))

    def idle(self, t):
        """nothing runs in this shell. one too new to have been looked at waits for the next sync"""
        front = t.get("foreground") or {}
        return (bool(t.get("pid")) and front.get("pid") == t["pid"] and front.get("name", "").lstrip("-") in SHELLS
                and not sandbox.descendants(t["pid"]))

    def adopt(self, sid, wid, space, tab, address, panes):
        spec = {"block": {"flavor": self.rx.SHELL_FLAVOR, "options": {}}}
        anchor = self.anchor(tab.get("root") or {}, address, panes) if wid else None
        if anchor:
            block, direction, side = anchor
            try:
                cwd = (self.ctl.block("process", sid, block).get("foreground") or {}).get("cwd")
            except self.rx.Fail:
                cwd = None
            if cwd:
                spec["block"]["options"]["cwd"] = cwd
            got = self.rex("session.new_split", {"session_id": sid, "anchor_id": block, "direction": direction,
                                                 "side": side, "ratio": 0.5, "layout": spec, "focus": True})
        else:
            got = self.rex("session.new_window", {"session_id": sid, "layout": spec,
                                                  **({"window_label": tab["name"][:128]} if tab.get("name") else {})})
            wid = (got or {}).get("window_id")
        if not got:
            return False
        block = got["block_ids"][0]
        self.known.setdefault("tabs", {})[wid] = tab["id"]
        new = self.spawn(sid, wid, block, space, tab["id"])

        def swap(doc):
            for s in doc["spaces"]:
                for t in s.get("tabs") or []:
                    found = rexlayout._find(t.get("root") or {}, new)
                    if found and found[1] is not None:
                        found[1]["children"].remove(found[0])
            found = rexlayout.locate(doc, address)
            if found:
                node = found[2]
                node["content"] = dict(node.get("content") or {}, terminal=new)
                node["id"] = "adopt:p:" + new

        rexlayout.edit(self.core.call, swap)
        # ending the old terminal before the window has seen the change closes the pane, and
        # with it the tab the person is looking at
        time.sleep(0.6)
        old = self.records().get(address)
        if old and self.idle(old):
            self.end(address)
        elif old and old.get("state") == "live":
            # something was started in it during the move: it stays, beside the new one
            rexlayout.edit(self.core.call, lambda doc: rexlayout.insert(doc, new, address, "right"))
        panes[new] = block
        for _ in range(5):
            if self.app("pane.focus", "--terminal", new):
                break
            time.sleep(0.2)
        return True

    def anchor(self, node, address, panes):
        """the neighbor of a new local pane that the server knows: (block, direction, side)"""
        path = []

        def walk(n):
            if rexlayout.terminal_of(n) == address:
                return True
            for i, child in enumerate(n.get("children") or []):
                if walk(child):
                    path.append((n, i))
                    return True
            return False

        walk(node)
        for parent, i in path:
            direction = "vertical" if parent.get("type") == "column" else "horizontal"
            for side, others in (("after", reversed(parent["children"][:i])), ("before", parent["children"][i + 1:])):
                for other in others:
                    found = [panes[a] for a in rexlayout.leaves(other) if a in panes]
                    if found:
                        return found[-1 if side == "after" else 0], direction, side
        return None

    # the server's state, written into the window

    def apply(self, remote):
        records = self.records()
        panes, extra = {}, []
        for address, t in self.mine(records).items():
            if t.get("state") != "live":
                continue
            block = t["labels"].get(L_BLOCK)
            if block in panes:
                extra.append(address)
            else:
                panes[block] = address
        wanted = {b for s in remote.values() for w in s["windows"] for b in leaves(w["tree"])}
        made = False
        for sid, session in remote.items():
            for window in session["windows"]:
                for block in leaves(window["tree"]):
                    if block in panes:
                        continue
                    now = time.monotonic()
                    recent = [at for at in self.respawns.get(block, []) if now - at < 60]
                    if len(recent) >= 3:
                        continue
                    self.respawns[block] = recent + [now]
                    panes[block] = self.spawn(sid, window["id"], block, self.space_id(sid), self.tab_id(window["id"]))
                    made = True
        addresses = dict(panes)
        by_address = {a: b for b, a in panes.items()}
        last = self.known.get("remote") or {}
        spaces = {sid: self.space_id(sid) for sid, s in remote.items() if s["windows"]}
        tabs = {w["id"]: self.tab_id(w["id"]) for s in remote.values() for w in s["windows"]}
        folders = {}
        for sid, session in remote.items():
            if session["windows"] and not (last.get(sid) or {}).get("windows") and not self.known.get("emptied", {}).get(sid):
                try:
                    block = leaves(session["windows"][0]["tree"])[0]
                    front = self.ctl.block("process", sid, block).get("foreground") or {}
                    folders[sid] = self.rx.folder_of(self.entry["target"], front.get("cwd"))
                except self.rx.Fail:
                    pass
        home = {tabs[w["id"]]: spaces[sid] for sid, s in remote.items() for w in s["windows"]}
        emptied = dict(self.known.get("emptied") or {})
        ended = {a for a, t in records.items() if (t.get("labels") or {}).get(L_SERVER) == self.ident
                 and t.get("state") != "live"}

        def change(doc):
            gone = {a for space in doc["spaces"] for t in space.get("tabs") or [] if t.get("id") in tabs.values()
                    for a in rexlayout.leaves(t.get("root") or {}) if a not in records and a not in by_address}
            if gone:
                gone -= set(self.records())
            ended.update(gone)
            placed = set(by_address) | ended
            keep, carried = set(spaces.values()), {}
            for space in doc["spaces"]:
                for tab in [t for t in space.get("tabs") or [] if home.get(t.get("id"), space.get("id")) != space.get("id")]:
                    if self.ours(space):
                        carried[tab["id"]] = tab
                        space["tabs"].remove(tab)
            for space in list(doc["spaces"]):
                mine = space.get("id") in keep
                for tab in list(space.get("tabs") or []):
                    if mine and tab.get("id") in tabs.values():
                        continue
                    # our terminals belong in our tabs only, wherever the window put them
                    for address in [a for a in rexlayout.leaves(tab.get("root") or {}) if a in placed]:
                        rexlayout.remove({"spaces": [space]}, address)
                if self.ours(space) and not mine and not space.get("tabs"):
                    if space in doc["spaces"]:
                        gave = next((sid for sid in remote if self.space_id(sid) == space["id"]), None)
                        if gave:
                            emptied[gave] = {"at": doc["spaces"].index(space), "space": space}
                        doc["spaces"].remove(space)
            for sid, session in remote.items():
                if sid not in spaces:
                    continue
                space = rexlayout.find_space(doc, spaces[sid])
                was = last.get(sid) or {}
                if space is None:
                    was_there = emptied.get(sid) or {}
                    space = dict({"machine": None, "folder": folders.get(sid) or ""}, **(was_there.get("space") or {}))
                    space.update(id=spaces[sid], name=session["label"], tabs=[])
                    doc["spaces"].insert(was_there.get("at", len(doc["spaces"])), space)
                elif session["label"] != was.get("label"):
                    space["name"] = session["label"]
                old = {w["id"]: w for w in was.get("windows") or []}
                order = []
                for window in session["windows"]:
                    tid = tabs[window["id"]]
                    tab = next((t for t in space["tabs"] if t.get("id") == tid), None) or carried.get(tid)
                    if tab is None:
                        tab = {"id": tid, "name": window["label"], "root": {"id": tid, "type": "row", "children": []}}
                    elif window["id"] not in old or window["label"] != old[window["id"]]["label"]:
                        tab["name"] = window["label"]
                    others = []
                    have = from_doc(tab["root"], by_address, others)
                    # this server's finished panes are not "other things in the tab"
                    others = [o for o in others if rexlayout.terminal_of(o) not in ended]
                    if not have or not same(flatten(have), window["tree"]):
                        tab["root"] = doc_root(window["tree"], addresses, others, tid)
                    order.append(tab)
                ours = {t.get("id") for t in order}
                rest = [t for t in space["tabs"] if t.get("id") not in ours and rexlayout.leaves(t.get("root") or {})]
                space["tabs"] = order + rest

        missing = [b for b in wanted if b not in addresses]
        if not missing:
            rexlayout.edit(self.core.call, change)
        for block, address in panes.items():
            if block not in wanted:
                self.end(address)
        for address in extra:
            self.end(address)
        self.relabel(remote, records, panes)
        emptied = {sid: was for sid, was in emptied.items() if sid in remote and sid not in spaces}
        self.known.update(remote=remote, spaces=spaces, tabs=tabs, emptied=emptied)
        write_json(self.sync_path, self.known)
        return made

    def relabel(self, remote, records, panes):
        """a terminal's labels say where it is, and a move to another session changes that"""
        for sid, session in remote.items():
            for window in session["windows"]:
                where = {L_SESSION: sid, L_WINDOW: window["id"], rexlayout.SPACE: self.space_id(sid), rexlayout.TAB: self.tab_id(window["id"])}
                for address in (panes.get(b) for b in leaves(window["tree"])):
                    had = (records.get(address) or {}).get("labels")
                    if had and any(had.get(k) != v for k, v in where.items()):
                        try:
                            self.core.call("terminal.label", {"terminal": address, "labels": where})
                        except rexlayout.LayoutError:
                            pass

    def sync(self):
        remote = self.settled()
        records = self.records()
        doc = self.document()
        panes = {a: t["labels"][L_BLOCK] for a, t in self.mine(records).items() if t.get("state") == "live"}
        sent = self.push_closes(remote, records)
        if not sent:
            sent = self.push_edits(remote, doc, panes)
        sent |= self.push_new(remote, doc, records)
        if sent:
            remote = self.settled()
        made = self.apply(remote)
        if self.entry.get("show") and self.known.get("spaces"):
            first = next(iter(self.known["spaces"].values()))
            # the window takes a moment to hear of a new space
            if self.app("space.select", "--id", first):
                self.registry.update(self.ident, show=False)
                self.entry["show"] = False
        set_status(self.state, self.ident, "connected", sessions=len(remote), moves=self.moves)
        return made

    def cleanup(self):
        """take this server out of the window. nothing is closed on the server"""
        records = self.records()
        mine = self.mine(records)

        def change(doc):
            for space in list(doc["spaces"]):
                for address in [a for t in list(space.get("tabs") or []) for a in rexlayout.leaves(t.get("root") or {})]:
                    if address in mine or (self.ours(space) and address not in records):
                        rexlayout.remove(doc, address)
            doc["spaces"][:] = [s for s in doc["spaces"] if not (self.ours(s) and not s.get("tabs"))]

        rexlayout.edit(self.core.call, change)
        for address, t in mine.items():
            self.end(address)
        for name in os.listdir(self.state):
            if name.startswith("ports-%s-" % self.ident) or name == self.ident + ".sync.json":
                os.unlink(os.path.join(self.state, name))
        self.known = {}

    # the loop

    def wanted(self):
        entry = self.registry.get(self.ident)
        if not entry or not entry.get("want"):
            raise Stop()
        self.entry = entry

    def follow(self):
        events = Core(self.core.binary)
        events.open()
        events.proc.stdin.write(b'{"jsonrpc":"2.0","id":1,"method":"events.subscribe","params":{}}\n')
        due, sweep = 0.0, 0.0
        try:
            while True:
                self.wanted()
                now = time.monotonic()
                if (due and now >= due) or now >= sweep:
                    due, sweep = 0.0, now + 5
                    try:
                        self.sync()
                    except rexlayout.LayoutError as e:
                        sys.stderr.write("%s\n" % self.rx.clean(e))
                        due = now + 1
                    continue
                watch = [self.ctl.ws, events.proc.stdout, self.wake]
                pending = self.ctl.events or getattr(self.ctl.ws, "held", None)
                wait = 0 if pending else max(0.0, min(due or sweep, sweep) - now)
                ready = select.select(watch, [], [], min(wait, 1))[0]
                now = time.monotonic()
                if self.wake in ready:
                    os.read(self.wake, 64)
                    due = due or now
                if self.ctl.ws in ready:
                    for op, raw in self.ctl.ws.pump():
                        self.ctl.take(raw)
                    if self.ctl.ws.closed:
                        raise OSError("closed")
                for op, raw in getattr(self.ctl.ws, "held", []):
                    self.ctl.take(raw)
                self.ctl.ws.held = []
                if self.ctl.events:
                    self.ctl.events.clear()
                    due = due or now + 0.15
                if events.proc.stdout in ready or b"\n" in events.buf:
                    for got in events.lines(0):
                        kind = (got.get("params") or {}).get("type")
                        if kind in ("doc", "created", "finished", "removed", "missed"):
                            due = due or now + 0.25
        finally:
            events.close()

    def serve(self):
        lock = lock_of(self.state, self.ident)
        if not lock:
            return 0
        lock.truncate(0)
        lock.write(str(os.getpid()))
        lock.flush()
        self.wake, send = os.pipe()
        for number in (signal.SIGHUP, signal.SIGUSR1):
            signal.signal(number, lambda *_: os.write(send, b"w"))
        os.environ["DACTYL_REX_SSH_CONTROL"] = control_path(self.state, self.ident)
        os.environ["DACTYL_REX_SSH_MASTER"] = "auto"
        failures, first = 0, True
        try:
            while True:
                self.wanted()
                host = self.rx.host_of(self.entry["target"])
                set_status(self.state, self.ident, "connecting" if first else "reconnecting",
                           "" if first else self.reason)
                first = False
                began = time.monotonic()
                try:
                    self.connect()
                    self.registry.update(self.ident, ever=True)
                    self.sync()
                    self.follow()
                except (self.rx.Fail, OSError, rexlayout.LayoutError) as e:
                    self.reason = str(e) if isinstance(e, self.rx.Fail) else "Lost the connection to %s." % host
                    if self.ctl:
                        self.ctl.ws.pipe.close()
                    self.ctl = None
                    sys.stderr.write("%s\n" % self.rx.clean(e))
                    entry = self.registry.get(self.ident) or {}
                    if not entry.get("ever"):
                        set_status(self.state, self.ident, "failed", self.reason)
                        return 1
                    failures = 0 if time.monotonic() - began > 30 else failures
                    set_status(self.state, self.ident, "reconnecting", self.reason)
                    if select.select([self.wake], [], [], BACKOFF[min(failures, len(BACKOFF) - 1)])[0]:
                        os.read(self.wake, 64)
                    failures += 1
        except Stop:
            if self.ctl:
                self.ctl.ws.close()
            self.cleanup()
            set_status(self.state, self.ident, "disconnected")
            return 0


# ---- the command line

def ssh_hosts(path=None, seen=None, depth=0):
    """Host names from ssh's config and what it includes. nothing else is read out of it"""
    path = path or os.path.expanduser("~/.ssh/config")
    seen = [] if seen is None else seen
    try:
        with open(path, errors="replace") as f:
            lines = f.read().split("\n")
    except OSError:
        return seen
    for line in lines:
        parts = line.strip().replace("=", " ", 1).split()
        if len(parts) < 2:
            continue
        key = parts[0].lower()
        if key == "host":
            for name in parts[1:]:
                if not any(c in name for c in "*?!") and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._-]*", name) and name not in seen:
                    seen.append(name)
        elif key == "include" and depth < 3:
            import glob
            for pattern in parts[1:]:
                pattern = os.path.expanduser(pattern.strip('"'))
                if not os.path.isabs(pattern):
                    pattern = os.path.join(os.path.expanduser("~/.ssh"), pattern)
                for found in sorted(glob.glob(pattern)):
                    ssh_hosts(found, seen, depth + 1)
    return seen


def start(rx, state, ident):
    pid = running(state, ident)
    if pid:
        os.kill(pid, signal.SIGUSR1)
        return
    log = os.open(os.path.join(state, ident + ".log"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    subprocess.Popen([sys.executable, "-B", os.path.join(HERE, "dactyl-rex"), "serve", ident, "--state", state],
                     stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True, cwd=state)
    os.close(log)
    for _ in range(100):
        if running(state, ident):
            break
        time.sleep(0.02)


def disconnect(rx, state, registry, entry):
    registry.update(entry["id"], want=False)
    pid = running(state, entry["id"])
    if pid:
        os.kill(pid, signal.SIGHUP)
        for _ in range(200):
            if not running(state, entry["id"]):
                return
            time.sleep(0.05)
    lock = lock_of(state, entry["id"])
    if lock:
        Link(rx, state, entry["id"]).cleanup()
        set_status(state, entry["id"], "disconnected")
        lock.close()


def main(rx, args):
    if args.cmd == "hosts":
        hosts = ssh_hosts()
        print(json.dumps(hosts) if args.json else "\n".join(hosts))
        return 0
    if args.cmd == "state-dir":
        print(state_dir(args, make=False))
        return 0
    state = state_dir(args)
    registry = Registry(state)
    if args.cmd == "serve":
        return Link(rx, state, args.target).serve()
    if args.cmd == "connect":
        if not shutil.which(core_binary(args.core)):
            raise rx.Fail("dactyl-core is not installed on this computer")
        target = args.target.strip()
        if not (target.startswith("unix:///") or rx.SERVER.fullmatch(target)):
            raise rx.Fail("not an ssh host: " + target)
        ident = hashlib.sha1(target.encode()).hexdigest()[:8]

        def add(servers):
            entry = next((s for s in servers if s["id"] == ident), None)
            if not entry:
                name = rx.host_of(target)
                if any(s["name"] == name for s in servers):
                    name = target
                entry = {"id": ident, "target": target, "name": name}
                servers.append(entry)
            installed = os.path.expanduser("~/.local/share/dactyl/app/herdr-app")
            entry.update(want=True, show=True, rex=args.rex, core=core_binary(args.core),
                         app=args.app or shutil.which("herdr-app") or installed,
                         home=os.environ.get("HERDR_APP_HOME") or "")

        registry.change(add)
        if not running(state, ident):
            set_status(state, ident, "connecting")
        start(rx, state, ident)
        print(ident)
        return 0
    if args.cmd in ("disconnect", "reconnect", "forget", "new-session"):
        entry = registry.find(args.target)
        if not entry:
            raise rx.Fail("no remembered server matches " + args.target)
        if args.cmd == "reconnect":
            registry.update(entry["id"], want=True, show=True)
            if not running(state, entry["id"]):
                set_status(state, entry["id"], "connecting")
            start(rx, state, entry["id"])
        elif args.cmd == "new-session":
            path = control_path(state, entry["id"])
            os.environ["DACTYL_REX_SSH_CONTROL"] = path
            ctl = rx.Control(entry["target"], entry.get("rex") or "rex")
            ctl.call("session.create", {"initial_windows": [
                {"layout": {"block": {"flavor": rx.SHELL_FLAVOR, "options": {}}}}]})
            ctl.ws.close()
        else:
            disconnect(rx, state, registry, entry)
            if args.cmd == "forget":
                registry.change(lambda servers: servers.remove(next(s for s in servers if s["id"] == entry["id"])))
                for suffix in (".status.json", ".log", ".lock"):
                    try:
                        os.unlink(os.path.join(state, entry["id"] + suffix))
                    except OSError:
                        pass
        return 0
    if args.cmd == "resume":
        for entry in registry.all():
            status = read_json(os.path.join(state, entry["id"] + ".status.json"), {})
            if entry.get("want") and status.get("state") != "failed" and not running(state, entry["id"]):
                if args.core:
                    registry.update(entry["id"], core=args.core)
                start(rx, state, entry["id"])
        return 0
    if args.cmd == "stop-all":
        # every core session's bridges, for uninstall
        folders = [state]
        if not args.state:
            base = state.split(os.sep + "session-")[0]
            folders = [base] + [os.path.join(base, n) for n in os.listdir(base) if n.startswith("session-")]
        for folder in folders:
            for entry in Registry(folder).all():
                pid = running(folder, entry["id"])
                if pid:
                    os.kill(pid, signal.SIGTERM)
        return 0
    out = []
    for entry in registry.all():
        status = read_json(os.path.join(state, entry["id"] + ".status.json"), {})
        word = status.get("state") or "disconnected"
        if word in ("connected", "connecting", "reconnecting") and not running(state, entry["id"]):
            word = "stopped"
        out.append({"id": entry["id"], "name": entry["name"], "target": entry["target"], "state": word,
                    "reason": status.get("reason") or ""})
    if args.json:
        print(json.dumps(out))
    else:
        for s in out:
            print("%s  %-12s %s  %s" % (s["id"], s["state"], rx.clean(s["target"]), rx.clean(s["reason"])))
    return 0
