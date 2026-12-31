#!/usr/bin/env python3
"""dactyl plugin, with git repositories in a scratch folder as the sources. nothing here uses the network"""
import json
import os
import pty
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REX = os.path.join(HERE, "rex")
ROOT = os.path.realpath(tempfile.mkdtemp(prefix="dactyl-plugins-"))
REPOS = ROOT + "/repos"
CONFIG, DATA = ROOT + "/config", ROOT + "/data"
PLUGINS = DATA + "/dactyl/plugins"
ENV = {"PATH": os.environ["PATH"], "HOME": ROOT, "XDG_CONFIG_HOME": CONFIG, "XDG_DATA_HOME": DATA, "XDG_STATE_HOME": ROOT + "/state",
       "XDG_RUNTIME_DIR": ROOT + "/run", "DC_SESSION": "plugins", "DACTYL_PLUGIN_TEST_FILE_URLS": "1", "DACTYL_LUA_HERDR_APP": "false"}
os.mkdir(ROOT + "/run", 0o700)
sys.dont_write_bytecode = True
sys.path[:0] = [HERE]
os.environ.update(ENV)
import pluginmanager as pm  # noqa: E402
import pluginstore as store  # noqa: E402
import rexkeys  # noqa: E402

passed = failed = skipped = 0
LUA = any(shutil.which(n) for n in ("luajit", "lua5.1", "lua51", "lua"))


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL: %s %s" % (name, str(detail)[-900:]))


def loads(name, ok, detail=""):
    """a check that needs a plugin to load. ok is a function: with no lua it is not run"""
    global skipped
    if LUA:
        return check(name, ok(), detail)
    skipped += 1
    print("skip %s: no Lua on this computer" % name)


def git(where, *args):
    clean = {"PATH": ENV["PATH"], "HOME": ROOT, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"}
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=where, env=clean, check=True,
                          capture_output=True, text=True).stdout.strip()


def repo(name, files, links=()):
    """makes or changes a repository, and gives its new commit"""
    where = "%s/%s" % (REPOS, name)
    if not os.path.isdir(where):
        os.makedirs(where)
        git(where, "init", "-q", "-b", "main")
        git(where, "config", "uploadpack.allowAnySHA1InWant", "true")
    for path, text in files.items():
        os.makedirs(os.path.dirname("%s/%s" % (where, path)), exist_ok=True)
        with open("%s/%s" % (where, path), "w") as f:
            f.write(text)
    for path, target in links:
        os.symlink(target, "%s/%s" % (where, path))
    git(where, "add", "-A")
    git(where, "commit", "-q", "-m", "x")
    return git(where, "rev-parse", "HEAD")


def link(name):
    return "file://%s/%s" % (REPOS, name)


def plugin(*args, cwd=None, **more):
    p = subprocess.run([sys.executable, "-B", REX, "plugin", *args], env=dict(ENV, **more), capture_output=True, text=True, timeout=60,
                       stdin=subprocess.DEVNULL, cwd=cwd)
    return p.returncode, p.stdout, p.stderr


def data(*args, **more):
    code, out, err = plugin(*args, "--json", **more)
    try:
        return json.loads(out)
    except ValueError:
        return {"code": code, "text": out + err}


def listed(name):
    return next((p for p in data("list")["plugins"] if p["name"] == name), None)


def asked(answers, *args, **more):
    """the command on a terminal, with an answer typed at each of its questions"""
    answers = [answers] if isinstance(answers, str) else answers
    pid, fd = pty.fork()
    if pid == 0:
        os.execve(sys.executable, [sys.executable, "-B", REX, "plugin", *args], dict(ENV, **more))
    seen, sent, end = b"", 0, time.monotonic() + 40
    while time.monotonic() < end:
        if not select.select([fd], [], [], 0.2)[0]:
            continue
        try:
            got = os.read(fd, 65536)
        except OSError:
            break
        if not got:
            break
        seen += got
        if len(re.findall(rb"\[Y/n\] |\[y/N\] |\(empty for none\): ", seen)) > sent:
            os.write(fd, (answers[sent] if sent < len(answers) else "").encode() + b"\n")
            sent += 1
    os.close(fd)
    return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), seen.decode()


def files(folder):
    return sorted(os.path.relpath(os.path.join(b, n), folder) for b, _, names in os.walk(folder) for n in names)


# ---- links
def parsed(text):
    try:
        s = pm.parse(text)
        return s.name, s.url, s.ref, s.tree
    except pm.Stop as e:
        return str(e)


