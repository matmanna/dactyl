local Account = {}
Account.__index = Account
local function new(start) return setmetatable({ balance = start, moves = 0 }, Account) end
function Account:add(n) self.balance = self.balance + n self.moves = self.moves + 1 return self end
function Account:get() return self.balance end

local Savings = setmetatable({}, { __index = Account })
Savings.__index = Savings
function Savings:interest() return self:add(self:get() % 3) end

local function round()
  local a, b = new(0), setmetatable({ balance = 1, moves = 0 }, Savings)
  for i = 1, 30000 do
    a:add(i % 4):add(1)
    b:add(2):interest()
  end
  return a:get() + a.moves + b:get() % 1000003 + b.moves
end

local rounds = tonumber(os.getenv("BENCH_ROUNDS") or "") or 27
local start, sum = os.clock(), nil
for _ = 1, rounds do
  local got = round()
  assert(sum == nil or got == sum, "rounds differ")
  sum = got
end
print(string.format("%.4f %.0f", os.clock() - start, sum))
