local function now() return tonumber((rex.exec({ "date", "+%s.%N" })).stdout) end

local out = {}
local function time(name, n, f)
  local start = now()
  for _ = 1, n do assert(f()) end
  out[name] = (now() - start) / n * 1e6
end

local shell = rex.layout.block{ flavor = "shell", options = { command = { "sleep", "600" } } }
assert(rex.session.new_window{ window_label = "bench", layout = shell })
local address = rex.call("terminal.list", {}).terminals[1].address
local block = assert(rex.block(address))

time("host_us", 2000, function() return rex.fs.stat(".") end)
time("core_us", 2000, function() return rex.call("server.status") end)
time("list_us", 1000, function() return rex.call("terminal.list", {}) end)
time("view_us", 300, function() return rex.session.view{} end)
time("title_us", 1000, function() return block:title{} end)

local events, seen, start = 2000, 0, nil
rex.on("dactyl.labels", function()
  seen = seen + 1
  if seen == 1 then start = now() end
  if seen == events then
    out.events_per_s = (events - 1) / (now() - start)
    print(rex.json.encode(out))
    rex.stop(0)
  end
end)
for i = 1, events do rex.call("terminal.label", { terminal = address, labels = { n = tostring(i) } }) end
rex.after(30, function() rex.stop(1) end)