GH = "https://github.com/me/clock"
for text, want in (("me/clock", ("me/clock", GH, None, None)), (GH, ("me/clock", GH, None, None)), (GH + ".git", ("me/clock", GH, None, None)),
                   (GH + "/", ("me/clock", GH, None, None)), ("github.com/me/clock", ("me/clock", GH, None, None)),
                   ("me/clock@v1.2", ("me/clock", GH, "v1.2", None)), ("me/clock.rex@feature/x", ("me/clock.rex", GH + ".rex", "feature/x", None)),
                   (GH + "/tree/main/plugins/a", ("me/clock", GH, None, ["main", "plugins", "a"])),
                   ("https://gitlab.com/group/part/clock", ("part/clock", "https://gitlab.com/group/part/clock", None, None)),
                   ("https://git.example.com/clock", ("git.example.com/clock", "https://git.example.com/clock", None, None))):
    check("link " + text, parsed(text) == want, parsed(text))
for text in ("http://github.com/me/clock", "git@github.com:me/clock.git", "ssh://git@github.com/me/clock", "https://user:token@github.com/me/clock",
             "me", "me/..", "../me/clock", "me/clock@--upload-pack=x", "me/clock@a..b", "-x/clock", "me/clock?x=1", "me/clo ck", "ext::sh -c x",
             "me/clock/more", "https://github.com/me/clock/blob/main/init.lua", "me/clock@abcdef1", "me/.git", "https://-x/me/clock", "me/clock@"):
    check("refused: " + text, isinstance(parsed(text), str), parsed(text))
del os.environ["DACTYL_PLUGIN_TEST_FILE_URLS"]
check("a file link is refused outside these tests", isinstance(parsed("file:///tmp/me/clock"), str), parsed("file:///tmp/me/clock"))
os.environ["DACTYL_PLUGIN_TEST_FILE_URLS"] = "1"

# ---- a folder of this computer
near = repo("near/rex-lamp", {"lua/lamp.lua": "return { setup = function() end }\n"})
spot = REPOS + "/near/rex-lamp"
PLAIN = {"DACTYL_PLUGIN_TEST_FILE_URLS": ""}
with open(spot + "/lua/loose.lua", "w") as f:
    f.write("return {}\n")
code, out, err = plugin("add", spot, "--off", "--yes", **PLAIN)
check("a path is added", code == 0 and listed("local/rex-lamp") and listed("local/rex-lamp")["commit"] == near, out + err)
check("from where it is", "from: " + spot in out and listed("local/rex-lamp")["source"] == spot, out)
check("without what is not committed", files(PLUGINS + "/local/rex-lamp/lua") == ["lamp.lua"], files(PLUGINS + "/local/rex-lamp"))
check("not twice", "already installed" in plugin("add", spot, "--off", "--yes", **PLAIN)[2])
near = repo("near/rex-lamp", {"lua/lamp.lua": "return { setup = function() return 1 end }\n"})
code, out, err = plugin("update", "rex-lamp", "--yes", **PLAIN)
check("a newer commit there is an update", code == 0 and listed("local/rex-lamp")["commit"] == near, out + err)
check("and it is removed like the others", plugin("remove", "rex-lamp")[0] == 0 and not listed("local/rex-lamp"))
check("the repository itself stays", os.path.isfile(spot + "/lua/lamp.lua"))
for text, want in ((REPOS + "/near", "not a git repository"), (REPOS + "/none", "there is no folder"), ("file://" + spot, "use an https link")):
    code, out, err = plugin("add", text, "--yes", **PLAIN)
    check("refused: " + want, code and want in err and not data("list")["plugins"], out + err)

os.makedirs(REPOS + "/near/empty")
git(REPOS + "/near/empty", "init", "-q")
code, out, err = plugin("add", REPOS + "/near/empty", "--yes", **PLAIN)
check("refused: nothing committed", code and "the repository is empty" in err and not data("list")["plugins"], out + err)

for text, cwd, more in (("../rex-lamp", REPOS + "/near/empty", {}), ("./rex-lamp", REPOS + "/near", {}), (".", spot, {}), ("..", spot + "/lua", {}),
                        ("~/rex-lamp", None, {"HOME": REPOS + "/near"})):
    code, out, err = plugin("add", text, "--off", "--yes", cwd=cwd, **PLAIN, **more)
    found = listed("local/rex-lamp") or {}
    check("added as " + text, code == 0 and found.get("source") == spot and found.get("commit") == near, out + err)
    plugin("remove", "rex-lamp")

git(REPOS, "clone", "-q", "--bare", spot, REPOS + "/near/lamp.git")
code, out, err = plugin("add", REPOS + "/near/lamp.git", "--off", "--yes", **PLAIN)
check("a bare repository is added", code == 0 and (listed("local/lamp") or {}).get("commit") == near, out + err)
plugin("remove", "local/lamp")
git(spot, "worktree", "add", "-q", "-b", "side", REPOS + "/tree/lamp")
code, out, err = plugin("add", REPOS + "/tree/lamp", "--off", "--yes", **PLAIN)
check("and a worktree", code == 0 and (listed("local/lamp") or {}).get("commit") == near, out + err)
plugin("remove", "local/lamp")

