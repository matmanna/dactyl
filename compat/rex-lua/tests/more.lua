local out = {}
local function check(name, ok, detail) out[#out + 1] = (ok and "ok   " or "FAIL ") .. name .. (detail and (" -> " .. tostring(detail)) or "") end
local S = "com.superlogical.terminal.shell"
rex.action{ name = "dup", title = "A", run = function() return 1 end }
rex.action{ name = "dup", title = "B", run = function() return 2 end }
check("duplicate action later wins", rex.invoke("dup") == 2)
local errs = {}
local p = rex.exec.start({ "sh", "-c", "echo e1 >&2; echo o1" }, { stderr = function(d) errs[#errs + 1] = d end })
local r = p:wait()
check("stderr callback", table.concat(errs) == "e1\n" and r.stdout == "o1\n" and r.stderr == "")
-- json lists and nulls
check("json.array keeps an empty list", rex.json.encode({ a = rex.json.array{}, b = {} }) == '{"a":[],"b":{}}')
check("json.array() and lists with items", rex.json.encode(rex.json.array()) == "[]" and rex.json.encode(rex.json.array{ 1 }) == "[1]")
check("json.null encodes", rex.json.encode({ a = rex.json.null }) == '{"a":null}')
local dropped = rex.json.decode('{"a":null,"b":[1,null,2]}')
check("decode drops null", dropped.a == nil and #dropped.b == 2)
local kept = rex.json.decode('{"a":null,"b":[1,null,2]}', { keep_null = true })
check("decode keep_null", kept.a == rex.json.null and #kept.b == 3 and rex.json.encode(kept) == '{"a":null,"b":[1,null,2]}')

-- files
local root = rex.exec{ "mktemp", "-d" }.stdout:gsub("\n$", "")
local function there(path) return rex.fs.stat(path) ~= nil end
check("mkdir makes parents", rex.fs.mkdir(root .. "/a/b/c") == true and rex.fs.mkdir(root .. "/a/b/c") == true)
local ex, why = rex.fs.mkdir(root .. "/a", { exclusive = true })
check("mkdir exclusive refuses an existing folder", ex == nil and why ~= nil, why)
check("mkdir exclusive makes a new one", rex.fs.mkdir(root .. "/new", { exclusive = true }) == true)
rex.fs.mkdir(root .. "/keep")
rex.fs.write(root .. "/keep/file", "safe")
rex.fs.write(root .. "/a/b/c/f", "x")
check("symlink", rex.fs.symlink(root .. "/keep", root .. "/a/link") == true
  and rex.fs.stat(root .. "/a/link", { follow = false }).type == "symlink" and rex.fs.read(root .. "/a/link/file") == "safe")
local again = rex.fs.symlink(root .. "/keep", root .. "/a/link")
check("symlink does not replace", again == nil)
local nr, nrw = rex.fs.remove(root .. "/a")
check("remove of a full folder needs recursive", nr == nil and there(root .. "/a/b/c/f"), nrw)
rex.fs.symlink(root .. "/keep", root .. "/top")
check("remove of a link takes the link", rex.fs.remove(root .. "/top/", { recursive = true }) == true
  and not there(root .. "/top") and rex.fs.read(root .. "/keep/file") == "safe")
check("recursive remove does not follow links", rex.fs.remove(root .. "/a", { recursive = true }) == true
  and not there(root .. "/a") and rex.fs.read(root .. "/keep/file") == "safe")
check("remove a file and an empty folder", rex.fs.remove(root .. "/keep/file") == true and rex.fs.remove(root .. "/new") == true)
check("remove of a missing path is true", rex.fs.remove(root .. "/nothing") == true)
check("remove refuses . and ..", rex.fs.remove(root .. "/keep/.", { recursive = true }) == nil
  and rex.fs.remove(root .. "/keep/..", { recursive = true }) == nil and there(root .. "/keep"))
rex.fs.remove(root, { recursive = true })

-- profile
check("profile.stop with none running", rex.profile.stop() == nil)
rex.profile.start{ interval = 0.001 }
check("one profile at a time", not pcall(rex.profile.start))
rex.sleep(0.3)
local function busy()
  local t, x = os.clock(), 0
  while os.clock() - t < 0.3 do x = x + 1 end
  return x
end
busy()
local prof = rex.profile.stop()
check("profile", prof.duration >= 0.6 and prof.interval == 0.001 and prof.samples > 50 and prof.samples < 500
  and prof.dropped == 0 and prof.lines[1].source:find("more.lua") and prof.lines[1].samples > 0
  and prof.functions[1].self >= prof.functions[#prof.functions].self and prof.functions[1].total >= prof.functions[1].self,
  rex.json.encode({ prof.duration, prof.samples, prof.lines[1] }))

local rs = rex.exec.session({ "sh", "-c", "echo $ABC; printf 0123456789" }, { env = { ABC = "xyz" }, max_bytes = 8 })
check("exec.session env and max_bytes", rs.output == "xyz\n0123" and rs.truncated == true, rex.json.encode(rs))
local rt = rex.exec.session({ "sleep", "5" }, { timeout = 0.5 })
check("exec.session timeout", rt.timed_out and rt.code == -1 and not rt.ok, rex.json.encode(rt))
local nb = rex.session.new_block{ flavor = S, options = { command = { "sh", "-c", "sleep 0.5; exit 4" }, exit = { on_completion = false } } }
local h = rex.block(nb.block_id)
local ev = rex.wait("terminal.child_exited", { block_id = h }, 10)
check("wait with a handle in the filter", ev and ev.exit_code == 4)
check("finished block stays with on_completion=false", rex.session.describe_block{ block_id = h }.state == "finished")
local kept = rex.exec.session{ "dcore", "get", (nb.block_id:gsub("^block:", "")), "--json" }.output
check("and its terminal is still there for the window to draw", kept:find('"state": ?"live"') and kept:find('"rex.ended": ?"4 '), kept)
h:close()
check("closing it is no second exit", not rex.wait("terminal.child_exited", { block_id = h }, 1))
local gone = rex.exec.session{ "dcore", "get", (nb.block_id:gsub("^block:", "")), "--json" }.output
check("until it is closed", not gone:find('"live"'), gone)
local scoped = rex.exec.start{ "sleep", "30" }
local loose = rex.exec.start({ "sleep", "2" }, { detach = true })
local ticks = 0
local slow
slow = rex.every(0.1, function()
  ticks = ticks + 1
  if ticks == 1 then rex.sleep(0.55) end
end)
rex.on("never_sent", function() end)
rex.after(0.2, function()
  check("command ended with the top level", scoped:running() == false)
  check("detached command still runs", loose:running() == true)
  local ok, err = pcall(rex.on, "x", function() end)
  check("rex.on later raises", ok == false, err)
end)
rex.after(1.0, function()
  check("missed ticks dropped", ticks >= 3 and ticks <= 6, ticks)
  print(table.concat(out, "\n"))
  rex.stop(0)
end)
