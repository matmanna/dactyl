local t = dofile((arg[0]:match("^(.*/)") or "./") .. "check.lua")
local packed = table.pack(1, nil, 3, nil)
t.eq("pack keeps the count", packed.n, 4)
t.eq("pack values", packed, { n = 4, 1, nil, 3 })
t.eq("pack nothing", table.pack().n, 0)
t.eq("unpack", t.all(table.unpack({ 1, 2, 3 })), { 1, 2, 3 })
t.eq("unpack range", t.all(table.unpack({ 1, 2, 3 }, 2, 3)), { 2, 3 })

local move = table.move
t.rows{
  { "forward", move, { { 1, 2, 3 }, 1, 3, 2 }, { { 1, 1, 2, 3 } } },
  { "back", move, { { 1, 2, 3 }, 2, 3, 1 }, { { 2, 3, 3 } } },
  { "into another", move, { { 1, 2, 3 }, 1, 3, 2, { 9 } }, { { 9, 1, 2, 3 } } },
  { "empty range", move, { { 1, 2 }, 2, 1, 1 }, { { 1, 2 } } },
}
local to = {}
t.ok("returns the destination", move({ 1 }, 1, 1, 1, to) == to)
local log = {}
move(setmetatable({}, { __index = function(_, i) return i * 10 end }), 1, 2, 1,
  setmetatable({}, { __newindex = function(_, i, v) log[#log + 1] = i .. "=" .. v end }))
t.eq("uses metamethods", table.concat(log, " "), "1=10 2=20")
t.errors{
  { "not a table", move, { 1, 1, 1, 1 }, "table expected" },
  { "no bounds", move, { {} }, "number expected" },
}

-- weak tables are 5.1's own
for _, mode in ipairs{ "k", "v", "kv" } do
  local weak = setmetatable({}, { __mode = mode })
  if mode == "k" then
    weak[{}] = 1
  else
    weak[1] = {}
  end
  weak.kept = "a string"
  collectgarbage()
  collectgarbage()
  local n = 0
  for _ in pairs(weak) do n = n + 1 end
  t.eq("__mode " .. mode, n, 1)
end
t.done("table and __mode")