os.makedirs(REPOS + "/near/lamp/.git")
code, out, err = plugin("add", REPOS + "/near/lamp", "--off", "--yes", **PLAIN)
check("a broken one does not become the one beside it", code and not data("list")["plugins"], out + err)
plugin("remove", "local/lamp")

repo("near/bulb-source", {"lua/rex-lamp.lua": "return {}\n"})
git(REPOS + "/near/empty", "config", "url.%s.insteadOf" % (REPOS + "/near/bulb-source"), spot)
code, out, err = plugin("add", spot, "--off", "--yes", cwd=REPOS + "/near/empty", **PLAIN)
check("the settings of the folder it runs in do not count", code == 0 and (listed("local/rex-lamp") or {}).get("commit") == near, out + err)

shutil.rmtree(PLUGINS + "/local/rex-lamp", ignore_errors=True)
code, out, err = plugin("enable", "rex-lamp", **PLAIN)
repo("local/rex-lamp", {"lua/lamp.lua": "return {}\n"})
other = plugin("add", link("local/rex-lamp"), "--off", "--yes")
check("another source of that name does not take its place", other[0] and "already installed from " + spot in other[2], other)
check("lost files: it names the path to add", "dactyl plugin add %s fetches" % spot in err, out + err)
code, out, err = plugin("add", spot, "--off", "--yes", **PLAIN)
check("which brings them back", code == 0 and os.path.isdir(PLUGINS + "/local/rex-lamp"), out + err)

os.rename(spot, spot + ".away")
last = repo("me/last", {"lua/last.lua": "return { setup = function() end }\n"})
plugin("add", link("me/last"), "--off", "--yes")
last = repo("me/last", {"lua/last.lua": "return { setup = function() return 1 end }\n"})
code, out, err = plugin("update", "--yes")
check("a folder that is gone does not hold back the others", code and "there is no folder" in err and listed("me/last")["commit"] == last, out + err)
plugin("remove", "me/last")
repo("me/a-dim", {"lua/dim.lua": "return { setup = function() end }\n"})
plugin("add", link("me/a-dim"), "--yes")
repo("me/b-last", {"lua/last.lua": "return { setup = function() end }\n"})
plugin("add", link("me/b-last"), "--off", "--yes")
repo("me/a-dim", {"lua/dim.lua": "error('dim bug')"})
last = repo("me/b-last", {"lua/last.lua": "return { setup = function() return 1 end }\n"})
code, out, err = plugin("update", "--yes")
loads("nor does one that no longer loads", lambda: code and "a-dim did not load" in err and listed("me/b-last")["commit"] == last, out + err)
plugin("remove", "me/a-dim")
plugin("remove", "me/b-last")
os.symlink(REPOS + "/near/bulb-source", spot)
code, out, err = plugin("update", "rex-lamp", "--yes", **PLAIN)
check("nor is another one taken through a link", code and "leads to" in err and listed("local/rex-lamp")["commit"] == near
      and listed("local/rex-lamp")["source"] == spot, out + err)
os.unlink(spot)
plugin("remove", "rex-lamp")
deep = repo("near/many", {"README.md": "x\n", "plugins/a/init.lua": 'rex.action{ name = "a" }\n', "b/x.lua": "", "c/y.lua": ""})
code, out, err = plugin("add", REPOS + "/near/many", "--yes", **PLAIN)
check("a plugin deeper down is named without a link", code and "plugins/a" in err and "/tree/" not in err, out + err)

# ---- add
CLOCK = '''local M = {}
function M.setup(opts)
  rex.action{ name = "clock", title = opts.title or "Clock", run = function() end }
  rex.bind("ctrl+shift+k", "clock")
  -- rex.action{ name = "commented", title = "Commented" }
end
return M
'''
README = "# rex-clock\n\n[![x](y)](z)\n\nShows the **time** in a [pane](x).\n"
first = repo("me/rex-clock", {"lua/clock.lua": CLOCK, "README.md": README, "Makefile": "all:\n\ttouch built\n"})
code, out, err = plugin("add", link("me/rex-clock"))
place = PLUGINS + "/me/rex-clock"
check("with nobody to ask it is added and off", code == 0 and "installed and off" in out and listed("me/rex-clock")["enabled"] is False, out + err)
for part in ("me/rex-clock, commit " + first[:12], "Shows the time in a pane.", "commands: clock", "keys: ctrl+shift+k", "Makefile", pm.RUNS):
    check("it says " + part[:30], part in out, out)
