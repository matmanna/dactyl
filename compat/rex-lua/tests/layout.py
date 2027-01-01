#!/usr/bin/env python3
"""rexlayout on documents alone, with no dactyl-core"""
import copy, json, os, pty, random, select, shutil, signal, sys, tempfile, time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import rexlayout  # noqa: E402
from harness import check, finish  # noqa: E402

leaf = {"id": "b1", "type": "block", "content": {"terminal": "t1"}}
doc = {"spaces": [{"id": "s1", "name": "work", "tabs": [{"id": "tb", "name": "one", "root": dict(leaf)}]}]}
block = lambda addr: {"addr": addr, "rec": {}}
session = {"raw": "s1", "label": "work", "blocks": [block("t1"), block("t2")],
           "windows": [{"raw": "tb", "label": "one", "blocks": [block("t1"), block("t2")]}]}
rexlayout.materialize(doc, session)
root = doc["spaces"][0]["tabs"][0]["root"]
check("a lone terminal keeps no children", all("children" not in c for c in root.get("children", []) if "content" in c)
      and "content" not in root, root)
check("both are listed", list(rexlayout.leaves(root)) == ["t1", "t2"], root)
rexlayout.remove(doc, "t2")
tabs = doc["spaces"][0]["tabs"] if doc["spaces"] else []
check("removing the new one keeps the tab", len(tabs) == 1 and list(rexlayout.leaves(tabs[0]["root"])) == ["t1"], doc)

# whole tabs beside a pane, and panes back to tabs
def split(kind, *kids, **size):
    return {"id": kind + str(len(kids)), "type": kind, "children": [dict(k, size={"weight": 1 / len(kids)}) for k in kids], **size}


def term(addr):
    return rexlayout._leaf(addr)


def drawn(node):
    if rexlayout.terminal_of(node):
        return rexlayout.terminal_of(node)
    if "content" in node:
        return node["content"]["mod"]
    return node["type"][0] + "(" + " ".join(drawn(c) for c in node["children"]) + ")"


def desk(*roots):
    tabs = [{"id": "tab%d" % i, "name": "n%d" % i, "root": dict(r, id="tab%d" % i) if "children" in r else {"id": "tab%d" % i, "type": "row", "children": [r]}}
            for i, r in enumerate(roots)]
    return {"spaces": [{"id": "s", "name": "work", "tabs": tabs}, {"id": "far", "name": "far", "tabs": [{"id": "x", "name": "", "root": term("t99")}]}]}


def shape(doc):
    return [(t["id"], t["name"], drawn(t["root"])) for t in doc["spaces"][0]["tabs"]]


def ids(node):
    return [node["id"]] + [i for c in node.get("children") or [] for i in ids(c)]


def refused(work):
    try:
        work()
    except rexlayout.LayoutError as e:
        return str(e)
    return None


wants = {"right": "r(t1 t2)", "left": "r(t2 t1)", "below": "c(t1 t2)", "above": "c(t2 t1)"}
for way, want in wants.items():
    doc = desk(term("t1"), term("t2"), term("t3"))
    before = copy.deepcopy(doc)
    undo = json.loads(json.dumps(rexlayout.join(doc, "tab1", "t1", way)))
    check("a tab goes " + way, shape(doc) == [("tab0", "n0", want), ("tab2", "n2", "r(t3)")], shape(doc))
    check(way + " gives each half", [round(r[2] * r[3], 3) for r in rexlayout.rects(doc["spaces"][0]["tabs"][0]["root"]).values()] == [0.5, 0.5])
    rexlayout.restore(doc, undo)
    check(way + " is taken back", doc == before, doc)
for way, want in {"right": "r(t1 t2 c(t3 t4))", "below": "r(t1 c(t2 t3 t4))"}.items():
    doc = desk(split("row", term("t1"), term("t2")), split("column", term("t3"), term("t4")))
    before = copy.deepcopy(doc)
    undo = rexlayout.join(doc, "tab1", "t2", way)
    root = doc["spaces"][0]["tabs"][0]["root"]
    check("a split tab keeps its arrangement " + way, shape(doc) == [("tab0", "n0", want)], shape(doc))
    check("the group has half of the pane's room " + way, round(sum(r[2] * r[3] for t, r in rexlayout.rects(root).items() if t in ("t3", "t4")), 3) == 0.25, rexlayout.rects(root))
    check("no id is there twice " + way, len(set(ids(root))) == len(ids(root)), ids(root))
    rexlayout.restore(doc, undo)
    check("a group is taken back " + way, doc == before, doc)

