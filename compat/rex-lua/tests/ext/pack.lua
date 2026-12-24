local t = dofile((arg[0]:match("^(.*/)") or "./") .. "check.lua")
local pack, unpack, size = string.pack, string.unpack, string.packsize

-- format, values, bytes
local rows = {
  { "b", { -2 }, "\254" }, { "B", { 200 }, "\200" },
  { "h", { -2 }, "\254\255" }, { ">H", { 258 }, "\1\2" },
  { "i", { -2 }, "\254\255\255\255" }, { "<I3", { 66051 }, "\3\2\1" }, { ">i3", { -2 }, "\255\255\254" },
  { ">I4", { 16909060 }, "\1\2\3\4" }, { "i8", { -1 }, string.rep("\255", 8) },
  { "j", { 9007199254740992 }, "\0\0\0\0\0\0\32\0" }, { "i8", { -9007199254740992 }, "\0\0\0\0\0\0\224\255" },
  { "i16", { -2 }, "\254" .. string.rep("\255", 15) }, { "I9", { 5 }, "\5" .. string.rep("\0", 8) },
  { "I16", { -1 }, string.rep("\255", 8) .. string.rep("\0", 8) },
  { "f", { 1.5 }, "\0\0\192\63" }, { ">f", { -2 }, "\192\0\0\0" },
  { "d", { 1.5 }, "\0\0\0\0\0\0\248\63" }, { ">n", { -0.25 }, "\191\208\0\0\0\0\0\0" },
  { "f", { math.huge }, "\0\0\128\127" }, { "d", { -math.huge }, "\0\0\0\0\0\0\240\255" },
  { "d", { 4.9406564584124654e-324 }, "\1\0\0\0\0\0\0\0" }, { "f", { 2 ^ -149 }, "\1\0\0\0" },
  { "z", { "ab" }, "ab\0" }, { "s1", { "ab" }, "\2ab" }, { ">s2", { "ab" }, "\0\2ab" },
  { "s", { "" }, string.rep("\0", 8) }, { "c3", { "abc" }, "abc" }, { "c0", { "" }, "" },
  { "<i2 >i2 =i2", { 1, 1, 1 }, "\1\0\0\1\1\0" },
  { "!4 b i4", { 1, 2 }, "\1\0\0\0\2\0\0\0" }, { "! b d", { 1, 0 }, "\1" .. string.rep("\0", 15) },
  { "b !2 i4", { 1, 2 }, "\1\0\2\0\0\0" }, { "i4", { 3 }, "\3\0\0\0" },
  { "!4 b Xi4", { 1 }, "\1\0\0\0" }, { "bXi4b", { 1, 2 }, "\1\2" },
}
for _, r in ipairs(rows) do
  local fmt, values, bytes = r[1], r[2], r[3]
  t.eq("pack " .. fmt, pack(fmt, (table.unpack)(values)), bytes)
  -- I16 of -1 is 64 set bits, past what reads back
  if fmt ~= "I16" then
    local got = t.all(unpack(fmt, bytes))
    t.eq("unpack " .. fmt .. " next", got[got.n], #bytes + 1)
    got[got.n], got.n = nil, got.n - 1
    t.eq("unpack " .. fmt, got, values)
  end
end

t.eq("x pads", pack("bxb", 1, 2), "\1\0\2")
t.eq("short c is padded", pack("c4", "ab"), "ab\0\0")
t.eq("numeric string", pack("i2", "7"), "\7\0")
t.eq("number as string", pack("z", 12), "12\0")
t.eq("float rounds to even", { unpack("f", pack("f", 1 + 2 ^ -24)) }, { 1, 5 })
t.eq("float overflows to inf", (unpack("f", pack("f", 1e39))), math.huge)
local zero = unpack("d", pack("d", -1 / math.huge))
t.ok("negative zero", zero == 0 and 1 / zero < 0)
local nan = unpack("d", pack("d", 0 / 0))
t.ok("nan", nan ~= nan)
nan = unpack("f", pack("f", 0 / 0))
t.ok("nan float", nan ~= nan)
t.eq("method", ("<i2"):pack(5), "\5\0")

t.rows{
  { "from a position", unpack, { "b", "\1\2\3", 2 }, { 2, 3 } },
  { "from the end", unpack, { "b", "\1\2\3", -1 }, { 3, 4 } },
  { "nothing to read", unpack, { "", "abc", 4 }, { 4 } },
  { "align from the start of the data", unpack, { "!4 i4", "\0\0\0\0\9\0\0\0", 2 }, { 9, 9 } },
  { "size fixed", size, { "i4 d c3 x" }, { 16 } },
  { "size aligned", size, { "!8 b d" }, { 16 } },
  { "size X", size, { "!8 b Xd" }, { 8 } },
  { "size empty", size, { "" }, { 0 } },
}

t.errors{
  { "i1 high", pack, { "i1", 128 }, "integer overflow" },
  { "i1 low", pack, { "i1", -129 }, "integer overflow" },
  { "I1 negative", pack, { "B", -1 }, "unsigned overflow" },
  { "I2 high", pack, { "H", 65536 }, "unsigned overflow" },
  { "i4 high", pack, { "i4", 2147483648 }, "integer overflow" },
  { "i8 too large", pack, { "i8", 2 ^ 63 }, "number has no integer representation" },
  { "fraction", pack, { "i4", 1.5 }, "number has no integer representation" },
  { "infinite", pack, { "i4", math.huge }, "number has no integer representation" },
  { "not a number", pack, { "i4", "x" }, "number expected, got string" },
  { "missing", pack, { "i4 i4", 1 }, "bad argument #3 to 'pack' (number expected, got nil)" },
  { "missing string", pack, { "z" }, "string expected, got nil" },
  { "long c", pack, { "c2", "abc" }, "string longer than given size" },
  { "long s1", pack, { "s1", string.rep("a", 256) }, "string length does not fit in given size" },
  { "zero in z", pack, { "z", "a\0b" }, "string contains zeros" },
  { "unknown option", pack, { "w", 1 }, "invalid format option 'w'" },
  { "size 17", pack, { "i17", 1 }, "integral size (17) out of limits [1,16]" },
  { "size 0", pack, { "i0", 1 }, "out of limits" },
  { "c without size", pack, { "c", "a" }, "missing size for format option 'c'" },
  { "X alone", pack, { "X" }, "invalid next option for option 'X'" },
  { "X of char", pack, { "Xz" }, "invalid next option for option 'X'" },
  { "align 3", pack, { "!4 b i3", 1, 2 }, "alignment not power of 2" },
  { "short data", unpack, { "i4", "abc" }, "data string too short" },
  { "short s", unpack, { "s1", "\5ab" }, "data string too short" },
  { "no zero", unpack, { "z", "abc" }, "unfinished string for format 'z'" },
  { "past the end", unpack, { "b", "a", 3 }, "initial position out of string" },
  { "position zero", unpack, { "b", "a", 0 }, "initial position out of string" },
  { "before the start", unpack, { "b", "a", -2 }, "initial position out of string" },
  { "over 2^53", unpack, { "i8", "\1\0\0\0\0\0\32\0" }, "8-byte integer does not fit" },
  { "under -2^53", unpack, { "i8", "\255\255\255\255\255\255\223\255" }, "8-byte integer does not fit" },
  { "unsigned all ones", unpack, { "I8", string.rep("\255", 8) }, "8-byte integer does not fit" },
  { "wide", unpack, { "i16", string.rep("\1", 16) }, "16-byte integer does not fit" },
  { "packsize s", size, { "s4" }, "variable-length format" },
  { "packsize z", size, { "z" }, "variable-length format" },
}
t.done("string.pack")