check("a command in a comment is not one", "Commented" not in out, out)
check("no build step was run", not os.path.exists(place + "/built"))
with open(store.lock_file()) as f:
    check("the lock file has the source and the commit", json.load(f)["plugins"]["me/rex-clock"] == {"source": link("me/rex-clock"), "commit": first})
check("adding it twice is refused", plugin("add", link("me/rex-clock"))[0] == 1)
check("init.lua is not made", not os.path.exists(CONFIG + "/dactyl/init.lua"))
code, out, err = plugin("enable", "rex-clock")
loads("enable names the source, the commit and what came with it",
      lambda: code == 0 and all(x in out for x in (link("me/rex-clock"), first[:12], "commands: Clock", "keys: ctrl+shift+k")), out + err)
loads("list says what is on", lambda: listed("me/rex-clock")["actions"] == [{"name": "clock", "title": "Clock"}], listed("me/rex-clock"))
code, out, err = plugin("options", "me/rex-clock", '{"title": "Zeit"}')
loads("options reach setup", lambda: code == 0 and listed("me/rex-clock")["actions"][0]["title"] == "Zeit", out + err)
check("options are printed", json.loads(plugin("options", "me/rex-clock")[1]) == {"title": "Zeit"})
check("options must be an object", plugin("options", "me/rex-clock", "[1]")[0] == 1)
check("disable", plugin("disable", "me/rex-clock")[0] == 0 and listed("me/rex-clock")["actions"] == [])
plugin("enable", "me/rex-clock")
info = data("info", "me/rex-clock")
loads("info", lambda: info["enabled"] and info["loads"] == "lua/clock.lua" and info["folder"] == place and info["build"] == ["Makefile"], info)

# ---- update
second = repo("me/rex-clock", {"lua/clock.lua": CLOCK.replace("Clock", "Watch")})
code, out, err = plugin("update", "me/rex-clock")
check("update shows both commits and changes nothing unasked",
      "%s -> %s" % (first[:12], second[:12]) in out and "not updated" in out and listed("me/rex-clock")["commit"] == first, out + err)
got = data("update", "me/rex-clock", "--check")
check("--check in json", got["updated"] is False and (got["old"], got["new"]) == (first, second), got)
third = repo("me/rex-clock", {"later": ""})
got = data("update", "me/rex-clock", "--yes", "--commit", second)
check("the commit that was shown is the one installed", got["updated"] and listed("me/rex-clock")["commit"] == second, got)
with open(place + "/lua/clock.lua") as f:
    check("the new files are there", "Watch" in f.read())
check("options stay", listed("me/rex-clock")["options"] == {"title": "Zeit"})
with open(place + "/lua/clock.lua", "a") as f:
    f.write("-- mine\n")
code, out, err = plugin("update", "me/rex-clock", "--yes")
check("an edited plugin is not updated", code == 1 and "changes of your own" in err, out + err)
git(place, "checkout", "-q", ".")
code, out, err = plugin("update", "--yes")
check("update with no name updates all", code == 0 and listed("me/rex-clock")["commit"] == third, out + err)
check("then there is nothing newer", "up to date" in plugin("update", "me/rex-clock")[1])
broken = repo("me/rex-clock", {"lua/clock.lua": "error('new bug')"})
got = data("update", "me/rex-clock", "--yes")
loads("an update that does not load is turned off", lambda: "new bug" in (got["error"] or "") and got["enabled"] is False, got)
entry = listed("me/rex-clock")
loads("and its row keeps the error", lambda: entry["enabled"] is False and "new bug" in (entry["error"] or ""), entry)

# ---- a new computer: the lock file is there and the clone is not
shutil.rmtree(PLUGINS)
check("missing files are said", "gone" in listed("me/rex-clock")["error"], listed("me/rex-clock"))
repo("me/rex-clock", {"lua/clock.lua": CLOCK})
code, out, err = plugin("add", link("me/rex-clock"), "--yes")
check("adding it again takes the commit of the lock file", listed("me/rex-clock")["commit"] == broken, out + err)

# ---- remove
code, out, err = plugin("remove", "me/rex-clock")
check("remove leaves no file behind", code == 0 and files(DATA) == [] and files(CONFIG) == [] and not os.path.exists(PLUGINS),
      (out + err, files(DATA), files(CONFIG)))
check("removing what is not there", plugin("remove", "me/rex-clock")[0] == 3)

# ---- asking
code, out = asked("", "add", link("me/rex-clock"))
loads("on a terminal it asks once, and enter adds it", lambda: code == 0 and out.count("[Y/n]") == 1 and listed("me/rex-clock")["enabled"], out)
plugin("remove", "me/rex-clock")
code, out = asked("n", "add", link("me/rex-clock"))
check("no adds nothing", code == 1 and data("list")["plugins"] == [] and not os.path.exists(PLUGINS), out)
code, out, err = plugin("add", link("me/rex-clock"), "--yes")
loads("--yes adds and turns on", lambda: code == 0 and "is on" in out, out + err)
plugin("remove", "me/rex-clock")
check("--off", data("add", link("me/rex-clock"), "--yes", "--off")["enabled"] is False)
plugin("remove", "me/rex-clock")

