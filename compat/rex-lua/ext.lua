-- what rex's lua has on top of 5.1. a function the interpreter already has is left alone

local byte, char, sub, find = string.byte, string.char, string.sub, string.find
local floor, concat = math.floor, table.concat
local unpack = unpack or table.unpack
local jit = rawget(_G, "jit")

local function badarg(n, name, why, level)
  error(string.format("bad argument #%d to '%s' (%s)", n, name, why), (level or 2) + 1)
end

local function number(v, n, name, level)
  if type(v) == "number" then return v end
  local got = type(v) == "string" and tonumber(v)
  if got then return got end
  badarg(n, name, "number expected, got " .. (v == nil and "nil" or type(v)), (level or 2) + 1)
end

local function integer(v, n, name, level)
  if type(v) ~= "number" then v = number(v, n, name, (level or 2) + 1) end
  if v % 1 ~= 0 then badarg(n, name, "number has no integer representation", (level or 2) + 1) end
  return v
end

local function text(v, n, name, level)
  if type(v) == "string" then return v end
  if type(v) == "number" then return tostring(v) end
  badarg(n, name, "string expected, got " .. type(v), (level or 2) + 1)
end

if not table.pack then
  function table.pack(...)
    return { n = select("#", ...), ... }
  end
end

if not table.unpack then table.unpack = unpack end

-- luajit's own table.move skips metamethods
if not table.move or table.move(setmetatable({}, { __index = function() return 1 end }), 1, 1, 1, {})[1] ~= 1 then
  function table.move(a1, first, last, to, a2)
    if type(a1) ~= "table" then badarg(1, "move", "table expected, got " .. type(a1)) end
    first, last, to = integer(first, 2, "move"), integer(last, 3, "move"), integer(to, 4, "move")
    if a2 == nil then a2 = a1 elseif type(a2) ~= "table" then badarg(5, "move", "table expected, got " .. type(a2)) end
    if last >= first then
      if last - first >= 9007199254740992 then badarg(3, "move", "too many elements to move") end
      local n = last - first
      if to > last or to <= first or a2 ~= a1 then
        for i = 0, n do a2[to + i] = a1[first + i] end
      else
        for i = n, 0, -1 do a2[to + i] = a1[first + i] end
      end
    end
    return a2
  end
end

-- bit, as luajit has it
if not rawget(_G, "bit") then
  local WORD, HALF = 4294967296, 2147483648
  local ands = {}

  -- luajit rounds half to even before it takes the low 32 bits
  local function word(v, n, name)
    if type(v) ~= "number" then v = number(v, n, name, 3) end
    if v % 1 ~= 0 then
      local low = floor(v)
      local d = v - low
      if d > 0.5 or (d == 0.5 and low % 2 == 1) then low = low + 1 end
      v = low
    end
    if v ~= v or v == math.huge or v == -math.huge then return 0 end
    return floor(v % WORD)
  end

  local function signed(u)
    if u >= HALF then return u - WORD end
    return u
  end

  local function band_byte(a, b)
    local key = a * 256 + b
    local got = ands[key]
    if not got then
      got = 0
      local x, y, p = a, b, 1
      while x > 0 and y > 0 do
        local i, j = x % 2, y % 2
        if i == 1 and j == 1 then got = got + p end
        x, y, p = (x - i) / 2, (y - j) / 2, p * 2
      end
      got = floor(got)
      ands[key] = got
    end
    return got
  end

  local function band32(a, b)
    local out, p = 0, 1
    for _ = 1, 4 do
      local x, y = a % 256, b % 256
      out = out + band_byte(x, y) * p
      a, b, p = (a - x) / 256, (b - y) / 256, p * 256
    end
    return floor(out)
  end

  local function fold(name, join)
    return function(first, ...)
      local out = word(first, 1, name)
      for i = 1, select("#", ...) do
        out = join(out, word((select(i, ...)), i + 1, name))
      end
      return signed(out)
    end
  end

  local function shift(name, move)
    return function(a, n)
      return signed(move(word(a, 1, name), word(n, 2, name) % 32))
    end
  end

  local function rol(u, n)
    local high = floor(u / 2 ^ (32 - n))
    return floor((u * 2 ^ n) % WORD) + high
  end

  bit = {
    tobit = function(a) return signed(word(a, 1, "tobit")) end,
    bnot = function(a) return signed(WORD - 1 - word(a, 1, "bnot")) end,
    band = fold("band", band32),
    bor = fold("bor", function(a, b) return a + b - band32(a, b) end),
    bxor = fold("bxor", function(a, b) return a + b - 2 * band32(a, b) end),
    lshift = shift("lshift", function(u, n) return floor((u * 2 ^ n) % WORD) end),
    rshift = shift("rshift", function(u, n) return floor(u / 2 ^ n) end),
    arshift = shift("arshift", function(u, n) return floor(signed(u) / 2 ^ n) % WORD end),
    rol = shift("rol", rol),
    ror = shift("ror", function(u, n) return rol(u, (32 - n) % 32) end),
    bswap = function(a)
      local u = word(a, 1, "bswap")
      local b1 = u % 256
      local b2 = floor(u / 256) % 256
      local b3 = floor(u / 65536) % 256
      local b4 = floor(u / 16777216)
      return signed(b1 * 16777216 + b2 * 65536 + b3 * 256 + b4)
    end,
    tohex = function(a, n)
      local u = word(a, 1, "tohex")
      local digits = n == nil and 8 or signed(word(n, 2, "tohex"))
      local upper = digits < 0
      if upper then digits = -digits end
      if digits > 8 then digits = 8 end
      if digits == 0 then return "" end
      return sub(string.format(upper and "%08X" or "%08x", u), -digits)
    end,
  }
