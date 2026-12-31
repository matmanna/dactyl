dofile((arg[0]:match("^(.*/)") or "./") .. "sandbox.lua")
local loadstring = loadstring or load

dofile((debug.getinfo(1, "S").source:match("^@(.*/)") or "./") .. "ext.lua")

local IN = assert(io.open(os.getenv("DACTYL_LUA_IN"), "r"))
local OUT = assert(io.open(os.getenv("DACTYL_LUA_OUT"), "w"))

local HANDLE = {}

local json = {}
-- an empty table marked as a list, and the value that stands for json null
local ARRAY = {}
local NULL = setmetatable({}, { __tostring = function() return "null" end })

local byte, find, format, match, sub = string.byte, string.find, string.format, string.match, string.sub
local create, resume = coroutine.create, coroutine.resume
local math_type = math.type

local MAX_DEPTH = 10000
-- luajit runs out of stack before 10000 levels, so every so many levels get a new one
local STACK_DEPTH = 2000
local hopped = false

local function on_new_stack(fn, ...)
  hopped = true
  local ok, a, b = resume(create(fn), ...)
  if not ok then error(a, 0) end
  return a, b
end

local escapes = { ['"'] = '\\"', ["\\"] = "\\\\", ["\b"] = "\\b", ["\f"] = "\\f", ["\n"] = "\\n", ["\r"] = "\\r", ["\t"] = "\\t" }
for i = 0, 31 do escapes[string.char(i)] = escapes[string.char(i)] or format("\\u%04x", i) end
for _, c in ipairs({ "<", ">", "&" }) do escapes[c] = format("\\u%04x", byte(c)) end

local REPLACEMENT = "\239\191\189"

-- the length of the utf-8 sequence that starts with byte a at i, if there is a whole one
local function sequence_at(s, i, a)
  local b, c, d = byte(s, i + 1, i + 3)
  if not b or b < 128 or b > 191 or a < 0xC2 or a > 0xF4 then return nil end
  if a < 0xE0 then return 2 end
  if (a == 0xE0 and b < 0xA0) or (a == 0xED and b > 0x9F) then return nil end
  if (a == 0xF0 and b < 0x90) or (a == 0xF4 and b > 0x8F) then return nil end
  if not c or c < 128 or c > 191 then return nil end
  if a < 0xF0 then return 3 end
  if not d or d < 128 or d > 191 then return nil end
  return 4
end

-- the next byte from i on that is not ascii
local function high_from(s, i)
  return find(s, "[\128-\255]", i)
end
-- luajit compiles a byte loop but not a pattern
if jit then
  high_from = function(s, i)
    for j = i, #s do
      if byte(s, j) > 127 then return j end
    end
  end
end

