local bodies = {}
for i = 1, 200 do bodies[i] = { x = i, y = i * 2, vx = i % 5, vy = i % 3, life = i % 17 } end

local function round()
  local state = { sum = 0, seen = 0 }
  for _ = 1, 100 do
    for i = 1, #bodies do
      local b = bodies[i]
      state.sum = state.sum + b.x + b.vx + b.y + b.vy + b.life
      state.seen = state.seen + 1
    end
  end
  return state.sum + state.seen
end

local rounds = tonumber(os.getenv("BENCH_ROUNDS") or "") or 150
local start, sum = os.clock(), nil
for _ = 1, rounds do
  local got = round()
  assert(sum == nil or got == sum, "rounds differ")
  sum = got
end
print(string.format("%.4f %.0f", os.clock() - start, sum))