# ---- a build step
LAMP = 'rex.action{ name = "lamp", title = "Lamp", run = function() end }'
repo("me/built", {"init.lua": LAMP, "Makefile": "all:\n\tmkdir -p bin\n\techo one > bin/lamp\n\techo more >> notes.txt\n", "notes.txt": "x\n"})
built, lamp = PLUGINS + "/me/built", PLUGINS + "/me/built/bin/lamp"
code, out = asked(["", "", ""], "add", link("me/built"))
check("no command, nothing is built", code == 0 and not os.path.exists(lamp) and "run it?" not in out and "build" not in store.locked()["me/built"], out)
plugin("remove", "me/built")
code, out = asked(["", "make", ""], "add", link("me/built"))
check("the command is shown and enter does not run it", code == 0 and "build step: make" in out and "[y/N]" in out and not os.path.exists(lamp), out)
check("and it is not kept", "build" not in store.locked()["me/built"])
plugin("remove", "me/built")
code, out = asked(["", "exit 3", "y"], "add", link("me/built"))
check("a build that fails adds nothing", code == 1 and "ended with code 3" in out and data("list")["plugins"] == [] and not os.path.exists(PLUGINS), out)
code, out = asked(["", "make\x1b[2J", "y"], "add", link("me/built"))
check("a command with control characters is refused", code == 1 and "plain text" in out, out)
code, out = asked(["", "make", "y"], "add", link("me/built"))
check("yes runs it in the plugin's folder", code == 0 and os.path.isfile(lamp) and store.locked()["me/built"].get("build") == "make", out)
repo("me/built", {"init.lua": LAMP + "\n"})
before = store.locked()["me/built"]["commit"]
code, out, err = plugin("update", "me/built", "--yes")
check("--yes does not run a build", code == 1 and "`make`" in err and store.locked()["me/built"]["commit"] == before and os.path.isfile(lamp), out + err)
code, out = asked(["y", "n"], "update", "me/built")
check("an update asks before it builds again", code == 1 and "build step: make" in out and store.locked()["me/built"]["commit"] == before and os.path.isfile(lamp), out)
code, out = asked(["y", "y"], "update", "me/built")
check("what the build made is no change of the person's", code == 0 and store.locked()["me/built"]["commit"] != before and os.path.isfile(lamp)
      and store.locked()["me/built"]["build"] == "make", out)
shutil.rmtree(built)
code, out, err = plugin("add", link("me/built"), "--yes")
check("one whose files are gone keeps its command", code == 0 and "not built" in out and not os.path.exists(lamp) and store.locked()["me/built"].get("build") == "make", out + err)
with open(built + "/init.lua", "a") as f:
    f.write("-- mine\n")
repo("me/built", {"init.lua": LAMP + "\n\n"})
check("a change of their own still stops it", "changes of your own" in plugin("update", "me/built")[2])
plugin("remove", "me/built")

# ---- branches, tags, folders
one = repo("me/many", {"plugins/a/init.lua": 'rex.action{ name = "a", title = "A", run = function() end }', "plugins/b/lua/b.lua": "return {}"})
git(REPOS + "/me/many", "tag", "v1")
git(REPOS + "/me/many", "branch", "feature/x")
two = repo("me/many", {"more": ""})
code, out, err = plugin("add", link("me/many"))
check("a repository with plugins in folders says which link to use", code == 1 and link("me/many") + "/tree/" in err and "plugins/a" in err, err)
got = data("add", link("me/many") + "/tree/feature/x/plugins/a", "--yes")
loads("a plugin in a folder is turned on", lambda: got.get("enabled"), got)
check("a link to a folder, on a branch with a slash", "plugin" in got and
      (got["plugin"]["ref"], got["plugin"]["path"], got["plugin"]["commit"]) == ("feature/x", "plugins/a", one), got)
check("it is named after the folder", got["plugin"]["name"] == "me/many/plugins/a", got)
got = data("add", link("me/many") + "/tree/v1/plugins/b", "--yes")
loads("and so is a second one of the same repository", lambda: got.get("enabled"), got)
check("two plugins of one repository", len(data("list")["plugins"]) == 2, got)
check("a tag stays where it is", "up to date" in plugin("update", "me/many/plugins/b")[1])
check("a folder that is not there", "no folder" in plugin("add", link("me/many") + "/tree/main/none", "--yes")[2])
check("a branch that is not there", "no branch or tag" in plugin("add", link("me/many") + "@none", "--yes")[2])
plugin("remove", "me/many/plugins/a")
plugin("remove", "me/many/plugins/b")
check("both are gone", not os.path.exists(PLUGINS) and files(CONFIG) == [], files(DATA))
got = data("add", link("me/many") + "/tree/main/plugins/a", "--commit", one, "--yes")
check("--commit installs that one and follows the branch",
      got["plugin"]["commit"] == one and data("update", "me/many/plugins/a", "--check")["new"] == two, got)
