-- run.sh compares ext.lua's bit, under lua5.1, with luajit's own
if not rawget(_G, "bit") then dofile((arg[0]:match("^(.*/)") or "./") .. "../../ext.lua") end
local seed = 11
local function random()
  seed = (seed * 16807) % 2147483647
  local v = seed % 4294967296
  if seed % 3 == 0 then v = v * 2 - 2147483648 end
  if seed % 7 == 0 then v = v + 0.5 end
  if seed % 11 == 0 then v = seed % 40 - 20 end
  return v
end
for case = 1, 3000 do
  local a, b, c = random(), random(), random()
  print(case, bit.tobit(a), bit.bnot(a), bit.band(a, b), bit.bor(a, b, c), bit.bxor(a, b), bit.lshift(a, b),
    bit.rshift(a, b), bit.arshift(a, b), bit.rol(a, b), bit.ror(a, b), bit.bswap(a), bit.tohex(a),
    bit.tohex(a, c % 17 - 8))
end
