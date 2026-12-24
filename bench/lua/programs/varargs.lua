local unpack = unpack or table.unpack

local function count(...) return select("#", ...) end
local function total(...)
  local sum = 0
  for i = 1, select("#", ...) do sum = sum + (select(i, ...)) end
  return sum
end
local function pack(...) return { n = select("#", ...), ... } end
local function forward(f, ...) return f(...) end

local function round()
  local sum = 0
  for i = 1, 8000 do
    local t = pack(i, i + 1, i + 2, i % 7)
    sum = sum + forward(total, unpack(t, 1, t.n)) + forward(count, 1, nil, i, nil) + math.max(unpack(t))
  end
  return sum
end

local rounds = tonumber(os.getenv("BENCH_ROUNDS") or "") or 54
local start, sum = os.clock(), nil
for _ = 1, rounds do
  local got = round()
  assert(sum == nil or got == sum, "rounds differ")
  sum = got
end
print(string.format("%.4f %.0f", os.clock() - start, sum))
