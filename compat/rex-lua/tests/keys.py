"""python3 keys.py: rex bindings in the window's keys.json"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import rexkeys  # noqa: E402

failed = 0


def eq(name, got, want):
    global failed
    ok = got == want
    failed += not ok
    print(("ok   " if ok else "FAIL ") + "keys: " + name + ("" if ok else f"\n  got  {got!r}\n  want {want!r}"))


for rex, window in (("cmd+shift+d", "shift-super-d"), ("ctrl+space>f", "ctrl-space f"), ("ctrl+[keyx]>[digit1]", "ctrl-x 1"),
                    ("ctrl+shift+/", "ctrl-?"), ("alt+return", "alt-enter"), ("ctrl+-", "ctrl--"), ("ctrl+=", "ctrl-="),
                    ("ctrl+>", "ctrl->"), ("ctrl+[arrowleft]", "ctrl-left"), ("G", "shift-g")):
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
''')

    def sync():
        subprocess.run([sys.executable, "-B", os.path.join(os.path.dirname(HERE), "dactyl-lua"), "sync-keys"], check=True,
                       stdout=subprocess.DEVNULL, env={**os.environ, "HERDR_APP_HOME": app, "DACTYL_LUA_CONFIG": config})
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
