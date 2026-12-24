local yield, wrap = coroutine.yield, coroutine.wrap

local function walk(node)
  if node then
    walk(node.left)
    yield(node.value)
    walk(node.right)
  end
end

local function build(depth, value)
  if depth == 0 then return nil end
  return { value = value, left = build(depth - 1, value * 2), right = build(depth - 1, value * 2 + 1) }
end

local tree = build(10, 1)

local function round()
  local sum = 0
  for v in wrap(function() walk(tree) end) do sum = sum + v end
  for i = 1, 500 do
    local co = coroutine.create(function(a)
      while true do a = yield(a * 2) end
    end)
    for j = 1, 10 do
      local _, got = coroutine.resume(co, i + j)
      sum = sum + got
    end
  end
  return sum
end

local rounds = tonumber(os.getenv("BENCH_ROUNDS") or "") or 440
local start, sum = os.clock(), nil
for _ = 1, rounds do
  local got = round()
  assert(sum == nil or got == sum, "rounds differ")
  sum = got
end
print(string.format("%.4f %.0f", os.clock() - start, sum))
