-- run by wire.py. what comes in and goes out here crosses the json lines between rex.lua and the host
local a, path = rex.args, rex.args.path
local seen = {}
for i, v in ipairs(a.numbers) do
  if v ~= v then seen[i] = "nan"
  elseif v == 0 then seen[i] = 1 / v < 0 and "-0" or "0"
  else seen[i] = string.format("%.17g", v) end
end

local all = {}
for i = 0, 127 do all[#all + 1] = string.char(i) end
local text = table.concat(all) .. " é ✓ 😀 \226\128\168\226\128\169 <a&b> "
assert(rex.fs.write(path, text .. "\255\128|"))
local read = assert(rex.fs.read(path))
local ran = assert(rex.exec({ "cat" }, { stdin = text .. string.rep("x", 70000) }))

-- numbers the host has to parse inside a request
rex.sleep(1e-7)
rex.sleep(0)
assert(rex.call("server.status", { a = 1e21, b = -1 / math.huge, c = 5e-324, d = 2 ^ 63, e = 0.1 + 0.2 }))

return {
  seen = seen,
  strings = a.strings,
  keys = a.keys,
  read = read == text .. "\239\191\189\239\191\189|",
  ran = ran.stdout == text .. string.rep("x", 70000),
  back = { 1e-7, 1e15, 1e21, 0.1 + 0.2, 5e-324, 2 ^ 53, 1 / 3, -1 / math.huge, 1.7976931348623157e308 },
}
