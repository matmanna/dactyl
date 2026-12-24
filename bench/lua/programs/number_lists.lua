local function round()
  local list = {}
  for i = 1, 20000 do list[#list + 1] = (i * 17) % 1009 end
  local sum, best, running = 0, 0, {}
  for i = 1, #list do
    local v = list[i]
    sum = sum + v
    if v > best then best = v end
    running[i] = sum % 10007
  end
  for _ = 1, 500 do table.insert(list, table.remove(list)) end
  table.insert(list, 1, 5)
  table.remove(list, 1)
  table.sort(running)
  return sum + best + running[1] + running[#running] + list[#list]
end

local rounds = tonumber(os.getenv("BENCH_ROUNDS") or "") or 47
local start, sum = os.clock(), nil
for _ = 1, rounds do
  local got = round()
  assert(sum == nil or got == sum, "rounds differ")
  sum = got
end
print(string.format("%.4f %.0f", os.clock() - start, sum))
