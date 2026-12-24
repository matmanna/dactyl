local items = {}
local seed = 7
for i = 1, 3000 do
  seed = (seed * 1103515245 + 12345) % 2147483648
  items[i] = { group = seed % 11, name = "n" .. seed % 997, id = i }
end

local function round()
  local copy = {}
  for i = 1, #items do copy[i] = items[i] end
  table.sort(copy, function(a, b)
    if a.group ~= b.group then return a.group < b.group end
    if a.name ~= b.name then return a.name < b.name end
    return a.id < b.id
  end)
  local sum = 0
  for i = 1, #copy, 7 do sum = (sum * 31 + copy[i].id) % 1000000007 end
  return sum
end

local rounds = tonumber(os.getenv("BENCH_ROUNDS") or "") or 84
local start, sum = os.clock(), nil
for _ = 1, rounds do
  local got = round()
  assert(sum == nil or got == sum, "rounds differ")
  sum = got
end
print(string.format("%.4f %.0f", os.clock() - start, sum))
