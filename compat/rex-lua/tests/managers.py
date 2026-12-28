"""plugins loaded the way rex's plugin managers and dactyl's own do it. the fixtures are written here, in the shape those use"""
import json
import os
import shutil
import sys
import tempfile

from harness import check, finish, run

HERE = os.path.dirname(os.path.realpath(__file__))
RUNNER = os.path.join(HERE, "..", "dactyl-lua")
home = os.path.realpath(tempfile.mkdtemp(prefix="dactyl-managers-"))
for name in [n for n in os.environ if n.startswith(("DACTYL_LUA_", "REX_", "XDG_", "DC_"))]:
    del os.environ[name]
os.environ.update(HOME=home, XDG_CONFIG_HOME=home + "/config", XDG_DATA_HOME=home + "/data", XDG_STATE_HOME=home + "/state",
                  XDG_RUNTIME_DIR=home + "/run", DACTYL_LUA_HERDR_APP="false")
os.mkdir(home + "/run", 0o700)
sys.path.insert(0, os.path.join(HERE, ".."))
import plugins  # noqa: E402

BLOCK_LUA = 'rex.block_type{ name = "%s", title = "%s", draw = function() return rex.tui.text(%s) end }\n'


def put(path, text):
    path = os.path.join(home, path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    return path


def fresh(config, at="config/rex/init.lua"):
    for part in ("config", "data"):
        shutil.rmtree(os.path.join(home, part), ignore_errors=True)
    return put(at, config)


def load(path):
    found = plugins.report(path)
    return found, [i["text"] for i in found["issues"]], {a["name"]: a for a in found["actions"]}, {b["flavor"]: b for b in found["block_types"]}


# ---- amber's steps: dofile of the manager, a searcher at 2, package.path only during setup, rex.plugin for blocks
config = fresh('''
local data = os.getenv("XDG_DATA_HOME") .. "/rex/plugins"
dofile(data .. "/me/manager/manager.lua").setup{ "me/clock.rex", { "me/plain", opts = { word = "hi" } } }
''')
put("data/rex/plugins/me/manager/manager.lua", '''
local here = debug.getinfo(1, "S").source:match("^@(.*)/[^/]*$")
local util = assert(loadfile(here .. "/util.lua"))()
local roots = {}
table.insert(package.loaders, 2, function(name)
  for _, root in ipairs(roots) do
    local path = util.exists(root .. "/" .. name:gsub("%.", "/") .. ".lua")
    if path then return assert(loadfile(path)) end
  end
  return "\\n\\tnot a plugin"
end)
local M, rows = {}, {}
function M.setup(list)
  local action = rex.action
  for _, spec in ipairs(list) do
    if type(spec) == "string" then spec = { spec } end
    local dir = here:gsub("/me/manager$", "/") .. spec[1]
    local root = util.exists(dir .. "/rex/lua/x") and dir .. "/rex/lua" or dir .. "/lua"
    local main = spec[1]:match("([^/]+)$"):gsub("%.rex$", "")
    local before = package.path
    package.path = before .. ";" .. root .. "/?.lua;" .. root .. "/?/init.lua"
    rex.action = function(def) rows[#rows + 1] = def.name return action(def) end
    local module = require(main)
    if type(module) == "table" and module.setup then module.setup(spec.opts or {}, { dir = dir, name = main }) end
    rex.action, package.path = action, before
  end
  action{ name = "manager_rows", title = table.concat(rows, " "), run = function() end }
end
return M
''')
put("data/rex/plugins/me/manager/util.lua", '''return { exists = function(path) local f = io.open(path, "r") if f then f:close() return path end end }''')
put("data/rex/plugins/me/clock.rex/lua/clock.lua", '''
return { setup = function() rex.plugin{ name = "clock", module = "clock_block", settings = { zone = "utc" } } end }
''')
put("data/rex/plugins/me/clock.rex/lua/clock_block.lua", '''
local face = require("clock_face")
''' + BLOCK_LUA % ("me.clock", "Clock", "face") + '''
rex.action{ name = "clock_zone", title = rex.settings.zone, run = function() end }
''')
put("data/rex/plugins/me/clock.rex/lua/clock_face.lua", 'return "tick"')
put("data/rex/plugins/me/plain/lua/plain.lua", '''
return { setup = function(opts, ctx) rex.action{ name = "plain", title = opts.word .. " " .. ctx.name, run = function() return "ran" end } end }
''')
found, issues, actions, blocks = load(config)
check("amber: loads without an issue", issues == [], issues)
check("amber: setup gets its options", actions.get("plain", {}).get("title") == "hi plain", actions)
check("amber: a wrapped rex.action still counts", actions.get("manager_rows", {}).get("title") == "plain", actions)
check("amber: a block module is found on the package.path of its rex.plugin", blocks.get("me.clock", {}).get("plugin") == "clock", blocks)
check("amber: the module sees rex.settings", actions.get("clock_zone", {}).get("title") == "utc", actions)
check("amber: plugin files are watched", any(f.endswith("clock_face.lua") for f in found["files"]), found["files"])

# ---- lazy.rex's steps: a shell bootstrap, the config folder from package.path, specs listed with find, roots kept
config = fresh('''
local data = os.getenv("XDG_DATA_HOME") .. "/rex/lazy"
if not io.open(data .. "/manager/lua/manager.lua", "r") then
  assert(rex.exec({ "sh", "-c", 'mkdir -p "$1/manager/lua" && cp "$2" "$1/manager/lua/manager.lua"', "sh", data, os.getenv("HOME") .. "/seed.lua" }).ok)
end
package.path = package.path .. ";" .. data .. "/manager/lua/?.lua"
require("manager").setup("specs")
''')
put("seed.lua", '''
local M = {}
function M.setup(import)
  local config = package.path:match("^(.-)%?%.lua;")
  local dir = config .. import
  assert(io.open(dir, "r")):close()
  local got = rex.exec({ "find", "-L", dir, "-maxdepth", "2", "-type", "f", "-name", "*.lua", "-print0" })
  local names = {}
  for path in got.stdout:gmatch("([^%z]+)") do names[#names + 1] = path:match("([^/]+)%.lua$") end
  table.sort(names)
  for _, name in ipairs(names) do
    local spec = require(import .. "." .. name)
    package.path = package.path .. ";" .. os.getenv("XDG_DATA_HOME") .. "/rex/lazy/" .. spec[1]:match("[^/]+$") .. "/lua/?/init.lua"
    require(spec.main).setup(spec.opts)
  end
end
return M
''')
put("config/rex/specs/a.lua", 'return { "me/rex-notes", main = "notes", opts = { title = "First" } }')
put("config/rex/specs/b.lua", 'return { "me/other.rex", main = "other", opts = { title = "Second" } }')
for name, repo in (("notes", "rex-notes"), ("other", "other.rex")):
    put("data/rex/lazy/%s/lua/%s/init.lua" % (repo, name),
        'return { setup = function(o) rex.action{ name = "%s", title = o.title, run = function() end } end }' % name)
found, issues, actions, blocks = load(config)
check("lazy.rex: loads without an issue", issues == [], issues)
check("lazy.rex: every spec file is read", [actions.get(n, {}).get("title") for n in ("notes", "other")] == ["First", "Second"], actions)
check("lazy.rex: spec files are watched", any(f.endswith("specs/b.lua") for f in found["files"]), found["files"])

# ---- clutch.rex's steps: a loader at 3, the config file found from the stack, register, plugin/*.lua
config = fresh('''
package.path = package.path .. ";" .. os.getenv("XDG_DATA_HOME") .. "/rex/clutch/manager/lua/?/init.lua"
require("manager").setup()
''')
put("data/rex/clutch/manager/lua/manager/init.lua", '''
local M = {}
function M.setup()
  local outermost
  for level = 2, 50 do
    local info = debug.getinfo(level, "S")
    if not info then break end
    local file = info.source:gsub("^@", "")
    if file:sub(1, 1) == "/" and file:find("%.lua$") then outermost = file end
  end
  local root = os.getenv("XDG_DATA_HOME") .. "/rex/clutch/tool"
  table.insert(package.loaders, 3, function(name)
    return name == "tool" and assert(loadfile(root .. "/rex/lua/tool.lua")) or "\\n\\tnot a plugin"
  end)
  local ok, modes = pcall(rex.modes)
  dofile(root .. "/plugin/extra.lua")
  require("tool").register{ title = outermost }
end
return M
''')
put("data/rex/clutch/tool/rex/lua/tool.lua", 'return { register = function(o) rex.action{ name = "tool", title = o.title, run = function() end } end }')
put("data/rex/clutch/tool/plugin/extra.lua", 'rex.bind("ctrl+t", "tool")')
found, issues, actions, blocks = load(config)
check("clutch.rex: loads without an issue", issues == [], issues)
check("clutch.rex: the outermost file is the configuration file", actions.get("tool", {}).get("title") == config, actions)
check("clutch.rex: plugin files are run", any(b.get("action") == "tool" for b in found["bindings"]), found["bindings"])
put("config/rex/init.lua", "\nerror('oops')")
check("an error names init.lua and its line, without folders", load(config)[1] == ["init.lua:2: oops"], load(config)[1])


# ---- dactyl's own
def install(plugs, config=None, at="config/dactyl/init.lua"):
    """plugs: name -> (files, settings)"""
    path = fresh(config or "", at)
    if config is None:
        os.unlink(path)
    lock = {}
    for name, (files, wish) in plugs.items():
        for file, text in files.items():
            put("data/dactyl/plugins/%s/%s" % (name, file), text)
        lock[name] = {"source": "https://example.com/" + name, "commit": "c" * 40}
    put("config/dactyl/plugins.lock.json", json.dumps({"version": 1, "plugins": lock}))
    put("config/dactyl/plugins.json", json.dumps({n: dict({"enabled": True}, **wish) for n, (_, wish) in plugs.items()}))
    put("data/dactyl/plugins/init.lua", "")
    return path if config is not None else os.path.join(home, "data/dactyl/plugins/init.lua")


def action(name, title="'x'"):
    return 'rex.action{ name = "%s", title = %s, run = function() return "%s ran" end }\n' % (name, title, name)


setup = "return { setup = function(o, ctx) %s end }"
found, issues, actions, blocks = load(install({
    "me/one.rex": ({"lua/one.lua": "local u = require('util')\n" + setup % action("one", "o.word .. u .. ctx.commit:sub(1, 1)"),
                    "lua/util.lua": "return 1"}, {"options": {"word": "w"}}),
    "me/rex-two": ({"rex/lua/two/init.lua": "local u = require('util')\n" + setup % (action("two", "'two' .. u") + "rex.bind('ctrl+t', 'two')"),
                    "rex/lua/util.lua": "return 2", "lua/nvim.lua": "error('for neovim')"}, {}),
    "me/three": ({"init.lua": "local part = require('three.lib.part')\n" + action("three", "part"), "lib/part.lua": "return 'part'"}, {}),
    "me/rex-four": ({"four.lua": "return { register = function() %s end }" % action("four")}, {}),
    "me/five": ({"rex/thing.lua": setup % action("five")}, {}),
    "me/six": ({"lua/six.lua": "return { setup = function() rex.plugin{ name = 'six', module = 'six_block', settings = { a = 'six' } } end }",
                "lua/six_block.lua": BLOCK_LUA % ("me.six", "Six", "rex.settings.a")}, {}),
    "me/off": ({"init.lua": action("off")}, {"enabled": False}),
}, "rex.bind('ctrl+t', 'own')\n" + action("own")))
check("own: loads without an issue", issues == [], issues)
check("own: options and commit reach setup", actions.get("one", {}).get("title") == "w1c", actions)
check("own: two plugins each keep a module called util", actions.get("two", {}).get("title") == "two2", actions)
check("own: an init.lua may require its own folder by name", actions.get("three", {}).get("title") == "part", actions)
check("own: one file at the top, and register", "four" in actions, actions)
check("own: one file in rex/", "five" in actions, actions)
check("own: a block module, marked with its plugin", blocks.get("me.six", {}).get("managed") == "me/six", blocks)
check("own: a plugin that is off is not loaded", "off" not in actions, actions)
check("own: an action is marked with its plugin", actions.get("four", {}).get("managed") == "me/rex-four" and "managed" not in actions["own"], actions)
check("own: the user's key wins", [b["action"] for b in found["bindings"] if b["key"] == "ctrl+t"] == ["own"], found["bindings"])

good = {"init.lua": action("good")}
for what, text in (("an error", "error('boom')"), ("a syntax error", "return {"), ("os.exit", "os.exit(3)"),
                   ("no end", "while true do end"), ("a wrong rex.action", "rex.action{}"), ("a missing module", "require('gone')")):
    path = install({"me/bad": ({"init.lua": text}, {}), "me/good": (good, {})}, action("own"))
    found, issues, actions, blocks = load(path)
    check("own: %s in one plugin leaves the rest" % what, {"good", "own"} <= set(actions), (issues, actions))
    check("own: %s is told apart from a mistake in init.lua" % what, not plugins.error_of(found), found["issues"])
    check("own: %s names the plugin" % what, [bool(m.get("error")) for m in found["managed"]] == [True, False], found["managed"])

stub = install({"me/good": (good, {})})
code, out, err = run(RUNNER, "actions", "--json")
check("own: works with no init.lua, and writes none", '"good"' in out and not os.path.exists(home + "/config/dactyl/init.lua"), out + err)
install({"me/good": (good, {})}, action("theirs"), "config/rex/init.lua")
code, out, err = run(RUNNER, "actions", "--json")
check("own: a rex configuration is still read", '"good"' in out and '"theirs"' in out, out + err)
other = put("elsewhere.lua", action("elsewhere"))
check("own: another file is loaded without them", set(load(other)[2]) == {"elsewhere"}, load(other)[2])
put("config/dactyl/plugins.json", "{")
code, out, err = run(RUNNER, "actions", "--json")
check("own: a plugins.json that is not json turns them off", '"theirs"' in out and '"good"' not in out, out + err)

shutil.rmtree(home)
finish("managers")
