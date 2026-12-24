-- prints what rex.json does with each case, one line a case. json.out is what it must print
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
for _, v in ipairs({ 0, -0.0, 1, -1, 3.0, 1.5, -2.25, 0.1, 1 / 3, 100 / 7, 123456789, 999999999999999, -999999999999999,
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
-- lua 5.3 and up read -0 as an integer, which has no sign
for _, text in ipairs({ "-0", "-0.0", " -0 ", "-0e1" }) do
  line("zero", show(text) .. " " .. tostring(1 / json.decode(text) == 1 / tonumber(text)))
end
decode(nil)
decode(12)
decode({})

local all = {}
for i, c in ipairs(every) do all[i] = c end
local value, err = json.decode(json.encode(table.concat(all)))
line("round", tostring(value == table.concat(all)) .. " " .. tostring(err))