doc = desk(split("row", term("t1"), split("column", term("t2"), term("t3"))), term("t4"))
before = copy.deepcopy(doc)
undo = rexlayout.part(doc, "t2", "new", "notes")
check("a pane gets a tab after its own", shape(doc) == [("tab0", "n0", "r(t1 t3)"), ("new", "notes", "r(t2)"), ("tab1", "n1", "r(t4)")], shape(doc))
rexlayout.restore(doc, undo)
check("that is taken back", doc == before, doc)
rexlayout.part(doc, "t2", "new", "notes", 0)
check("a pane gets the place it had", [t[0] for t in shape(doc)] == ["new", "tab0", "tab1"], shape(doc))

def weights(doc):
    return [round(c["size"]["weight"], 3) for c in doc["spaces"][0]["tabs"][0]["root"]["children"]]


for way, anchor in (("right", "t1"), ("left", "t1"), ("right", "t2"), ("left", "t2")):
    doc = desk(split("row", term("t1"), term("t2")), term("t3"))
    rexlayout.join(doc, "tab1", anchor, way)
    rexlayout.part(doc, "t3", "tab1", "n1", 1, anchor)
    check("a pane %s of %s gives its room back" % (way, anchor), weights(doc) == [0.5, 0.5], weights(doc))
doc = desk(split("row", term("t1"), term("t2"), term("t3")))
rexlayout.part(doc, "t2", "new", "")
check("a pane that was split off gives it to the one before it", weights(doc) == [0.667, 0.333], weights(doc))
doc = desk(term("t4"), term("t5"))
check("the last pane of a tab stays", refused(lambda: rexlayout.part(doc, "t4", "y", "")) == "the block already has a window of its own")

doc = desk(term("t1"), term("t2"), term("t3"))
before = copy.deepcopy(doc)
for name, work in {
    "a tab beside its own pane": lambda: rexlayout.join(doc, "tab0", "t1", "right"),
    "a tab that closed": lambda: rexlayout.join(doc, "gone", "t1", "right"),
    "a pane that closed": lambda: rexlayout.join(doc, "tab0", "t8", "right"),
    "a pane of another session": lambda: rexlayout.join(doc, "tab0", "t99", "right"),
}.items():
    check(name + " is refused", refused(work) and doc == before, doc)
undo = rexlayout.join(doc, "tab1", "t1", "right")
now = copy.deepcopy(doc)
rexlayout.remove(doc, "t2")
closed = copy.deepcopy(doc)
check("nothing is taken back once a pane closed", refused(lambda: rexlayout.restore(doc, undo)) and doc == closed, doc)
doc = now
rexlayout.join(doc, "tab2", "t2", "below")
check("nor once a second tab joined", refused(lambda: rexlayout.restore(doc, undo)) == "the panes have changed since")

# what the person changed after a move stays when it is undone
def pane_of(doc, addr):
    return rexlayout.locate(doc, addr)[2]


def mod(name):
    return {"id": "m-" + name, "type": "block", "content": {"mod": name}}


def undone(doc, move, since):
    undo = json.loads(json.dumps(move(doc)))
    since(doc)
    rexlayout.restore(doc, undo)
    return doc


def add_mod(doc):
    root = doc["spaces"][0]["tabs"][0]["root"]
    root["children"] = [dict(c, size={"weight": 1}) for c in root["children"]] + [mod("welcome")]


def names(doc):
    pane_of(doc, "t1")["title"], pane_of(doc, "t2")["title"] = "front", "mine"


beside_t1 = lambda d: rexlayout.join(d, "tab1", "t1", "right")
for name, doc, move in (("join", desk(term("t1"), term("t2")), beside_t1),
                        ("part", desk(split("row", term("t1"), term("t2"), term("t3"))), lambda d: rexlayout.part(d, "t2", "new", ""))):
    after = []
    said = refused(lambda: undone(doc, move, lambda d: (add_mod(d), after.append(copy.deepcopy(d)))))
    check("a mod pane opened since stops the undo of a " + name, said == "the panes have changed since" and doc == after[0], (said, doc))