plugin("remove", "me/many/plugins/a")

# ---- what is refused, and what never stops the rest
repo("me/escape", {"init.lua": ""}, [("out", "../../../../etc/passwd")])
code, out, err = plugin("add", link("me/escape"), "--yes")
check("a link out of the repository", code == 1 and "outside the repository" in err and not os.path.exists(PLUGINS), err)
repo("me/huge", {"init.lua": "", **{"f/%d" % n: "text" for n in range(30)}})
small = ("import runpy, sys; sys.path.insert(0, %r); import pluginmanager as p; p.MAX_FILES, p.MAX_BYTES = %s\n"
         "sys.argv[:] = ['rex', 'plugin', 'add', %r, '--yes']; runpy.run_path(%r, run_name='__main__')")
for limits, said in (("5, 1 << 20", "files"), ("5000, 10", "larger")):
    p = subprocess.run([sys.executable, "-B", "-c", small % (HERE, limits, link("me/huge"), REX)], env=ENV, capture_output=True, text=True, timeout=60)
    check("too many " + said, p.returncode == 1 and said in p.stderr and not os.path.exists(PLUGINS), p.stderr + p.stdout)
repo("me/program", {"main.go": "", "go.mod": ""})
check("a repository with no lua", "no plugin found in me/program. if it has its own installer, follow its readme" in plugin("add", link("me/program"), "--yes")[2])
check("a repository that is not there", plugin("add", link("me/nothing"), "--yes")[0] == 1)
repo("me/hooked", {"init.lua": "", ".gitattributes": "* filter=evil\n",
                   ".gitmodules": '[submodule "x"]\n\tpath = x\n\turl = file://%s/me/many\n' % REPOS})
os.makedirs(ROOT + "/hooks")
with open(ROOT + "/hooks/post-checkout", "w") as f:
    f.write("#!/bin/sh\ntouch %s/hook-ran\n" % ROOT)
os.chmod(ROOT + "/hooks/post-checkout", 0o755)
with open(ROOT + "/.gitconfig", "w") as f:
    f.write('[core]\n\thooksPath = %s/hooks\n[filter "evil"]\n\tsmudge = touch %s/filter-ran\n' % (ROOT, ROOT))
code, out, err = plugin("add", link("me/hooked"), "--yes")
check("no hook, filter or submodule of the user's git runs", code == (0 if LUA else 1) and not any(
    os.path.exists(p) for p in (ROOT + "/hook-ran", ROOT + "/filter-ran", PLUGINS + "/me/hooked/x")), out + err)

repo("me/good", {"init.lua": 'rex.action{ name = "good", title = "Good", run = function() end }'})
plugin("add", link("me/good"), "--yes")
for what, text in (("error", "error('boom')"), ("exit", "os.exit(1)"), ("loop", "while true do end")):
    repo("me/bad-" + what, {"init.lua": text})
    code, out, err = plugin("add", link("me/bad-" + what), "--yes")
    bad, good = listed("me/bad-" + what), listed("me/good")
    loads("a plugin that does not load is off, with the reason: " + what, lambda: code == 1 and bad["enabled"] is False and bad["error"], (out + err, bad))
    loads("and the others stay on: " + what, lambda: good["enabled"] and good["actions"], good)
with open(PLUGINS + "/me/good/init.lua", "w") as f:
    f.write("error('later')")
bad = listed("me/good")
loads("one that stops loading later has the reason in its row", lambda: "later" in (bad["error"] or ""), bad)
with open(store.settings_file(), "w") as f:
    f.write("{ broken")
code, out, err = plugin("enable", "me/good")
with open(store.settings_file()) as f:
    check("a plugins.json that is not json is reported and kept", code == 1 and "not valid json" in err and f.read() == "{ broken", out + err)
shutil.rmtree(DATA)
shutil.rmtree(CONFIG)

