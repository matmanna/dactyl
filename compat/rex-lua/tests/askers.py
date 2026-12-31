"""python3 askers.py: scripts that other scripts find and ask, and what nobody announces. needs dcore and a core of its own"""
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

from harness import check, finish

# before this folder, which has a sandbox.py too
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), ".."))
import scriptclient
import termlists

RUNNER = [sys.executable, "-B", os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "dactyl-lua")]
ANSWERS = """
rex.on("client_perform_requested", function(ctx, ev)
  print("asked " .. ev.action .. " " .. tostring(ev.args.word) .. " " .. ev.requester.client_id:match("^client:") .. " " .. ev.origin)
  if ev.action == "slow" then return end
  if ev.action == "no" then rex.call("client.reply", { call_id = ev.call_id, error = { code = "refused", message = "not now" } }) return end
  if ev.action == "null" then rex.call("client.reply", { call_id = ev.call_id, result = rex.json.null }) return end
  local _, both = rex.call("client.reply", { call_id = ev.call_id, result = 1, error = { code = "refused" } })
  local _, neither = rex.call("client.reply", { call_id = ev.call_id })
  local _, other = rex.call("client.reply", { call_id = "call:x", result = 1 })
  rex.call("client.reply", { call_id = ev.call_id, result = { word = ev.args.word:upper(), errs = both:match("code=([%w_]+)") .. " " .. neither:match("code=([%w_]+)") .. " " .. other:match("code=([%w_]+)") } })
end)
rex.on("client_performed", function(_, ev) print("done " .. ev.action .. " " .. ev.outcome) io.stdout:flush() end)
rex.call("client.set_label", { label = "  desk  " })
rex.call("client.keymap", { actions = { { name = "up", title = "Up" }, { name = "no" }, { name = "slow" }, { name = "null" } } })
print("ready") io.stdout:flush()
"""
FIND = 'local at for _, c in ipairs(rex.call("client.list", {}).clients) do if c.info.label == "desk" then at = c.client_id end end '
folder = tempfile.mkdtemp(prefix="askers-")


def lua(code, *more, **opts):
    return subprocess.run([*RUNNER, "do", *more, "-e", code], capture_output=True, text=True, timeout=60, **opts)


def ask(action, more=""):
    done = lua(FIND + 'local r, e = rex.call("client.perform", { client_id = at, action = "%s", args = { word = "hey" }%s }) return { r = r, e = e }' % (action, more))
    try:
        return json.loads(done.stdout)
    except ValueError:
        return {"e": done.stdout + done.stderr}


def start(code, *more, **opts):
    child = subprocess.Popen([*RUNNER, "do", *more, "-e", code], stdout=subprocess.PIPE, text=True, **opts)
    check("it starts", child.stdout.readline().strip() == "ready")
    return child


def until(test):
    end = time.monotonic() + 10
    while not test() and time.monotonic() < end:
        time.sleep(0.1)
    return test()


