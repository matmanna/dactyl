local json = rex and rex.json
if not json then
  local function encode(v)
    local t = type(v)
    if t == "string" then return '"' .. v:gsub('["\\]', "\\%0") .. '"' end
    if t ~= "table" then return tostring(v) end
    local parts = {}
    if #v > 0 then
      for i = 1, #v do parts[i] = encode(v[i]) end
      return "[" .. table.concat(parts, ",") .. "]"
    end
    for k, x in pairs(v) do parts[#parts + 1] = encode(k) .. ":" .. encode(x) end
    return "{" .. table.concat(parts, ",") .. "}"
  end
  local function decode(s, i)
    local c = s:sub(i, i)
    if c == "{" or c == "[" then
      local t, close = {}, c == "{" and "}" or "]"
      i = i + 1
      while s:sub(i, i) ~= close do
        if c == "{" then
          local k, v
          k, i = decode(s, i)
          v, i = decode(s, i + 1)
          t[k] = v
        else
          t[#t + 1], i = decode(s, i)
        end
        if s:sub(i, i) == "," then i = i + 1 end
      end
      return t, i + 1
    end
    if c == '"' then
      local j = s:find('"', i + 1, true)
      return s:sub(i + 1, j - 1), j + 1
    end
    local word = s:match("^[^,%]}]+", i)
    if word == "true" then return true, i + 4 end
    if word == "false" then return false, i + 5 end
    return tonumber(word), i + #word
  end
  json = { encode = encode, decode = function(s) return (decode(s, 1)) end }
end

local data = {}
for i = 1, 100 do
  data[i] = { id = i, name = "item " .. i, done = i % 4 == 0, tags = { "a", "b" .. i % 5 }, size = { w = i % 80, h = i % 24 } }
end

local function round()
  local text = json.encode(data)
  local back = json.decode(text)
  local sum = #text
  for _, item in ipairs(back) do
    sum = sum + item.id + #item.name + #item.tags[2] + item.size.w + (item.done and 1 or 0)
  end
  return sum
end

local rounds = tonumber(os.getenv("BENCH_ROUNDS") or "") or 270
local start, sum = os.clock(), nil
for _ = 1, rounds do
  local got = round()
  assert(sum == nil or got == sum, "rounds differ")
  sum = got
end
print(string.format("%.4f %.0f", os.clock() - start, sum))