# ---- with no lua: a PATH that has git and nothing else
bare = ROOT + "/bare"
os.mkdir(bare)
os.symlink(shutil.which("git"), bare + "/git")
NO_LUA = {"PATH": bare}
SAID = "Plugins need LuaJIT or Lua 5.1, and neither is installed"
repo("me/late", {"init.lua": 'rex.action{ name = "late", title = "Late", run = function() end }'})
code, out, err = plugin("check", link("me/late"), **NO_LUA)
check("no lua: check says so", SAID in out, out + err)
check("no lua: json has it too", data("check", link("me/late"), **NO_LUA)["needs"] == SAID)
code, out = asked("", "add", link("me/late"), **NO_LUA)
check("no lua: it says so before it asks, and adds it switched off",
      code == 0 and 0 <= out.find(SAID) < out.find("add it, switched off? [Y/n]") and "installed and off" in out, out)
row = data("list", **NO_LUA)["plugins"][0]
check("no lua: its row says the same", (row["enabled"], row["error"]) == (False, SAID), row)
code, out, err = plugin("enable", "me/late", **NO_LUA)
check("no lua: enable fails and names no internals", code == 1 and SAID in err and "dactyl-lua" not in out + err and "init.lua" not in out + err, out + err)
loads("the reason goes once there is a lua", lambda: listed("me/late")["error"] is None and plugin("enable", "me/late")[0] == 0 and listed("me/late")["enabled"])
if not LUA:
    with open(store.settings_file(), "w") as f:
        json.dump({"me/late": {"enabled": True}}, f)
newer = repo("me/late", {"more": ""})
code, out, err = plugin("update", "me/late", "--yes", **NO_LUA)
row = data("list", **NO_LUA)["plugins"][0]
check("no lua: one that is on is updated and stays on", code == 0 and (row["enabled"], row["commit"], row["error"]) == (True, newer, SAID), (out + err, row))
check("no lua: options are kept", plugin("options", "me/late", '{"a": 1}', **NO_LUA)[0] == 0 and data("list", **NO_LUA)["plugins"][0]["options"] == {"a": 1})
plugin("remove", "me/late", **NO_LUA)
code, out, err = plugin("add", link("me/late"), "--yes", **NO_LUA)
check("no lua: --yes adds it off and exits 1", code == 1 and SAID in err and data("list", **NO_LUA)["plugins"][0]["enabled"] is False, out + err)
plugin("remove", "me/late", **NO_LUA)

# ---- the reader of its lua
repo("me/picker", {"README.md": "x", "init.lua": '''
rex.action{ name = "pick", title = "Pick one", run = function() rex.ui.no_such{} rex.exec{ "no-such-program" } end }
rex.action{ name = "float", title = "Float", run = function() rex.client.queue("pane.no_such") rex.exec{ "sh", "-c", "true" } end }
rex.block_type{ name = "me.trees", title = "Trees", draw = function() rex.no_such_draw() end }
rex.action{ name = "plain", title = "Plain", run = function() rex.exec{ "osascript", "-e", "beep" } end }
'''})
code, out, err = plugin("check", link("me/picker"))
check("check names a missing call and what it affects", code == 1 and "uses rex.ui.no_such, which dactyl does not have. affects: pick\n" in out, out + err)
check("and a missing action of the window", "uses the pane.no_such action, which dactyl does not have. affects: float\n" in out, out)
check("and what a block of it uses", "uses rex.no_such_draw, which dactyl does not have. affects: me.trees\n" in out, out)
check("check lists what works in part", out.find("which dactyl does not have") < out.find("works in part: ") and "rex.block_type" in out.split("works in part: ")[1], out)
check("check names a program that is not installed, and the readme",
      re.search(r"not installed: .*no-such-program.*\. see %s#readme" % re.escape(link("me/picker")), out) is not None, out)
check("check says when it is for macos", sys.platform == "darwin" or "macos only: osascript" in out, out)
check("check leaves nothing behind", files(DATA) == [], files(DATA))
code, out, err = plugin("check", REPOS + "/me/picker")
check("check takes a folder", code == 1 and "commands: Pick one, Float, Plain" in out, out + err)
repo("me/asker", {"init.lua": 'rex.action{ name = "ask", title = "Ask", run = function() return rex.ui.pick{ title = "x", items = {} } end }'})
code, out, err = plugin("check", REPOS + "/me/asker")
check("check passes when nothing is missing", code == 0 and "does not have" not in out, out + err)

# ---- a rex setup
REX_DATA, REX_CONFIG = DATA + "/rex", CONFIG + "/rex"
os.makedirs(REX_DATA + "/plugins/me")
os.makedirs(REX_DATA + "/lazy/rex-clock")
git(REX_DATA, "clone", "-q", REPOS + "/me/many", REX_DATA + "/plugins/me/many")
git(REX_DATA + "/plugins/me/many", "remote", "set-url", "origin", "git@github.com:me/many.git")
os.makedirs(REX_CONFIG)
with open(REX_CONFIG + "/init.lua", "w") as f:
    f.write('require("tool")\n')
with open(REX_CONFIG + "/tool.lua", "w") as f:
    f.write('rex.action{ name = "tool", title = "Tool", run = function() end }\n')


