-- prints what rex.json does with each case, one line a case. json.out is what it must print
-- the same file runs under rex with `rex do`. rex 1.1.0-preview.4 differs only in the wording of errors
-- changed on purpose from the earlier pinned output: numbers are written with the fewest digits that read
-- back (no exponent from 1e-6 up to 1e21, and -0 keeps its sign), an empty list indents as [], < > & and
-- U+2028/9 are escaped and DEL is not, bytes that are not utf-8 become U+FFFD both ways, decode refuses
-- what RFC 8259 refuses, half a surrogate pair is U+FFFD, nesting stops at 10000 and a cut off text no
-- longer reports a line of rex.lua
local json = rex.json
local NULL, huge = json.null, math.huge

local function show(s)
  return '"' .. s:gsub('[^%w%p ]', function(c) return string.format("\\x%02x", c:byte()) end) .. '"'
end

local function dump(v)
  if v == NULL then return "NULL" end
  if type(v) == "string" then return show(v) end
  if type(v) == "number" then
    if v ~= v then return "nan" end
    return string.format("%.17g", v)
  end
  if type(v) ~= "table" then return tostring(v) end
  local parts = {}
  for k, x in pairs(v) do parts[#parts + 1] = dump(k) .. "=" .. dump(x) end
  table.sort(parts)
  return "{" .. table.concat(parts, " ") .. "}"
end

local function why(message)
  -- where in rex.lua an error came from is not part of the result
  message = tostring(message):gsub("^.-rex%.lua:%d+: ", "rex.lua: ")
  if message:find("stack overflow", 1, true) then return "stack overflow" end
  return show(message)
end

local count = 0
local function line(kind, text)
  count = count + 1
  print(count .. " " .. kind .. " " .. text)
end

local function encode(value, opts)
  local out, err = json.encode(value, opts)
  if out then line("encode", show(out)) else line("encode", "error " .. why(err)) end
end

local function both(value)
  encode(value)
  encode(value, { indent = true })
end

local function decode(text, opts)
  local value, err = json.decode(text, opts)
  local input = type(text) == "string" and show(#text > 80 and text:sub(1, 40) .. "..." .. #text or text) or type(text)
  if err then line("decode", input .. " error " .. why(err)) else line("decode", input .. " -> " .. dump(value)) end
end

local every = {}
for i = 0, 255 do every[#every + 1] = string.char(i) end

both(nil)
for _, v in ipairs({ NULL, true, false, "", "plain", "a b/c", 'say "hi"', "back\\slash", "\b\f\n\r\t", "\0\1\31\127",
  "héllo ✓ 😀", table.concat(every), "x\n" .. string.rep("y", 300) .. '"' }) do
  encode(v)
end
-- lua 5.1 folds a written -0.0 into 0
for _, v in ipairs({ 0, tonumber("-0.0"), 1, -1, 3.0, 1.5, -2.25, 0.1, 1 / 3, 100 / 7, 123456789, 999999999999999, -999999999999999,
  1e15, -1e15, 2 ^ 53, 1e20, 1e100, 1e308, -1e308, 1e-7, 5e-324, 123456.7e3 }) do
  encode(v)
  encode({ v })
end
encode(huge)
encode(-huge)
encode(0 / 0)
encode({ 1, 0 / 0 })
encode({ a = huge })

both({})
both(json.array())
both(json.array({ 1, 2 }))
both(json.array({ a = 1 }))
both({ 1, 2, 3 })
both({ "a", { "b", {} }, json.array() })
both({ b = 2, a = 1, c = { z = {}, y = json.array(), x = NULL } })
both({ id = 1, name = "item 1", done = false, tags = { "a", "b1" }, size = { w = 1, h = 1 } })
both({ { id = 1, name = "one" }, { id = 2, name = "two\n" } })
both({ 1, nil, 3 })
both({ [1] = 1, [3] = 3 })
both({ [2] = "b" })
both({ [0] = "z", "a" })
both({ [-1] = 1, [1] = 2 })
both({ [1.5] = 1, [1] = 2 })
both({ 1, 2, a = 3 })
both({ [10] = 1, ["2"] = 2, ["b"] = 3, [3] = 4 })
both({ ["B"] = 1, ["a"] = 2, ["_"] = 3, ["aa"] = 4, ["é"] = 5, [""] = 6, ['q"\n'] = 7, ["10"] = 8, ["9"] = 9 })
both({ NULL, NULL })
both({ a = print })
both({ print })
both(print)
encode(coroutine.create(function() end))
encode({ [true] = 1 })
encode({ a = 1, [{}] = 1 })
local loop = { a = {} }
loop.a.b = loop
encode(loop)
local ring = {}
ring[1] = ring
encode(ring)
local shared = { 1 }
encode({ shared, shared, { s = shared } })

local nested, keyed = 1, 1
for _ = 1, 60 do nested, keyed = { nested }, { k = keyed } end
both(nested)
both(keyed)
for _ = 1, 940 do nested, keyed = { nested }, { k = keyed } end
for _, v in ipairs({ nested, keyed }) do
  local out = json.encode(v)
  line("deep", #out .. " " .. show(out:sub(1, 12)) .. " " .. show(json.encode(json.decode(out))) :sub(-12))
end

for _, text in ipairs({
  "", " ", "   \n\t", "null", " true ", "false", "\r\n[1]\r\n", "\11\12 1", "\1", "{}", "[]", "{ }", "[ \n ]",
  "0", "1", "-1", "42", "007", "-007", "1.5", "-2.25", "1.", "1.e2", "1e3", "1E+3", "1e-3", "1e", "1e+", "1+2", "1-", "12-3",
  "-", "- 1", "+1", ".5", "-.5", "1..2", "1.2.3", "0x10", "1f", "Infinity", "NaN", "nan", "-inf",
  "123456789012345", "1234567890123456", "12345678901234567890", "-9007199254740993", "1e308", "1e309", "-1e309", "1e-400",
  "0.1", "3.14159265358979323846", "[1,2,3]", "[0,0.0]", "[1 , 2 ]", "[1,]", "[,1]", "[1 2]", "[1", "[", "]", "}",
  "[1,2}", "[[[]]]", "[null]", "[1,null,2]", "[null,null,1]", "null null", "1 2", "[] x", "{} {", "truex", "tru", "True", "nul", "nullx",
  '""', '"abc"', '"abc', '"', '"a\\', '"a\\"', '"\\"\\\\\\/"', '"\\b\\f\\n\\r\\t"', '"\\q\\x"', '"raw\ncontrol\1"', '"héllo ✓"',
  '"\\u0041\\u00e9\\u2713\\u0000\\u007f\\u0080\\u07ff\\u0800\\uffff"', '"\\uD83D\\uDE00"', '"\\ud83d\\ude00x"', '"\\uD800"',
  '"\\uDC00"', '"\\uD800\\u0041"', '"\\uD800\\uD800\\uDC00"', '"\\uD800x"', '"\\uD800\\n"', '"\\uD800\\u12"', '"\\u12"', '"\\u12x4"',
  '"\\uZZZZ"', '"\\u"', '"\\u 1 "', '"\\u1234', '"a\\nb\\nc"d"', 'x', "'a'", "{'a':1}",
  '{"a":1}', '{ "a" : 1 , "b" : [ true , false ] }', '{"a":null}', '{"a":null,"a":1}', '{"a":1,"a":null}', '{"a":1,"a":2}',
  '{"":""}', '{"a\\n\\u0041":"b\\t"}', '{1:2}', '{null:1}', '{true:1}', '{[1]:1}', '{a:1}', '{"a"}', '{"a" 1}', '{"a":}', '{"a":1,}',
  '{,}', '{"a":1 "b":2}', '{"a":1', '{"a":', '{"a"', '{"a', '{', '{"a":1}}', '  {  "a"  :  {  "b"  :  [  ]  }  }  ',
  string.rep("[", 60) .. string.rep("]", 60), string.rep('{"k":', 40) .. "1" .. string.rep("}", 40),
  string.rep("[", 1000) .. "7" .. string.rep("]", 999), string.rep("[", 200000),
  '"' .. string.rep("a", 5000) .. '"', '"' .. string.rep("a\\n", 200) .. '"', "[" .. string.rep("123,", 300) .. "4]",
}) do
  if #text < 1500 or text:sub(1, 1) ~= "[" or text:sub(2, 2) ~= "[" or #text > 100000 then
    decode(text)
    decode(text, { keep_null = true })
  else
    decode(text)
  end
end
for _, text in ipairs({ "-0", "-0.0", " -0 ", "-0e1", "[-0]", "-0E+5" }) do
  local value = json.decode(text)
  if type(value) == "table" then value = value[1] end
  line("zero", show(text) .. " " .. tostring(1 / value == -huge) .. " " .. json.encode(value))
end
decode(nil)
decode(12)
decode({})

local ascii = table.concat(every, "", 1, 128) .. "\195\169\226\156\147\240\159\152\128\226\128\168\239\191\189"
line("round", tostring(json.decode(json.encode(ascii)) == ascii))
line("round", show(json.decode(json.encode(table.concat(every)))))

-- bytes that are not utf-8, one U+FFFD each, whether they are encoded or read
local bad = { "\128", "\191", "\192", "\193", "\194", "\245", "\255", "a\195", "\195a", "\226\156", "\226\156a", "\237\159\191",
  "\237\160\128", "\238\128\128", "\192\128", "\193\191", "\194\128", "\224\159\191", "\224\160\128", "\240\143\191\191",
  "\240\144\128\128", "\240\144\128", "\244\143\191\191", "\244\144\128\128", "\245\128\128\128", "\254\255",
  "\128\128\128", "x\255y\254z", "\239\191\191", "\226\128\168\226\128\169\226\128\170", "\255\226\128\168<", "\195\169\255\195\169" }
for _, v in ipairs(bad) do
  encode(v)
  decode('"' .. v .. '"')
  decode('"\\n' .. v .. '\\t"')
  decode(v)
end
encode({ ["\255"] = 1, ["\254"] = 2 })
decode('{"\255":1,"\254":2}')
for _, v in ipairs({ "<a href='x'>&amp;</a>", "\127", "/", "a\\/b" }) do encode(v) end
for i = 0, 127 do
  local c = string.char(i)
  encode(c)
  decode('"' .. c .. '"')
  decode('"\\' .. c .. '"')
  decode("1" .. c)
  decode(c .. "1")
end

-- number keys, and keys that come to the same text
for _, v in ipairs({ { ["1"] = "str", [1] = "num" }, { [1] = "num", ["1"] = "str", "x" }, { [1.5] = 1, ["1.5"] = 2 }, { [1e21] = 1 },
  { [1e-7] = 1 }, { [0.1] = 1 }, { [2 ^ 53] = 1 }, { [1e15] = 1 }, { [-0.5] = 1 }, { [huge] = 1 }, { [-huge] = 1 }, { [1 / 3] = 1 },
  { [2] = 1, [4] = 1 }, { [2] = 1, [3] = 1 }, { 1, [3] = 3, [4] = 4 }, json.array({ [2] = 1 }),
  setmetatable({ 1 }, { __len = function() return 5 end }), setmetatable({}, { __index = { a = 1 } }),
  { a = json.array(), b = {}, c = { json.array(), {} } } }) do
  both(v)
end
for _, o in ipairs({ { indent = 2 }, { indent = "\t" }, { indent = 0 }, { indent = false }, { pretty = true } }) do
  encode({ a = { 1 } }, o)
end
for _, o in ipairs({ "x", 2, true, false }) do
  local out = json.encode(1, o)
  line("options", tostring(out) .. " " .. tostring(json.decode("1", o)))
end
line("options", tostring(json.decode("[null]", { keep_null = "yes" })[1] == NULL))

-- numbers: the edges, then made up ones over every size
local function number(text) return (assert(tonumber(text))) end
for _, text in ipairs({ "-0.0", "1.0", "100.0", "-3.0", "0.000001", "0.0000015", "0.00001", "1.234e-7", "9.999999999999999e-7", "1e-6",
  "1e-7", "-1e-7", "1e14", "1e15", "1e16", "999999999999999.9", "1000000000000000.1", "2147483647.0", "2147483648.0", "4294967296.0",
  "9007199254740991.0", "9007199254740992.0", "9007199254740994.0", "9223372036854775808.0", "-9223372036854775808.0",
  "18446744073709551616.0", "1e19", "1e20", "999999999999999900000.0", "1e21", "-1e21", "1e22", "1.5e21", "123456789012345678.0",
  "1.2345678901234567e20", "1.2345678901234567e21", "1234567.8", "4.35", "0.30000000000000004", "1.7976931348623157e308",
  "2.2250738585072014e-308", "2.225073858507201e-308", "4.9406564584124654e-324", "1e-323", "1.5e-323", "1e-310", "1e23", "9e-265",
  "5.684341886080802e-14", "1.1805916207174113e21" }) do
  local v = number(text)
  encode({ v, -v })
  line("back", tostring(json.decode(json.encode(v)) == v))
end

local sum, wrong, total = 0, 0, 0
local function record(v)
  if v == huge or v == -huge then return "" end
  local out = json.encode(v)
  total = total + 1
  if json.decode(out) ~= v then wrong = wrong + 1 end
  -- luajit builds differ on which way 17 or 18 digits that end in 5 lose the last one
  local exact = string.format("%.40g", v):gsub("e.*", ""):gsub("%D", ""):gsub("^0+", "")
  if (#exact == 17 or #exact == 18) and exact:sub(-1) == "5" then return out end
  for i = 1, #out do sum = (sum * 31 + out:byte(i)) % 1000000007 end
  return out
end
local function summary(name)
  line(name, total .. " wrong " .. wrong .. " sum " .. string.format("%.0f", sum))
  sum, wrong, total = 0, 0, 0
end
for e = -1074, 1023 do
  local v = 2 ^ e
  local out = record(v)
  if e % 7 == 0 then line("power", e .. " " .. out) end
  record(v * 3)
  if e > -1022 then
    record(v * (1 + 2 ^ -52))
    record(v * (1 - 2 ^ -53))
  end
end
summary("powers")
local seed = 1
local function random(n)
  seed = (seed * 16807) % 2147483647
  return seed % n
end
for i = 1, 12000 do
  local m = 1 + random(1048576) / 1048576 + random(1048576) / 1099511627776 + random(4096) / 4503599627370496
  local e
  if i % 3 == 0 then e = random(2098) - 1074 elseif i % 3 == 1 then e = random(120) - 40 else e = random(20) + 40 end
  local v = m * 2 ^ e
  if random(2) == 0 then v = -v end
  local out = record(v)
  if i % 60 == 0 then line("random", out) end
end
summary("random")
for i = 1, 4000 do
  local v = (random(2000001) - 1000000) / 10 ^ random(12)
  local out = record(v)
  if i % 200 == 0 then line("short", out) end
end
summary("short")

-- numbers as they are read
for _, text in ipairs({ "0.0", "1.0", "1e2", "00", "-01", "01.5", "0e", "0.e1", "-e1", "1e1.5", "1ee1", "9223372036854775807", "-9223372036854775808",
  "18446744073709551616", "9007199254740993.0", "1e400", "-1e400", "2.4703282292062328e-324", "1.7976931348623159e308",
  string.rep("1", 400), "0." .. string.rep("0", 400) .. "1", "1e0000000000000000002", "1e99999999999999999999",
  "0e99999999999999999999", "-", "-Infinity", "[NaN]", "000000000000000000", "100000000000000000000" }) do
  decode(text)
end

-- what is around a value, and what is cut off
for _, text in ipairs({ "\239\187\191[1]", "\239\187\191", "\194\160 1", "\t\r\n 1 \t\r\n", "[1]\11", "[1,\11 2]", "[1,\12 2]", "1\0", "1 \0",
  '{"a":1}x', "/*x*/1", "[1]//", "#", '"\\\'"', '"\\x41"', '"\\U0041"', '"\\u+123"', '"\t"', '"\0"', '"\127"', '"a"b' }) do
  decode(text)
end
local whole = '{"k\\u00e9":[true,false,null,-1.5e+3,"s\\n\195\169",{}]}'
for i = 1, #whole do decode(whole:sub(1, i)) end

for _, depth in ipairs({ 1999, 2000, 2001, 4001, 9999, 10000, 10001, 100000 }) do
  for _, pair in ipairs({ { "[", "]" }, { '{"k":', "}" } }) do
    local text = pair[1]:rep(depth) .. "1" .. pair[2]:rep(depth)
    local value, err = json.decode(text)
    local v = 1
    for _ = 1, depth do v = pair[1] == "[" and { v } or { k = v } end
    local out, why_not = json.encode(v)
    local pretty = json.encode(v, { indent = depth < 2002 })
    line("depth", depth .. " " .. pair[1]:sub(1, 1) .. " " .. (value and "read" or why(err)) .. " " ..
      (out and tostring(out == text) or why(why_not)) .. " " .. tostring(pretty and #pretty))
  end
end
local deep = {}
local tail = deep
for _ = 1, 3000 do tail[1] = {} tail = tail[1] end
tail[1] = deep
encode(deep)
tail[1] = function() end
encode(deep)
tail[1] = nil
encode({ json.decode(string.rep("[", 3000) .. "x") })