-- every byte that is not part of a utf-8 sequence becomes U+FFFD
local function valid_utf8(s)
  local parts, from = nil, 1
  local i = high_from(s, 1)
  while i do
    local a = byte(s, i)
    while a and a > 127 do
      local len
      local b, c = byte(s, i + 1, i + 2)
      -- most characters outside latin are three bytes with no special range
      if a > 0xE0 and a < 0xED and c and b > 127 and b < 192 and c > 127 and c < 192 then
        len = 3
      else
        len = sequence_at(s, i, a)
      end
      if not len then
        parts = parts or {}
        parts[#parts + 1] = sub(s, from, i - 1)
        parts[#parts + 1] = REPLACEMENT
        len, from = 1, i + 1
      end
      i = i + len
      a = byte(s, i)
    end
    i = high_from(s, i)
  end
  if not parts then return s end
  parts[#parts + 1] = sub(s, from)
  return table.concat(parts)
end

local function quote(s)
  if not find(s, '[%c"\\<>&\128-\255]') then return '"' .. s .. '"' end
  local high = high_from(s, 1)
  if high then s = valid_utf8(s) end
  if not high or find(s, '[%c"\\<>&]') then s = s:gsub('[%c"\\<>&]', escapes) end
  if high and find(s, "\226\128", 1, true) then
    s = s:gsub("\226\128\168", "\\u2028"):gsub("\226\128\169", "\\u2029")
  end
  return '"' .. s .. '"'
end

-- the number of items when the keys are exactly 1 to n
local function array_length(t)
  local n, top = 0, 0
  for k in pairs(t) do
    if type(k) ~= "number" or k < 1 or k % 1 ~= 0 then return nil end
    n = n + 1
    if k > top then top = k end
  end
  if n == top and (n > 0 or getmetatable(t) == ARRAY) then return n end
end

-- the fewest digits that read back as v, in %g's form
local function shortest(v)
  if v < 2.2250738585072014e-308 and v > -2.2250738585072014e-308 then
    for digits = 1, 14 do
      local s = format("%." .. digits .. "g", v)
      if tonumber(s) == v then return s end
    end
  end
  local s = format("%.15g", v)
  if tonumber(s) == v then return s end
  s = format("%.16g", v)
  if tonumber(s) == v then return s end
  -- below a power of two doubles are twice as close, so the nearest 16 digits can miss while the next ones up do not
  local size = v < 0 and -v or v
  if size == 2 ^ math.floor(math.log(size) / math.log(2) + 0.5) then
    local head, last, tail = match(format("%.15e", v), "^(.-)(%d)(e.*)$")
    local up = head .. (last + 1) .. tail
    if last ~= "9" and tonumber(up) == v then return up end
  end
  return format("%.17g", v)
end

-- exponents only below 1e-6 and from 1e21, and never in a key
local function number_text(v, key)
  if v % 1 == 0 and v > -1e15 and v < 1e15 then
    if v == 0 and 1 / v < 0 then return "-0" end
    return format("%d", v)
  end
  if v ~= v or v == math.huge or v == -math.huge then
    if key then return v > 0 and "+Inf" or "-Inf" end
    error("cannot encode a number that is not finite", 0)
  end
  if math_type and math_type(v) == "integer" then return format("%d", v) end
  local s = shortest(v)
  if not find(s, "e", 1, true) then return s end
  local sign, first, rest, exp = match(s, "^(%-?)(%d)%.?(%d*)e([+-]%d+)$")
  local digits = first .. rest
  -- 16 digits from %.15e can end in zeros, which %g never writes
  digits = match(digits, "^(.-)0*$")
  exp = tonumber(exp)
  if not key and (exp < -6 or exp >= 21) then
    local point = #digits > 1 and "." .. sub(digits, 2) or ""
    return sign .. first .. point .. (exp < 0 and "e-" or "e+") .. math.abs(exp)
  end
  if exp < 0 then return sign .. "0." .. string.rep("0", -exp - 1) .. digits end
  if #digits <= exp + 1 then return sign .. digits .. string.rep("0", exp + 1 - #digits) end
  return sign .. sub(digits, 1, exp + 1) .. "." .. sub(digits, exp + 2)
end

-- appends the pieces of v after out[n] and returns the new length
local function encode_value(v, out, n, depth, state)
  local kind = type(v)
  if v == nil or v == NULL then n = n + 1 out[n] = "null" return n end
  if kind == "string" then n = n + 1 out[n] = quote(v) return n end
  if kind == "number" then n = n + 1 out[n] = number_text(v) return n end
  if kind == "boolean" then n = n + 1 out[n] = v and "true" or "false" return n end
  if kind ~= "table" then error("cannot encode a " .. kind, 0) end
  if getmetatable(v) == HANDLE then n = n + 1 out[n] = quote(rawget(v, "id")) return n end
  local seen = state.seen
  if seen[v] then error("cannot encode a table that contains itself", 0) end
  if depth >= MAX_DEPTH then error("cannot encode tables nested more than " .. MAX_DEPTH .. " deep", 0) end
  if depth % STACK_DEPTH == 0 and depth > 0 then
    if not hopped then return (on_new_stack(encode_value, v, out, n, depth, state)) end
    hopped = false
  end
  seen[v] = true
  n = n + 1
  local inner = state.indent and "\n" .. string.rep("  ", depth + 1)
  local length = array_length(v)
  if length then
    out[n] = "["
    for i = 1, length do
      if i > 1 then n = n + 1 out[n] = "," end
      if inner then n = n + 1 out[n] = inner end
      n = encode_value(v[i], out, n, depth + 1, state)
    end
    if inner and length > 0 then n = n + 1 out[n] = "\n" .. string.rep("  ", depth) end
    n = n + 1
    out[n] = "]"
  else
    -- number keys are written as text, and a string key of the same text wins
    local keys, numbered = {}, nil
    for k in pairs(v) do
      local of = type(k)
      if of == "string" then
        keys[#keys + 1] = k
      elseif of == "number" then
        local name = number_text(k, true)
        if rawget(v, name) == nil then
          numbered = numbered or {}
          numbered[name] = k
          keys[#keys + 1] = name
        end
      else
        error("cannot encode a table key of type " .. of, 0)
      end
    end
    table.sort(keys)
    out[n] = "{"
    local names = state.names
    for i = 1, #keys do
      local k = keys[i]
      local name = names[k]
      if not name then
        name = quote(k) .. (inner and ": " or ":")
        names[k] = name
      end
      if i > 1 then n = n + 1 out[n] = "," end
      if inner then n = n + 1 out[n] = inner end
      n = n + 1
      out[n] = name
      local item
      if numbered and numbered[k] then item = v[numbered[k]] else item = v[k] end
      n = encode_value(item, out, n, depth + 1, state)
    end
    if inner and #keys > 0 then n = n + 1 out[n] = "\n" .. string.rep("  ", depth) end
    n = n + 1
    out[n] = "}"
  end
  seen[v] = nil
  return n
end

local function encode_all(value, indent)
  local out = {}
  hopped = false
  local n = encode_value(value, out, 0, 0, { indent = indent, seen = {}, names = {} })
  return table.concat(out, "", 1, n)
end

function json.encode(value, opts)
  if opts ~= nil and type(opts) ~= "table" then return nil, "options must be a table, got " .. type(opts) end
  local ok, out = pcall(encode_all, value, opts and opts.indent)
  if ok then return out end
  return nil, out
end

local utf8_char = utf8.char

local unescapes = { b = "\b", f = "\f", n = "\n", r = "\r", t = "\t", ['"'] = '"', ["\\"] = "\\", ["/"] = "/" }

-- the next byte that is not json white space, and where it is
local function skip(s, i)
  local b = byte(s, i)
  if b and b > 32 then return i, b end
  i = find(s, "[^ \t\r\n]", i)
  if i then return i, byte(s, i) end
  return nil
end

-- luajit compiles a byte loop but not a pattern, so it reads short strings itself
local LOOK = jit and 24 or 0

-- i is at the opening quote. the set is every byte but printable ascii less '"', '\\' and ']', in the order luajit runs fastest
local function string_at(s, i)
  for j = i + 1, i + LOOK do
    local c = byte(s, j)
    if c == 34 then return sub(s, i + 1, j - 1), j + 1 end
    if not c or c < 32 or c == 92 or c > 127 then break end
  end
  local first = find(s, "[^^-~#-[ !]", i + 1)
  if first and byte(s, first) == 34 then return sub(s, i + 1, first - 1), first + 1 end
  local parts
  local j = i + 1
  while true do
    local k = find(s, '["\\]', j)
    if not k then error("unterminated string", 0) end
    local chunk = sub(s, j, k - 1)
    if chunk ~= "" and find(chunk, "[^\32-\127]") then
      if find(chunk, "[^\32-\255]") then error("control character in the string at " .. i, 0) end
      chunk = valid_utf8(chunk)
    end
    local ends = byte(s, k) == 34
    if ends and not parts then return chunk, k + 1 end
    parts = parts or {}
    parts[#parts + 1] = chunk
    if ends then return table.concat(parts), k + 1 end
    local e = sub(s, k + 1, k + 1)
    if e == "u" then
      local hex = match(s, "^%x%x%x%x", k + 2)
      if not hex then error("bad \\u escape at " .. k, 0) end
      local n = tonumber(hex, 16)
      j = k + 6
      if n >= 0xD800 and n < 0xE000 then
        -- half of a surrogate pair on its own is U+FFFD
        local low = n < 0xDC00 and match(s, "^\\u(%x%x%x%x)", j)
        low = low and tonumber(low, 16)
        if low and low >= 0xDC00 and low < 0xE000 then
          n = 0x10000 + (n - 0xD800) * 0x400 + (low - 0xDC00)
          j = j + 6
        else
          n = 0xFFFD
        end
      end
      parts[#parts + 1] = utf8_char(n)
    else
      parts[#parts + 1] = unescapes[e] or error("bad escape at " .. k, 0)
      j = k + 2
    end
  end
end

local NEGATIVE_ZERO = tonumber("-0.0")
-- python writes these words, so the host's lines may hold them
local nonfinite = false
local words = { NaN = 0 / 0, Infinity = math.huge, ["-Infinity"] = -math.huge }

-- short whole numbers are added up here, everything else goes to tonumber
local function number_at(s, i, b)
  local j, minus = i, b == 45
  if minus then
    j = i + 1
    b = byte(s, j)
  end
  if b and b >= 48 and b <= 57 then
    local n, stop = 0, j + 15
    if b == 48 then
      j = j + 1
      b = byte(s, j)
    else
      repeat
        n = n * 10 + (b - 48)
        j = j + 1
        b = byte(s, j)
      until not b or b < 48 or b > 57 or j == stop
    end
    -- not followed by . e E or a sixteenth digit
    if j < stop and b ~= 46 and b ~= 101 and b ~= 69 then
      if minus then n = n == 0 and NEGATIVE_ZERO or -n end
      return n, j
    end
    local last = match(s, "^-?%d+()", i)
    if byte(s, last) == 46 then last = match(s, "^%d+()", last + 1) end
    local power = last and match(s, "^[eE]()", last)
    if power then last = match(s, "^[+-]?%d+()", power) end
    if not last then error("bad number at " .. i, 0) end
    local text = sub(s, i, last - 1)
    local value = tonumber(text)
    -- luajit gives up on an exponent of many digits
    if not value then
      local zero = find(text, "^[-0.]+[eE]") or find(text, "[eE]%-")
      value = (zero and 0 or math.huge) * (minus and -1 or 1)
      if value == 0 and minus then value = NEGATIVE_ZERO end
    end
    if math_type and math_type(value) == "integer" and (value > 2 ^ 53 or value < -2 ^ 53) then
      -- the digits of a large float read back as that float, not as the integer they spell
      local float = value + 0.0
      if number_text(float) == text then value = float end
    end
    return value, last
  end
  if nonfinite then
    local word = match(s, "^-?%a+", i)
    if word and words[word] then return words[word], i + #word end
  end
  error("unexpected character at " .. i, 0)
end

local function decode_at(s, i, keep, depth)
  local b
  i, b = skip(s, i)
  if not i then error("unexpected end of JSON", 0) end
  if b == 34 then return string_at(s, i) end
  if b == 123 or b == 91 then
    if depth >= MAX_DEPTH then error("nested more than " .. MAX_DEPTH .. " deep", 0) end
    if depth % STACK_DEPTH == 0 and depth > 0 then
      if not hopped then return on_new_stack(decode_at, s, i, keep, depth) end
      hopped = false
    end
  end
  if b == 123 then
    local t = {}
    i, b = skip(s, i + 1)
    if b == 125 then return t, i + 1 end
    while true do
      if b ~= 34 then error(i and "expected a string key at " .. i or "unexpected end of JSON", 0) end
      local k
      k, i = string_at(s, i)
      i, b = skip(s, i)
      if b ~= 58 then error(i and "expected ':' at " .. i or "unexpected end of JSON", 0) end
      t[k], i = decode_at(s, i + 1, keep, depth + 1)
      i, b = skip(s, i)
      if b == 125 then return t, i + 1 end
      if b ~= 44 then error(i and "expected ',' or '}' at " .. i or "unexpected end of JSON", 0) end
      i, b = skip(s, i + 1)
    end
  elseif b == 91 then
    local t = {}
    i, b = skip(s, i + 1)
    if not i then error("unexpected end of JSON", 0) end
    if b == 93 then return t, i + 1 end
    while true do
      local v
      v, i = decode_at(s, i, keep, depth + 1)
      if v ~= nil then t[#t + 1] = v end
      i, b = skip(s, i)
      if b == 93 then return t, i + 1 end
      if b ~= 44 then error(i and "expected ',' or ']' at " .. i or "unexpected end of JSON", 0) end
      i = i + 1
    end
  elseif b == 116 and sub(s, i, i + 3) == "true" then
    return true, i + 4
  elseif b == 102 and sub(s, i, i + 4) == "false" then
    return false, i + 5
  elseif b == 110 and sub(s, i, i + 3) == "null" then
    if keep then return NULL, i + 4 end
    return nil, i + 4
  end
  return number_at(s, i, b)
end

function json.array(t)
  if t ~= nil and type(t) ~= "table" then error("rex.json.array: expected a table, got " .. type(t), 2) end
  return setmetatable(t or {}, ARRAY)
end

json.null = NULL

local function decode_text(text, keep)
  hopped = false
  local ok, value, at = pcall(decode_at, text, 1, keep, 0)
  if not ok then return nil, value end
  if find(text, "[^ \t\r\n]", at) then return nil, "trailing characters at " .. at end
  return value
end

function json.decode(text, opts)
  if type(text) ~= "string" then return nil, "expected a string, got " .. type(text) end
  return decode_text(text, type(opts) == "table" and opts.keep_null)
end

-- a line from the host
local function from_host(line)
  nonfinite = true
  local value, err = decode_text(line)
  nonfinite = false
  return value, err
end

local callbacks = {}
local next_callback = 0

local function send(msg)
  local text, err = json.encode(msg)
  if not text then error(err, 0) end
  OUT:write(text, "\n")
  OUT:flush()
end

-- set where many blocks share this state, see shared.lua
local transport

local function request(op, msg)
  if transport then return transport(op, msg) end
  msg = msg or {}
  msg.op = op
  send(msg)
  while true do
    local line = IN:read("*l")
    if not line then os.exit(130) end
    local reply = assert(from_host(line))
    if reply.cb then
      local fn = callbacks[reply.cb]
      if fn then
        local ok, err = pcall(fn, reply.data)
        if not ok then io.stderr:write("Error: " .. tostring(err) .. "\n") end
      end
      send({ op = "cb_done" })
    else
      return reply
    end
  end
end

local function answer(reply)
  if reply.ok then
    if reply.v == nil then return {} end
    return reply.v
  end
  if reply.raise then error(reply.err, 0) end
  return nil, reply.err
end

local boot = request("init").v
local MODE = boot.mode
local loading = true
local issues = {}
-- what holds while a plugin's code runs: its name and env as its module loads, and in a block how its waits go on
local live = { env = {} }

local current = { session_id = boot.session_id, block_id = boot.block_id, client_id = boot.client_id }
local base = current

local SELF = debug.getinfo(1, "S").source

local function where()
  for level = 2, 40 do
    local info = debug.getinfo(level, "Sl")
    if not info then break end
    if info.source ~= SELF and info.what ~= "C" and (info.currentline or 0) > 0 then
      return (info.short_src:match("([^/]+)$") or info.short_src) .. ":" .. info.currentline
    end
  end
  return "?"
end

-- the plugin of the plugin manager that is loading. its mistakes never stop the user's own file
local managing

-- the plugin whose code is loading, from rex.plugin or from the plugin manager
local function loading_plugin() return live.plugin or managing and managing.name end

local function issue(level, text, at)
  if managing and level == "error" then
    managing.error = managing.error or (at or where()) .. ": " .. text
    level = "warning"
  end
  issues[#issues + 1] = { level = level, text = text, at = at or where(), plugin = live.plugin, managed = managing and managing.name }
  if MODE == "script" then io.stderr:write(level .. " " .. (at or where()) .. ": " .. text .. "\n") end
end

local function plain(value, seen)
  if type(value) ~= "table" or value == NULL then return value end
  if getmetatable(value) == HANDLE then return rawget(value, "id") end
  seen = seen or {}
  if seen[value] then return nil end
  seen[value] = true
  local out = {}
  for k, v in pairs(value) do
    if type(v) ~= "function" then out[k] = plain(v, seen) end
  end
  seen[value] = nil
  if getmetatable(value) == ARRAY then setmetatable(out, ARRAY) end
  return out
end

-- whether plain(value, seen) would give copy again
local function same(value, copy, seen)
  if type(value) ~= "table" or value == NULL then
    return type(value) == type(copy) and value == copy and (value ~= 0 or 1 / value == 1 / copy)
  end
  if getmetatable(value) == HANDLE then return rawget(value, "id") == copy end
  if type(copy) ~= "table" or getmetatable(copy) ~= (getmetatable(value) == ARRAY and ARRAY or nil) then return false end
  seen[value] = true
  local left = 0
  for k, v in pairs(value) do
    if type(v) ~= "function" and not seen[v] then
      if not same(v, copy[k], seen) then
        seen[value] = nil
        return false
      end
      left = left + 1
    end
  end
  seen[value] = nil
  for _ in pairs(copy) do left = left - 1 end
  return left == 0
end

local function filled(args)
  if args ~= nil and type(args) ~= "table" then error("expected a table of arguments, got " .. type(args), 3) end
  local out = plain(args or {})
  if out.session_id == nil then
    local b = args and args.block_id
    if type(b) == "table" and getmetatable(b) == HANDLE then
      out.session_id = rawget(b, "session_id")
    else
      out.session_id = current.session_id
    end
  end
  return out
end

local function load_time_failure(name)
  if MODE == "config" and loading then
    local text = name .. " has no client while the file loads"
    issue("warning", text)
    return text
  end
end

local function call(method, args, server)
  local failed = load_time_failure(method)
  if failed then return nil, failed end
  return answer(request("call", { method = method, args = args, server = server }))
end

-- a raised table fails with its message, as in rex
local function error_text(e)
  if type(e) == "table" and e.message ~= nil then return tostring(e.message) end
  return tostring(e)
end

-- window actions that wait until the running action has returned
local queued

local function flush_queue(waiting)
  for _, args in ipairs(waiting) do
    local reply = request("call", { method = "client.perform", args = args })
    if not reply.ok then return args.action .. ": " .. reply.err end
  end
end

rex = {}
rex.json = json

rex.session = setmetatable({}, {
  __index = function(_, name)
    return function(args)
      return call("session." .. name, filled(args))
    end
  end,
})

function rex.call(method, args)
  if type(method) ~= "string" then error("rex.call: expected a method name, got " .. type(method), 2) end
  return call(method, plain(args or {}))
end

local function block_call(creator, method, args, block_id, session_id, server)
  local a = plain(args or {})
  return call("block.method", {
    session_id = session_id or a.session_id or not server and current.session_id or nil,
    block_id = block_id or a.block_id or not server and current.block_id or nil,
    creator = creator,
    method = method,
    args = a,
  }, server)
end

local handle_methods = {}

function handle_methods.close(self, args)
  local a = plain(args or {})
  a.session_id = rawget(self, "session_id")
  a.block_id = rawget(self, "id")
  return call("block.close", a, rawget(self, "server"))
end

function handle_methods.event(self, ev)
  local e = plain(ev or {})
  if e.payload == nil then
    local payload = {}
    for k, v in pairs(e) do
      if k ~= "type" then payload[k] = v end
    end
    e = { type = e.type, payload = payload }
  end
  local r, err = call("block.event", { session_id = rawget(self, "session_id"), block_id = rawget(self, "id"), event = e },
    rawget(self, "server"))
  if r == nil then return nil, err end
  return true
end

function handle_methods.call(self, name, args)
  return block_call(rawget(self, "creator"), name, args, rawget(self, "id"), rawget(self, "session_id"), rawget(self, "server"))
end

HANDLE.__index = function(h, name)
  local own = handle_methods[name]
  local fn = function(self, args)
    if self ~= h then error("call block methods with a colon, as in b:" .. tostring(name) .. "{}", 2) end
    if own then return own(self, args) end
    return handle_methods.call(self, name, args)
  end
  if name == "call" then
    fn = function(self, method, args)
      if self ~= h then error("call block methods with a colon, as in b:call(name)", 2) end
      return handle_methods.call(self, method, args)
    end
  end
  return fn
end
HANDLE.__tostring = function(h) return rawget(h, "id") end

local function make_handle(id, session_id, creator, server)
  return setmetatable({ id = id, session_id = session_id, creator = creator, server = server }, HANDLE)
end

rex.block = setmetatable({ call = function(creator, method, args) return block_call(creator, method, args) end }, {
  __call = function(_, target, creator)
    if type(target) == "table" and getmetatable(target) == HANDLE then target = rawget(target, "id") end
    if target == nil then
      if not current.block_id then error("rex.block: there is no current block", 2) end
      return make_handle(current.block_id, current.session_id, creator)
    end
    local r, err = call("target.resolve", { session_id = current.session_id, block = tostring(target) })
    if r == nil then return nil, err end
    return make_handle(r.block_id, r.session_id, creator)
  end,
})

rex.layout = {}

function rex.layout.block(t)
  t = t or {}
  return { block = { flavor = t.flavor, options = t.options, label = t.label } }
end

local function split(direction)
  return function(ratio, a, b)
    return { split = { direction = direction, ratio = ratio, before = a, after = b } }
  end
end

rex.layout.horizontal = split("horizontal")
rex.layout.vertical = split("vertical")

local actions = {}
local action_order = {}
local bindings = {}
local removals = 0
local unbinds = {}
local modes = {}
local settings = {}
local hosts = {}
local depth = 0

local block_types = {}
local block_order = {}

local ARG_TYPES = { string = true, number = true, integer = true, boolean = true, object = true, array = true, any = true }

local UTF8 = "[%z\1-\127\194-\244][\128-\191]*"
local MODS = { command = "cmd", super = "cmd", meta = "cmd", win = "cmd", control = "ctrl", option = "alt", opt = "alt" }
local SHIFTED = { ["`"] = "~", ["1"] = "!", ["2"] = "@", ["3"] = "#", ["4"] = "$", ["5"] = "%", ["6"] = "^",
  ["7"] = "&", ["8"] = "*", ["9"] = "(", ["0"] = ")", ["-"] = "_", ["="] = "+", ["["] = "{", ["]"] = "}",
  ["\\"] = "|", [";"] = ":", ["'"] = '"', [","] = "<", ["."] = ">", ["/"] = "?" }

local KEY_NAMES = { escape = "esc", ["return"] = "enter", page_up = "pageup", page_down = "pagedown" }

-- a block sees what was typed, so the case of a lone character is kept
local function block_key(key)
  if key:match("^%s*$") then return nil, 'a blank key, write the space key as "space"' end
  if #key > 1 and key:find("[^+]>.") then return nil, "a block cannot bind a sequence of keys" end
  local last = key:match("([^+]+)$") or "+"
  local has, mods = {}, {}
  for word in key:sub(1, #key - #last):lower():gmatch("[^+]+") do
    local p = MODS[word] or word
    if not has[p] then has[p], mods[#mods + 1] = true, p end
  end
  local single = last:match("^" .. UTF8 .. "$") ~= nil
  if single and has.shift and not has.ctrl and not has.cmd then
    if not last:match("^%a$") then
      local typed = SHIFTED[last]
      return nil, "a block sees the character shift types" .. (typed and ', write "' .. typed .. '"' or "")
    end
    last = last:upper()
    for i, mod in ipairs(mods) do
      if mod == "shift" then table.remove(mods, i) end
    end
  end
  if not single then
    last = last:lower()
    last = KEY_NAMES[last] or last
  elseif has.ctrl then
    last = last:lower()
  end
  table.sort(mods)
  mods[#mods + 1] = last
  return table.concat(mods, "+")
end

local METHOD_FIELDS = { run = "function", title = "string", description = "string", category = "string",
  keywords = "string", args = "table", repeats = "boolean", keys = "any" }

local function sorted_names(t)
  local names = {}
  for k in pairs(t) do names[#names + 1] = k end
  table.sort(names, function(a, b) return tostring(a) < tostring(b) end)
  return names
end

-- a shorthand such as { name = "string", n = "integer?" }, or a json schema, as a json schema
local function to_schema(spec)
  if spec.type ~= nil then return plain(spec) end
  local props, required = {}, {}
  for k, v in pairs(spec) do
    if type(k) ~= "string" then return nil, "a name must be a string, got " .. type(k) end
    if type(v) ~= "string" then return nil, 'the type of "' .. k .. '" must be a string, got ' .. type(v) end
    local kind = v:gsub("%?$", "")
    if not ARG_TYPES[kind] then return nil, 'unknown type "' .. v .. '" for "' .. k .. '"' end
    props[k] = kind == "any" and {} or { type = kind }
    if not v:find("%?$") then required[#required + 1] = k end
  end
  table.sort(required)
  local out = { type = "object", properties = props, additionalProperties = false }
  if required[1] then out.required = setmetatable(required, ARRAY) end
  return out
end

-- a table under events declares what the block emits. a function there is a handler, as under on
local function read_events(events)
  local declared = {}
  for _, name in ipairs(sorted_names(events)) do
    local spec = events[name]
    if type(name) ~= "string" then return nil, "rex.block_type: events: a name must be a string, got " .. type(name) end
    if type(spec) == "table" then
      local schema, why = to_schema(spec)
      if not schema then return nil, "rex.block_type: events." .. name .. ": " .. why end
      declared[name] = schema
    elseif type(spec) ~= "function" then
      return nil, "rex.block_type: events." .. name .. " must be a table that describes the fields, got " .. type(spec)
    end
  end
  return declared
end

-- a method is a function, or a table with run and, for one with keys, a title
local function read_method(name, m, at)
  if type(m) == "function" then return { run = m, keys = {} } end
  local where = "rex.block_type: methods." .. tostring(name)
  if type(m) ~= "table" then return nil, where .. " must be a function or a table" end
  for k, v in pairs(m) do
    local want = METHOD_FIELDS[k]
    if not want then
      issue("warning", where .. ": field " .. tostring(k) .. " is not supported and was ignored", at)
    elseif want ~= "any" and type(v) ~= want then
      return nil, where .. ": " .. k .. " must be a " .. want .. ", got " .. type(v)
    end
  end
  if type(m.run) ~= "function" then return nil, where .. ": run is required" end
  if m.args and m.args.type == nil then
    for k, v in pairs(m.args) do
      if type(v) ~= "string" or not ARG_TYPES[(v:gsub("%?$", ""))] then
        return nil, where .. ": unknown type for argument " .. tostring(k)
      end
    end
  end
  local list = m.keys
  if type(list) == "string" then list = { list } end
  if list ~= nil and type(list) ~= "table" then return nil, where .. ": keys must be a key or a list of keys" end
  local keys = {}
  for _, entry in ipairs(list or {}) do
    if type(entry) == "string" then entry = { key = entry } end
    if type(entry) ~= "table" or type(entry.key) ~= "string" then return nil, where .. ": each of keys needs a key" end
    local k, why = block_key(entry.key)
    if k then
      keys[#keys + 1] = { key = k, args = entry.args, title = entry.title or m.title }
    else
      issue("warning", where .. ': key "' .. entry.key .. '" is ignored: ' .. why, at)
    end
  end
  if list and not m.title then return nil, where .. ": a method with keys needs a title" end
  return { run = m.run, title = m.title, description = m.description, args = m.args, keys = keys }
end

-- the keys a block type starts with: its methods' own, then the block's keys table
local function default_keys(def, methods, at)
  local list, taken = {}, {}
  for _, name in ipairs(sorted_names(methods)) do
    for _, entry in ipairs(methods[name].keys) do
      if taken[entry.key] then
        issue("warning", 'rex.block_type: key "' .. entry.key .. '" is already used by ' .. taken[entry.key], at)
      else
        taken[entry.key] = "methods." .. name
        list[#list + 1] = { key = entry.key, action = name, title = entry.title, args = entry.args }
      end
    end
  end
  for _, written in ipairs(sorted_names(def.keys or {})) do
    local bound = def.keys[written]
    local k, why = block_key(tostring(written))
    if not k then
      if at then issue("warning", 'rex.block_type: keys["' .. tostring(written) .. '"] is ignored: ' .. why, at) end
    elseif taken[k] then
      issue("warning", 'rex.block_type: keys["' .. k .. '"] is ignored, ' .. taken[k] .. " has that key", at)
    elseif type(bound) == "string" then
      list[#list + 1] = { key = k, action = bound, title = methods[bound] and methods[bound].title }
    elseif type(bound) == "function" then
      list[#list + 1] = { key = k, fn = bound }
    end
  end
  return list
end

local read_types

do
  local undeclared = {}
  local BLOCK_TABLES = { "keys", "methods", "events", "on", "options" }
  local REX_REFUSES = { "setup", "start", "open", "load", "restore", "resume", "drop", "accepts_drops", "icon" }

  -- the type is read when its file has run, so what is added to the returned table counts
  function rex.block_type(def)
    if not loading then error("rex.block_type only works while the file loads", 2) end
    local at = where()
    if type(def) ~= "table" then return issue("error", "rex.block_type: expected a table, got " .. type(def), at) end
    local name = def.name
    local named = type(name) == "string" and name:match("^[a-z0-9_-]+%.[a-z0-9_%.-]+$") and not name:match("^com%.superlogical%.terminal")
    if named then
      undeclared[#undeclared + 1] = { def = def, name = name, at = at }
    else
      issue("error", "rex.block_type: name must be a dotted lowercase name such as example.notes", at)
    end
    for _, k in ipairs(REX_REFUSES) do
      if def[k] ~= nil then issue("warning", "rex.block_type: field " .. k .. " is not supported and was ignored", at) end
    end
    for _, k in ipairs{ "keys", "methods", "events", "on" } do
      if def[k] == nil then def[k] = {} end
    end
    return def
  end

  local function read_type(def, at)
    if type(def.draw) ~= "function" then return nil, "rex.block_type: draw must be a function" end
    for _, k in ipairs(BLOCK_TABLES) do
      if def[k] ~= nil and type(def[k]) ~= "table" then return nil, "rex.block_type: " .. k .. " must be a table" end
    end
    for _, k in ipairs{ "init", "create", "key", "on_key", "close" } do
      if def[k] ~= nil and type(def[k]) ~= "function" then return nil, "rex.block_type: " .. k .. " must be a function" end
    end
    local methods = {}
    for _, m in ipairs(sorted_names(def.methods or {})) do
      local read, why = read_method(m, def.methods[m], at)
      if not read then return nil, why end
      methods[m] = read
    end
    local events, options, why
    events, why = read_events(def.events or {})
    if not events then return nil, why end
    if def.options then
      options, why = to_schema(def.options)
      if not options then return nil, "rex.block_type: options: " .. why end
    end
    return { def = def, source = at, methods = methods, keys = default_keys(def, methods, at), events = events, options = options }
  end

  function read_types()
    local list = undeclared
    undeclared = {}
    for _, t in ipairs(list) do
      local found, why = read_type(t.def, t.at)
      if found then
        found.plugin, found.managed = live.plugin, managing and managing.name
        if not block_types[t.name] then block_order[#block_order + 1] = t.name end
        block_types[t.name] = found
      else
        issue("error", why, t.at)
      end
    end
  end
end

rex.tui = {}

local columns, clusters = dofile((SELF:match("^@(.*/)") or "./") .. "helpers.lua")(rex, request, boot.kind == "block", live)
local shared = boot.plugin and dofile((SELF:match("^@(.*/)") or "./") .. "shared.lua")

local COLORS = { black = 0, red = 1, green = 2, yellow = 3, blue = 4, magenta = 5, cyan = 6, white = 7 }
local ATTRS = { { "bold", "1" }, { "dim", "2" }, { "italic", "3" }, { "underline", "4" }, { "reverse", "7" },
  { "strikethrough", "9" } }
local STYLE, SPAN = {}, {}
local warned = {}

local function color(value, base, field)
  if type(value) == "table" then
    local light, dark = value.light or value.dark, value.dark or value.light
    light, dark = color(light, base, field), color(dark, base, field)
    return light == dark and dark or "{" .. light .. "~" .. dark .. "}"
  end
  if value == "default" then return tostring(base + 9) end
  if type(value) == "number" and value % 1 == 0 and value >= 0 and value <= 255 then return base + 8 .. ";5;" .. value end
  if type(value) == "string" then
    local r, g, b = value:match("^#(%x%x)(%x%x)(%x%x)$")
    if r then return table.concat({ base + 8, 2, tonumber(r, 16), tonumber(g, 16), tonumber(b, 16) }, ";") end
    local plain_name = value:gsub("^bright_", "")
    if COLORS[plain_name] then return tostring(base + COLORS[plain_name] + (plain_name == value and 0 or 60)) end
  end
  error("rex.tui.style: " .. field .. ' takes a color name such as "red", 0 to 255 or "#rrggbb"', 3)
end

local function words(...)
  local out = {}
  for i = 1, select("#", ...) do out[i] = tostring((select(i, ...))) end
  return table.concat(out)
end

STYLE.__call = function(self, ...) return setmetatable({ sgr = self.sgr, text = words(...) }, SPAN) end
STYLE.__tostring = function() return "rex.tui.style" end
SPAN.__tostring = function(self) return self.text end

function rex.tui.style(fields)
  if type(fields) ~= "table" then
    error("rex.tui.style takes a table, as rex.tui.style{ bold = true }, got " .. type(fields), 2)
  end
  local codes, known = {}, { fg = true, bg = true, link = true }
  for _, a in ipairs(ATTRS) do
    known[a[1]] = true
    if fields[a[1]] then codes[#codes + 1] = fields[a[1]] == "curly" and a[2] == "4" and "4:3" or a[2] end
  end
  if fields.fg ~= nil then codes[#codes + 1] = color(fields.fg, 30, "fg") end
  if fields.bg ~= nil then codes[#codes + 1] = color(fields.bg, 40, "bg") end
  for k in pairs(fields) do
    if not known[k] and not warned[k] then
      warned[k] = true
      local text = "rex.tui.style: field " .. tostring(k) .. " is not supported and was ignored"
      if loading then issue("warning", text) else rex.log("warn", text) end
    end
  end
  local sgr = table.concat(codes, ";")
  if fields.link ~= nil then
    if type(fields.link) ~= "string" then error("rex.tui.style: link must be a string, got " .. type(fields.link), 2) end
    -- what follows the bar is the address for the host to write as osc 8
    if fields.link ~= "" then sgr = sgr .. "|" .. fields.link end
  end
  return setmetatable({ sgr = sgr }, STYLE)
end

local function whole(value, name, method)
  if type(value) ~= "number" or value % 1 ~= 0 then
    error("frame:" .. method .. ": " .. name .. " must be a whole number, got " .. tostring(value), 3)
  end
  return value
end

local FRAME = {}
FRAME.__index = FRAME

-- ops are collected for the host: { x, row, text, sgr } writes text, { 0, row, rows, sgr } fills rows, and with a
-- true at the end adds a style to them. a frame narrower than the block gives its first and last column after sgr
local function new_frame(ops, scrolls, top, left, width, height, narrow)
  return setmetatable({ width = width, height = height, _top = top, _left = left, _narrow = narrow, _ops = ops,
    _scrolls = scrolls }, FRAME)
end

local function put(frame, x, row, text, sgr)
  local ops = frame._ops
  ops.used = true
  if row >= 1 and row <= frame.height and x <= frame.width then
    local op = { frame._left + x, frame._top + row, text, sgr or "" }
    if frame._narrow then op[5], op[6] = frame._left + 1, frame._left + frame.width end
    ops[#ops + 1] = op
  end
end

local function put_rows(frame, row, rows, sgr, add)
  frame._ops.used = true
  if rows < 1 or frame.width < 1 then return end
  local op = { 0, frame._top + row, rows, sgr }
  if frame._narrow or add then op[5], op[6], op[7] = frame._left + 1, frame._left + frame.width, add end
  frame._ops[#frame._ops + 1] = op
end

function FRAME:print(x, y, ...)
  whole(x, "x", "print")
  whole(y, "y", "print")
  self._ops.used = true
  local n, i, style = select("#", ...), 1, nil
  while i <= n do
    local v = select(i, ...)
    local mt = type(v) == "table" and getmetatable(v)
    if mt == STYLE and not style and i < n then
      style = v
    else
      local text, sgr
      if type(v) == "string" or type(v) == "number" then text, sgr = tostring(v), style and style.sgr
      elseif mt == SPAN then text, sgr = v.text, v.sgr
      else error("frame:print: argument " .. i + 2 .. " must be a string, a number or a span, got "
        .. (mt == STYLE and "a style, call it with the text" or type(v)), 2) end
      if y >= 1 and y <= self.height then
        put(self, x, y, text, sgr)
        x = math.min(x + columns(text), self.width + 1)
      end
      style = nil
    end
    i = i + 1
  end
  return x
end

function FRAME:print_right(y, ...)
  whole(y, "y", "print_right")
  local width = 0
  for i = 1, select("#", ...) do
    local v = select(i, ...)
    if type(v) == "string" or type(v) == "number" then width = width + columns(tostring(v))
    elseif type(v) == "table" and getmetatable(v) == SPAN then width = width + columns(v.text) end
  end
  return self:print(self.width - width + 1, y, ...)
end

function FRAME:fill(style)
  if style ~= nil and getmetatable(style) ~= STYLE then error("frame:fill takes a style from rex.tui.style", 2) end
  put_rows(self, 1, self.height, style and style.sgr or "")
end

function FRAME:apply(style)
  if getmetatable(style) ~= STYLE then error("frame:apply takes a style from rex.tui.style", 2) end
  if style.sgr ~= "" then put_rows(self, 1, self.height, style.sgr, true) end
end

local function part(frame, top, left, width, height)
  return new_frame(frame._ops, frame._scrolls, frame._top + top, frame._left + left, width, height,
    frame._narrow or width < frame.width)
end

function FRAME:row(i)
  whole(i, "i", "row")
  return part(self, i - 1, 0, self.width, (i >= 1 and i <= self.height) and 1 or 0)
end

-- each cut gives both pieces, the upper or left one first
local function cut_at(name, size, from_end)
  FRAME[name] = function(self, n)
    if type(n) ~= "number" or n ~= n then error("frame:" .. name .. ": n must be a number, got " .. type(n), 2) end
    n = math.max(0, math.min(math.floor(n), self[size]))
    local first = from_end and self[size] - n or n
    if size == "height" then
      return part(self, 0, 0, self.width, first), part(self, first, 0, self.width, self.height - first)
    end
    return part(self, 0, 0, first, self.height), part(self, 0, first, self.width - first, self.height)
  end
end

cut_at("cut_top", "height")
cut_at("cut_bottom", "height", true)
cut_at("cut_left", "width")
cut_at("cut_right", "width", true)

local HINTS = {}
HINTS.__index = HINTS
HINTS.__tostring = function() return "frame:hints" end

-- the key of the hint at a cell of the block, as a mouse event gives it
function HINTS:at(x, y)
  if y ~= self.y then return nil end
  for _, h in ipairs(self) do
    if x >= h.from and x <= h.to then return h.key end
  end
end

function FRAME:hints(list)
  if type(list) ~= "table" then error("frame:hints takes a list of { key, label }", 2) end
  local x = 1
  self._ops.used = true
  local bold, dim = rex.tui.style{ bold = true }, rex.tui.style{ dim = true }
  local drawn = setmetatable({ y = self.height > 0 and self._top + 1 or nil }, HINTS)
  for n, h in ipairs(list) do
    if type(h) ~= "table" or type(h.key) ~= "string" then error("frame:hints: hint " .. n .. " needs a key", 2) end
    if n > 1 then x = self:print(x, 1, " ", dim("\194\183"), " ") end
    local from = x
    x = self:print(x, 1, bold(h.key))
    if h.label and h.label ~= "" then x = self:print(x, 1, dim(" " .. tostring(h.label))) end
    if x > from then drawn[#drawn + 1] = { key = h.key, from = self._left + from, to = self._left + x - 1 } end
  end
  return drawn
end

local LIST = {}
LIST.__index = LIST
LIST.__tostring = function() return "rex.tui.list" end

local function index_of(value, name, method)
  if type(value) ~= "number" or value ~= value then
    error("list:" .. method .. ": " .. name .. " must be a number, got " .. type(value), 3)
  end
  return math.floor(value)
end

function LIST:move(selected, n)
  local at = index_of(selected == nil and self.selected or selected or 0, "selected", "move") + index_of(n, "n", "move")
  return math.max(1, math.min(at, self.count))
end

-- x and y are cells of the block, as a mouse event gives them
function LIST:at(x, y)
  local row = index_of(y, "y", "at") - self._y
  x = index_of(x, "x", "at") - self._x
  if x < 1 or x > self.width or row < 1 or row > self.height then return nil end
  local i = self.top + row - 1
  return i <= self.count and i or nil
end

function LIST:scroll(n)
  self.top = math.max(1, math.min(self.top + index_of(n, "n", "scroll"), self.count - self.height + 1))
  self._scrolled = true
end

local function pieces(cell, out)
  local mt = type(cell) == "table" and getmetatable(cell)
  if mt == SPAN then out[#out + 1] = { cell.text, cell.sgr }
  elseif type(cell) == "table" and mt ~= STYLE then
    for _, part_of in ipairs(cell) do pieces(part_of, out) end
  elseif type(cell) == "string" or type(cell) == "number" then out[#out + 1] = { tostring(cell), "" }
  elseif cell ~= nil then
    error("frame:list: a cell must be a string, a number, a span or a list of those, got "
      .. (mt == STYLE and "a style, call it with the text" or type(cell)), 3)
  end
  return out
end

local function cells_of(item, columns_given)
  if type(item) ~= "table" or getmetatable(item) == SPAN then return { item } end
  if item.text ~= nil and item[1] == nil then
    local style = item.style
    return { setmetatable({ text = tostring(item.text), sgr = type(style) == "table" and style.sgr or style == "bold" and "1"
      or style == "dim" and "2" or style == "reverse" and "7" or style == "accent" and "36" or "" }, SPAN) }
  end
  if not columns_given and item[2] ~= nil and not warned.list_columns then
    warned.list_columns = true
    rex.log("warn", "frame:list: rows of several cells need columns in rex")
  end
  return item
end

local function column_of(c, n)
  if c == nil or c == "auto" then return {} end
  if type(c) == "number" then return { width = math.max(0, math.floor(c)) } end
  if type(c) ~= "table" then error("frame:list: column " .. n .. ' must be a width, "auto" or a table, got ' .. tostring(c), 3) end
  for _, field in ipairs{ "width", "min_width", "max_width" } do
    if c[field] ~= nil and type(c[field]) ~= "number" and not (field == "width" and c[field] == "auto") then
      error("frame:list: column " .. n .. ": " .. field .. " must be a number, got " .. type(c[field]), 3)
    end
  end
  if c.align ~= nil and c.align ~= "left" and c.align ~= "right" then
    error("frame:list: column " .. n .. ': align must be "left" or "right"', 3)
  end
  return { width = type(c.width) == "number" and math.max(0, math.floor(c.width)) or nil, right = c.align == "right",
    low = math.max(0, math.floor(c.min_width or 0)), high = c.max_width and math.floor(c.max_width) }
end

local function width_of(cell)
  local width = 0
  for _, piece in ipairs(pieces(cell, {})) do width = width + columns(piece[1]) end
  return width
end

-- a longer list is measured by its rows in view, as making every row on each draw would be slow
local MEASURED = 500

local function widths_of(list, room, first, last, cells)
  local out, loose, used = {}, {}, 0
  for n, c in ipairs(list) do
    out[n] = c.width or 0
    if not c.width then loose[#loose + 1] = n end
  end
  if loose[1] then
    for i = first, last do
      local row = cells(i)
      for _, n in ipairs(loose) do
        if row[n] ~= nil then out[n] = math.max(out[n], width_of(row[n])) end
      end
    end
  end
  for _, n in ipairs(loose) do out[n] = math.max(list[n].low or 0, math.min(out[n], list[n].high or math.huge)) end
  for n = 1, #out do used = used + out[n] + (n > 1 and 1 or 0) end
  while used > room do
    local widest
    for _, n in ipairs(loose) do
      if out[n] > math.max(1, list[n].low or 0) and (not widest or out[n] >= out[widest]) then widest = n end
    end
    if not widest then break end
    out[widest], used = out[widest] - 1, used - 1
  end
  return out
end

function FRAME:list(t)
  if type(t) ~= "table" or type(t.items) ~= "table" then error("frame:list takes a table, as frame:list{ items = items }", 2) end
  if t.columns ~= nil and type(t.columns) ~= "table" then
    error("frame:list: columns must be a table, got " .. type(t.columns), 2)
  end
  self._ops.used = true
  local rows, total = self.height, #t.items
  local chosen = tonumber(t.selected) or 0
  local place = self._left == 0 and self._top or self._top .. "," .. self._left
  local before = getmetatable(t.last or 0) == LIST and t.last or nil
  local top = before and before.top - 1 or self._scrolls[place] or 0
  -- a list that was scrolled stays there until another item is selected
  local held = before and before._scrolled and before.selected == t.selected
  if chosen >= 1 and rows >= 1 and not held then top = math.max(math.min(top, chosen - 1), chosen - rows) end
  top = math.max(0, math.min(top, total - rows))
  self._scrolls[place] = top
  local list = setmetatable({ top = top + 1, height = rows, width = self.width, count = total, selected = t.selected,
    _x = self._left, _y = self._top, _scrolled = held }, LIST)
  if rows < 1 then return list end

  local made = {}
  local function cells(i)
    if not made[i] then
      local item = t.items[i]
      if t.row then item = t.row(item, i) end
      made[i] = cells_of(item, t.columns)
    end
    return made[i]
  end
  local last, count = math.min(total, top + rows), t.columns and #t.columns or 1
  if not t.columns then
    for i = top + 1, last do count = math.max(count, #cells(i)) end
  end
  local layout = {}
  for n = 1, count do layout[n] = column_of(t.columns and t.columns[n], n) end
  if count == 1 and not t.columns then layout[1].width = self.width end
  local all = total <= MEASURED
  local widths = widths_of(layout, self.width, all and 1 or top + 1, all and total or last, cells)
  for i = top + 1, last do
    local y, x, row = i - top, 1, cells(i)
    for n = 1, count do
      local left = widths[n]
      local at = x
      if layout[n].right and row[n] ~= nil then at = x + math.max(0, left - width_of(row[n])) end
      for _, piece in ipairs(row[n] ~= nil and pieces(row[n], {}) or {}) do
        if left < 1 then break end
        local text = columns(piece[1]) > left and rex.text.truncate(piece[1], left) or piece[1]
        put(self, at, y, text, piece[2])
        at, left = at + columns(text), left - columns(text)
      end
      x = x + widths[n] + 1
    end
    if i == chosen then
      local style = t.selected_style
      put_rows(self, y, 1, type(style) == "table" and style.sgr or type(style) == "string" and cells_of{ text = "", style = style }[1].sgr
        or "7", true)
    end
  end
  return list
end

-- ---- the text field and the text view

local DIM, ELLIPSIS, REPLACEMENT = "2", "\226\128\166", "\239\191\189"

local function without_controls(value, name, level)
  if type(value) == "number" then value = tostring(value) end
  if type(value) ~= "string" then error(name .. ": text must be a string, got " .. type(value), level + 1) end
  return (value:gsub("\194[\128-\159]", ""):gsub("%c", ""))
end

local function is_word(g) return g:find("^[%w\128-\255]") ~= nil end
local function is_blank(g) return g == " " end

local function word_left(g, at)
  while at > 0 and not is_word(g[at]) do at = at - 1 end
  while at > 0 and is_word(g[at]) do at = at - 1 end
  return at
end

local function word_right(g, at)
  while at < #g and not is_word(g[at + 1]) do at = at + 1 end
  while at < #g and is_word(g[at + 1]) do at = at + 1 end
  return at
end

local fields = setmetatable({}, { __mode = "k" })
local views = setmetatable({}, { __mode = "k" })

local function insert(f, text)
  local head, tail = {}, {}
  for i = 1, f.at do head[#head + 1] = f.g[i] end
  for i = f.at + 1, #f.g do tail[#tail + 1] = f.g[i] end
  local before = table.concat(head) .. text
  f.g = clusters(before .. table.concat(tail))
  f.at = math.min(#clusters(before), #f.g)
end

-- removes the clusters after from up to to, and returns them
local function cut(f, from, to)
  local out = {}
  for _ = from + 1, to do out[#out + 1] = table.remove(f.g, from + 1) end
  f.at = from
  return table.concat(out)
end

local function kill(f, from, to)
  local text = cut(f, from, to)
  if text ~= "" then f.killed = text end
end

local EDIT = {
  left = function(f) f.at = math.max(0, f.at - 1) end,
  right = function(f) f.at = math.min(#f.g, f.at + 1) end,
  home = function(f) f.at = 0 end,
  ["end"] = function(f) f.at = #f.g end,
  wordleft = function(f) f.at = word_left(f.g, f.at) end,
  wordright = function(f) f.at = word_right(f.g, f.at) end,
  backspace = function(f) if f.at > 0 then cut(f, f.at - 1, f.at) end end,
  delete = function(f) if f.at < #f.g then cut(f, f.at, f.at + 1) end end,
  killword = function(f) kill(f, word_left(f.g, f.at), f.at) end,
  killnext = function(f) kill(f, f.at, word_right(f.g, f.at)) end,
  killblank = function(f)
    local at = f.at
    while at > 0 and is_blank(f.g[at]) do at = at - 1 end
    while at > 0 and not is_blank(f.g[at]) do at = at - 1 end
    kill(f, at, f.at)
  end,
  killstart = function(f) kill(f, 0, f.at) end,
  killend = function(f) local at = f.at; kill(f, at, #f.g) end,
  yank = function(f) if f.killed then insert(f, f.killed) end end,
}

local EDIT_KEYS = {
  left = "left", ["shift+left"] = "left", ["ctrl+b"] = "left", right = "right", ["shift+right"] = "right",
  ["ctrl+f"] = "right", home = "home", ["ctrl+a"] = "home", ["end"] = "end", ["ctrl+e"] = "end",
  ["alt+left"] = "wordleft", ["ctrl+left"] = "wordleft", ["alt+b"] = "wordleft", ["alt+right"] = "wordright",
  ["ctrl+right"] = "wordright", ["alt+f"] = "wordright", backspace = "backspace", ["ctrl+h"] = "backspace",
  ["shift+backspace"] = "backspace", ["ctrl+backspace"] = "backspace", delete = "delete", ["ctrl+d"] = "delete",
  ["alt+delete"] = "delete", ["ctrl+delete"] = "delete", ["shift+delete"] = "delete", ["alt+backspace"] = "killword",
  ["alt+d"] = "killnext", ["ctrl+w"] = "killblank", ["ctrl+u"] = "killstart", ["ctrl+k"] = "killend", ["ctrl+y"] = "yank",
}
for _, mod in ipairs{ "alt+", "ctrl+", "shift+" } do
  EDIT_KEYS[mod .. "home"], EDIT_KEYS[mod .. "end"] = "home", "end"
end

local function event_key(ev, name)
  if type(ev) ~= "table" then error(name .. ": takes the ev that key(self, ev) receives, got " .. type(ev), 3) end
  return type(ev.key) == "string" and ev.key or "", type(ev.text) == "string" and ev.text or ""
end

local FIELD = {}
local field_methods = {
  insert = function(self, text)
    insert(fields[self], without_controls(text, "field:insert", 2))
  end,
  key = function(self, ev)
    local f = fields[self]
    local key, text = event_key(ev, "field:key")
    if text ~= "" and not key:find("ctrl+", 1, true) and not key:find("alt+", 1, true) and not key:find("cmd+", 1, true) then
      insert(f, without_controls(text, "field:key", 2))
      return true
    end
    local edit = EDIT[EDIT_KEYS[key] or ""]
    if edit then edit(f) end
    return edit ~= nil
  end,
}
FIELD.__tostring = function() return "rex.tui.field" end
FIELD.__index = function(self, k)
  if k == "text" then return table.concat(fields[self].g) end
  return field_methods[k]
end
FIELD.__newindex = function(self, k, v)
  if k ~= "text" then error('a field has no "' .. tostring(k) .. '" to set, only text', 2) end
  local f = fields[self]
  f.g = clusters(without_controls(v, "field.text", 2))
  f.at = #f.g
end

local function view_text(v, value, level)
  if type(value) == "number" then value = tostring(value) end
  if type(value) ~= "string" then error("text_view.text: text must be a string, got " .. type(value), level + 1) end
  local lines = {}
  for line in (value .. "\n"):gmatch("([^\n]*)\n") do lines[#lines + 1] = line end
  if lines[#lines] == "" then lines[#lines] = nil end
  v.text, v.lines, v.rows = value, lines, nil
end

local function printable(line)
  line = line:gsub("\r$", "")
  if not line:find("%c") and not line:find("\194[\128-\159]") then return line end
  local out, col = {}, 0
  for c in line:gmatch(UTF8) do
    local ch = c
    if ch == "\t" then ch = string.rep(" ", 8 - col % 8)
    elseif ch:find("^%c") or ch:find("^\194[\128-\159]") then ch = REPLACEMENT end
    col = col + columns(ch)
    out[#out + 1] = ch
  end
  return table.concat(out)
end

-- the rows a line takes, broken at spaces when wrap is on
local function broken(line, width, wrap, out)
  if not line:find("[\128-\255]") then
    repeat
      if #line <= width then out[#out + 1] = line return end
      if not wrap then out[#out + 1] = line:sub(1, width) return end
      local at = width + 1
      if line:sub(at, at) ~= " " then
        local space = line:sub(1, width):match("^.*() ")
        at = space and line:sub(1, space - 1):find("%S") and space or width + 1
      end
      out[#out + 1] = (line:sub(1, at - 1):gsub(" +$", ""))
      line = line:sub(at):gsub("^ +", "")
    until line == ""
    return
  end
  local g, first, continued = clusters(line), 1, false
  while first <= #g do
    if continued then
      while g[first] == " " do first = first + 1 end
      if first > #g then return end
    end
    local used, last, space, seen = 0, first - 1, nil, false
    while last < #g and used + columns(g[last + 1]) <= width do
      last = last + 1
      used = used + columns(g[last])
      if g[last] ~= " " then seen = true elseif seen then space = last end
    end
    if last < first then last = first end
    if wrap and last < #g and g[last + 1] ~= " " and space then last = space end
    out[#out + 1] = (table.concat(g, "", first, last):gsub(" +$", ""))
    if not wrap then return end
    first, continued = last + 1, true
  end
  if not continued then out[#out + 1] = "" end
end

function rex.text.wrap(text, width)
  if type(text) == "number" then text = tostring(text) end
  if type(text) ~= "string" then error("rex.text.wrap: text must be a string, got " .. type(text), 2) end
  if type(width) ~= "number" or width ~= width then error("rex.text.wrap: width must be a number, got " .. type(width), 2) end
  local out = {}
  for line in (text .. "\n"):gmatch("([^\n]*)\n") do broken(line, math.max(1, math.floor(width)), true, out) end
  return out
end

local function rows_of(v, width)
  if v.rows and v.width == width and v.wrapped == v.wrap then return v.rows end
  local out, starts = {}, {}
  for n, line in ipairs(v.lines) do
    starts[#out + 1] = n
    broken(printable(line), width, v.wrap, out)
  end
  v.rows, v.starts, v.width, v.wrapped = out, starts, width, v.wrap
  return out
end

local function scroll_to(v, top)
  if v.width then top = math.min(top, #rows_of(v, v.width) - v.height) end
  v.top = math.max(0, math.floor(top))
end

local VIEW_KEYS = {
  up = -1, k = -1, down = 1, j = 1, pageup = "-page", b = "-page", ["ctrl+b"] = "-page", pagedown = "page",
  space = "page", ["ctrl+f"] = "page", ["ctrl+u"] = "-half", ["ctrl+d"] = "half", home = "top", g = "top",
  ["end"] = "bottom", G = "bottom",
}
for _, mod in ipairs{ "alt+", "ctrl+", "shift+" } do
  VIEW_KEYS[mod .. "up"], VIEW_KEYS[mod .. "down"] = -1, 1
  VIEW_KEYS[mod .. "home"], VIEW_KEYS[mod .. "end"] = "top", "bottom"
end

local VIEW = {}
local view_methods = {
  scroll = function(self, n)
    if type(n) ~= "number" then error("text_view:scroll: n must be a number, got " .. type(n), 2) end
    scroll_to(views[self], views[self].top + n)
  end,
  key = function(self, ev)
    local v = views[self]
    local by = VIEW_KEYS[(event_key(ev, "text_view:key"))]
    if not by then return false end
    local page, half = math.max(1, v.height), math.max(1, math.floor(v.height / 2))
    local top = by == "top" and 0 or by == "bottom" and math.huge
    if by == "bottom" and not v.width then top = v.top end
    scroll_to(v, top or v.top + (by == "page" and page or by == "-page" and -page or by == "half" and half
      or by == "-half" and -half or by))
    return true
  end,
}
VIEW.__tostring = function() return "rex.tui.text_view" end
VIEW.__index = function(self, k)
  local v = views[self]
  if k == "text" then return v.text end
  if k == "wrap" then return v.wrap end
  if k == "line_numbers" then return v.numbers end
  if k == "line_count" then return #v.lines end
  return view_methods[k]
end
VIEW.__newindex = function(self, k, value)
  local v = views[self]
  if k == "text" then return view_text(v, value, 2) end
  if k == "line_numbers" then
    v.numbers = value and true or false
    return
  end
  if k ~= "wrap" then error('a text_view has no "' .. tostring(k) .. '" to set, only text, wrap and line_numbers', 2) end
  v.wrap = value and true or false
end

local function known_fields(name, t, known)
  if t == nil then return {} end
  if type(t) ~= "table" then error(name .. " takes a table, got " .. type(t), 3) end
  local unknown = {}
  for k in pairs(t) do
    if not known[k] then unknown[#unknown + 1] = '"' .. tostring(k) .. '"' end
  end
  table.sort(unknown)
  if unknown[1] and not warned[name] then
    warned[name] = true
    local text = name .. ": ignored unknown fields: " .. table.concat(unknown, ", ")
    if loading then issue("warning", text) else rex.log("warn", text) end
  end
  return t
end

function rex.tui.field(t)
  t = known_fields("rex.tui.field", t, { text = true })
  local text = t.text ~= nil and without_controls(t.text, "rex.tui.field", 2) or ""
  local self = setmetatable({}, FIELD)
  local g = clusters(text)
  fields[self] = { g = g, at = #g, from = 0 }
  return self
end

function rex.tui.text_view(t)
  t = known_fields("rex.tui.text_view", t, { text = true, wrap = true, line_numbers = true })
  local v = { top = 0, height = 10, wrap = t.wrap ~= false, numbers = t.line_numbers and true or false }
  view_text(v, t.text ~= nil and t.text or "", 2)
  local self = setmetatable({}, VIEW)
  views[self] = v
  return self
end

-- one line, scrolled no further than the cursor needs, with a mark on each side that has more
function FRAME:field(field)
  local f = fields[field]
  if not f then error("frame:field: takes a field from rex.tui.field, got " .. type(field), 2) end
  self._ops.used = true
  if self.height < 1 or self.width < 1 then return end
  local g, at, width = f.g, f.at, self.width
  local wide = {}
  for i = 1, #g do wide[i] = columns(g[i]) end
  if at == #g then wide[#g + 1] = 1 end
  local count = #wide
  local rest = {}
  rest[count + 1] = 0
  for i = count, 1, -1 do rest[i] = rest[i + 1] + wide[i] end
  local function room(from) return width - (from > 0 and 1 or 0) end
  -- the last cluster that fits when the window starts after from
  local function last(from)
    local space = room(from)
    if rest[from + 1] <= space then return count end
    local i, used = from, 0
    while i < count and used + wide[i + 1] <= space - 1 do i = i + 1; used = used + wide[i] end
    return i
  end
  local from = math.min(f.from, at)
  while from < at and last(from) < at + 1 do from = from + 1 end
  while from > 0 and rest[from] <= room(from - 1) do from = from - 1 end
  f.from = from
  local upto = last(from)
  local x = 1
  if from > 0 then
    put(self, x, 1, ELLIPSIS, DIM)
    x = 2
  end
  local shown = table.concat(g, "", from + 1, math.min(upto, #g))
  if shown ~= "" then put(self, x, 1, shown, "") end
  local cursor = x
  for i = from + 1, at do cursor = cursor + wide[i] end
  if cursor <= width then self._ops[#self._ops + 1] = { self._left + cursor, self._top + 1, false, "7" } end
  if upto < count then
    for i = from + 1, upto do x = x + wide[i] end
    put(self, x, 1, ELLIPSIS, DIM)
  end
end

function FRAME:text_view(view)
  local v = views[view]
  if not v then error("frame:text_view: takes a view from rex.tui.text_view, got " .. type(view), 2) end
  self._ops.used = true
  if self.height < 1 or self.width < 1 then return end
  v.height = self.height
  local gutter = v.numbers and #tostring(#v.lines) + 1 or 0
  if gutter >= self.width then gutter = 0 end
  local rows = rows_of(v, self.width - gutter)
  v.top = math.max(0, math.min(v.top, #rows - self.height))
  for i = 1, math.min(self.height, #rows - v.top) do
    local number = gutter > 0 and v.starts[v.top + i]
    if number then put(self, gutter - #tostring(number), i, tostring(number), DIM) end
    if rows[v.top + i] ~= "" then put(self, gutter + 1, i, rows[v.top + i], "") end
  end
end

function rex.tui.text(value, opts)
  opts = opts or {}
  return { kind = "text", text = tostring(value), wrap = opts.wrap, style = opts.style }
end

function rex.tui.list(t)
  return { kind = "list", items = t.items or {}, selected = t.selected, count = t.count, row = t.row }
end

function rex.tui.input(t)
  return { kind = "input", label = t.label, value = t.value }
end

function rex.tui.hints(list)
  return { kind = "hints", hints = list }
end

-- a list longer than this goes to the host without its rows, which then asks for the ones in view
local LONG_LIST = 100

local function without_rows(tree)
  if type(tree) ~= "table" then return plain(tree), {} end
  local rows = {}
  local function cut(node, at)
    if type(node) ~= "table" or node.kind ~= "list" then return plain(node) end
    local items, row, total = node.items, node.row, node.count
    if type(row) ~= "function" then
      if type(items) ~= "table" or #items <= LONG_LIST then return plain(node) end
      total, row = #items, function(i) return items[i] end
    end
    rows[at] = row
    total = tonumber(total) or 0
    return { kind = "list", selected = plain(node.selected), total = total >= 1 and total < math.huge and math.floor(total) or 0 }
  end
  if tree.kind then return cut(tree, 1), rows end
  local out = {}
  for k, node in pairs(tree) do out[k] = cut(node, k) end
  return out, rows
end

local function add_rows(view, rows, want)
  for _, w in ipairs(want) do
    local items = {}
    for i = w.from, w.to do
      local item = rows[w.at](i)
      items[#items + 1] = item == nil and "" or plain(item)
    end
    local node = view.kind and view or view[w.at]
    node.first, node.items = w.from, items
  end
end

local drawing = false

local function fs(op, msg)
  if drawing then error("rex.fs cannot be used in draw", 3) end
  return answer(request("fs_" .. op, msg))
end

rex.fs = {
  list = function(path) return fs("list", { path = path }) end,
  stat = function(path, opts) return fs("stat", { path = path, follow = opts and opts.follow }) end,
  read = function(path) return fs("read", { path = path }) end,
  write = function(path, data) return fs("write", { path = path, data = data }) end,
  mkdir = function(path, opts) return fs("mkdir", { path = path, exclusive = opts and opts.exclusive }) end,
  remove = function(path, opts) return fs("remove", { path = path, recursive = opts and opts.recursive }) end,
  symlink = function(target, path) return fs("symlink", { target = target, path = path }) end,
  exists = function(path) return fs("exists", { path = path }) end,
  realpath = function(path) return fs("realpath", { path = path }) end,
  home_dir = function() return answer(request("fs_home")) end,
  -- the configuration file's folder, and nil in a script
  script_dir = function()
    if boot.mode ~= "config" and MODE ~= "config" or not boot.config then return nil end
    return boot.config:match("^(.*)/[^/]*$") or "."
  end,
}

local profile

local function sample()
  local p = profile
  if not p then return end
  local count = math.floor((os.clock() - p.clock) / p.interval)
  if count < 1 then return end
  p.clock = p.clock + count * p.interval
  local top, seen = nil, {}
  for level = 2, 60 do
    local info = debug.getinfo(level, "nSl")
    if not info then break end
    if info.source ~= SELF and info.what ~= "C" then
      local key = info.short_src .. ":" .. (info.linedefined or 0)
      local f = p.functions[key]
      if not f then
        f = { name = info.name or (info.what == "main" and "main" or "?"), source = info.short_src, line = info.linedefined,
          self = 0, total = 0 }
        p.functions[key] = f
      end
      if not top then
        top = info
        f.self = f.self + count
      end
      if not seen[key] then
        seen[key] = true
        f.total = f.total + count
      end
    end
  end
  if not top then return end
  p.samples = p.samples + count
  local key = top.short_src .. ":" .. top.currentline
  local line = p.lines[key] or { source = top.short_src, line = top.currentline, samples = 0 }
  line.samples = line.samples + count
  p.lines[key] = line
end

local function sorted(found, field)
  local out = {}
  for _, v in pairs(found) do out[#out + 1] = v end
  table.sort(out, function(a, b) return a[field] > b[field] end)
  return out
end

rex.profile = {}

function rex.profile.start(opts)
  if profile then error("rex.profile.start: a profile is already running", 2) end
  local interval = opts and opts.interval or 0.001
  if type(interval) ~= "number" then error("rex.profile.start: interval is a number of seconds", 2) end
  local started = request("now").v
  -- compiled traces never call the hook
  if jit then
    jit.off()
    jit.flush()
  end
  profile = { interval = math.max(interval, 0.0001), samples = 0, lines = {}, functions = {}, started = started,
    clock = os.clock() }
  debug.sethook(sample, "", 100)
end

function rex.profile.stop()
  local p = profile
  if not p then return nil end
  debug.sethook()
  profile = nil
  if jit then jit.on() end
  return { duration = request("now").v - p.started, interval = p.interval, samples = p.samples, dropped = 0,
    lines = sorted(p.lines, "samples"), functions = sorted(p.functions, "self") }
end

local plugins, plugin_order, broken_plugins = {}, {}, {}

-- package.path as it was at each rex.plugin: a plugin manager may take its folders off again
local search_paths = {}

do
  local PLUGIN_FIELDS = { name = true, command = true, module = true, env = true, settings = true, enabled = true, flavors = true, probe = true }

  local function plugin_flavors(name, list)
    if list == nil then
      return { { flavor = "dactyl.plugin." .. name:gsub("%-", "_") } }
    end
    if type(list) ~= "table" or #list == 0 then return nil end
    local out = {}
    for _, entry in ipairs(list) do
      if type(entry) == "string" then entry = { flavor = entry } end
      local flavor = type(entry) == "table" and entry.flavor
      if type(flavor) ~= "string" or not flavor:match("^[a-z0-9_]+%.[a-z0-9_%.]+$") or flavor:match("^com%.superlogical%.terminal") then
        return nil
      end
      out[#out + 1] = { flavor = flavor, title = entry.title, description = entry.description, options_schema = entry.options_schema }
    end
    return out
  end

  -- a list of strings when list is set, else names to strings
  local function strings(t, list)
    if type(t) ~= "table" then return false end
    local n = 0
    for k, v in pairs(t) do
      n = n + 1
      if type(v) ~= "string" or (not list and type(k) ~= "string") then return false end
    end
    return not list or n == #t
  end

  local function module_path(name)
    local part = name:gsub("%.", "/"):gsub("%%", "%%%%")
    for template in package.path:gmatch("[^;]+") do
      local path = template:gsub("%?", part)
      -- a relative folder is wherever the server happened to start
      local f = path:sub(1, 1) == "/" and io.open(path, "r")
      if f then
        f:close()
        return path
      end
    end
  end

  -- the fields and their rules are the ones rex 1.1.0-preview.4 reports on. flavors and probe are dactyl's own
  local function declare_plugin(_, def)
    if not loading then error("rex.plugin only works while the file loads", 2) end
    local at = where()
    if type(def) ~= "table" then return issue("warning", "rex.plugin: expected a table, got " .. type(def), at) end
    local name = def.name
    local function refuse(why)
      if type(name) == "string" then broken_plugins[#broken_plugins + 1] = name end
      issue("warning", "rex.plugin" .. (type(name) == "string" and " " .. name or "") .. ": " .. why .. ", so the entry is left out", at)
    end
    local unknown = {}
    for k in pairs(def) do
      if not PLUGIN_FIELDS[k] then unknown[#unknown + 1] = tostring(k) end
    end
    table.sort(unknown)
    if unknown[1] then return refuse("unknown field " .. table.concat(unknown, ", ")) end
    if type(name) ~= "string" or #name > 64 or not (name:match("^[a-z0-9]$") or name:match("^[a-z0-9][a-z0-9_%.%-]*[a-z0-9]$")) then
      return refuse("name is lowercase letters, digits, dots, dashes and underscores, up to 64")
    end
    local command, module = def.command, def.module
    if (command == nil) == (module == nil) then return refuse("give one of command or module") end
    if command ~= nil then
      if not strings(command, true) or not command[1] then return refuse("command is a list of strings, the program first") end
      if command[1]:sub(1, 1) ~= "/" then return refuse("the program in command must be an absolute path") end
    elseif type(module) ~= "string" then
      return refuse("module is the name of a lua file beside this one")
    end
    if def.env ~= nil and not strings(def.env) then return refuse("env maps names to strings") end
    if def.enabled ~= nil and type(def.enabled) ~= "boolean" then return refuse("enabled is true or false") end
    if def.probe ~= nil and type(def.probe) ~= "boolean" then return refuse("probe is true or false") end
    if def.settings ~= nil and (type(def.settings) ~= "table" or not pcall(json.encode, plain(def.settings))) then
      return refuse("settings is a table of json values")
    end
    if plugins[name] then
      return issue("warning", "rex.plugin " .. name .. ": " .. plugins[name].source .. " already uses the name, so the entry is left out", at)
    end
    local found = { name = name, command = command, module = module, env = def.env, settings = plain(def.settings),
      enabled = def.enabled ~= false, source = at }
    if command then
      found.flavors = plugin_flavors(name, def.flavors)
      if not found.flavors or not pcall(json.encode, plain(found.flavors)) then
        return refuse("flavors lists dotted lowercase names such as example.demo.clock")
      end
      found.probe = def.probe
      if def.flavors ~= nil then found.probe = false end
    elseif def.flavors ~= nil then
      return refuse("a module declares its own flavors with rex.block_type")
    elseif def.probe ~= nil then
      return refuse("probe is for a command, a module has no program to start")
    else
      found.module_file = boot.config and module_path(module)
      if not found.module_file then return refuse("there is no " .. module .. ".lua beside the configuration file or on package.path") end
      found.managed = managing and managing.name
    end
    search_paths[name] = package.path
    plugin_order[#plugin_order + 1] = name
    plugins[name] = found
  end

  rex.plugin = setmetatable({
    restart = function(arg)
      local name = type(arg) == "table" and arg.name or arg
      if type(name) ~= "string" then error("rex.plugin.restart: expected a plugin's name", 2) end
      return call("server.plugin_restart", { name = name })
    end,
  }, { __call = declare_plugin })
end

function rex.action(def)
  if not loading then error("rex.action only works while the file loads", 2) end
  local at = where()
  if type(def) ~= "table" then return issue("error", "rex.action: expected a table, got " .. type(def), at) end
  if type(def.name) ~= "string" or not def.name:match("^[a-z0-9_]+$") then
    return issue("error", "rex.action: name must be lowercase letters, digits and underscores", at)
  end
  if type(def.title) ~= "string" then return issue("error", "rex.action: title is required", at) end
  if type(def.run) ~= "function" then return issue("error", "rex.action: run must be a function", at) end
  if type(def.args) == "table" and def.args.type == nil then
    for k, v in pairs(def.args) do
      if type(v) ~= "string" or not ARG_TYPES[(v:gsub("%?$", ""))] then
        return issue("error", "rex.action: unknown type for argument " .. tostring(k), at)
      end
    end
  end
  if actions[def.name] then
    issue("warning", "rex.action: " .. def.name .. " is defined twice, the later one wins", at)
  else
    action_order[#action_order + 1] = def.name
  end
  actions[def.name] = {
    name = def.name, title = def.title, run = def.run, description = def.description,
    category = def.category or "Actions", keywords = def.keywords, args = def.args,
    repeats = def.repeats and true or nil, source = at, managed = managing and managing.name,
  }
end

local function type_ok(value, want)
  if want == "any" then return true end
  if want == "string" then return type(value) == "string" end
  if want == "number" then return type(value) == "number" end
  if want == "integer" then return type(value) == "number" and value % 1 == 0 end
  if want == "boolean" then return type(value) == "boolean" end
  if want == "array" then return type(value) == "table" and (next(value) == nil or array_length(value) ~= nil) end
  if want == "object" then return type(value) == "table" end
  return true
end

local function check_args(action, args)
  local spec = action.args
  if type(spec) ~= "table" then return end
  if spec.type ~= nil then return request("check_args", { args = plain(args), schema = plain(spec) }).v end
  local names = {}
  for k, v in pairs(spec) do names[#names + 1] = k .. (v:match("%?$") and "?" or "") end
  table.sort(names)
  for k, v in pairs(args) do
    local want = spec[k]
    if not want then
      return string.format('no argument named "%s"; the action takes %s', tostring(k), table.concat(names, ", "))
    end
    if not type_ok(v, (want:gsub("%?$", ""))) then
      return string.format('argument "%s" must be a %s', k, (want:gsub("%?$", "")))
    end
  end
  for k, v in pairs(spec) do
    if not v:match("%?$") and args[k] == nil then return string.format('argument "%s" is required', k) end
  end
end

-- KEY=VALUE from a command line, read as the action's schema says: "7" stays text for a string argument
local function shaped(action, args, raw)
  local spec = action.args
  if type(spec) ~= "table" or type(raw) ~= "table" then return args end
  local props = spec.type ~= nil and (type(spec.properties) == "table" and spec.properties or {}) or spec
  for k, text in pairs(raw) do
    local want = props[k]
    if type(want) == "table" then want = want.type end
    if type(want) == "string" then want = want:gsub("%?$", "") end
    if want == "string" then
      args[k] = text
    elseif want == "array" or want == "object" then
      local ok, value = pcall(json.decode, text)
      if ok and type(value) == "table" then args[k] = value end
    end
  end
  return args
end

local load_config

local function run_action(action, args, origin)
  if depth >= 16 then return nil, "rex.invoke: calls can nest at most 16 deep" end
  args = args or {}
  local bad = check_args(action, args)
  if bad then return nil, bad end
  local ctx = { session_id = current.session_id, block_id = current.block_id, client_id = current.client_id, origin = origin }
  local outer = queued
  queued = outer or {}
  local from = #queued
  depth = depth + 1
  local ok, result = pcall(action.run, ctx, args)
  depth = depth - 1
  local waiting = queued
  queued = outer
  if not ok then
    for i = #waiting, from + 1, -1 do waiting[i] = nil end
    return nil, error_text(result)
  end
  if not outer then
    local failure = flush_queue(waiting)
    if failure then return nil, failure end
  end
  if result == true then result = nil end
  return result
end

function rex.invoke(name, args)
  if MODE == "config" and loading then
    issue("warning", "rex.invoke does nothing while the file loads")
    return nil, "rex.invoke does nothing while the file loads"
  end
  local action = actions[name]
  if not action and MODE == "script" and load_config then
    load_config()
    action = actions[name]
  end
  if not action then return nil, "no action named " .. tostring(name) end
  return run_action(action, args, "script")
end

local function norm_key(key)
  local mode, rest = key:match("^([%w_%-]+)/(.+)$")
  local steps = {}
  for step in (rest or key):gmatch("[^>]+") do
    local parts = {}
    for p in step:gmatch("[^+]+") do parts[#parts + 1] = p end
    local last = table.remove(parts)
    for i, p in ipairs(parts) do parts[i] = MODS[p:lower()] or p:lower() end
    if last and not (#parts == 0 and last:match("^%u$")) then last = last:lower() end
    table.sort(parts)
    parts[#parts + 1] = last
    steps[#steps + 1] = table.concat(parts, "+")
  end
  return table.concat(steps, ">"), mode
end

function rex.bind(key, target, args)
  local at = where()
  if type(key) ~= "string" then return issue("error", "rex.bind: expected a string, got " .. type(key), at) end
  if type(target) ~= "string" and type(target) ~= "function" then
    return issue("error", "rex.bind: expected an action name or a function, got " .. type(target), at)
  end
  if not loading and type(target) ~= "function" then error("rex.bind: only functions can be bound later", 2) end
  local k, mode = norm_key(key)
  if mode and type(target) == "function" then return issue("error", "rex.bind: a function cannot be bound in a mode", at) end
  if mode and not modes[mode] then modes[mode] = { name = mode, exclusive = false, source = at } end
  local under
  for i = #bindings, 1, -1 do
    if bindings[i].key == k and bindings[i].mode == mode then under = table.remove(bindings, i) end
  end
  if not (under and under.fn and type(target) == "function") then under = nil end
  bindings[#bindings + 1] = {
    under = under,
    key = k, mode = mode, source = at, args = args, block_key = not mode and block_key(key) or nil,
    action = type(target) == "string" and target or nil,
    fn = type(target) == "function" and target or nil, managed = managing and managing.name,
  }
end

function rex.unbind(key, target)
  local removed = 0
  local function drop(test)
    for i = #bindings, 1, -1 do
      local kept, last
      local b = bindings[i]
      while b do
        local older = b.under
        b.under = nil
        if test(b) then
          removed = removed + 1
        else
          if last then last.under = b else kept = b end
          last = b
        end
        b = older
      end
      if kept then bindings[i] = kept else table.remove(bindings, i) end
    end
  end
  if type(key) == "table" and key.mode and key.key == nil then
    drop(function(b) return b.mode == key.mode end)
    modes[key.mode] = nil
  elseif type(key) == "table" then
    drop(function(b) return b == key end)
    return 1
  elseif type(key) == "string" then
    local k, mode = norm_key(key)
    local own = not mode and block_key(key)
    if own and loading then unbinds[#unbinds + 1] = { key = own, target = type(target) == "string" and target or nil } end
    drop(function(b)
      return b.key == k and b.mode == mode and (target == nil or b.action == target or b.fn == target)
    end)
  else
    return issue("error", "rex.unbind: expected a key, got " .. type(key), where())
  end
  removals = removals + 1
  return removed
end

function rex.mode(name, options)
  if not loading then error("rex.mode only works while the file loads", 2) end
  if type(name) ~= "string" then return issue("error", "rex.mode: expected a name, got " .. type(name), where()) end
  modes[name] = { name = name, exclusive = options and options.exclusive and true or false, source = where() }
end

function rex.bindings(filter)
  if not loading then error("rex.bindings only works while the file loads", 2) end
  local out = {}
  for _, b in ipairs(bindings) do
    if not filter or ((filter.key == nil or norm_key(filter.key) == b.key) and (filter.mode == nil or filter.mode == b.mode)
        and (filter.action == nil or filter.action == b.action)) then
      out[#out + 1] = b
    end
  end
  return out
end

function rex.modes()
  if not loading then error("rex.modes only works while the file loads", 2) end
  local out = {}
  for _, m in pairs(modes) do out[#out + 1] = m end
  table.sort(out, function(a, b) return a.name < b.name end)
  return out
end

function rex.host(def)
  if not loading then error("rex.host only works while the file loads", 2) end
  if type(def) ~= "table" or type(def.label) ~= "string" or not (def.endpoints or def.endpoint) then
    return issue("error", "rex.host: label and endpoints are required", where())
  end
  hosts[#hosts + 1] = { label = def.label, endpoints = def.endpoints or { def.endpoint }, id = def.id, icon = def.icon }
end

function rex.set(key, value)
  if not loading then error("rex.set only works while the file loads", 2) end
  local kind = type(value)
  if type(key) ~= "string" then return issue("error", "rex.set: expected a setting name, got " .. type(key), where()) end
  if kind ~= "boolean" and kind ~= "number" and kind ~= "string" and kind ~= "table" then
    return issue("error", "rex.set: " .. key .. " cannot hold a " .. kind, where())
  end
  settings[#settings + 1] = { key = key, value = plain(value), source = where() }
end

local function matcher(kind)
  return setmetatable({ matcher = kind }, {
    __call = function(_, options)
      return { matcher = kind, prefix = options and options.prefix }
    end,
  })
end

rex.match = {
  uuid = matcher("uuid"),
  id = matcher("id"),
  name = matcher("name"),
  any = matcher("any"),
  under = function(dir) return { matcher = "under", dir = dir } end,
}

rex.client = setmetatable({
  queue = function(name, args)
    if MODE == "config" and loading then error("rex.client.queue: there is no client while the file loads", 2) end
    local wanted = { client_id = current.client_id, action = name, args = plain(args or {}), queued = true }
    if queued and current.client_id then
      queued[#queued + 1] = wanted
      return true
    end
    local reply = request("call", { method = "client.perform", args = wanted })
    if not reply.ok then error(reply.err, 2) end
    return reply.v or {}
  end,
}, {
  __index = function(_, name)
    return function(args)
      local a = plain(args or {})
      if a.client_id == nil then a.client_id = current.client_id end
      return call("client." .. name, a)
    end
  end,
})

rex.ui = {}

local function ask(kind)
  return function(spec)
    if MODE == "script" then return nil, "unsupported" end
    if MODE ~= "config" or depth ~= 1 then return nil, "failed", "a prompt only works inside an action" end
    local reply = request("ask", { kind = kind, spec = plain(spec) })
    if not reply.ok then error(reply.err, 2) end
    local a = reply.v
    if a.reason then return nil, a.reason, a.detail end
    if a.ids then return a.ids end
    if kind == "input" then return a.text end
    if a.text then return { text = a.text } end
    return a.id
  end
end

rex.ui.input = ask("input")
rex.ui.pick = ask("pick")

local function plain_copy(t)
  local out = {}
  for k, v in pairs(t or {}) do out[k] = v end
  return out
end

local function exec_opts(opts, streaming)
  local o = {}
  if next(live.env) then
    opts = plain_copy(opts)
    opts.env = plain_copy(opts.env)
    for k, v in pairs(live.env) do
      if opts.env[k] == nil then opts.env[k] = v end
    end
  end
  for k, v in pairs(opts or {}) do
    if type(v) == "function" and streaming and (k == "stdout" or k == "stderr") then
      next_callback = next_callback + 1
      -- where many blocks share this state, what the output changed is drawn by shared.lua
      callbacks[next_callback] = live.callback and live.callback(v) or function(data)
        live.stale = true
        return v(data)
      end
      o[k] = { callback = next_callback }
    elseif type(v) ~= "function" then
      o[k] = plain(v)
    end
  end
  -- json has no infinity, and no timeout is the same
  if o.timeout == math.huge then o.timeout = nil end
  if managing and not streaming and o.timeout == nil then o.timeout = boot.managed_limit or 5 end
  return o
end

local proc_methods = {}
local PROC = {
  __index = function(h, k)
    if k == "pid" then return rawget(h, "_pid") end
    return proc_methods[k]
  end,
}

function proc_methods.wait(h, seconds)
  if seconds == math.huge then seconds = nil end
  if live.wait then return live.wait({ id = h._id, seconds = seconds }) end
  return answer(request("proc_wait", { id = h._id, seconds = seconds }))
end
function proc_methods.write(h, data)
  local r, err = answer(request("proc_write", { id = h._id, data = data }))
  if r == nil then return nil, err end
  return true
end
function proc_methods.close_stdin(h) request("proc_close_stdin", { id = h._id }) end
function proc_methods.kill(h, signal) request("proc_kill", { id = h._id, signal = signal }) end
function proc_methods.running(h) return request("proc_running", { id = h._id }).v == true end

rex.exec = setmetatable({
  login_path = function() return answer(request("login_path")) end,
  start = function(argv, opts)
    local r, err = answer(request("exec_start", { argv = argv, opts = exec_opts(opts, true) }))
    if r == nil then return nil, err end
    return setmetatable({ _id = r.id, _pid = r.pid }, PROC)
  end,
  session = function(argv, opts)
    local failed = load_time_failure("rex.exec.session")
    if failed then return nil, failed end
    local o = exec_opts(opts)
    if o.session_id == nil then o.session_id = current.session_id end
    return answer(request("exec_session", { argv = argv, opts = o }))
  end,
}, {
  __call = function(_, argv, opts)
    if live.wait then return live.wait({ argv = argv, opts = exec_opts(opts) }) end
    return answer(request("exec", { argv = argv, opts = exec_opts(opts) }))
  end,
})

-- math.huge is what rex gives where nothing limits the run
function rex.time_left() return request("time_left").v or math.huge end

do
  local LEVELS = { debug = true, info = true, warn = true, error = true }

  function rex.log(...)
    if MODE == "config" and loading then return end
    local parts, level, from = {}, "info", 1
    if select("#", ...) > 1 and LEVELS[...] then level, from = ..., 2 end
    for i = from, select("#", ...) do
      local v = select(i, ...)
      parts[#parts + 1] = type(v) == "table" and json.encode(plain(v)) or tostring(v)
    end
    local text = "[" .. level .. "] " .. table.concat(parts, "\t")
    if MODE == "block" then return request("block_log", { text = text }) end
    io.stderr:write(text .. "\n")
  end
end

function rex.servers()
  local r = answer(request("servers"))
  return r and r.labels or {}
end

function rex.server(label)
  local found = false
  for _, name in ipairs(rex.servers()) do
    if name == label then found = true end
  end
  if not found then error("rex.server: no server labeled " .. tostring(label), 2) end
  -- the ids of this server mean nothing on another, so none are filled in
  return {
    session = setmetatable({}, { __index = function(_, name)
      return function(args) return call("session." .. name, plain(args or {}), label) end
    end }),
    call = function(method, args)
      if type(method) ~= "string" then error("call: expected a method name, got " .. type(method), 2) end
      return call(method, plain(args or {}), label)
    end,
    block = setmetatable({
      call = function(creator, method, args) return block_call(creator, method, args, nil, nil, label) end,
    }, {
      __call = function(_, target, creator)
        if target == nil then error("block: which block on " .. label .. "?", 2) end
        local r, err = call("target.resolve", { block = tostring(plain(target)) }, label)
        if r == nil then return nil, err end
        return make_handle(r.block_id, r.session_id, creator, label)
      end,
    }),
  }
end

local handlers = {}
local timers = {}
local next_timer = 0
local fail_fast = boot.fail_fast

local function report(err)
  io.stdout:flush()
  if tostring(err):find("interrupted!", 1, true) then os.exit(130) end
  io.stderr:write("Error: " .. tostring(err) .. "\n")
  if fail_fast then
    request("stop", { code = 1 })
    os.exit(1)
  end
end

if MODE == "script" or MODE == "block" then
  rex.args = boot.args or {}
  rex.session_id = boot.session_id
  rex.block_id = boot.block_id
  rex.client_id = boot.client_id

  function rex.on(event, fn)
    -- a block runs the configuration file too, where a plugin's module and a file of its own may listen
    local own = boot.kind == "block" and (loading_plugin() or not (boot.flavor or boot.plugin))
    if MODE == "config" and not own then return issue("warning", "rex.on is never called from the configuration file") end
    if not loading then error("rex.on only works while the script first runs", 2) end
    if type(event) ~= "string" or type(fn) ~= "function" then error("rex.on: expected an event name and a function", 2) end
    handlers[event] = handlers[event] or {}
    if own then return table.insert(handlers[event], { fn = fn, plugin = loading_plugin() }) end
    table.insert(handlers[event], fn)
    request("on", { event = event })
  end

  function rex.sleep(seconds)
    seconds = tonumber(seconds) or 0
    if live.wait then live.wait({ seconds = seconds }) else request("sleep", { seconds = seconds }) end
  end

  function rex.wait(event, filter, timeout)
    if type(filter) == "number" and timeout == nil then filter, timeout = nil, filter end
    local fields = type(filter) == "table" and plain(filter) or nil
    local test = type(filter) == "function" and filter or nil
    local after = 0
    local left = timeout
    while true do
      local reply = request("wait", { event = event, fields = fields, timeout = left, after = after, peek = test ~= nil })
      local got = reply.v
      if not got then return nil, "timeout" end
      if not test or test(got.ev, got.ctx) == true then
        if test then request("consume", { seq = got.seq }) end
        return got.ev, got.ctx
      end
      after = got.seq
      if timeout then left = got.left end
    end
  end

  function rex.stop(code)
    io.stdout:flush()
    request("stop", { code = code or 0 })
    os.exit(code or 0)
  end

  local function cancel(t)
    if t._active then
      t._active = false
      timers[t._id] = nil
      request("cancel", { id = t._id })
    end
  end
  local TIMER = { __index = { cancel = cancel, stop = cancel, active = function(t) return t._active end } }

  -- own is set for a block's timer. the others are the plugin's, and wait while one of its callbacks does
  local function timer(seconds, fn, every, own)
    if type(seconds) ~= "number" or type(fn) ~= "function" then error("expected seconds and a function", 3) end
    if every and seconds <= 0 then error("rex.every: seconds must be more than zero", 3) end
    next_timer = next_timer + 1
    local t = setmetatable({ _id = next_timer, _fn = fn, _every = every, _own = own, _plugin = loading_plugin(), _active = true,
      _place = live.mark and live.mark() }, TIMER)
    timers[t._id] = t
    request("timer", { id = t._id, seconds = seconds, every = every, own = own })
    return t
  end
  live.timer = timer

  function rex.after(seconds, fn) return timer(seconds, fn, false) end
  function rex.every(seconds, fn) return timer(seconds, fn, true) end
else
  function rex.on()
    if not loading_plugin() then issue("warning", "rex.on is never called from the configuration file") end
  end

  -- only a block runs a plugin's timers, and its module has to load here too
  local function inert(name)
    return function()
      if not loading then error(name .. " only works in a script or a block", 2) end
      if not loading_plugin() then issue("warning", name .. " never fires in the configuration file") end
      local function nothing() end
      return { cancel = nothing, stop = nothing, active = function() return false end }
    end
  end
  rex.after, rex.every = inert("rex.after"), inert("rex.every")

  function rex.sleep(seconds)
    if loading then error("rex.sleep has nothing to pause while the file loads", 2) end
    request("sleep", { seconds = tonumber(seconds) or 0 })
  end
end

local function refuse(name)
  return function() error(name .. " is not available; use rex.exec", 2) end
end
io.popen = refuse("io.popen")
os.execute = refuse("os.execute")

do
  local getenv = os.getenv
  function os.getenv(name)
    local own = live.env[name]
    if own == nil and live.here then own = live.here[name] end
    if own ~= nil then return own end
    return getenv(name)
  end
end

local function add_path(dir)
  package.path = dir .. "/?.lua;" .. dir .. "/?/init.lua;" .. package.path
end

local function load_chunk(source)
  if source.code then return loadstring(source.code, "=" .. (source.name or "script")) end
  local f, err = io.open(source.file, "r")
  if not f then return nil, err end
  local text = f:read("*a")
  f:close()
  text = text:gsub("^#![^\n]*", "")
  return loadstring(text, "@" .. (source.whole and source.file or source.file:match("([^/]+)$") or source.file))
end

-- the message without the folders in front of the file it starts with
local function brief(err)
  return (tostring(err):gsub("^[^\n:]*/([^/:\n]+:%d+:)", "%1"))
end

local config_loaded = false

-- the files a block came from, watched for changes
local loaded_files = {}
for _, name in ipairs{ "dofile", "loadfile" } do
  local real = _G[name]
  _G[name] = function(path, ...)
    if type(path) == "string" then loaded_files[#loaded_files + 1] = path end
    return real(path, ...)
  end
end

local function files()
  local out, seen = {}, {}
  for _, path in ipairs(loaded_files) do
    if not seen[path] then out[#out + 1] = path end
    seen[path] = true
  end
  return out
end

local managed = boot.managed or {}

-- lua allows a function 200 locals, so what one part needs stays in it
do
  local module_files = {}
  local searchers = package.searchers or package.loaders
  local search = searchers[2]
  searchers[2] = function(name)
    local chunk, path = search(name)
    if type(chunk) == "function" and path then
      module_files[name] = path
      loaded_files[#loaded_files + 1] = path
    end
    return chunk, path
  end

  -- stops a plugin that does not finish loading, or that ends the program
  local function contained(fn, ...)
    local exit, args, deadline = os.exit, { n = select("#", ...), ... }, os.time() + (boot.managed_limit or 5)
    os.exit = function() error("it called os.exit while it loaded", 0) end
    -- compiled code never calls the hook
    if jit then jit.off() end
    debug.sethook(function()
      if os.time() > deadline then error("it did not finish loading", 0) end
    end, "", 10000)
    local ok, err = pcall(fn, table.unpack(args, 1, args.n))
    debug.sethook()
    if jit then jit.on() end
    os.exit = exit
    return ok, err
  end

  -- one plugin of dactyl's own manager, see pluginstore.py
  local function load_managed(p)
    local folders = {}
    for _, dir in ipairs(p.roots) do folders[#folders + 1] = dir .. "/?.lua;" .. dir .. "/?/init.lua" end
    local path = table.concat(folders, ";")
    local before = package.path
    -- two plugins may each have a module called util
    for name, file in pairs(module_files) do
      for _, other in ipairs(managed) do
        if other ~= p and file:sub(1, #other.dir + 1) == other.dir .. "/" then package.loaded[name] = nil end
      end
    end
    managing, rex.settings = p, p.options
    package.path = path .. ";" .. before
    local ok, err = contained(function()
      local module
      if p.main then
        module = require(p.main)
      else
        loaded_files[#loaded_files + 1] = p.entry
        local chunk, why = load_chunk({ file = p.entry, whole = true })
        if not chunk then error(why, 0) end
        module = chunk()
      end
      local setup = type(module) == "table" and (module.setup or module.register)
      if type(setup) == "function" then setup(p.options, { name = p.name, dir = p.dir, module_dir = p.module_dir, commit = p.commit }) end
    end)
    if not ok then issue("error", brief(err), p.name) end
    read_types()
    managing, rex.settings = nil, {}
    package.path = before .. ";" .. path
  end

  local function load_module(p)
    loaded_files[#loaded_files + 1] = p.module_file
    local run, err = load_chunk({ file = p.module_file, whole = true })
    if not run then error(err, 0) end
    run()
  end

  load_config = function()
    if config_loaded or not boot.config then return end
    config_loaded = true
    local was_mode, was_loading = MODE, loading
    MODE, loading = "config", true
    rex.settings = {}
    -- first, so the user's own file has the last word on a key or a setting
    for _, p in ipairs(managed) do load_managed(p) end
    add_path(boot.config:match("^(.*)/[^/]*$") or ".")
    local chunk, err = load_chunk({ file = boot.config, whole = boot.kind ~= "block" })
    if chunk then
      -- a plugin manager looks for the first file on the stack, which is this one in a stack of its own
      local ok, failure = resume(create(chunk))
      if not ok then issue("error", brief(failure), "init.lua") end
      read_types()
    else
      issue("error", brief(err), "init.lua")
    end
    -- lua plugins: their block types run like any other
    for _, name in ipairs(plugin_order) do
      local p = plugins[name]
      if p.module_file and p.enabled and (not boot.plugin or boot.plugin == name) then
        local path = package.path
        live.plugin, live.env, rex.settings, package.path = name, p.env or {}, p.settings or {}, search_paths[name]
        local fine, why
        if p.managed then
          for _, m in ipairs(managed) do
            if m.name == p.managed then managing = m end
          end
          fine, why = contained(load_module, p)
        else
          fine, why = pcall(load_module, p)
        end
        if not fine then issue("error", brief(why), p.module) end
        read_types()
        managing, live.plugin, live.env, rex.settings, package.path = nil, nil, {}, {}, path
      end
    end
    MODE, loading = was_mode, was_loading
  end
end

local function summary()
  local acts, binds, ms = {}, {}, {}
  for _, name in ipairs(action_order) do
    local a = actions[name]
    acts[#acts + 1] = { name = a.name, title = a.title, description = a.description, category = a.category,
      keywords = a.keywords, args = a.args, repeats = a.repeats, source = a.source, managed = a.managed }
  end
  for _, b in ipairs(bindings) do
    binds[#binds + 1] = { key = b.key, mode = b.mode, action = b.action, fn = b.fn and true or nil, args = b.args,
      source = b.source, block_key = b.block_key, managed = b.managed }
  end
  for _, m in pairs(modes) do ms[#ms + 1] = m end
  local types = {}
  for _, name in ipairs(block_order) do
    local b = block_types[name]
    local keys, methods = json.array({}), {}
    for _, k in ipairs(b.keys) do
      if k.action then keys[#keys + 1] = { key = k.key, action = k.action, title = k.title, args = k.args } end
    end
    for m, method in pairs(b.methods) do
      methods[m] = { title = method.title, args = method.args and plain(method.args) }
    end
    types[#types + 1] = { flavor = name, title = b.def.title or name, description = b.def.description, source = b.source,
      plugin = b.plugin, managed = b.managed, keys = keys, methods = next(methods) and methods or nil, options_schema = b.options,
      events = next(b.events) and b.events or nil }
  end
  local plug = {}
  for _, name in ipairs(plugin_order) do plug[#plug + 1] = plugins[name] end
  local added = {}
  for _, p in ipairs(managed) do added[#added + 1] = { name = p.name, error = p.error } end
  return { managed = added, plugins = plug, broken = broken_plugins, files = files(), block_types = types, actions = acts, bindings = binds, modes = ms, settings = settings, hosts = hosts, issues = issues, removals = removals, unbinds = unbinds }
end

local function show(value)
  if value == nil then return end
  local text, err = json.encode(plain(value), { indent = boot.pretty })
  if not text then error(err, 0) end
  io.stdout:write(text, "\n")
end

local function finish(code)
  io.stdout:flush()
  request("done", { code = code or 0 })
  os.exit(code or 0)
end

local function fail(err)
  io.stdout:flush()
  if tostring(err):find("interrupted!", 1, true) then os.exit(130) end
  io.stderr:write("Error: " .. tostring(err) .. "\n")
  finish(1)
end

local function event_loop()
  local announced, handled = false, false
  while true do
    local reply = request("next", { announce = not announced, scope_end = handled })
    announced, handled = true, true
    local m = reply.v or {}
    if m.kind == "timer" then
      local t = timers[m.id]
      if t and t._active then
        if not t._every then
          t._active = false
          timers[t._id] = nil
        end
        current = base
        local ok, err = pcall(t._fn, { session_id = base.session_id, block_id = base.block_id, client_id = base.client_id, origin = "timer" })
        if not ok then report(err) end
      end
    elseif m.kind == "event" then
      current = { session_id = m.ctx.session_id, block_id = m.ctx.block_id, client_id = m.ctx.client_id }
      for _, name in ipairs(m.names) do
        for _, fn in ipairs(handlers[name] or {}) do
          local ok, err = pcall(fn, m.ctx, m.ev)
          if not ok then report(err) end
        end
      end
      current = base
    else
      return m.code or 0
    end
  end
end

-- the settings, environment, timers and handlers that go on once a plugin's module has run. returns the events it wants
local function adopt(plugin, manager)
  MODE = "block"
  local owner = plugins[plugin or ""] or {}
  local whose = plugin or manager
  rex.settings, live.env, live.owner = owner.settings or {}, owner.env or {}, whose
  if plugin then
    package.path = search_paths[plugin]
  else
    for _, p in ipairs(managed) do
      if p.name == manager then rex.settings = p.options end
    end
  end
  for _, t in pairs(plain_copy(timers)) do
    if t._plugin ~= whose then t:cancel() end
  end
  local listening = {}
  for event, list in pairs(handlers) do
    local kept = {}
    for _, h in ipairs(list) do
      if h.plugin == whose then kept[#kept + 1] = h.fn end
    end
    handlers[event] = kept
    if kept[1] then listening[#listening + 1] = event end
  end
  return listening
end

-- one block, from its declaration to its close. drive has what differs where blocks share this state, see shared.lua
local function live_block(name, found, boot, listening, drive)
  local request, finish, fail = drive.request or request, drive.finish or finish, drive.fail or fail
  local pcall = drive.pcall or pcall
  local def, methods = found.def, found.methods
  local closing, started = false, false
  local start
  -- rex's self also reads these from the declaration
  local declared = { methods = true, keys = true, on = true, events = true, draw = true }
  local called = { init = true, create = true, close = true, key = true, on_key = true }
  local self = setmetatable({ id = drive.id or boot.id, options = boot.options or {}, state = boot.state or {}, cache = {},
    width = boot.width, height = boot.height }, { __index = function(_, k)
      -- a function added to the type can be called on the block
      if declared[k] or (type(def[k]) == "function" and not called[k]) then return def[k] end
    end })
  local function given(value, what, level)
    if type(value) == "number" then return tostring(value) end
    if type(value) ~= "string" then error(what .. " must be a string, got " .. type(value), level + 1) end
    return value
  end
  function self.close() closing = true end
  function self.emit(_, event, payload)
    event = given(event, "self:emit: the event name", 2)
    local fields
    -- a block that declares no events may emit any
    if next(found.events) then
      fields = found.events[event]
      if not fields then error("self:emit: " .. name .. ' declares no event "' .. event .. '"', 2) end
      if payload ~= nil and type(payload) ~= "table" then
        error('self:emit: the fields of "' .. event .. '" must be a table, got ' .. type(payload), 2)
      end
    end
    local reply = request("block_emit", { event = event, payload = plain(payload or {}), schema = fields })
    if not reply.ok then error("self:emit: " .. reply.err, 2) end
  end
  -- every callback is followed by a draw of its own block
  function self.redraw() if drive.redraw then drive.redraw() end end
  local function timed(what, make)
    return function(_, seconds, fn)
      if type(seconds) ~= "number" then error("self:" .. what .. ": seconds must be a number, got " .. type(seconds), 2) end
      if type(fn) ~= "function" then error("self:" .. what .. ": fn must be a function, got " .. type(fn), 2) end
      if seconds < 0 or (what == "every" and seconds == 0) then
        error("self:" .. what .. ": seconds must be " .. (what == "every" and "more than zero" or "zero or more"), 2)
      end
      return make(seconds, function() return fn(self) end)
    end
  end
  self.every = timed("every", function(seconds, fn) return live.timer(seconds, fn, true, drive.number or true) end)
  self.after = timed("after", function(seconds, fn) return live.timer(seconds, fn, false, drive.number or true) end)
  function self.set_title(_, title) request("block_title", { title = given(title, "self:set_title: the title", 2) }) end
  function self.copy(_, text)
    text = given(text, "self:copy: the text", 2)
    start()
    request("block_copy", { text = text })
  end

  local problem
  local function guard(fn, ...)
    local ok, a, b = pcall(fn, ...)
    if ok then return true, a, b end
    problem = tostring(a)
    request("block_log", { text = problem })
    return false, problem
  end

  print = function(...)
    local parts = {}
    for i = 1, select("#", ...) do parts[i] = tostring((select(i, ...))) end
    rex.log(table.concat(parts, " "))
  end

  local wanted, handlers_of = {}, {}
  for _, from in ipairs{ def.events or {}, def.on or {} } do
    for event, fn in pairs(from) do
      if type(fn) == "function" then
        if not handlers_of[event] then wanted[#wanted + 1] = event end
        handlers_of[event] = fn
      end
    end
  end
  local watch = true
  for _, s in ipairs(settings) do
    if s.key == "dactyl.watch" then watch = s.value ~= false end
  end

  -- the block type's keys, changed by the user's rex.unbind and rex.bind
  local bound = {}
  for _, k in ipairs(found.keys) do bound[k.key] = k end
  local user = boot.keys or { bindings = bindings, unbinds = unbinds }
  local prefix = name .. "."
  for _, u in ipairs(user.unbinds or {}) do
    local k = bound[u.key]
    if k and (u.target == nil or u.target == prefix .. tostring(k.action)) then bound[u.key] = nil end
  end
  for _, b in ipairs(user.bindings or {}) do
    if type(b.action) == "string" and b.action:sub(1, #prefix) == prefix then
      local method = b.action:sub(#prefix + 1)
      if not b.block_key then
        request("block_log", { text = 'rex.bind: a block cannot bind "' .. b.key .. '"' })
      elseif methods[method] then
        bound[b.block_key] = { action = method, args = b.args }
      else
        request("block_log", { text = "rex.bind: " .. name .. " has no method named " .. method })
      end
    end
  end

  local function failed(err) return rex.tui.text("draw failed: " .. tostring(err), { wrap = true }) end

  -- what the host has of self.state, when that is a table with only string keys
  local kept
  -- adds to msg what changed in self.state since the last time, by top level key
  local function with_state(msg)
    local state = self.state
    local named = type(state) == "table" and state ~= NULL and getmetatable(state) == nil
    for k in pairs(named and state or {}) do named = named and type(k) == "string" end
    if not named or not kept then
      msg.state = plain(state)
      return named and msg.state or nil
    end
    local now, seen = {}, { [state] = true }
    for k, v in pairs(state) do
      if type(v) ~= "function" and v ~= state then
        local ok, unchanged = pcall(same, v, kept[k], seen)
        if not ok then seen = { [state] = true } end
        if ok and unchanged then
          now[k] = kept[k]
        else
          now[k] = plain(v, seen)
          msg.changed = msg.changed or {}
          msg.changed[k] = now[k]
        end
      end
    end
    for k in pairs(kept) do
      if now[k] == nil then
        msg.removed = msg.removed or {}
        msg.removed[#msg.removed + 1] = k
      end
    end
    return now
  end

  local function request_with_state(op, msg)
    kept = with_state(msg)
    local sent, reply = pcall(request, op, msg)
    if sent then return reply end
    kept = nil
    error(reply, 0)
  end

  local unsaved = false
  local function show_tree(tree, saving)
    local view, rows = without_rows(tree)
    local msg = { tree = view, problem = problem }
    local reply = (saving and request_with_state or request)("block_draw", msg)
    if saving then unsaved = false end
    local want = type(reply.v) == "table" and reply.v.want
    if not want then return end
    drawing = true
    local ok, err = pcall(add_rows, view, rows, want)
    drawing = false
    request("block_draw", { tree = ok and view or failed(err), problem = problem, final = true })
  end

  local function cannot(why)
    local shown = rex.tui.text("cannot draw or save: " .. tostring(why), { wrap = true })
    request("block_draw", { tree = shown, problem = problem })
  end

  local scrolls = {}
  local function draw(saving)
    local ops = {}
    -- output that comes from here on may miss this drawing, and then the host asks for another
    live.stale = nil
    local frame = new_frame(ops, scrolls, 0, 0, self.width, self.height)
    drawing = true
    local ok, tree = pcall(def.draw, self, frame)
    drawing = false
    if not ok then
      tree = failed(tree)
    elseif ops.used then
      ops.used = nil
      tree = { kind = "frame", ops = setmetatable(ops, ARRAY) }
    end
    local sent, why = pcall(show_tree, tree, saving or unsaved)
    if not sent then cannot(why) end
  end

  -- the state goes with the request for the next event: after the drawing is out, and before a callback can hang
  local function draw_and_wait(msg)
    draw()
    msg.stale = live.stale
    local sent, reply = pcall(request_with_state, "block_next", msg)
    if not sent then
      unsaved = true
      cannot(reply)
      return request("block_next", { input = msg.input, wait = msg.wait }).v or {}
    end
    unsaved = false
    return reply.v or {}
  end

  local queue, handle = {}, nil
  local asked = 0
  local told_width, told_height = boot.width, boot.height

  -- the host calls this while a callback waits on a sleep or a command, so the screen keeps up
  local function waiting(size)
    if size then self.width, self.height = size.width, size.height end
    if not drawing and not closing then draw(true) end
  end

  start = function()
    if started then return end
    started = true
    next_callback = next_callback + 1
    callbacks[next_callback] = waiting
    local api = { methods = {}, keys = json.array({}), events = found.events }
    for m, method in pairs(methods) do
      local args = method.args and to_schema(method.args)
      api.methods[m] = { title = method.title, description = method.description, args = args }
    end
    for _, k in ipairs(found.keys) do
      if k.action then api.keys[#api.keys + 1] = { key = k.key, action = k.action, title = k.title, args = k.args } end
    end
    for _, event in ipairs(listening) do
      if not handlers_of[event] then wanted[#wanted + 1] = event end
    end
    request("block_start", { events = wanted, flavor = name, title = def.title, files = files(), watch = watch,
      redraw = next_callback, api = plain(api), mouse = handlers_of.mouse ~= nil, focus = handlers_of.focus ~= nil })
  end

  -- waits by running the block's own loop, so it works inside pcall and metamethods. other callbacks stay queued
  function self.input(_, opts)
    if drawing then error("self:input: draw cannot wait", 2) end
    if type(opts) ~= "table" then error('self:input takes a table, as self:input{ title = "Filter" }, got ' .. type(opts), 2) end
    for k in pairs(opts) do
      if k ~= "title" and k ~= "text" then rex.log("warn", "self:input: field " .. tostring(k) .. " is not supported and was ignored") end
    end
    local text = opts.text == nil and "" or opts.text
    if type(text) ~= "string" and type(text) ~= "number" then error("self:input: text must be a string, got " .. type(text), 2) end
    if closing then return nil end
    start()
    asked = asked + 1
    local id, typed = asked, queue
    queue = {}
    request("block_prompt", { id = id, title = tostring(opts.title or ""), text = tostring(text), typed = setmetatable(typed, ARRAY) })
    while not closing do
      local m = draw_and_wait({ input = true })
      if m.kind == "input" and m.id == id then return m.value end
      handle(m)
    end
    request("block_prompt", { id = id, cancel = true })
    return nil
  end

  local caller = { client_id = boot.client_id }

  local function press(key)
    if def.on_key then
      local ok, handled = guard(def.on_key, self, key)
      if not ok or handled then return end
    end
    local hit = bound[key]
    local fn = hit and (hit.fn or (methods[hit.action] and methods[hit.action].run))
    if fn then
      guard(fn, self, plain_copy(hit.args), plain_copy(caller))
    elseif def.key then
      local text = key == "space" and " " or key:match("^" .. UTF8 .. "$")
      local ok, handled = guard(def.key, self, { key = key, text = text })
      if key == "ctrl+c" and not (ok and handled) then closing = true end
    elseif key == "ctrl+c" then
      closing = true
    end
  end

  local function call_method(m)
    local method = methods[m.method]
    local ok, result, failure = false, "the block has no method named " .. tostring(m.method), nil
    -- the host has checked the arguments against the method's schema
    if method then ok, result, failure = pcall(method.run, self, m.args or {}, { client_id = m.client_id or boot.client_id }) end
    if ok and result == nil and failure then ok, result = false, failure end
    if not ok and type(result) == "table" and result.message then result = result.message end
    local reply = { conn = m.conn, ok = ok, error = not ok and tostring(result) or nil }
    if ok then reply.result = plain(result) end
    local sent, why = pcall(request, "block_reply", reply)
    if not sent then request("block_reply", { conn = m.conn, ok = false, error = "the result: " .. tostring(why) }) end
  end

  local function typed_keys(keys)
    problem = nil
    for _, key in ipairs(keys) do queue[#queue + 1] = key end
    while queue[1] and not closing do press(table.remove(queue, 1)) end
  end

  local left = false
  local function leave()
    if def.close and not left then
      left = true
      guard(def.close, self)
    end
    pcall(request_with_state, "block_draw", {})
    finish(0)
  end
  drive.draw = waiting
  function drive.blame(text) problem = text end
  function drive.leave()
    closing = true
    leave()
  end

  -- a wait in one of the plugin's own callbacks holds only that queue. the block goes on with its keys, calls,
  -- timers and drawing, and leaves from here when it is closed meanwhile
  local held = 0
  local function plugin_wait(what)
    local id, why = answer(request("block_wait", what))
    if id == nil then return nil, why end
    held, live.wait = held + 1, nil
    while true do
      local m = draw_and_wait({ wait = id })
      if m.kind == "waited" then
        held, live.wait = held - 1, plugin_wait
        return answer(m)
      end
      handle(m)
      if closing then leave() end
    end
  end

  local later = {}
  local function plugin_call(fn, ...)
    if drive.plugin_call then return drive.plugin_call(fn, ...) end
    if held > 0 then
      later[#later + 1] = { fn, ... }
      return
    end
    live.wait = plugin_wait
    guard(fn, ...)
    live.wait = nil
    while later[1] and not closing do
      local call = table.remove(later, 1)
      live.wait = plugin_wait
      guard(call[1], call[2], call[3])
      live.wait = nil
    end
  end

  handle = function(m)
    if m.kind == "key" then
      typed_keys(m.keys)
    elseif m.kind == "paste" then
      if handlers_of.paste then
        problem = nil
        guard(handlers_of.paste, self, { text = m.text })
      elseif def.on_key then
        -- a block with dactyl's on_key takes a paste as typed keys
        typed_keys(m.keys)
      end
    elseif m.kind == "call" then
      call_method(m)
    elseif m.kind == "event" then
      for _, event in ipairs(m.names) do
        if handlers_of[event] then guard(handlers_of[event], self, m.ev) end
        -- an event of the core comes to the plugin once and not with each block
        for _, fn in ipairs(not m.core and handlers[event] or {}) do plugin_call(fn, m.ctx or {}, m.ev) end
      end
    elseif m.kind == "timer" then
      local t = timers[m.id]
      if t and t._active then
        if not t._every then
          t._active = false
          timers[t._id] = nil
        end
        local run = t._own and guard or plugin_call
        run(t._fn, { session_id = boot.session_id, block_id = boot.block_id, origin = "timer" })
      end
    elseif m.kind == "size" then
      local changed = m.width ~= told_width or m.height ~= told_height
      self.width, self.height, told_width, told_height = m.width, m.height, m.width, m.height
      if changed and handlers_of.resize then guard(handlers_of.resize, self, { width = m.width, height = m.height }) end
    elseif m.kind ~= "input" and m.kind ~= "draw" then
      closing = true
    end
  end

  if found.options then
    local reply = request("block_options", { schema = found.options, options = plain(self.options) })
    if not reply.ok then fail(reply.err) end
    self.options = reply.v
  end

  if def.init then
    guard(def.init, self, self.options)
  elseif def.create then
    guard(def.create, self)
  end
  start()
  for _, i in ipairs(issues) do request("block_log", { text = i.at .. ": " .. i.text }) end

  while not closing do handle(draw_and_wait({})) end
  leave()
end

local function run_block()
  load_config()
  loading = false
  local name = boot.flavor or (#block_order == 1 and block_order[1])
  for _, i in ipairs(issues) do
    -- a plugin with a mistake stops its own blocks and not the others'
    local other = i.plugin and block_types[name] and block_types[name].plugin ~= i.plugin
    if i.level == "error" and not other then fail(i.at .. ": " .. i.text) end
  end
  if not name then fail("the file declares " .. #block_order .. " block types, name one with --type") end
  local found = block_types[name]
  if not found then fail("no block type named " .. tostring(name)) end
  live_block(name, found, boot, adopt(found.plugin, found.managed), {})
end

local function run_plugin()
  shared{
    encode = json.encode, decode = from_host, input = IN, output = OUT,
    timers = timers, handlers = handlers, callbacks = callbacks, live = live,
    connect = function(fn) transport = fn end,
    load = function()
      load_config()
      loading = false
      for _, i in ipairs(issues) do
        if i.level == "error" then return nil, i.at .. ": " .. i.text end
      end
      return { listening = adopt(boot.plugin), files = files(), settings = settings, declared = plugins[boot.plugin], issues = issues }
    end,
    run = function(opened, listening, drive)
      local found = block_types[opened.flavor]
      if not found then return drive.fail("no block type named " .. tostring(opened.flavor)) end
      live_block(opened.flavor, found, opened, listening, drive)
    end,
    save = function() return { current = current, drawing = drawing, here = live.here } end,
    enter = function(was)
      current, base, drawing, live.here = was.current, was.current, was.drawing, was.here
      rex.session_id, rex.block_id, rex.client_id = current.session_id, current.block_id, current.client_id
    end,
  }
end

local function main()
  if boot.plugin then
    run_plugin()
  elseif boot.kind == "block" then
    run_block()
  elseif boot.kind == "script" then
    local chunk, err = load_chunk(boot.source)
    if not chunk then fail(err) end
    if boot.source.file then add_path(boot.source.file:match("^(.*)/[^/]*$") or ".") end
    local results = { pcall(chunk) }
    loading = false
    if not results[1] then fail(results[2]) end
    request("scope_end")
    if boot.action then
      local action = actions[boot.action]
      if not action then fail("the file defines no action named " .. boot.action) end
      local result, failure = run_action(action, shaped(action, boot.args, boot.raw), boot.origin)
      if failure then fail(brief(failure)) end
      local ok, problem = pcall(show, result)
      if not ok then fail(problem) end
      finish(0)
    end
    local ok, problem = pcall(show, results[2])
    if not ok then fail(problem) end
    io.stdout:flush()
    finish(event_loop())
  elseif boot.kind == "action" then
    load_config()
    loading = false
    if boot.binding then
      local found
      for _, b in ipairs(bindings) do
        local id = "key-" .. ((b.mode and (b.mode .. "/") or "") .. b.key):gsub("[^%w]", function(c)
          return (c == "+" or c == ">") and "-" or format("_%02x", byte(c))
        end)
        if id == boot.binding then found = b end
      end
      if not found then fail("no binding with the id " .. boot.binding) end
      if found.fn then
        local ctx = { session_id = current.session_id, block_id = current.block_id, client_id = current.client_id, origin = "key" }
        request("limit", { kind = "key", what = found.key })
        queued = {}
        local ok, handled
        local b = found
        repeat
          ok, handled = pcall(b.fn, ctx, { keybinding = found.key, prefix = found.key:match("^(.+)>[^>]+$") })
          b = b.under
        until not ok or handled == true or not b
        request("limit")
        if not ok then fail(brief(error_text(handled))) end
        local problem = flush_queue(queued)
        if problem then fail(problem) end
        -- a press the function did not take belongs to the program. a sequence has no single press to give it
        if handled ~= true and boot.client_id and not found.key:find(".>.") then
          request("call", { method = "client.perform", args = { action = "pane.send_key", args = { key = found.key } } })
        end
        finish(0)
      end
      boot.action = found.action
      boot.args, boot.raw = found.args or {}, nil
    end
    local action = actions[boot.action]
    if not action and not tostring(boot.action):find(".", 1, true) then fail("no action named " .. tostring(boot.action)) end
    if not action then
      local reply = request("call", { method = "client.perform", args = { action = boot.action, args = boot.args, client_id = boot.client_id } })
      if not reply.ok then fail(reply.err) end
      finish(0)
    end
    request("limit", { kind = "action", what = boot.action })
    local result, failure = run_action(action, shaped(action, boot.args, boot.raw), boot.origin)
    request("limit")
    if failure then fail(brief(failure)) end
    local ok, problem = pcall(show, result)
    if not ok then fail(problem) end
    finish(0)
  elseif boot.kind == "report" then
    load_config()
    loading = false
    io.stdout:flush()
    request("report", { summary = summary() })
    finish(0)
  end
end

local ok, crash = xpcall(main, function(e) return e end)
if not ok then
  if tostring(crash):find("interrupted!", 1, true) then os.exit(130) end
  io.stderr:write("Error: " .. tostring(crash) .. "\n")
  os.exit(1)
end