try:
    watch = start('''for _, n in ipairs{ "client_joined", "client_changed", "client_left" } do
      rex.on(n, function(_, ev) print(n .. " " .. tostring(ev.client and ev.client.info.label)) io.stdout:flush() end) end print("ready") io.stdout:flush()''', "--for", "60")
    script = start(ANSWERS, "--for", "60")
    got = ask("up")
    check("a script answers another", got.get("r", {}).get("result") == {"word": "HEY", "errs": "bad_request bad_request not_found"}, got)
    check("and says who did it", str(got.get("r", {}).get("performed_by")).startswith("client:lua-"), got)
    check("an error keeps its code", "refused: not now" in ask("no").get("e", ""))
    got = ask("null")
    check("null is a result", "r" in got and "e" not in got and got["r"].get("result") is None, got)
    check("an action it did not declare", "code=not_supported" in ask("other").get("e", "") or "not_supported" in ask("other").get("e", ""))
    began = time.monotonic()
    got = ask("slow", ", timeout_ms = 400")
    check("a request ends when nobody answers", "code=timeout" in got.get("e", "") and time.monotonic() - began < 5, got)
    check("and the next one gets its turn", "result" in ask("up").get("r", {}))
    listed = json.loads(lua(FIND + 'return rex.call("client.inspect", { client_id = at })').stdout)
    check("client.inspect lists what it declared", [a["name"] for a in listed["actions"]] == ["no", "null", "slow", "up"], listed)
    check("it is no app", json.loads(lua('return rex.json.array(rex.call("client.list", { kinds = { "app" } }).clients)').stdout) == [])
    for label, why in (("x" * 65, "64 bytes"), ("a\\nb", "control")):
        got = lua('local _, e = rex.call("client.set_label", { label = "%s" }) return e' % label).stdout
        check("a label with " + why, "bad_request" in got and why in got, got)
    check("a script that is gone", "code=not_found" in lua('local _, e = rex.call("client.perform", { client_id = "client:lua-000000000000", action = "x" }) return e').stdout)
    check("a script can declare that it answers nothing", lua('rex.on("client_perform_requested", function() end) local r, e = rex.call("client.keymap", { actions = {} }) print(type(r), e) rex.stop(0)').stdout.split()[:2] == ["table", "nil"])
    for text in (b"[]\n", b"{}\n"):
        with socket.socket(socket.AF_UNIX) as s:
            s.connect(next(os.path.join(scriptclient.folder(), r["client_id"].partition(":")[2] + ".sock") for r in scriptclient.records() if r["label"] == "desk"))
            s.sendall(text)
            s.settimeout(5)
            check("a request without an action is dropped", s.recv(100) == b"")
    check("and the script goes on", "result" in ask("up").get("r", {}))
    script.send_signal(signal.SIGKILL)
    script.wait()
    time.sleep(5.2)
    check("one that was killed is not listed", lua(FIND + "return at == nil").stdout.strip() == "true")
    watch.send_signal(signal.SIGTERM)
    said = watch.communicate(timeout=10)[0].split("\n")
    check("others hear it come, change and go", [s for s in said if s.endswith("desk")] and said.count("client_left nil") >= 1 and any(s.startswith("client_joined") for s in said), said)
    asked = script.stdout.read()
    check("it heard the request and how it ended", "asked up hey client: api" in asked and "done up performed" in asked and "done no refused" in asked and "done slow client_disconnected" in asked, asked)

    config = os.path.join(folder, "init.lua")
    with open(config, "w") as f:
        f.write('rex.bind("ctrl+1", function() print("oldest") return true end)\n'
                'rex.bind("ctrl+1", function() print("older") return true end)\n'
                'rex.bind("ctrl+1", function() print("newer") return false end)\n'
                'rex.bind("ctrl+1", function(_, ev) print("newest " .. ev.keybinding) end)\n'
                'local gone = function() print("gone") return true end\n'
                'rex.bind("ctrl+2", function() print("under") return true end)\nrex.bind("ctrl+2", gone)\nprint("removed " .. rex.unbind("ctrl+2", gone))\n'
                'rex.bind("ctrl+3", function() print("function") return true end)\nrex.action{ name = "act", title = "Act", run = function() print("action") end }\nrex.bind("ctrl+3", "act")\n'
                'rex.bind("ctrl+4", "act")\nrex.bind("ctrl+4", function() print("only me") end)\n'
                'rex.bind("ctrl+5", function() print("below") return true end)\nrex.bind("ctrl+5", function() error("broke") end)\n')
    env = {**os.environ, "DACTYL_LUA_CONFIG": config}
    press = lambda n: subprocess.run([*RUNNER, "do", "--key", "key-ctrl-%d" % n], capture_output=True, text=True, env=env)
    check("the older functions on a key are tried in turn", press(1).stdout.splitlines()[1:] == ["newest ctrl+1", "newer", "older"], press(1))
    check("a function taken off a key leaves the one before it", press(2).stdout.splitlines() == ["removed 1", "under"], press(2))
    check("an action takes the place of a function", press(3).stdout.splitlines()[1:] == ["action"], press(3))
    check("a function takes the place of an action", press(4).stdout.splitlines()[1:] == ["only me"], press(4))
    broke = press(5)
    check("one that fails ends the press", broke.returncode == 1 and "broke" in broke.stderr and "below" not in broke.stdout, broke)

    keys = start('''rex.on("keymap_changed", function(_, ev) print(#ev.hash .. " " .. type(ev.generation)) io.stdout:flush() rex.stop(0) end) print("ready") io.stdout:flush()''', "--for", "20", env=env)
    with open(config, "a") as f:
        f.write('rex.bind("ctrl+6", "act")\n')
    check("keymap_changed when the file binds another key", keys.communicate(timeout=30)[0].strip() == "64 number")

    with open(config, "w") as f:
        f.write('rex.set("resume.trust.claude", false)\nrex.set("resume.trust.top", { command = { "btop", rex.match.uuid }, detect = true })\n'
                'rex.set("resume.trust.near", { command = { "near", rex.match.under("~") }, detect = true })\nrex.set("resume.trust.asks", { command = { "asks" } })\n'
                'rex.set("resume.trust.bad\\27[2Jname", { command = { "a\\27b" }, detect = true })\n')
    text = subprocess.run([*RUNNER, "resume-rules"], capture_output=True, text=True, env=env).stdout
    check("trust settings as core's rules", '[[resume.rule]]\nmatch = ["claude", "*"]\naction = "never"\n\n# the * at the end fits any more words, or none\n[[resume.rule]]\nmatch = ["btop", "*"]\naction = "relaunch"' in text
          and text.count("[[resume.rule]]") == 2 and '# "near"' in text and '# "asks"' in text and "\x1b" not in text, text)
    told = subprocess.run([*RUNNER, "config", "check"], capture_output=True, text=True, env=env).stdout
    check("config check says they are not in use yet", "resume rules: 2, not in use" in told, told)

    for text, want in (("127.0.0.53%lo", "127.0.0.53"), ("[::1]", "::1"), ("*", "::"), ("[::ffff:10.0.0.1]", "10.0.0.1"), ("[fe80::1]%nothere", "fe80::1%nothere"),
                       ("[fe80::1]%" + socket.if_nameindex()[0][1], "fe80::1%%%d" % socket.if_nameindex()[0][0])):
        check("the address " + text, termlists.plain_address(text) == want, termlists.plain_address(text))
    for n in range(termlists.ENTRIES + 5):
        os.mkdir(os.path.join(folder, "d%d" % n))
    counts = [(len(r["entries"]), r["truncated"]) for r in (termlists.list_dir({}, {"path": folder, "limit": n}) for n in (0, 5000, 3, 0.5))]
    check("a folder's list has an end", counts == [(2000, True), (2000, True), (3, True), (1, True)], counts)
finally:
    shutil.rmtree(folder, ignore_errors=True)
finish("askers")
