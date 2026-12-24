local function check(i)
  if i % 3 == 0 then error({ code = i % 11 }) end
  if i % 5 == 0 then error("bad value", 0) end
  return i % 13
end

local function deep(n, i)
  if n == 0 then return check(i) end
  local v = deep(n - 1, i)
  return v
end

local function round()
  local sum = 0
  for i = 1, 3000 do
    local ok, got = pcall(deep, 4, i)
    if ok then sum = sum + got
    elseif type(got) == "table" then sum = sum + got.code * 3
    else sum = sum + #got end
  end
  return sum
end

local rounds = tonumber(os.getenv("BENCH_ROUNDS") or "") or 350
local start, sum = os.clock(), nil
for _ = 1, rounds do
  local got = round()
  assert(sum == nil or got == sum, "rounds differ")
  sum = got
end
print(string.format("%.4f %.0f", os.clock() - start, sum))
