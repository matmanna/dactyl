local j = rex.json.encode
local seen = {}
rex.on("block_created", function(c, e) seen[#seen + 1] = "created " .. tostring(e.label) .. " " .. tostring(c.origin) end)
rex.on("dactyl.finished", function(c, e) seen[#seen + 1] = "raw finished " .. tostring(e.exit_code) end)
rex.on("terminal.title_changed", function(c, e) seen[#seen + 1] = "title " .. tostring(e.title) .. " " .. e.type .. " " .. e.name end)
local t = rex.call("terminal.run", { argv = { "sh", "-c", "printf '\\033]2;hello\\007'; sleep 0.5; exit 7" }, cwd = "/tmp", no_parent = true, rm = true, labels = { ["rex.label"] = "ev" } })
local id = "block:" .. t.address
local ev, ctx = rex.wait("terminal.child_exited", { block_id = id }, 20)
print(ev and ev.exit_code, ev and ev.type, ev and ev.name, ev and ev.payload.exit_code, ev and ev.error, ctx and ctx.block_id == id, ctx and ctx.origin)
local closed = rex.wait("block_closed", function(e) return e.block_id == id end, 10)
print(closed and closed.reason, closed and closed.label, closed and closed.type)
print(rex.wait("terminal.bell", nil, 0.5))
rex.after(0.3, function() table.sort(seen) print(j(seen)) rex.stop(0) end)