doc = undone(desk(split("row", term("t1"), mod("welcome")), term("t2")), beside_t1, names)
check("a mod pane that was there does not", shape(doc) == [("tab0", "n0", "r(t1 welcome)"), ("tab1", "n1", "r(t2)")], doc)
for name, doc, move in (("join", desk(term("t1"), term("t2")), beside_t1),
                        ("part", desk(split("row", term("t1"), term("t2"), term("t3"))), lambda d: rexlayout.part(d, "t2", "new", ""))):
    before = copy.deepcopy(doc)
    undone(doc, move, names)
    check("names given since stay after the undo of a " + name, [pane_of(doc, t).get("title") for t in ("t1", "t2")] == ["front", "mine"], doc)
    names(before)
    check("and nothing else differs", doc == before, doc)
doc = desk(term("t1"), term("t2"))
names(doc)
check("a name taken away since stays away", "title" not in pane_of(undone(doc, beside_t1, lambda d: pane_of(d, "t2").pop("title")), "t2"), doc)
sizes = {
    "a border beside the joined pane": (desk(split("row", term("t1"), term("t2")), term("t3")), lambda d: rexlayout.join(d, "tab1", "t2", "right"), ("t1", "t2", "horizontal", 0.8), [0.6, 0.4]),
    "a border beside a parted pane's place": (desk(split("row", term("t1"), term("t2"), term("t3"))), lambda d: rexlayout.part(d, "t2", "new", ""), ("t1", "t3", "horizontal", 0.5), [0.25, 0.25, 0.5]),
    "a border that was not moved": (desk(split("row", term("t1"), term("t2")), term("t3")), lambda d: rexlayout.join(d, "tab1", "t2", "below"), None, [0.5, 0.5]),
}
for name, (doc, move, border, want) in sizes.items():
    undone(doc, move, lambda d: border and rexlayout.set_ratio(d, *border))
    check(name + " keeps its place", weights(doc) == want, weights(doc))
doc = undone(desk(term("t1"), split("row", term("t3"), term("t4"))), beside_t1, lambda d: rexlayout.set_ratio(d, "t3", "t4", "horizontal", 0.75))
check("so does one within the group that joined", [round(rexlayout.rects(doc["spaces"][0]["tabs"][1]["root"])[t][2], 3) for t in ("t3", "t4")] == [0.75, 0.25], doc)
doc = desk(term("t1"), term("t2"), term("t3"))
first = rexlayout.join(doc, "tab1", "t1", "right")
second = rexlayout.join(doc, "tab2", "t2", "below")
check("a move under a later one waits for it", refused(lambda: rexlayout.restore(doc, first)) == "the panes have changed since")
rexlayout.restore(doc, second)
rexlayout.restore(doc, first)
check("and is taken back after it", shape(doc) == shape(desk(term("t1"), term("t2"), term("t3"))), shape(doc))
doc = desk(term("t1"), term("t2"))
undo = beside_t1(doc)
rexlayout.swap(doc, "t1", "t2")
check("panes that changed places since stop an undo", refused(lambda: rexlayout.restore(doc, undo)) == "the panes have changed since", doc)


class Store:
    """a core that holds one document"""

    def __init__(self, value, fail=0, rival=None, error=RuntimeError):
        self.error = error
        self.value, self.version, self.fail, self.rival, self.sets = value, 1, fail, rival, 0

    def __call__(self, method, params):
        if method == "doc.get":
            return {"value": copy.deepcopy(self.value), "version": self.version}
        self.sets += 1
        if self.fail:
            self.fail -= 1
            if self.rival:
                self.rival(self.value)
                self.version += 1
            raise self.error("version")
        self.value, self.version = params["value"], self.version + 1
        return {"version": self.version}


core = Store(desk(term("t1"), term("t2")), fail=99)
before = copy.deepcopy(core.value)


class Late(Exception):
    kind = "conflict"


