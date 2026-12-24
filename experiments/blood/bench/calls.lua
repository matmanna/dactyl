-- bench/lua/calls.lua with two changes: no rex.session.new_window or rex.session.view (the blood host has neither),
-- and the clock is clock_gettime, since rex.exec can wait 0.2 s after a quick command on these hosts
-- needs DACTYL_LUA_NATIVE=1 for the ffi
local ffi = require("ffi")
ffi.cdef("struct bench_ts { long sec; long nsec; }; int clock_gettime(int, struct bench_ts *);")
local ts = ffi.new("struct bench_ts")
local function now()
  ffi.C.clock_gettime(1, ts)
  return tonumber(ts.sec) + tonumber(ts.nsec) / 1e9
end

local out = {}
local function time(name, n, f)
  local start = now()
  for _ = 1, n do assert(f()) end
  out[name] = (now() - start) / n * 1e6
end

local address = rex.call("terminal.run", { argv = { "sleep", "600" }, cwd = "/", no_parent = true, rm = true }).address
local block = assert(rex.block(address))

time("host_us", 5000, function() return rex.fs.stat(".") end)
time("core_us", 2000, function() return rex.call("server.status") end)
time("list_us", 1000, function() return rex.call("terminal.list", {}) end)
time("title_us", 1000, function() return block:title{} end)

local events, seen, start = 2000, 0, nil
rex.on("dactyl.labels", function()
  seen = seen + 1
  if seen == 1 then start = now() end
  if seen == events then
    out.events_per_s = (events - 1) / (now() - start)
    print(rex.json.encode(out))
    rex.call("terminal.kill", { terminal = address })
    rex.stop(0)
  end
end)
for i = 1, events do rex.call("terminal.label", { terminal = address, labels = { n = tostring(i) } }) end
rex.after(30, function() rex.stop(1) end)
