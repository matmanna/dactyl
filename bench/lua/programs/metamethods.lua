local V = {}
V.__index = V
V.__add = function(a, b) return setmetatable({ x = a.x + b.x, y = a.y + b.y }, V) end
V.__eq = function(a, b) return a.x == b.x and a.y == b.y end
V.__lt = function(a, b) return a.x < b.x end
V.__len = function(a) return a.x end

local proxy = setmetatable({}, { __index = function(_, k) return k % 9 end,
  __newindex = function(t, k, v) rawset(t, "last", k + v) end, __call = function(_, a) return a + 1 end })

local function round()
  local sum, total, one = 0, setmetatable({ x = 0, y = 0 }, V), setmetatable({ x = 1, y = 2 }, V)
  for i = 1, 20000 do
    total = total + one
    if one < total then sum = sum + 1 end
    if total == one then sum = sum + 100 end
    sum = sum + proxy[i] + proxy(i % 5)
    proxy[i] = 1
  end
  return sum + total.x + total.y + proxy.last
end

local rounds = tonumber(os.getenv("BENCH_ROUNDS") or "") or 29
local start, sum = os.clock(), nil
for _ = 1, rounds do
  local got = round()
  assert(sum == nil or got == sum, "rounds differ")
  sum = got
end
print(string.format("%.4f %.0f", os.clock() - start, sum))
