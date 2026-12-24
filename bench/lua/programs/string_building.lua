local function round()
  local parts = {}
  for i = 1, 3000 do
    parts[#parts + 1] = "row " .. i .. ": " .. string.rep("=", i % 12) .. " " .. string.format("%5.1f%%", i % 1000 / 10)
  end
  local text = table.concat(parts, "\n")
  local line = ""
  for i = 1, 500 do line = line .. string.char(97 + i % 26) end
  return #text + #line + #text:upper():lower() + line:byte(250)
end

local rounds = tonumber(os.getenv("BENCH_ROUNDS") or "") or 92
local start, sum = os.clock(), nil
for _ = 1, rounds do
  local got = round()
  assert(sum == nil or got == sum, "rounds differ")
  sum = got
end
print(string.format("%.4f %.0f", os.clock() - start, sum))
