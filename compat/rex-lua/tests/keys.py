"""python3 keys.py: rex bindings in the window's keys.json"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import clientactions  # noqa: E402
import rexkeys  # noqa: E402

failed = 0


def eq(name, got, want):
    global failed
    ok = got == want
    failed += not ok
    print(("ok   " if ok else "FAIL ") + "keys: " + name + ("" if ok else f"\n  got  {got!r}\n  want {want!r}"))


for rex, window in (("cmd+shift+d", "shift-super-d"), ("ctrl+space>f", "ctrl-space f"), ("ctrl+[keyx]>[digit1]", "ctrl-x 1"),
                    ("ctrl+shift+/", "ctrl-?"), ("alt+return", "alt-enter"), ("ctrl+-", "ctrl--"), ("ctrl+=", "ctrl-="),
                    ("ctrl+>", "ctrl->"), ("ctrl+a>shift+=", "ctrl-a +"), ("ctrl+a>shift+6", "ctrl-a ^"), ("ctrl+a>w>shift+n", "ctrl-a w shift-n"), ("ctrl+[arrowleft]", "ctrl-left"), ("G", "shift-g")):
    eq(rex, rexkeys.window_key(rex), window)
eq("two spellings of a press are one key", rexkeys.norm("ctrl-?"), rexkeys.norm("shift-ctrl-/"))
ids = [rexkeys.binding_id({"key": k}) for k in ("ctrl+[", "ctrl+]", "ctrl+b>c", "ctrl+b", "ctrl+-", "ctrl+_")]
eq("every key has an id of its own", len(set(ids)), len(ids))

SHIPPED = {"global": {"ctrl-shift-t": "tab.new", "ctrl-n": "tab.next"}, "terminal": {"ctrl-shift-c": "terminal.copy"},
           "layout:dactyl": {"ctrl-shift-s": "dactyl-topbar.sidebar"}, "layout:other": {"ctrl-9": "x"}}
A, B = rexkeys.RUN_KEY + "a", rexkeys.RUN_KEY + "b"


def merged(wanted, keys=None, record=None):
    keys = json.loads(json.dumps(keys or SHIPPED))
    return keys, rexkeys.merge(keys, SHIPPED, record or {}, wanted)


keys, record = merged({"ctrl-9": A})
eq("a free key is written", (keys["global"]["ctrl-9"], record), (A, {"ctrl-9": A}))
for chord in ("ctrl-shift-t", "ctrl-T", "ctrl-shift-c", "ctrl-shift-s", "ctrl-n f"):
    keys, record = merged({chord: A})
    eq(f"{chord} stays with the window", (keys, record), (SHIPPED, {}))
keys, record = merged({"g": A})
eq("a key the person types with is not taken", (keys, record), (SHIPPED, {}))
keys, record = merged({"ctrl-9": A}, record={"ctrl-9": A})
eq("a key the person removed is not written again", (keys, record), (SHIPPED, {"ctrl-9": A}))
keys, record = merged({}, {**SHIPPED, "global": {**SHIPPED["global"], "ctrl-9": A}}, {"ctrl-9": A})
eq("a binding that is gone leaves the file", (keys, record), (SHIPPED, {}))
chosen = {**SHIPPED, "global": {"ctrl-n": "tab.next", "ctrl-T": A}}
keys, record = merged({"ctrl-shift-t": A}, chosen)
eq("a key the person gave to a plugin stays", (keys, record), (chosen, {"ctrl-shift-t": A}))
keys, record = merged({}, chosen, record)
eq("and goes back to the window with the plugin", rexkeys.held(keys, "ctrl-shift-t"), [("global", "ctrl-shift-t", "tab.new")])



def tree(node):
    return [round(node.get("size", {}).get("weight", 1), 3)] + [tree(c) for c in node.get("children", [])]


pane = {"size": {"weight": 0.7}}
beside = {"type": "row", "children": [dict(pane), {"type": "column", "size": {"weight": 0.3}, "children": [dict(pane), dict(pane), dict(pane)]}]}
clientactions.even(beside)
eq("balance halves a row of a pane and a stack", tree(beside), [1, [0.5], [0.5, [0.333], [0.333], [0.333]]])
nested = {"type": "row", "children": [dict(pane), {"type": "row", "children": [dict(pane), dict(pane)]}]}
clientactions.even(nested)
eq("balance counts the panes of a row inside a row", tree(nested), [1, [0.333], [0.667, [0.5], [0.5]]])
alone = dict(pane)
clientactions.even(alone)
eq("balance leaves a single pane alone", alone, pane)

root = tempfile.mkdtemp(prefix="rexkeys-")
try:
    app = os.path.join(root, "app")
    os.makedirs(os.path.join(app, "dactyl"))
    for name in (rexkeys.KEYS, rexkeys.SHIPPED):
        with open(os.path.join(app, name), "w") as f:
            json.dump(SHIPPED, f)
    config = os.path.join(root, "init.lua")
    with open(config, "w") as f:
        f.write('''
rex.action{ name = "pick", title = "Pick a project", category = "Projects", keywords = "open switch", run = function() end }
rex.bind("ctrl+space>f", "pick")
rex.bind("ctrl+shift+t", "pick")
rex.bind("ctrl+alt+h", "pane.focus", { direction = "left" })
rex.bind("ctrl+alt+x", "no.such.action")
rex.bind("ctrl+alt+s", "pane.split", { direction = "left" })
rex.bind("ctrl+alt+u", "client.url.open", { url = "https://example.com" })
rex.mode("resize", { exclusive = true })
rex.bind("resize/h", "pane.resize", { direction = "left" })
rex.bind("ctrl+a>n", "pane.focus_next")
rex.bind("ctrl+a>p", "pane.focus_previous")
rex.bind("ctrl+a>g", "pane.go_to_directory")
rex.bind("ctrl+a>shift+=", "pane.balance")
rex.bind("ctrl+a>w>n", "client.window.new")
rex.bind("resize/z", "pane.no_such")
rex.block_type{ name = "pane.clock", title = "Clock", draw = function() return rex.tui.text("") end }
rex.bind("ctrl+a>c", "pane.clock.reset")
''')

    def lua(*args):
        return subprocess.run([sys.executable, "-B", os.path.join(os.path.dirname(HERE), "dactyl-lua"), *args], check=True, text=True,
                              stdout=subprocess.PIPE, env={**os.environ, "HERDR_APP_HOME": app, "DACTYL_LUA_CONFIG": config, "XDG_RUNTIME_DIR": root}).stdout

    def sync():
        lua("sync-keys")
        return [rexkeys.read(os.path.join(app, n)) for n in (rexkeys.KEYS, rexkeys.LIST)]

    keys, listed = sync()
    by = {b["keys"]: b for b in listed["bindings"]}
    eq("the configuration's keys are in keys.json", keys["global"].get("ctrl-space f"), by["ctrl-space f"]["command"])
    eq("a clash is listed and not written", (by["ctrl-shift-t"].get("taken"), keys["global"]["ctrl-shift-t"]), (True, "tab.new"))
    eq("a window action keeps its arguments", by["ctrl-alt-h"]["run"], ["pane.go", {"direction": "left"}])
    eq("an action nobody defines is left out", "ctrl-alt-x" in by, False)
    eq("one that takes more than a window command runs on the host", ["run" in by[k] for k in ("ctrl-alt-s", "ctrl-alt-u")], [False, False])
    eq("a mode's key is listed and not written", (by["h"]["mode"], "h" in keys["global"]), ("resize", False))
    eq("the palette gets the action", [(a["title"], a["category"]) for a in listed["actions"]], [("Pick a project", "Projects")])
    eq("the next pane, the one before and go to directory are the window's own", [by["ctrl-a " + k]["run"][0] for k in "npg"],
       ["dactyl-topbar.pane_next", "dactyl-topbar.pane_prev", "dactyl-topbar.go_dir"])
    eq("balance runs on the host", (keys["global"].get("ctrl-a +"), "run" in by["ctrl-a +"]), (by["ctrl-a +"]["command"], False))
    eq("the actions dactyl does not have are listed", [(b["keys"], b["mode"], b["action"]) for b in listed["lacking"]],
       [("ctrl-a w n", None, "client.window.new"), ("z", "resize", "pane.no_such")])
    eq("and get no key", "ctrl-a w n" in keys["global"], False)
    said = ["rex.bind: ctrl+a>w>n does nothing, dactyl has no action client.window.new", "rex.bind: resize/z does nothing, dactyl has no action pane.no_such"]
    for command in ("check", "reload"):
        got = json.loads(lua("config", command, "--json"))["diagnostics"]
        eq("config %s warns about them, with the line" % command, [(d["severity"], d["message"]) for d in got], [("warning", s) for s in said])
        eq("config %s names the line" % command, got[0]["source"].rpartition(":")[2], "15")
    eq("config check prints it", "warning init.lua:15: " + said[0] in lua("config", "check").splitlines(), True)
    eq("keymap knows balance", "not bound" in next(line for line in lua("keymap").splitlines() if "pane.balance" in line), False)
    with open(config) as f:
        whole = f.read()
    with open(config, "w") as f:
        f.write(whole + "rex.bind(")
    eq("a configuration with an error loses no keys", sync()[0], keys)
    with open(config, "w") as f:
        f.write("")
    eq("an emptied one gives them all back", sync()[0], SHIPPED)
    with open(os.path.join(app, rexkeys.KEYS), "w") as f:
        f.write("{ broken")
    sync()
    with open(os.path.join(app, rexkeys.KEYS)) as f:
        eq("a keys.json with an error is not written over", f.read(), "{ broken")
finally:
    shutil.rmtree(root)

sys.exit(1 if failed else 0)