end

if not rawget(_G, "utf8") then
  local utf8 = {}
  utf8.charpattern = "[%z\1-\127\194-\244][\128-\191]*"

  -- as rex and 5.3: surrogates pass, nothing above U+10FFFF does
  local function decode(s, i)
    local c = byte(s, i)
    if c < 128 then return c, i + 1 end
    local count, res, least
    if c < 192 then return nil
    elseif c < 224 then count, res, least = 1, c - 192, 128
    elseif c < 240 then count, res, least = 2, c - 224, 2048
    elseif c < 248 then count, res, least = 3, c - 240, 65536
    else return nil end
    for k = 1, count do
      local cc = byte(s, i + k)
      if not cc or cc < 128 or cc > 191 then return nil end
      res = res * 64 + cc - 128
    end
    if res < least or res > 1114111 then return nil end
    return res, i + count + 1
  end

  local function continuation(s, i)
    local c = byte(s, i)
    return c ~= nil and c >= 128 and c < 192
  end

  local function from(pos, len)
    if pos >= 0 then return pos end
    if -pos > len then return 0 end
    return len + pos + 1
  end

  local function encode(c)
    if c < 128 then return char(c) end
    if c < 2048 then return char(192 + floor(c / 64), 128 + c % 64) end
    if c < 65536 then return char(224 + floor(c / 4096), 128 + floor(c / 64) % 64, 128 + c % 64) end
    return char(240 + floor(c / 262144), 128 + floor(c / 4096) % 64, 128 + floor(c / 64) % 64, 128 + c % 64)
  end

  local function code(v, n)
    v = integer(v, n, "char", 3)
    if v < 0 or v > 1114111 then badarg(n, "char", "value out of range", 3) end
    return encode(v)
  end

  function utf8.char(...)
    local n = select("#", ...)
    if n == 1 then return (code((...), 1)) end
    local out = {}
    for i = 1, n do out[i] = code((select(i, ...)), i) end
    return concat(out)
  end

  function utf8.len(s, i, j)
    if type(s) ~= "string" then s = text(s, 1, "len") end
    local len = #s
    i = i == nil and 1 or from(integer(i, 2, "len"), len)
    j = j == nil and len or from(integer(j, 3, "len"), len)
    if i < 1 or i > len + 1 then badarg(2, "len", "initial position out of string") end
    if j > len then badarg(3, "len", "final position out of string") end
    local n = 0
    while i <= j do
      local c = byte(s, i)
      if c < 128 then
        if jit then
          n, i = n + 1, i + 1
        else
          -- puc lua has no jit, so a run of ascii is skipped in one call
          local k = find(s, "[\128-\255]", i)
          if not k or k > j then return n + j - i + 1 end
          n, i = n + k - i, k
        end
      else
        local got, after = decode(s, i)
        if not got then return nil, i end
        n, i = n + 1, after
      end
    end
    return n
  end

  function utf8.codepoint(s, i, j)
    if type(s) ~= "string" then s = text(s, 1, "codepoint") end
    local len = #s
    i = i == nil and 1 or from(integer(i, 2, "codepoint"), len)
    local last = j == nil and i or from(integer(j, 3, "codepoint"), len)
    if i < 1 then badarg(2, "codepoint", "out of range") end
    if last > len then badarg(3, "codepoint", "out of range") end
    if i > last then return end
    local got, after = decode(s, i)
    if not got then error("invalid UTF-8 code", 2) end
    if after > last then return got end
    local out, n = { got }, 1
    while after <= last do
      got, after = decode(s, after)
      if not got then error("invalid UTF-8 code", 2) end
      n = n + 1
      out[n] = got
    end
    if n > 7000 then error("string slice too long", 2) end
    return unpack(out, 1, n)
  end

  function utf8.offset(s, n, i)
    s = text(s, 1, "offset")
    local len = #s
    n = integer(n, 2, "offset")
    if i == nil then
      i = n >= 0 and 1 or len + 1
    else
      i = from(integer(i, 3, "offset"), len)
    end
    if i < 1 or i > len + 1 then badarg(3, "offset", "position out of range") end
    if n == 0 then
      while i > 1 and continuation(s, i) do i = i - 1 end
    else
      if continuation(s, i) then error("initial position is a continuation byte", 2) end
      if n < 0 then
        while n < 0 and i > 1 do
          repeat i = i - 1 until i <= 1 or not continuation(s, i)
          n = n + 1
        end
      else
        n = n - 1
        while n > 0 and i <= len do
          repeat i = i + 1 until not continuation(s, i)
          n = n - 1
        end
      end
    end
    if n == 0 then return i end
    return nil
  end

  local function step(s, pos)
    local i = pos + 1
    if pos > 0 then
      while continuation(s, i) do i = i + 1 end
    end
    if i > #s then return nil end
    local got, after = decode(s, i)
    if not got or continuation(s, after) then error("invalid UTF-8 code", 2) end
    return i, got
  end

  function utf8.codes(s)
    return step, text(s, 1, "codes"), 0
  end

  _G.utf8 = utf8
