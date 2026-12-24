local function add(a, b) return a + b end
local function pick(a) return a % 2 == 0 and a or -a end
local function fib(n) if n < 2 then return n end return fib(n - 1) + fib(n - 2) end

local function round()
  local sum = 0
  for i = 1, 100000 do sum = add(sum, pick(i % 1000)) end
  return sum + fib(19)
end

local rounds = tonumber(os.getenv("BENCH_ROUNDS") or "") or 44
local start, sum = os.clock(), nil
for _ = 1, rounds do
  local got = round()
  assert(sum == nil or got == sum, "rounds differ")
  sum = got
end
print(string.format("%.4f %.0f", os.clock() - start, sum))