def times():
    return {p: os.stat(REX_CONFIG + "/" + p).st_mtime_ns for p in os.listdir(REX_CONFIG)}


before = times()
got = {p["name"]: p for p in data("list")["from_rex"]}
amber = got.get("me/many") or {}
check("a plugin of amber has its link and commit", (amber.get("source"), amber.get("commit"), amber.get("manager")) == ("https://github.com/me/many", two, "Amber"), got)
check("one with no link", got["rex-clock"]["source"] is None and got["rex-clock"]["manager"] == "lazy.rex", got)
loads("a tool that wrote its own lua into rex's folder", lambda: got.get("tool", {}).get("loaded") is True, got)
plugin("add", link("me/good"), "--yes")
out = subprocess.run([os.path.join(HERE, "..", "rex-lua", "dactyl-lua"), "actions", "--json"], env=ENV, capture_output=True, text=True).stdout
loads("adding a plugin keeps the rex setup", lambda: {a["name"] for a in json.loads(out)} == {"tool", "good"}, out)
check("and writes nothing to it, and makes no init.lua", before == times() and not os.path.exists(CONFIG + "/dactyl/init.lua"))

listing = data("list")

listed_keys = rexkeys.sync(ROOT + "/no-window", {"actions": [{"name": "good", "title": "Good"}], "bindings": [{"key": "ctrl+shift+g", "action": "good", "managed": "me/good"}]}, None)
check("the window's list of keys says which plugin asked", [(k["keys"], k["managed"]) for k in listed_keys] == [("ctrl-shift-g", "me/good")], listed_keys)

# ---- the ones tried in dactyl
with open(os.path.join(HERE, "..", "acceptance", "plugins.json")) as f:
    accepted = {p["repo"]: p for p in json.load(f)["plugins"]}
day, ran = pm.tried()
check("the list says when it was tried", re.fullmatch(r"\d{4}-\d\d-\d\d", day), day)
check("each plugin is at the commit the acceptance run has", ran and all(t["commit"] == accepted[t["name"]]["commit"] for t in ran), ran)
check("and has a licence", all(accepted[t["name"]]["licence"] != "none given" for t in ran))
check("list has the ones that can be added for the settings page", listing["tried"] == [t for t in ran if not t["own_setup"]] and listing["tried_on"] == day, listing["tried"])
check("each of those says what it does in a short line", all(t["about"] and len(t["about"]) < 60 for t in listing["tried"]), listing["tried"])
for t in ran:
    source = pm.parse(t["source"])
    check(t["name"] + " has a link that add takes", source.name == t["name"] and source.url == "https://github.com/" + t["name"], t["source"])
code, out, err = plugin("list", "--tried")
check("list --tried names each with the command that adds it", code == 0 and all(t["name"] in out for t in ran) and
      all(("--commit " + t["commit"] in out) != t["own_setup"] for t in ran), out + err)
check("list --tried --json", data("list", "--tried") == {"tried_on": day, "plugins": ran})
keep = pm.TRIED
pm.TRIED = ROOT + "/tried.json"
with open(pm.TRIED, "w") as f:
    json.dump({"tried_on": day, "plugins": [{"name": "me/many", "source": "https://github.com/me/many", "commit": two, "programs": ["no-such-a or no-such-b", "no-such-c or sh"]}]}, f)
seen = pm.facts(REPOS + "/me/many", pm.Source("me/many", "https://github.com/me/many", commit=two))
check("a tried commit brings the programs it needs", seen["programs"] == [{"name": "no-such-a or no-such-b", "installed": False, "unnamed": True},
                                                                   {"name": "no-such-c or sh", "installed": True, "unnamed": True}] and seen["tried"] == two, seen)
check("and the text names only what is in its source", not any(l.startswith("programs named") for l in pm.lines(seen)) and any(l.startswith("not installed: no-such-a") for l in pm.lines(seen)), pm.lines(seen))
later = pm.facts(REPOS + "/me/many", pm.Source("me/many", "https://github.com/me/many", commit=one))
check("another commit of it knows the tried one", later["tried"] == two and later["programs"] == [], later)
check("a repository of that name elsewhere is not it", pm.facts(REPOS + "/me/many", pm.Source("me/many", "https://example.com/me/many", commit=two))["tried"] is None)
pm.save("me/many/plugins/a", lock={"source": "x", "commit": two})
check("one that is installed leaves the list", pm.listing()["tried"] == [])
pm.save("me/many/plugins/a", lock=False)
pm.TRIED = keep

shutil.rmtree(ROOT)
print("plugin manager passed: %d, failed: %d%s" % (passed, failed, ", skipped: %d, there is no lua" % skipped if skipped else ""))
sys.exit(1 if failed else 0)
