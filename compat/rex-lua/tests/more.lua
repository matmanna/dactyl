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
local rs = rex.exec.session({ "sh", "-c", "echo $ABC; printf 0123456789" }, { env = { ABC = "xyz" }, max_bytes = 8 })
check("exec.session env and max_bytes", rs.output == "xyz\n0123" and rs.truncated == true, rex.json.encode(rs))
local rt = rex.exec.session({ "sleep", "5" }, { timeout = 0.5 })
check("exec.session timeout", rt.timed_out and rt.code == -1 and not rt.ok, rex.json.encode(rt))
local nb = rex.session.new_block{ flavor = S, options = { command = { "sh", "-c", "sleep 0.5; exit 4" }, exit = { on_completion = false } } }
local h = rex.block(nb.block_id)
local ev = rex.wait("terminal.child_exited", { block_id = h }, 10)
check("wait with a handle in the filter", ev and ev.exit_code == 4)
check("finished block stays with on_completion=false", rex.session.describe_block{ block_id = h }.state == "finished")
h:close()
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
