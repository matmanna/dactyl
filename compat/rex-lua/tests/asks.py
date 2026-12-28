"""python3 asks.py: rex.ui.pick and rex.ui.input, with a stand-in for the window. it needs a core of its own"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import rexasks  # noqa: E402

failed = 0


def eq(name, got, want):
    global failed
    ok = got == want
    failed += not ok
    print(("ok   " if ok else "FAIL ") + "asks: " + name + ("" if ok else f"\n  got  {got!r}\n  want {want!r}"))


def wrong(kind, spec):
    try:
        rexasks.question(kind, spec)
    except ValueError as e:
        return str(e)
    return None


eq("a title is needed", wrong("input", {}), "rex.ui.input: title is required")
eq("ids are unique", wrong("pick", {"title": "t", "items": ["a", {"id": "a"}]}), "rex.ui.pick: two items have the id 'a'")
eq("no more than 2000 items", wrong("pick", {"title": "t", "items": [str(i) for i in range(2001)]}), "rex.ui.pick: at most 2000 items, got 2001")
eq("several, or typed text", wrong("pick", {"title": "t", "items": [], "multiple": True, "allow_other": True}),
   "rex.ui.pick: multiple and allow_other cannot be used together")
eq("an hour at most", wrong("input", {"title": "t", "timeout": 3601}), "rex.ui.input: timeout must be more than 0 and at most 3600 seconds")
eq("an unknown icon is a warning", rexasks.question("pick", {"title": "t", "items": [{"id": "a", "icon": "boat"}]})[1], ["rex.ui.pick: no icon named boat"])
eq("an empty list from lua is a list", rexasks.question("pick", {"title": "t", "items": {}})[0]["items"], [])

# the stand-in answers each question with the next of the answers it was given
WINDOW = '''#!/usr/bin/env python3
import json, os, sys
home = os.environ["HERDR_APP_HOME"]
with open(home + "/calls", "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\\n")
command = sys.argv[2] if len(sys.argv) > 2 else ""
if "rex_ask-" in command:
    base = home + "/dactyl/asks/" + command.split("rex_ask-")[1]
    with open(home + "/answers.json") as f:
        answers = json.load(f)
    answer = answers.pop(0)
    with open(home + "/answers.json", "w") as f:
        json.dump(answers, f)
    with open(home + "/asked.json", "w") as f:
        f.write(open(base + ".json").read())
    open(base + ".open.json", "w").write("{}")
    if answer is not None:
        open(base + ".answer.json", "w").write(json.dumps(answer))
print("{}")
'''
CONFIG = '''
local NEW = "\\0new"
rex.action{ name = "projects", title = "Projects", run = function()
  local id = rex.ui.pick{ title = "Projects", items = { { id = "/w/one", title = "one" }, { id = NEW, title = "New" } } }
  if id ~= NEW then return { id = id } end
  local name, why = rex.ui.input{ title = "Name", placeholder = "my-project", confirm = "Create" }
  if not name then return { why = why } end
  rex.client.queue("client.tab.next", {})
  return { name = name }
end }
rex.action{ name = "branch", title = "Branch", run = function() return rex.ui.pick{ title = "Branch", allow_other = true, items = { "main" } } end }
rex.action{ name = "stage", title = "Stage", run = function() return rex.ui.pick{ title = "Stage", multiple = true, items = { "a", "b" } } end }
rex.action{ name = "wait", title = "Wait", run = function() return { select(2, rex.ui.input{ title = "Wait", timeout = 1.5 }) } end }
rex.action{ name = "nested", title = "Nested", run = function() return rex.invoke("why") end }
rex.action{ name = "why", title = "Why", run = function() return { select(2, rex.ui.input{ title = "x" }) } end }
rex.action{ name = "bad", title = "Bad", run = function() rex.ui.input{} end }
rex.action{ name = "drop", title = "Drop", run = function() rex.client.queue("client.tab.next", {}) error("stop") end }
'''
root = tempfile.mkdtemp(prefix="rexasks-")
try:
    app, window, config = (os.path.join(root, n) for n in ("app", "herdr-app", "init.lua"))
    os.makedirs(app)
    with open(window, "w") as f:
        f.write(WINDOW)
    os.chmod(window, 0o755)
    with open(config, "w") as f:
        f.write(CONFIG)
    env = {**os.environ, "HERDR_APP_HOME": app, "DACTYL_LUA_CONFIG": config, "DACTYL_LUA_HERDR_APP": window, "DACTYL_LUA_ACTION_LIMIT": "1"}

    def do(action, *answers, extra=("--window",)):
        with open(os.path.join(app, "answers.json"), "w") as f:
            json.dump(answers, f)
        open(os.path.join(app, "calls"), "w").close()
        r = subprocess.run([sys.executable, "-B", os.path.join(os.path.dirname(HERE), "dactyl-lua"), "do", action, *extra],
                           env=env, capture_output=True, text=True, timeout=60)
        with open(os.path.join(app, "calls")) as f:
            calls = [c for c in f.read().splitlines() if c.startswith("do ") and "rex_ask" not in c]
        return (json.loads(r.stdout) if r.stdout.strip() else None) if r.returncode == 0 else r.stderr.strip().split("\n")[0], calls

    eq("a chosen item is its id", do("projects", {"id": "/w/one"}), ({"id": "/w/one"}, []))
    said, calls = do("projects", {"id": "\0new"}, {"text": "shop"})
    eq("a second question, and what was queued goes out after", (said, len(calls), "tab.next" in calls[0]), ({"name": "shop"}, 1, True))
    with open(os.path.join(app, "asked.json")) as f:
        eq("the window gets the question", json.load(f), {"kind": "input", "title": "Name", "placeholder": "my-project", "confirm": "Create", "timeout": 300})
    eq("an id that was not offered is no answer", do("projects", {"id": "/etc"})[0], {})
    eq("a cancel says so", do("projects", {"id": "\0new"}, {"cancelled": True}), ({"why": "cancelled"}, []))
    eq("typed text comes as text", do("branch", {"text": "fix/x"})[0], {"text": "fix/x"})
    eq("several come in the list's order", do("stage", {"ids": ["b", "a"]})[0], ["a", "b"])
    eq("no answer in time, and the wait is not the action's", do("wait", None)[0], ["timeout"])
    eq("no window", do("why", extra=())[0], ["no_client"])
    eq("another action's run cannot ask", do("nested")[0], ["failed", "a prompt only works inside an action"])
    eq("a mistake in the call is an error", "title is required" in do("bad")[0], True)
    eq("a failed action drops what it queued", do("drop")[1], [])
    folder = os.path.join(app, "dactyl", "asks")
    eq("questions are private and are cleaned up", (stat.S_IMODE(os.stat(folder).st_mode), os.listdir(folder)), (0o700, ["lock"]))
finally:
    shutil.rmtree(root)

sys.exit(1 if failed else 0)
