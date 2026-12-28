"""what programs that install lua into a rex configuration ask the rex command, and actions run through it.
smoke.sh runs it on its throwaway core, with window-state.py as the window"""
import json
import os
import subprocess
import sys
import time

from harness import check, finish

HERE = os.path.dirname(os.path.realpath(__file__))
REX = os.path.join(HERE, "..", "..", "rex-cli", "rex")
APP = os.environ["HERDR_APP_HOME"]
CONFIG = os.path.join(os.environ["XDG_CONFIG_HOME"], "rex")
PLAIN = {k: v for k, v in os.environ.items() if k not in ("DACTYL_LUA_WINDOW", "DACTYL_LUA_HERDR_APP")}
NONE = {**PLAIN, "REX_HERDR_APP": "/nonexistent"}
WINDOW = {**PLAIN, "REX_HERDR_APP": os.path.join(HERE, "window-state.py")}


def rex(*argv, env=NONE, stdin=""):
    p = subprocess.run([sys.executable, REX, *argv], capture_output=True, text=True, timeout=60, env=env, input=stdin)
    return p.returncode, p.stdout, p.stderr


def js(*argv, **options):
    code, out, err = rex(*argv, **options)
    try:
        return json.loads(out) if code == 0 else {"failed": err}
    except ValueError:
        return {"unreadable": out}


def write(text):
    os.makedirs(CONFIG, exist_ok=True)
    with open(os.path.join(CONFIG, "init.lua"), "w") as f:
        f.write(text)


def calls():
    with open(os.path.join(APP, "calls.log")) as f:
        return [line for line in f.read().splitlines() if line.startswith("do ")]


# before anything is configured
code, out, _ = rex("version")
check("version has an api revision line", code == 0 and any(line.strip().startswith("api: revision 69") for line in out.splitlines()), out)
check("--version", rex("--version") == (0, out, ""))
got = js("version", "--json", "--autostart=false")
check("version --json", got.get("rex_version") and got.get("api_revision") == 69, got)
got = js("server", "status", "--json", "--autostart=false")
check("server status --json", got.get("rex_version") and got.get("api_revision") == 69 and got.get("instance_id") and got.get("address"), got)
got = js("keymap", "--json")
check("keymap --json with no window and no keys file", got == {"bindings": [], "modes": [], "problems": []}, got)
got = js("config", "check", "--json", "--autostart=false")
check("config check --json without a file", got.get("plugins") == [] and got.get("plugins_incomplete") is False and got.get("path"), got)
check("api describe of a known method", rex("api", "describe", "client.perform", "--json")[0] == 0)
code, _, err = rex("api", "describe", "layout.none", "--json", "--autostart=false")
check("api describe of an unknown method", code == 3 and 'API method "layout.none" not found' in err, err)
check("block types --json lists creators", isinstance(js("block", "types", "--json", "--autostart=false").get("creators"), list))

write('''require("tool")
rex.bind("alt+f", "ask")
rex.bind("ctrl+b>g", function() end)
''')
with open(os.path.join(CONFIG, "tool.lua"), "w") as f:
    f.write('''
rex.action{ name = "ask", title = "Ask", args = { question = "string" }, run = function(ctx, args)
  return { answer = args.question .. "!", origin = ctx.origin, client = ctx.client_id }
end }
rex.action{ name = "go", title = "Go", args = { tab = "string", fail = "boolean?" }, run = function(ctx, args)
  rex.client.queue("session.select", { session_id = ctx.session_id, window_id = args.tab })
  local before = rex.fs.read(os.getenv("HERDR_APP_HOME") .. "/calls.log") or ""
  if args.fail then error({ message = "gave up", code = "refused" }) end
  return not before:find(args.tab:sub(8), 1, true)
end }
rex.action{ name = "bad_queue", title = "Bad", run = function(ctx) rex.client.queue("session.select", { nope = 1 }) end }
rex.action{ name = "where", title = "Where", run = function() return { rex.fs.script_dir(), rex.fs.realpath("/usr/../usr"), rex.fs.home_dir() } end }
rex.bind("alt+shift+t", "ask")
''')
code, out, _ = rex("config", "check")
check("config check", code == 0 and "bindings: 3" in out, out)
check("config check PATH before the command's own flags", rex("--autostart=false", "config", "check", os.path.join(CONFIG, "init.lua"))[0] == 0)
check("config reload", rex("config", "reload")[0] == 0)
got = js("config", "reload", "--json", "--autostart=false")
check("config reload --json", got.get("diagnostics") == [] and got.get("generation", 0) >= 2, got)
bound = {">".join(b["keys"]): b for b in js("keymap", "--json").get("bindings", [])}
check("keymap has the file's keys and where each was bound", bound.get("alt+f", {}).get("action") == "ask"
      and bound["alt+shift+t"]["source"] == os.path.join(CONFIG, "tool.lua") + ":13" and "ctrl+b>g" in bound, bound)

