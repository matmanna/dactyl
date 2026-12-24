local words = { "the", "pane", "splits", "when", "an", "agent", "starts", "and", "closes", "after", "its", "work", "ends" }
local text = {}
local seed = 3
for i = 1, 4000 do
  seed = (seed * 75 + 74) % 65537
  text[i] = words[seed % #words + 1] .. (seed % 9 == 0 and ".\n" or " ")
end
text = table.concat(text)

local function round()
  local count, order = {}, {}
  for word in text:gmatch("%a+") do
    word = word:lower()
    if not count[word] then order[#order + 1] = word end
    count[word] = (count[word] or 0) + 1
  end
  table.sort(order, function(a, b) if count[a] ~= count[b] then return count[a] > count[b] end return a < b end)
  local sum = 0
  for i, word in ipairs(order) do sum = sum + i * count[word] + #word end
  return sum
end

local rounds = tonumber(os.getenv("BENCH_ROUNDS") or "") or 400
local start, sum = os.clock(), nil
for _ = 1, rounds do
  local got = round()
  assert(sum == nil or got == sum, "rounds differ")
  sum = got
end
print(string.format("%.4f %.0f", os.clock() - start, sum))