def slept(fail, error):
    """how often an edit wrote and the longest it could have waited, with a core that refuses `fail` writes"""
    core, naps = Store(desk(term("t1"), term("t2")), fail=fail, error=error), []
    uniform, sleep, random.uniform, time.sleep = random.uniform, time.sleep, lambda low, high: high, naps.append
    try:
        rexlayout.edit(core, lambda d: rexlayout.join(d, "tab1", "t1", "right"))
        return core.sets, naps
    except error:
        return None, naps
    finally:
        random.uniform, time.sleep = uniform, sleep


check("a write that came too late waits before the next, a little longer each time", slept(3, Late) == (4, [0.02, 0.04, 0.08]), slept(3, Late))
check("nine of them are got over, in under a second", slept(9, Late)[0] == 10 and sum(slept(9, Late)[1]) < 0.7, slept(9, Late))
check("the tenth is told", slept(10, Late)[0] is None)
check("any other failure is tried again at once, and not as often", slept(5, RuntimeError) == (6, []) and slept(6, RuntimeError) == (None, []), slept(5, RuntimeError))
try:
    rexlayout.edit(core, lambda d: rexlayout.join(d, "tab1", "t1", "right"))
    check("a write that fails is told", False)
except RuntimeError:
    check("a write that fails leaves the old layout", core.value == before, core.value)
core = Store(desk(term("t1"), term("t2")))
rexlayout.edit(core, lambda d: rexlayout.join(d, "tab1", "t1", "right"))
check("a move is one write", core.sets == 1, core.sets)
core = Store(desk(term("t1"), term("t2"), term("t3")), fail=1, rival=lambda d: d["spaces"][0]["tabs"].pop(2))
rexlayout.edit(core, lambda d: rexlayout.join(d, "tab1", "t1", "right"))
check("a tab closed meanwhile stays closed", shape(core.value) == [("tab0", "n0", "r(t1 t2)")], shape(core.value))
core = Store(desk(term("t1"), term("t2")), fail=1, rival=lambda d: d["spaces"][0]["tabs"].pop(1))
check("the moved tab closed meanwhile", refused(lambda: rexlayout.edit(core, lambda d: rexlayout.join(d, "tab1", "t1", "right")))
      and shape(core.value) == [("tab0", "n0", "r(t1)")], core.value)

def shop():
    """two sessions of this computer"""
    doc = desk(split("row", term("t1"), term("t2"), mod("notes")), term("t3"))
    doc["spaces"].append({"id": "sp2", "name": "docs", "folder": "/docs", "color": "kept", "tabs": [{"id": "only", "name": "n", "root": {"id": "only", "type": "row", "children": [term("t7")]}}]})
    return doc


def homes(doc):
    return [(s["id"], [(t["id"], rexlayout.leaves(t["root"])) for t in s["tabs"]]) for s in doc["spaces"] if s["id"] in (HOME, "sp2")]


HOME = shop()["spaces"][0]["id"]
doc = shop()
before = copy.deepcopy(doc)
undo = json.loads(json.dumps(rexlayout.send(doc, "tab0", "sp2")))
check("a tab sent to a session is its last, as it was", homes(doc) == [(HOME, [("tab1", ["t3"])]), ("sp2", [("only", ["t7"]), ("tab0", ["t1", "t2"])])]
      and rexlayout.find_tab(doc, "tab0")[1] == rexlayout.find_tab(before, "tab0")[1], homes(doc))
check("taking it back closes nothing", rexlayout.restore(doc, undo) == {"closed": []})
check("and it is in its place again", doc == before, doc)
undo = rexlayout.send(doc, "only", HOME)
check("a session that gave its last tab goes", "sp2" not in [s["id"] for s in doc["spaces"]] and homes(doc)[0][1][-1] == ("only", ["t7"]), homes(doc))
rexlayout.remove(doc, "t3")
rexlayout.restore(doc, undo)
check("and comes back whole, whatever else closed since", rexlayout.find_space(doc, "sp2") == rexlayout.find_space(before, "sp2"), doc)
undo = rexlayout.send(doc, "tab0", "sp2")
check("a pane can be opened in a sent tab before it is taken back", not refused(lambda: (rexlayout.insert(doc, "t1", "t8", "below"), rexlayout.restore(doc, undo)))
      and sorted(rexlayout.leaves(rexlayout.find_tab(doc, "tab0")[1]["root"])) == ["t1", "t2", "t8"] and rexlayout.find_tab(doc, "tab0")[0]["id"] == HOME, doc)
