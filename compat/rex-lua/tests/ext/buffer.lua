local t = dofile((arg[0]:match("^(.*/)") or "./") .. "check.lua")
local b = buffer.create(16)
t.eq("type", type(b), rawget(_G, "newproxy") and "userdata" or "table")
t.eq("len", { buffer.len(b), #b, b:len() }, { 16, 16, 16 })
t.eq("zeros", buffer.tostring(b), string.rep("\0", 16))
t.ok("same bytes are not equal", buffer.create(1) ~= buffer.create(1))
t.ok("equal to itself", b == b)

-- write, offset, value, read, wanted
for _, r in ipairs{
  { "u8", 200, "u8", 200 }, { "u8", 256, "u8", 0 }, { "u8", -1, "u8", 255 }, { "i8", 200, "i8", -56 },
  { "u16", 65537, "u16", 1 }, { "i16", -2, "i16", -2 }, { "i16", -2, "u16", 65534 },
  { "u32", 4294967295, "u32", 4294967295 }, { "u32", 4294967295, "i32", -1 }, { "i32", -5, "i32", -5 },
  { "u32", 2 ^ 32 + 7, "u32", 7 }, { "f32", 1.5, "f32", 1.5 }, { "f64", -1 / 3, "f64", -1 / 3 },
  { "u8", 3.9, "u8", 3 },
} do
  local c = buffer.create(9)
  buffer["write" .. r[1]](c, 1, r[2])
  t.eq("write" .. r[1] .. " " .. r[2] .. " read" .. r[3], buffer["read" .. r[3]](c, 1), r[4])
end

local c = buffer.create(4)
c:writeu32(0, 0x01020304)
t.eq("little endian", buffer.tostring(c), "\4\3\2\1")
t.eq("method read", c:readu8(0), 4)
t.eq("last byte", c:readu8(#c - 1), 1)

local s = buffer.fromstring("hello world")
t.eq("fromstring", { #s, buffer.tostring(s) }, { 11, "hello world" })
t.eq("readstring", s:readstring(6, 5), "world")
t.eq("readstring none", s:readstring(11, 0), "")
s:writestring(0, "J")
s:writestring(6, "there!", 5)
t.eq("writestring", s:tostring(), "Jello there")
s:fill(0, 65, 2)
t.eq("fill count", s:tostring(), "AAllo there")
s:fill(8, 66)
t.eq("fill the rest", s:tostring(), "AAllo thBBB")
local d = buffer.fromstring("123456")
d:copy(2, d, 0, 4)
t.eq("copy onto itself", d:tostring(), "121234")
d:copy(0, d, 2, 4)
t.eq("copy back", d:tostring(), "123434")
local e = buffer.create(4)
e:copy(1, buffer.fromstring("abc"))
t.eq("copy whole", e:tostring(), "\0abc")

local p = buffer.create(32)
local next_at = buffer.pack(p, 2, ">i4 s1 z", -7, "ab", "cd")
t.eq("pack returns the next offset", next_at, 12)
t.eq("unpack", t.all(buffer.unpack(p, 2, ">i4 s1 z")), { -7, "ab", "cd", 12 })
t.eq("unpack fixed", t.all(p:unpack(2, ">i4")), { -7, 6 })

local big = buffer.fromstring(string.rep("abc", 5000))
t.eq("long round trip", buffer.tostring(big), string.rep("abc", 5000))
t.eq("long slice", big:readstring(1, 9000), string.rep("abc", 5000):sub(2, 9001))

t.errors{
  { "read past", buffer.readu8, { b, 16 }, "out of bounds" },
  { "read across", buffer.readu32, { b, 13 }, "out of bounds" },
  { "read negative", buffer.readu8, { b, -1 }, "out of bounds" },
  { "write past", buffer.writef64, { b, 9, 1 }, "out of bounds" },
  { "readstring past", buffer.readstring, { b, 10, 7 }, "out of bounds" },
  { "writestring past", buffer.writestring, { b, 15, "ab" }, "out of bounds" },
  { "writestring count", buffer.writestring, { b, 0, "ab", 3 }, "string" },
  { "fill past", buffer.fill, { b, 8, 0, 9 }, "out of bounds" },
  { "copy past", buffer.copy, { b, 0, buffer.create(17) }, "out of bounds" },
  { "pack past", buffer.pack, { b, 14, "i4", 1 }, "buffer" },
  { "pack range", buffer.pack, { b, 0, "i1", 300 }, "integer overflow" },
  { "unpack past", buffer.unpack, { b, 14, "i4" }, "buffer" },
  { "create negative", buffer.create, { -1 }, "size" },
  { "create fraction", buffer.create, { 2.5 }, "number has no integer representation" },
  { "offset fraction", buffer.readu8, { b, 1.5 }, "number has no integer representation" },
  { "write infinity", buffer.writeu8, { b, 0, math.huge }, "number has no integer representation" },
  { "not a buffer", buffer.readu8, { "x", 0 }, "buffer expected" },
}
t.ok("tostring", tostring(b):find("^buffer: ") ~= nil, tostring(b))
t.eq("create through a buffer", #b.create(3), 3)
t.eq("a number as a string", buffer.fromstring(5):tostring(), "5")
local a = buffer.create(16)
t.eq("pack aligns from the buffer start", a:pack(1, "!4 b i4", 1, 2), 8)
t.eq("aligned bytes", a:readstring(0, 8), "\0\1\0\0\2\0\0\0")
t.eq("unpack aligns from the buffer start", t.all(a:unpack(2, "!4 i4")), { 2, 8 })
t.done("buffer")
