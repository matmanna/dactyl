local list, map = {}, {}
for i = 1, 3000 do
  list[i] = i * 3 % 101
  map["k" .. i] = i % 37
end

local function round()
  local sum = 0
  for _ = 1, 5 do
    for i = 1, #list do sum = sum + list[i] end
    for i, v in ipairs(list) do sum = sum + i % 7 + v end
    for _, v in pairs(map) do sum = sum + v end
  end
  return sum
end

local rounds = tonumber(os.getenv("BENCH_ROUNDS") or "") or 220
local start, sum = os.clock(), nil
for _ = 1, rounds do
  local got = round()
  assert(sum == nil or got == sum, "rounds differ")
  sum = got
end
print(string.format("%.4f %.0f", os.clock() - start, sum))