doc = shop()
undo = rexlayout.send(doc, "tab0", "sp2")
rexlayout.send(doc, "tab1", "sp2")
check("a session emptied by a later move waits for that one", refused(lambda: rexlayout.restore(doc, undo)) == "the session is closed")
for name, work in {
    "a tab to its own session": lambda d: rexlayout.send(d, "tab0", HOME),
    "a tab to a session that closed": lambda d: rexlayout.send(d, "tab0", "gone"),
    "a tab that closed": lambda d: rexlayout.send(d, "gone", "sp2"),
    "a pane to a session that closed": lambda d: rexlayout.part(d, "t2", "new", "", to="gone"),
}.items():
    doc = shop()
    check(name + " is refused", refused(lambda: work(doc)) and doc == shop(), doc)
doc = shop()
undo = json.loads(json.dumps(rexlayout.part(doc, "t2", "new", "later", to="sp2")))
check("a pane sent to a session gets its last tab", homes(doc) == [(HOME, [("tab0", ["t1"]), ("tab1", ["t3"])]), ("sp2", [("only", ["t7"]), ("new", ["t2"])])], homes(doc))
rexlayout.remove(doc, "t7")
check("taking it back names the session that closes", rexlayout.restore(doc, undo) == {"closed": ["docs"]})
check("and leaves no empty session behind", homes(doc) == [(HOME, [("tab0", ["t1", "t2"]), ("tab1", ["t3"])])], homes(doc))
doc = shop()
undo = rexlayout.send(doc, "tab0", "sp2")
rexlayout.remove(doc, "t7")
check("so does taking back a whole tab", rexlayout.restore(doc, undo) == {"closed": ["docs"]} and not rexlayout.find_space(doc, "sp2"), doc)
doc = shop()
undo = rexlayout.part(doc, "t2", "new", "", to="sp2")
for gone in ("t1", "t3"):
    rexlayout.remove(doc, gone)
if rexlayout.find_space(doc, HOME):
    doc["spaces"].remove(rexlayout.find_space(doc, HOME))
check("a pane whose session closed stays where it is", refused(lambda: rexlayout.restore(doc, undo)) in ("the session is closed", "the panes have changed since") and rexlayout.find_tab(doc, "new")[1], doc)
doc = shop()
undo = rexlayout.part(doc, "t2", "new", "", to="sp2")
rexlayout.send(doc, "tab1", "sp2")
rexlayout.send(doc, "tab0", "sp2")
check("and says so when its old tab went elsewhere", refused(lambda: rexlayout.restore(doc, undo)) == "the session is closed", doc)


class Now:
    """a world looked up later, in which t2 has closed"""
    records = {"t1": {}}
    sessions = [{"raw": "s1", "label": "work", "blocks": [block("t1")], "windows": [{"raw": "tb", "label": "one", "blocks": [block("t1")]}]}]


doc = {"spaces": []}
rexlayout.place(doc, Now, session, None, {"raw": "closed"})
check("what closed since it was looked up is not listed again", [(s["id"], [rexlayout.leaves(t["root"]) for t in s["tabs"]]) for s in doc["spaces"]] == [("s1", [["t1"]])], doc)
check("nor put anywhere", refused(lambda: rexlayout.still(Now, "t2")) == "the block is closed" and not refused(lambda: rexlayout.still(Now, "t1")))
doc = shop()
rexlayout.remove(doc, "t1")
check("a terminal beside a page can leave it", not refused(lambda: rexlayout.part(doc, "t2", "new", "", to="sp2")) and rexlayout.find_tab(doc, "new")[0]["id"] == "sp2", doc)
core = Store(shop(), fail=1, rival=lambda d: d["spaces"].pop())
check("a session closed at the same moment gets nothing", refused(lambda: rexlayout.edit(core, lambda d: rexlayout.send(d, "tab0", "sp2"))) == "the session is closed"
      and rexlayout.leaves(rexlayout.find_tab(core.value, "tab0")[1]["root"]) == ["t1", "t2"], core.value)



class Gone(Exception):
    final = True


asked = []


