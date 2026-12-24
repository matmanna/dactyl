-- prints what string.pack, utf8 and table.move give. run.sh compares ext.lua with a real 5.4
local here = arg[0]:match("^(.*/)") or "./"
if _VERSION == "Lua 5.1" then dofile(here .. "../../ext.lua") end
local unpack = table.unpack

local seed = 7
local function random(n)
  seed = (seed * 16807) % 2147483647
  return seed % n
end

local function show(v)
  if type(v) == "number" then
    if v ~= v then return "nan" end
    if v == 0 or v == 1 / 0 or v == -1 / 0 then return (string.format("%.0f", v)) end
    local m, e = math.abs(v), 0
    if m < 2 ^ 53 and m % 1 == 0 then return (string.format("%.0f", v)) end
    -- %.17g rounds ties differently between luajit and libc, so print the exact bits
    while m >= 2 do m, e = m / 2, e + 1 end
    while m < 1 do m, e = m * 2, e - 1 end
    return (string.format("%s%.0fp%d", v < 0 and "-" or "", (m - 1) * 2 ^ 52, e))
  end
  if type(v) == "string" then return (v:gsub(".", function(c) return string.format("%02x", c:byte()) end)) end
  return tostring(v)
end

local function line(...)
  local out = {}
  for i = 1, select("#", ...) do out[i] = show((select(i, ...))) end
  print(table.concat(out, " "))
end

local function try(name, fn, ...)
  local got = { n = 0 }
  local function keep(...) got = { n = select("#", ...), ... } end
  keep(pcall(fn, ...))
  if not got[1] then
    local why = tostring(got[2]):match("%((.-)%)$") or tostring(got[2]):gsub("^.-:%d+: ", "")
    -- rex words these as 5.3 does
    why = why:gsub("out of bounds", function() return name:find("len") and "out of string" or "out of range" end)
    why = why:gsub("got no value", "got nil")
    return print(name .. " error " .. why)
  end
  io.write(name, " ")
  line(unpack(got, 2, got.n))
end

local numbers = { "i1", "I1", "i2", "I2", "i3", "I3", "i4", "I4", "i5", "I6", "i7", "i8", "I8", "i12", "f", "d", "b", "H", "j" }
local others = { "z", "s1", "s2", "c5", "x", "Xi4", "Xd", "<", ">", "=", "!", "!2", "!4", " " }

for case = 1, 3000 do
  local fmt, values = {}, {}
  for _ = 1, 1 + random(6) do
    if random(3) == 0 then
      local o = others[1 + random(#others)]
      fmt[#fmt + 1] = o
      if o == "z" or o == "s1" or o == "s2" then values[#values + 1] = string.rep("q", random(9))
      elseif o == "c5" then values[#values + 1] = string.rep("r", random(6)) end
    else
      local o = numbers[1 + random(#numbers)]
      fmt[#fmt + 1] = o
      local v
      if o == "f" or o == "d" then
        v = (random(2000001) - 1000000) / (1 + random(1000)) * 2.0 ^ (random(61) - 30)
      else
        local size = tonumber(o:match("%d+")) or (o == "b" and 1) or (o == "H" and 2) or 8
        local bits = math.min(size * 8, 50)
        v = random(2147483647) % (2 ^ math.min(bits, 31))
        if bits > 31 then v = v * (2 ^ (bits - 31)) + random(1000) end
        v = math.floor(v)
        if o:match("^[ibj]") then v = v - math.floor(2 ^ (bits - 1)) end
        if random(20) == 0 then v = v * 3 end
      end
      values[#values + 1] = v
    end
  end
  fmt = table.concat(fmt)
  try(case .. " size " .. fmt, string.packsize, fmt)
  local ok, bytes = pcall(string.pack, fmt, unpack(values))
  try(case .. " pack " .. fmt, string.pack, fmt, unpack(values))
  if ok then
    try(case .. " unpack " .. fmt, string.unpack, fmt, bytes)
    try(case .. " cut " .. fmt, string.unpack, fmt, bytes:sub(1, random(#bytes + 1)))
  end
end

for _, v in ipairs{ 0.1, -0.1, 1 / 3, 3.4028234663852886e38, 3.4028235677973366e38, 1.1754943508222875e-38,
  1.1754942106924411e-38, 1e-45, 7e-46, 2.2250738585072014e-308, 2.225073858507201e-308, 1.7976931348623157e308 } do
  try("float " .. show(v), string.pack, "f d >f >d", v, v, -v, -v)
  try("back " .. show(v), string.unpack, "f d", string.pack("f d", v, v))
end

-- no surrogates, past U+10FFFF or lax: ext.lua does what rex does there, not what 5.4 does
local parts = { "a", "Z", "\195\169", "\226\130\172", "\240\159\152\128", "\128", "\255", "\192\128", "\226\130",
  "\244\144\128\128", "\0" }
for case = 1, 2000 do
  local s = {}
  for _ = 1, random(8) do
    s[#s + 1] = parts[1 + random(random(4) == 0 and #parts or 5)]
  end
  s = table.concat(s)
  local i, j, n = random(2 * #s + 3) - #s - 1, random(2 * #s + 3) - #s - 1, random(11) - 5
  try(case .. " len", utf8.len, s)
  try(case .. " len i", utf8.len, s, i)
  try(case .. " len ij", utf8.len, s, i, j)
  try(case .. " codepoint", utf8.codepoint, s, i)
  try(case .. " codepoint ij", utf8.codepoint, s, i, j)
  try(case .. " offset", utf8.offset, s, n)
  try(case .. " offset i", function(...) return (utf8.offset(...)) end, s, n, i)
  try(case .. " codes", function()
    local out = {}
    for p, c in utf8.codes(s) do out[#out + 1] = p .. ":" .. c end
    return table.concat(out, ",")
  end)
end
for _ = 1, 500 do
  local c = random(2147483647) % (2 ^ (1 + random(20)))
  try("char " .. show(c), utf8.char, math.floor(c))
end

for case = 1, 500 do
  local a, b = {}, {}
  for i = 1, 8 do a[i], b[i] = i, -i end
  local f, e, to = random(8) + 1, random(8), random(8) + 1
  local into = random(2) == 0 and b or nil
  local got = table.move(a, f, e, to, into)
  local out = {}
  for i = 1, 20 do out[i] = tostring(got[i]) end
  print(case .. " move " .. table.concat(out, ","))
end
