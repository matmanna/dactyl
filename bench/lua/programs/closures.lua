local function counter(start)
  local n = start
  return function(step) n = n + step return n end
end

local function map(list, f)
  local out = {}
  for i = 1, #list do out[i] = f(list[i]) end
  return out
end

local function round()
  local sum = 0
  for i = 1, 5000 do
    local c = counter(i)
    c(1)
    local out = map({ 1, 2, 3, 4 }, function(v) return v * i end)
    sum = sum + c(2) + out[4]
  end
  return sum
end

local rounds = tonumber(os.getenv("BENCH_ROUNDS") or "") or 70
local start, sum = os.clock(), nil
for _ = 1, rounds do
  local got = round()
  assert(sum == nil or got == sum, "rounds differ")
  sum = got
end
print(string.format("%.4f %.0f", os.clock() - start, sum))