end

if not string.pack then
  local MAXINT = 16
  local cached = 0

  local function digits(fmt, i)
    local from, to = find(fmt, "^%d+", i)
    if not from then return nil, i end
    return tonumber(sub(fmt, from, to)), to + 1
  end

  local function limit(v, default)
    v = v or default
    if v > MAXINT or v <= 0 then error(string.format("integral size (%d) out of limits [1,%d]", v, MAXINT), 0) end
    return v
  end

  local FIXED = { b = { "int", 1 }, B = { "uint", 1 }, h = { "int", 2 }, H = { "uint", 2 }, l = { "int", 8 },
    L = { "uint", 8 }, j = { "int", 8 }, J = { "uint", 8 }, T = { "uint", 8 }, f = { "float", 4 }, d = { "double", 8 },
    n = { "double", 8 }, x = { "pad", 1 } }

  local function option(fmt, i, state)
    local c = sub(fmt, i, i)
    i = i + 1
    local known = FIXED[c]
    if known then return known[1], known[2], i end
    local v
    if c == "i" or c == "I" then
      v, i = digits(fmt, i)
      return c == "i" and "int" or "uint", limit(v, 4), i
    elseif c == "s" then
      v, i = digits(fmt, i)
      return "lstr", limit(v, 8), i
    elseif c == "z" then
      return "zstr", 0, i
    elseif c == "c" then
      v, i = digits(fmt, i)
      if not v then error("missing size for format option 'c'", 0) end
      return "char", v, i
    elseif c == "X" then
      return "align", 0, i
    elseif c == " " then
      return nil, 0, i
    elseif c == "<" or c == "=" then
      state.little = true
      return nil, 0, i
    elseif c == ">" then
      state.little = false
      return nil, 0, i
    elseif c == "!" then
      v, i = digits(fmt, i)
      state.max = limit(v, 8)
      return nil, 0, i
    end
    error("invalid format option '" .. c .. "'", 0)
  end

  -- a mistake is kept in place, so what comes before it is checked first as in 5.3
  local function parse(fmt, name)
    local state = { little = true, max = 1 }
    local ops, i, n = {}, 1, #fmt
    local function step()
      local kind, size
      kind, size, i = option(fmt, i, state)
      if not kind then return end
      local align = size
      if kind == "align" then
        local next_kind, next_size
        if i <= n then next_kind, next_size, i = option(fmt, i, state) end
        if not next_size or next_kind == "char" or next_size == 0 then
          error("bad argument #1 to '" .. name .. "' (invalid next option for option 'X')", 0)
        end
        align = next_size
      end
      if align <= 1 or kind == "char" then
        align = 1
      else
        if align > state.max then align = state.max end
        local p = 1
        while p < align do p = p * 2 end
        if p ~= align then error("bad argument #1 to '" .. name .. "' (format asks for alignment not power of 2)", 0) end
      end
      ops[#ops + 1] = { kind = kind, size = size, align = align, little = state.little }
    end
    while i <= n do
      local ok, why = pcall(step)
      if not ok then
        ops[#ops + 1] = { kind = "bad", size = 0, align = 1, why = why }
        break
      end
    end
    return ops
  end

  local caches = { pack = {}, unpack = {}, packsize = {} }

  local function compiled(fmt, name)
    local ops = caches[name][fmt]
    if ops then return ops end
    ops = parse(text(fmt, 1, name, 3), name)
    if cached >= 256 then caches, cached = { pack = {}, unpack = {}, packsize = {} }, 0 end
    caches[name][fmt], cached = ops, cached + 1
    return ops
  end

  local zeros = string.rep("\0", 16)

  local function put_int(v, size, little, signed)
    if size == 1 then
      return char(v % 256)
    elseif size == 2 then
      local u = v % 65536
      local a = u % 256
      if little then return char(a, (u - a) / 256) end
      return char((u - a) / 256, a)
    elseif size == 4 then
      local u = v % 4294967296
      local a = u % 256
      u = (u - a) / 256
      local b = u % 256
      u = (u - b) / 256
      local c = u % 256
      if little then return char(a, b, c, (u - c) / 256) end
      return char((u - c) / 256, c, b, a)
    end
    local parts = {}
    for i = 1, size do
      local b = v % 256
      v = (v - b) / 256
      -- an unsigned value wraps at 8 bytes and is zero above them
      parts[i] = (i > 8 and not signed) and 0 or b
    end
    local out = char(unpack(parts, 1, size))
    if little then return out end
    return out:reverse()
  end

  local frexp, ldexp = math.frexp, math.ldexp

  local function even(x)
    local low = floor(x)
    local d = x - low
    if d > 0.5 or (d == 0.5 and low % 2 == 1) then return low + 1 end
    return low
  end

  local function split_float(v, bias, bits, top)
    local sign = 0
    if v < 0 or (v == 0 and 1 / v < 0) then sign, v = 1, -v end
    if v ~= v then return sign, top, 2 ^ (bits - 1) end
    if v == math.huge then return sign, top, 0 end
    if v == 0 then return sign, 0, 0 end
    local m, e = frexp(v)
    local exp = e + bias - 1
    local mant
    if exp <= 0 then
      mant, exp = even(ldexp(v, bias - 1 + bits)), 0
      if mant >= 2 ^ bits then mant, exp = 0, 1 end
    else
      mant = even((m * 2 - 1) * 2 ^ bits)
      if mant >= 2 ^ bits then mant, exp = 0, exp + 1 end
    end
    if exp >= top then return sign, top, 0 end
    return sign, exp, mant
  end

  local function put_float(v, size, little)
    local out
    if size == 4 then
      local sign, exp, mant = split_float(v, 127, 23, 255)
      out = char(mant % 256, floor(mant / 256) % 256, floor(mant / 65536) + (exp % 2) * 128, floor(exp / 2) + sign * 128)
    else
      local sign, exp, mant = split_float(v, 1023, 52, 2047)
      local low = mant % 4294967296
      local high = (mant - low) / 4294967296
      out = put_int(low, 4, true) ..
        char(high % 256, floor(high / 256) % 256, floor(high / 65536) + (exp % 16) * 16, floor(exp / 16) + sign * 128)
    end
    if little then return out end
    return out:reverse()
  end

  local function get_float(s, pos, size, little)
    local a, b, c, d, e, f, g, h
    if size == 4 then
      a, b, c, d = byte(s, pos, pos + 3)
      if not little then a, b, c, d = d, c, b, a end
      local sign = d >= 128 and -1 or 1
      local exp = (d % 128) * 2 + floor(c / 128)
      local mant = (c % 128) * 65536 + b * 256 + a
      if exp == 255 then
        if mant == 0 then return sign * math.huge end
        return 0 / 0
      end
      if exp == 0 then return sign * ldexp(mant, -149) end
      return sign * ldexp(mant + 8388608, exp - 150)
    end
    a, b, c, d, e, f, g, h = byte(s, pos, pos + 7)
    if not little then a, b, c, d, e, f, g, h = h, g, f, e, d, c, b, a end
    local sign = h >= 128 and -1 or 1
    local exp = (h % 128) * 16 + floor(g / 16)
    local mant = ((((((g % 16) * 256 + f) * 256 + e) * 256 + d) * 256 + c) * 256 + b) * 256 + a
    if exp == 2047 then
      if mant == 0 then return sign * math.huge end
      return 0 / 0
    end
    if exp == 0 then return sign * ldexp(mant, -1074) end
    return sign * ldexp(mant + 4503599627370496, exp - 1075)
  end

  local function get_int(s, pos, size, little, signed)
    if size == 1 then
      local a = byte(s, pos)
      if signed and a >= 128 then return a - 256 end
      return a
    elseif size == 2 then
      local a, b = byte(s, pos, pos + 1)
      if not little then a, b = b, a end
      local v = b * 256 + a
      if signed and v >= 32768 then return v - 65536 end
      return v
    elseif size == 4 then
      local a, b, c, d = byte(s, pos, pos + 3)
      if not little then a, b, c, d = d, c, b, a end
      local v = ((d * 256 + c) * 256 + b) * 256 + a
      if signed and v >= 2147483648 then return v - 4294967296 end
      return v
    end
    local first, last, step = pos + size - 1, pos, -1
    if not little then first, last, step = pos, pos + size - 1, 1 end
    local negative = signed and byte(s, first) >= 128
    local v = 0
    for i = first, last, step do
      local b = byte(s, i)
      if negative then b = 255 - b end
      -- 2^45 * 256 is the last value a double still counts by ones
      if v > 35184372088832 or (v == 35184372088832 and (negative or b > 0)) then
        error(string.format("%d-byte integer does not fit into Lua Integer", size), 3)
      end
      v = v * 256 + b
    end
    if negative then return -v - 1 end
    return v
  end

  function string.pack(fmt, ...)
    local ops = compiled(fmt, "pack")
    local out, n, total, arg = {}, 0, 0, 0
    local args = { ... }
    local count = select("#", ...)
    for i = 1, #ops do
      local op = ops[i]
      local kind, size, align = op.kind, op.size, op.align
      if align > 1 then
        local pad = (align - total % align) % align
        if pad > 0 then
          n = n + 1
          out[n] = sub(zeros, 1, pad)
          total = total + pad
        end
      end
      if kind == "bad" then
        error(op.why, 2)
      elseif kind == "pad" then
        n = n + 1
        out[n] = "\0"
        total = total + 1
      elseif kind ~= "align" then
        arg = arg + 1
        local v = args[arg]
        if arg > count then
          local want = (kind == "char" or kind == "lstr" or kind == "zstr") and "string" or "number"
          badarg(arg + 1, "pack", want .. " expected, got nil")
        end
        if kind == "int" or kind == "uint" then
          v = integer(v, arg + 1, "pack")
          if v >= 9223372036854775808 or v < -9223372036854775808 then
            badarg(arg + 1, "pack", "number has no integer representation")
          end
          if size < 8 then
            local lim = 2 ^ (size * 8 - 1)
            if kind == "int" then
              if v < -lim or v >= lim then badarg(arg + 1, "pack", "integer overflow") end
            elseif v < 0 or v >= lim * 2 then
              badarg(arg + 1, "pack", "unsigned overflow")
            end
          end
          n = n + 1
          out[n] = put_int(v, size, op.little, kind == "int")
          total = total + size
        elseif kind == "float" or kind == "double" then
          n = n + 1
          out[n] = put_float(number(v, arg + 1, "pack"), size, op.little)
          total = total + size
        else
          v = text(v, arg + 1, "pack")
          if kind == "char" then
            if #v > size then badarg(arg + 1, "pack", "string longer than given size") end
            n = n + 1
            out[n] = v
            if #v < size then
              n = n + 1
              out[n] = string.rep("\0", size - #v)
            end
            total = total + size
          elseif kind == "lstr" then
            if size < 8 and #v >= 2 ^ (size * 8) then badarg(arg + 1, "pack", "string length does not fit in given size") end
            out[n + 1] = put_int(#v, size, op.little)
            out[n + 2] = v
            n = n + 2
            total = total + size + #v
          else
            if find(v, "\0", 1, true) then badarg(arg + 1, "pack", "string contains zeros") end
            out[n + 1] = v
            out[n + 2] = "\0"
            n = n + 2
            total = total + #v + 1
          end
        end
      end
    end
    if n == 1 then return out[1] end
    return concat(out, "", 1, n)
  end

  function string.unpack(fmt, s, pos)
    local ops = compiled(fmt, "unpack")
    if type(s) ~= "string" then s = text(s, 2, "unpack") end
    local len = #s
    if pos == nil then
      pos = 1
    else
      pos = integer(pos, 3, "unpack")
      if pos < 0 then pos = len + pos + 1 end
      if pos < 1 or pos > len + 1 then badarg(3, "unpack", "initial position out of string") end
    end
    local out, n = {}, 0
    for i = 1, #ops do
      local op = ops[i]
      local kind, size, align = op.kind, op.size, op.align
      if align > 1 then pos = pos + (align - (pos - 1) % align) % align end
      if kind == "align" then size = 0 end
      if pos + size > len + 1 then badarg(2, "unpack", "data string too short") end
      if kind == "bad" then error(op.why, 2) end
      if kind == "int" or kind == "uint" then
        n = n + 1
        out[n] = get_int(s, pos, size, op.little, kind == "int")
      elseif kind == "float" or kind == "double" then
        n = n + 1
        out[n] = get_float(s, pos, size, op.little)
      elseif kind == "char" then
        n = n + 1
        out[n] = sub(s, pos, pos + size - 1)
      elseif kind == "lstr" then
        local many = get_int(s, pos, size, op.little, false)
        if many < 0 or pos + size + many > len + 1 then badarg(2, "unpack", "data string too short") end
        n = n + 1
        out[n] = sub(s, pos + size, pos + size + many - 1)
        pos = pos + many
      elseif kind == "zstr" then
        local stop = find(s, "\0", pos, true)
        if not stop then badarg(2, "unpack", "unfinished string for format 'z'") end
        n = n + 1
        out[n] = sub(s, pos, stop - 1)
        pos = stop + 1
      end
      pos = pos + size
    end
    if n == 1 then return out[1], pos end
    n = n + 1
    out[n] = pos
    return unpack(out, 1, n)
  end

  function string.packsize(fmt)
    local ops = compiled(fmt, "packsize")
    local total = 0
    for i = 1, #ops do
      local op = ops[i]
      if op.kind == "bad" then error(op.why, 2) end
      if op.kind == "lstr" or op.kind == "zstr" then badarg(1, "packsize", "variable-length format") end
      if op.align > 1 then total = total + (op.align - total % op.align) % op.align end
      if op.kind ~= "align" then total = total + op.size end
      if total > 2147483647 then badarg(1, "packsize", "format result too large") end
    end
    return total
  end
end

if not rawget(_G, "buffer") then
  local pack, unpack_string, packsize = string.pack, string.unpack, string.packsize
  local lib = {}
  local data = setmetatable({}, { __mode = "k" })
  local proxy, make

  local meta = {
    __index = lib,
    __len = function(b) return data[b].n end,
    __newindex = function() error("attempt to modify a buffer", 2) end,
    __tostring = function(b) return (tostring(data[b]):gsub("^table", "buffer")) end,
  }

  -- newproxy is how 5.1 makes a userdata; a later lua gets a table
  if rawget(_G, "newproxy") then
    proxy = newproxy(true)
    local own = getmetatable(proxy)
    for k, v in pairs(meta) do own[k] = v end
    own.__metatable = "buffer"
    make = function() return newproxy(proxy) end
  else
    meta.__metatable = "buffer"
    make = function() return setmetatable({}, meta) end
  end

  local function new(bytes, n)
    local b = make()
    data[b] = { bytes = bytes, n = n }
    return b
  end

  local function whole(v, n, name)
    return integer(v, n, name, 3)
  end

  -- a written number drops its fraction, infinity and nan have no bytes
  local function written(v, n, name)
    if type(v) ~= "number" then v = number(v, n, name, 3) end
    if v ~= v or v == math.huge or v == -math.huge then badarg(n, name, "number has no integer representation", 3) end
    return v < 0 and -floor(-v) or floor(v)
  end

  local function open(b, name)
    local got = data[b]
    if not got then badarg(1, name, "buffer expected, got " .. type(b), 3) end
    return got
  end

  local function span(got, offset, count, name)
    offset = whole(offset, 2, name)
    if not (offset >= 0 and count >= 0 and offset + count <= got.n) then error("buffer access out of bounds", 3) end
    return offset
  end

  local function fresh(n)
    local bytes = {}
    for i = 0, n - 1 do bytes[i] = 0 end
    return bytes
  end

  local function load(bytes, offset, s, count)
    for from = 1, count, 4096 do
      local to = from + 4095
      if to > count then to = count end
      local chunk = { byte(s, from, to) }
      for i = 1, to - from + 1 do bytes[offset + from + i - 2] = chunk[i] end
    end
  end

  local function slice(bytes, offset, count)
    if count <= 4096 then
      if count <= 0 then return "" end
      return char(unpack(bytes, offset, offset + count - 1))
    end
    local out = {}
    for from = offset, offset + count - 1, 4096 do
      local to = from + 4095
      if to > offset + count - 1 then to = offset + count - 1 end
      out[#out + 1] = char(unpack(bytes, from, to))
    end
    return concat(out)
  end

  function lib.create(size)
    size = whole(size, 1, "create")
    if not (size >= 0 and size <= 1073741824) then badarg(1, "create", "size") end
    return new(fresh(size), size)
  end

  function lib.fromstring(s)
    s = text(s, 1, "fromstring")
    local bytes = {}
    load(bytes, 0, s, #s)
    return new(bytes, #s)
  end

  function lib.tostring(b)
    local got = open(b, "tostring")
    return slice(got.bytes, 0, got.n)
  end

  function lib.len(b)
    return open(b, "len").n
  end

  for _, size in ipairs{ 1, 2, 4 } do
    local bits = size * 8
    local range = size == 1 and 256 or size == 2 and 65536 or 4294967296
    local half = range / 2

    local function reader(name, signed)
      return function(b, offset)
        local got = data[b] or open(b, name)
        offset = span(got, offset, size, name)
        local bytes = got.bytes
        local v = bytes[offset]
        if size == 2 then
          v = v + bytes[offset + 1] * 256
        elseif size == 4 then
          v = v + bytes[offset + 1] * 256 + bytes[offset + 2] * 65536 + bytes[offset + 3] * 16777216
        end
        if signed and v >= half then return v - range end
        return v
      end
    end

    local function writer(name)
      return function(b, offset, v)
        local got = data[b] or open(b, name)
        offset = span(got, offset, size, name)
        v = written(v, 3, name)
        local bytes = got.bytes
        for i = 0, size - 1 do
          local low = v % 256
          bytes[offset + i] = floor(low)
          v = (v - low) / 256
        end
      end
    end

    lib["readu" .. bits] = reader("readu" .. bits, false)
    lib["readi" .. bits] = reader("readi" .. bits, true)
    lib["writeu" .. bits] = writer("writeu" .. bits)
    lib["writei" .. bits] = writer("writei" .. bits)
  end

  for _, f in ipairs{ { "f32", "<f", 4 }, { "f64", "<d", 8 } } do
    local kind, fmt, size = f[1], f[2], f[3]
    lib["read" .. kind] = function(b, offset)
      local got = data[b] or open(b, "read" .. kind)
      offset = span(got, offset, size, "read" .. kind)
      return (unpack_string(fmt, slice(got.bytes, offset, size)))
    end
    lib["write" .. kind] = function(b, offset, v)
      local got = data[b] or open(b, "write" .. kind)
      offset = span(got, offset, size, "write" .. kind)
      load(got.bytes, offset, pack(fmt, number(v, 3, "write" .. kind)), size)
    end
  end

  function lib.readstring(b, offset, count)
    local got = open(b, "readstring")
    count = whole(count, 3, "readstring")
    offset = span(got, offset, count, "readstring")
    return slice(got.bytes, offset, count)
  end

  function lib.writestring(b, offset, s, count)
    local got = open(b, "writestring")
    s = text(s, 3, "writestring")
    if count == nil then count = #s else count = whole(count, 4, "writestring") end
    if count > #s then error("string length overflow", 2) end
    offset = span(got, offset, count, "writestring")
    load(got.bytes, offset, s, count)
  end

  function lib.fill(b, offset, value, count)
    local got = open(b, "fill")
    offset = whole(offset, 2, "fill")
    value = written(value, 3, "fill") % 256
    if count == nil then count = got.n - offset else count = whole(count, 4, "fill") end
    offset = span(got, offset, count, "fill")
    local bytes = got.bytes
    for i = offset, offset + count - 1 do bytes[i] = value end
  end

  function lib.copy(target, offset, source, from, count)
    local to, src = open(target, "copy"), data[source]
    if not src then badarg(3, "copy", "buffer expected, got " .. type(source)) end
    from = from == nil and 0 or whole(from, 4, "copy")
    if count == nil then count = src.n - from else count = whole(count, 5, "copy") end
    from = span(src, from, count, "copy")
    offset = span(to, offset, count, "copy")
    local a, b = to.bytes, src.bytes
    if offset <= from then
      for i = 0, count - 1 do a[offset + i] = b[from + i] end
    else
      for i = count - 1, 0, -1 do a[offset + i] = b[from + i] end
    end
  end

  -- alignment counts from the start of the buffer, so lead with what is before the offset
  local function lead(fmt, offset)
    if type(fmt) ~= "string" or not find(fmt, "!", 1, true) then return fmt, 0 end
    local skip = offset % 16
    return string.rep("x", skip) .. fmt, skip
  end

  function lib.pack(b, offset, fmt, ...)
    local got = open(b, "pack")
    offset = span(got, offset, 0, "pack")
    local aligned, skip = lead(fmt, offset)
    local s = pack(aligned, ...)
    if skip > 0 then s = sub(s, skip + 1) end
    if offset + #s > got.n then error("buffer access out of bounds", 2) end
    load(got.bytes, offset, s, #s)
    return offset + #s
  end

  local sizes = {}

  function lib.unpack(b, offset, fmt)
    local got = open(b, "unpack")
    offset = span(got, offset, 0, "unpack")
    local aligned, skip = lead(fmt, offset)
    local size = sizes[aligned]
    if size == nil then
      local ok, n = pcall(packsize, aligned)
      size = ok and n or false
      sizes[aligned] = size
    end
    if size and offset + size - skip > got.n then error("buffer access out of bounds", 2) end
    local s = slice(got.bytes, offset, size and size - skip or got.n - offset)
    if skip > 0 then s = string.rep("\0", skip) .. s end
    local out = { unpack_string(aligned, s) }
    local n = #out
    out[n] = offset + out[n] - 1 - skip
    return unpack(out, 1, n)
  end

  _G.buffer = lib
end
