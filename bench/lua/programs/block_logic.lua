local rows = {}
local owners = { "ana", "bo", "cy", "dee", "eli" }
local words = { "deploy", "review", "fix", "write", "test", "ship" }
for i = 1, 4000 do
  rows[i] = { id = i, title = words[i % #words + 1] .. " " .. words[i % 5 + 1] .. " " .. i, owner = owners[i % #owners + 1],
    priority = i * 7 % 4, done = i % 9 == 0, age = i * 31 % 400 }
end

local filters = { "fix", "re", "test 1", "" }
local turn = 0

local function view(filter)
  local shown = {}
  for _, row in ipairs(rows) do
    if not row.done and row.title:lower():find(filter, 1, true) then shown[#shown + 1] = row end
  end
  table.sort(shown, function(a, b)
    if a.priority ~= b.priority then return a.priority < b.priority end
    if a.age ~= b.age then return a.age > b.age end
    return a.id < b.id
  end)
  local lines = {}
  for i = 1, math.min(#shown, 40) do
    local r = shown[i]
    lines[i] = string.format("%-4d p%d %-24s %-4s %3dd", r.id, r.priority, r.title, r.owner, r.age)
  end
  return shown, lines
end

local function round()
  local sum = 0
  for _, filter in ipairs(filters) do
    local shown, lines = view(filter)
    sum = sum + #shown + shown[1].id + shown[#shown].id + #table.concat(lines, "\n")
  end
  return sum
end

local rounds = tonumber(os.getenv("BENCH_ROUNDS") or "") or 26
local start, sum = os.clock(), nil
for _ = 1, rounds do
  local got = round()
  assert(sum == nil or got == sum, "rounds differ")
  sum = got
end
print(string.format("%.4f %.0f", os.clock() - start, sum))
