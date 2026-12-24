local function round()
  local keep, sum = {}, 0
  for i = 1, 30000 do
    local p = { x = i, y = i + 1 }
    local q = { p.x, p.y, {} }
    sum = sum + q[1] + q[2] + #q[3]
    if i % 100 == 0 then keep[#keep + 1] = q end
  end
  return sum + #keep
end

local rounds = tonumber(os.getenv("BENCH_ROUNDS") or "") or 29
local start, sum = os.clock(), nil
for _ = 1, rounds do
  local got = round()
  assert(sum == nil or got == sum, "rounds differ")
  sum = got
end
print(string.format("%.4f %.0f", os.clock() - start, sum))
