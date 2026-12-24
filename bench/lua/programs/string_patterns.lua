local lines = {}
for i = 1, 400 do
  lines[i] = string.format("2026-12-%02d host%d GET /api/item/%d status=%d ms=%d  ", i % 28 + 1, i % 7, i * 13, i % 5 == 0 and 500 or 200, i % 90)
end

local function round()
  local sum = 0
  for _, line in ipairs(lines) do
    local day, host, path, status, ms = line:match("^(%d+%-%d+%-%d+) (%S+) %u+ (%S+) status=(%d+) ms=(%d+)")
    sum = sum + #day + #host + #path + tonumber(status) + tonumber(ms)
    for k, v in line:gmatch("(%w+)=(%w+)") do sum = sum + #k + #v end
    local trimmed = line:gsub("^%s+", ""):gsub("%s+$", "")
    local masked, n = trimmed:gsub("%d", "#")
    sum = sum + #masked + n + (path:find("item/1", 1, true) and 1 or 0)
  end
  return sum
end

local rounds = tonumber(os.getenv("BENCH_ROUNDS") or "") or 130
local start, sum = os.clock(), nil
for _ = 1, rounds do
  local got = round()
  assert(sum == nil or got == sum, "rounds differ")
  sum = got
end
print(string.format("%.4f %.0f", os.clock() - start, sum))