def gone(method, params):
    asked.append(method)
    if method == "doc.set":
        raise Gone("not known")
    return {"value": {"spaces": []}, "version": 1}


try:
    rexlayout.edit(gone, lambda d: d.update(n=1))
    said = ""
except Gone as e:
    said = str(e)
check("a write whose end is not known is not tried again", said == "not known" and asked == ["doc.get", "doc.set"], asked)

for shell in ("bash", "fish"):
    argv, ok = rexlayout.shell_argv(["ls", "a b"], shell)
    check(shell + " starts a command as a login shell", ok and argv[:2] == [shell, "-l"] and argv[-2:] == ["ls", "a b"], argv)
    check(shell + " is left out again", rexlayout.unwrapped(argv) == ["ls", "a b"], rexlayout.unwrapped(argv))
    check(shell + " is left out of a named one too", rexlayout.unwrapped(rexlayout.named(argv)) == ["ls", "a b"], rexlayout.unwrapped(rexlayout.named(argv)))
check("shell none is the command itself", rexlayout.shell_argv(["ls"], "none") == (["ls"], True))
check("other commands are left alone", rexlayout.unwrapped(["bash", "-l"]) == ["bash", "-l"])
argv = rexlayout.named(rexlayout.held(rexlayout.shell_argv(["ls", "a b"], "bash")[0], "/bin/dcore"))
check("what keeps the last screen is left out too", rexlayout.unwrapped(argv) == ["ls", "a b"], rexlayout.unwrapped(argv))
rec = {"address": "t1", "state": "live", "pid": 7, "argv": rexlayout.held(["ls"], "/bin/dcore"), "labels": {"rex.ended": "4 7"}}
now = rexlayout.settle({"terminals": [rec]})["terminals"][0]
check("a held program that ended is finished", (now["state"], now["exit_code"], now["argv"]) == ("finished", 4, ["ls"]), now)
check("but not one started since", rexlayout.settled(dict(rec, pid=8))["state"] == "live")
with tempfile.TemporaryDirectory() as folder:
    dcore, broken, said = folder + "/dcore", folder + "/broken", folder + "/said"
    for path, text in ((dcore, '#!/bin/sh\necho "$3" > "$0.new"; mv "$0.new" "%s"\n' % said), (broken, "#!/bin/sh\nexit 1\n")):
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, 0o755)

    def hold(shell, argv, dcore):
        pid, fd = pty.fork()
        if not pid:
            signal.signal(signal.SIGINT, signal.SIG_DFL)
            os.execv(shell, rexlayout.held(argv, dcore))
        return pid, fd

    # sh is bash on some machines and dash on others
    for shell in filter(None, map(shutil.which, ("sh", "bash", "dash", "ash"))):
        for name, argv, keys, code in (("a program that ends", ["sh", "-c", "exit 4"], b"", "4"),
                                       ("ctrl+c", [shutil.which("sleep"), "60"], b"\x03", "130"),
                                       ("ctrl+z and then ctrl+c", [shutil.which("sleep"), "60"], b"\x1a\x03", "130")):
            pid, fd = hold(shell, argv, dcore)
            for key in keys:
                time.sleep(0.5)
                os.write(fd, bytes([key]))
            end = time.monotonic() + 5
            while not os.path.exists(said) and time.monotonic() < end:
                time.sleep(0.05)
            got = open(said).read() if os.path.exists(said) else ""
            check("%s: %s leaves the terminal running" % (shell, name),
                  got == "rex.ended=%s %s\n" % (code, pid) and os.waitpid(pid, os.WNOHANG) == (0, 0), got)
            # before the wait: a program on macos does not end while its terminal has output that nobody reads
            os.close(fd)
            if got:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
                os.remove(said)
    pid, fd = hold(shutil.which("sh"), ["sh", "-c", "exit 4"], broken)
    end, got = time.monotonic() + 15, (0, 0)
    while got == (0, 0) and time.monotonic() < end:
        time.sleep(0.05)
        try:
            select.select([fd], [], [], 0.05)[0] and os.read(fd, 65536)
        except OSError:
            pass
        got = os.waitpid(pid, os.WNOHANG)
    check("a program whose end cannot be told ends its terminal", got == (pid, 4 << 8), got)
    os.close(fd)
finish("layout")