got = js("api", "call", "--timeout", "1h", "client.action", "-", stdin='{"action": "ask", "args": {"question": "why"}}')
check("client.action gives the action's result", got == {"result": {"answer": "why!", "origin": "api"}}, got)
code, _, err = rex("api", "call", "client.action", '{"action": "none"}')
check("client.action of no action", code == 3 and "not_found" in err, err)
code, _, err = rex("api", "call", "client.action", '{"action": "ask", "args": {"nope": 1}}')
check("client.action with a wrong argument", code == 1 and "nope" in err, err)
code, _, err = rex("api", "call", "client.action", '{"action": "pane.split"}')
check("client.action refuses the window's actions", code == 3 and "client.perform" in err, err)
check("api call client.list", js("api", "call", "client.list") == {"clients": []})
code, out, err = rex("do", "where")
where = json.loads(out)
check("script_dir, realpath and home_dir", where[0] == CONFIG and where[1] == "/usr" and where[2] == os.path.expanduser("~"), err or out)
code, out, _ = rex("do", "-e", "return rex.fs.script_dir() == nil")
check("a script has no script_dir", out.strip() == "true", out)

# with a window
got = js("new", "cli", "--json", "--", "sleep", "600", env=WINDOW)
block, session = got["block_ids"][0], got["session_id"]
more = js("window", "new", "-s", "cli", "--json", "--", "sleep", "600", env=WINDOW)
tab = more["window_id"]
check("whoami --json names the session", js("whoami", "--json", env={**NONE, "REX_BLOCK": block}).get("session_id") == session)
rex("focus", block, env=WINDOW)
before = len(calls())
code, out, err = rex("do", "go", "tab=" + tab, "-s", "cli", env=WINDOW)
check("a queued action waits until run returns", code == 0 and calls()[before:] == [
    'do space.select {"id": "%s"}' % session[8:], 'do tab.select {"id": "%s"}' % tab[7:]], (out, err, calls()[before:]))
before = len(calls())
code, _, err = rex("do", "go", "tab=" + tab, "fail=true", "-s", "cli", env=WINDOW)
check("and is dropped when run fails", code == 1 and calls()[before:] == [], calls()[before:])
check("a raised table fails with its message", err.strip() == "Error: gave up", err)
code, _, err = rex("do", "bad_queue", env=WINDOW)
check("a queued action that is wrong fails the action", code == 1 and "bad_request" in err, err)
code, _, err = rex("do", "go", "tab=" + tab, "-s", "cli")
check("queue without a window raises", code == 1 and "no client" in err, err)
before = len(calls())
code, out, err = rex("do", "session.select", "session_id=" + session, "window_id=" + tab, "--json", env=WINDOW)
check("rex do session.select", code == 0 and calls()[before:][-1] == 'do tab.select {"id": "%s"}' % tab[7:], (err, calls()[before:]))
code, _, err = rex("do", "session.select", "nope=1", env=WINDOW)
check("rex do refuses an argument the action lacks", code == 2 and "nope" in err, err)
code, _, err = rex("do", "session.select", "session_id=session:none", env=WINDOW)
check("rex do with an unknown session", code == 3 and "session_not_found" in err, err)
got = js("api", "call", "client.list", env=WINDOW)
check("api call client.list with a window", [c["info"]["kind"] for c in got["clients"]] == ["app"] and got["clients"][0]["connection_state"] == "connected", got)
left = os.path.join(os.environ["XDG_STATE_HOME"], "left-running")
code, _, err = rex("do", "-e", 'rex.exec.start({ "sh", "-c", "sleep 1; echo one; echo two >&2; echo three; : > " .. rex.args.at }, { detach = true })',
                   "at=" + left)
check("the script does not wait for a detached command", code == 0 and not os.path.exists(left), err)
until = time.monotonic() + 10
while not os.path.exists(left) and time.monotonic() < until:
    time.sleep(0.1)
check("a detached command can still print once the script has ended", os.path.exists(left))
rex("kill", session, env=WINDOW)
os.unlink(os.path.join(CONFIG, "init.lua"))
os.unlink(os.path.join(CONFIG, "tool.lua"))
finish("the rex command, for installers")
