local floor = math.floor

local function round()
  local x, y, sum = 1, 0.5, 0
  for i = 1, 200000 do
    x = (x * 75 + 74) % 65537
    y = y + (x % 7) * 0.25 - floor(y / 1000) * 1000
    sum = (sum + x + floor(y) + i % 3) % 1000000007
  end
  return sum
end

local rounds = tonumber(os.getenv("BENCH_ROUNDS") or "") or 16
local start, sum = os.clock(), nil
for _ = 1, rounds do
  local got = round()
  assert(sum == nil or got == sum, "rounds differ")
  sum = got
end
print(string.format("%.4f %.0f", os.clock() - start, sum))
