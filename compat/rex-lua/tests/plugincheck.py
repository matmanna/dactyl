import json
import os
import subprocess
import sys
import tempfile

from harness import check, finish

HERE = os.path.dirname(os.path.realpath(__file__))
TOOL = os.path.join(HERE, "..", "plugincheck.py")
sys.path.insert(0, os.path.join(HERE, ".."))
import plugincheck

known = plugincheck.Known()
# taken from the code, so a call that is added later counts without an edit here
for name in ("rex.session.view", "rex.exec.start", "rex.fs.read", "rex.json.encode", "rex.client.queue", "call server.version",
             "action session.select", "action client.url.open", "action client.host.connect", "call hosts.put", "event block_availability_changed", "event active_window_changed", "event terminal.bell",
             "event com.example.todo.changed", "event dactyl.finished", "event dactyl.pwd"):
    check("has " + name, known.has(name))
for name in ("rex.no_such", "rex.session.no_such", "call client.no_such", "action pane.no_such", "event no_such", "event terminal.no_such", "event dactyl.finnished", "rex.fs.no_such"):
    check("lacks " + name, not known.has(name))

with tempfile.TemporaryDirectory() as top:
    def write(name, text):
        path = os.path.join(top, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    write("a/init.lua", '''
-- rex.session.in_a_comment{}
--[[ rex.also_a_comment() ]]
local session = rex.session
local note = "rex.in_a_string"
session.view{}
rex.on("terminal.bell", function() end)
rex.on("no_such_event", function() end)
rex.call("server.version")
rex.call("client.no_such", {})
rex.client.queue("session.select", { session_id = rex.args.id })
rex.client.perform{ action = "pane.no_such" }
rex.bind("alt+x", "pane.zoom")
rex.exec({ "git", "status" })
rex.exec.start{ "/usr/bin/fzf" }
rex.layout.block{ flavor = "shell", options = { command = { "sh", "-c", "htop" } } }
''')
    write("a/tests/skipped.lua", "rex.from_a_test()")
    write("a/editor.lua", "local rex = require('mine')\nrex.other()")
    got = plugincheck.scan(os.path.join(top, "a"))
    check("missing", got["missing"] == ["action pane.no_such", "call client.no_such", "event no_such_event"], got["missing"])
    check("a call that is also a table", {"rex.exec", "rex.exec.start"} <= set(got["calls"]), got["calls"])
    check("an alias is followed", "rex.session.view" in got["calls"], got["calls"])
    check("programs", got["programs"] == ["fzf", "git", "sh"], got["programs"])
    check("keys", sorted(got) == ["calls", "mac_only", "missing", "partial", "programs"])
    check("partial is a part of calls", set(got["partial"]) <= set(got["calls"]))

    write("mac/init.lua", '''rex.exec({ "pbcopy" }, { stdin = "x" })
rex.exec{ "osascript", "-e", "beep" }
rex.exec{ "open", "-a", "Notes" }
rex.log("open the file")
rex.exec{ "sh", "-c", "pbpaste | cat" }''')
    check("mac only", plugincheck.scan(os.path.join(top, "mac"))["mac_only"] == ["open", "osascript", "pbcopy", "pbpaste"],
          plugincheck.scan(os.path.join(top, "mac"))["mac_only"])
    write("both/init.lua", '''local copy = on_mac and { "pbcopy" } or { "wl-copy" }
rex.exec(copy)
rex.log("open the file, defaults apply")''')
    check("with another program for linux", plugincheck.scan(os.path.join(top, "both"))["mac_only"] == [])
    write("bad/init.lua", "rex.exec{ \"unclosed\n--[[ never ends")
    check("lua that does not parse", plugincheck.scan(os.path.join(top, "bad"))["missing"] == [])

    p = subprocess.run([sys.executable, "-B", TOOL, "--json", os.path.join(top, "a")], capture_output=True, text=True)
    check("--json", json.loads(p.stdout) == got, p.stderr)
    p = subprocess.run([sys.executable, "-B", TOOL, os.path.join(top, "a")], capture_output=True, text=True)
    check("text", "3 missing" in p.stdout and "missing   call client.no_such" in p.stdout, p.stdout)
    check("no such folder", subprocess.run([sys.executable, "-B", TOOL, os.path.join(top, "none")], capture_output=True).returncode == 1)
finish("plugincheck")
