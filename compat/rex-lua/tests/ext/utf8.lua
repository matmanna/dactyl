local t = dofile((arg[0]:match("^(.*/)") or "./") .. "check.lua")
local nil_at = function(at) return { n = 2, nil, at } end
local word = "h\195\169\226\130\172\240\159\152\128!" -- h, e acute, euro, a face, !

t.rows{
  { "char none", utf8.char, {}, { "" } },
  { "char ascii", utf8.char, { 72, 105 }, { "Hi" } },
  { "char every length", utf8.char, { 0x7F, 0x80, 0x7FF, 0x800, 0xFFFF, 0x10000 },
    { "\127\194\128\223\191\224\160\128\239\191\191\240\144\128\128" } },
  { "char highest", utf8.char, { 0x10FFFF }, { "\244\143\191\191" } },
  { "len empty", utf8.len, { "" }, { 0 } },
  { "len ascii", utf8.len, { "hello" }, { 5 } },
  { "len mixed", utf8.len, { word }, { 5 } },
  { "len from a position", utf8.len, { word, 2 }, { 4 } },
  { "len between", utf8.len, { word, 2, 4 }, { 2 } },
  { "len negative", utf8.len, { word, -1 }, { 1 } },
  { "len at the end", utf8.len, { "abc", 4 }, { 0 } },
  { "len j past i", utf8.len, { "abc", 3, 1 }, { 0 } },
  { "len counts a char that starts before j", utf8.len, { "\226\130\172", 1, 1 }, { 1 } },
  { "len inside a char", utf8.len, { word, 3 }, nil_at(3) },
  { "len bad byte", utf8.len, { "ab\255cd" }, nil_at(3) },
  { "len truncated", utf8.len, { "ab\226\130" }, nil_at(3) },
  { "len overlong", utf8.len, { "\192\128" }, nil_at(1) },
  { "len surrogate", utf8.len, { "\237\160\128" }, { 1 } },
  { "codepoint surrogate", utf8.codepoint, { "\237\160\128" }, { 0xD800 } },
  { "len too high", utf8.len, { "\244\144\128\128" }, nil_at(1) },
  { "codepoint first", utf8.codepoint, { "hi" }, { 104 } },
  { "codepoint range", utf8.codepoint, { word, 1, -1 }, { 104, 233, 8364, 128512, 33 } },
  { "codepoint one", utf8.codepoint, { word, 4 }, { 8364 } },
  { "codepoint negative", utf8.codepoint, { word, -1 }, { 33 } },
  { "codepoint empty", utf8.codepoint, { "abc", 3, 2 }, {} },
  { "offset first", utf8.offset, { word, 1 }, { 1 } },
  { "offset third", utf8.offset, { word, 3 }, { 4 } },
  { "offset one past", utf8.offset, { word, 6 }, { #word + 1 } },
  { "offset too far", utf8.offset, { word, 7 }, { n = 1 } },
  { "offset last", utf8.offset, { word, -1 }, { #word } },
  { "offset second to last", utf8.offset, { word, -2 }, { 7 } },
  { "offset of this char", utf8.offset, { word, 0, 9 }, { 7 } },
  { "offset from i", utf8.offset, { word, 2, 2 }, { 4 } },
  { "offset back from i", utf8.offset, { word, -1, 4 }, { 2 } },
}

t.errors{
  { "char negative", utf8.char, { -1 }, "bad argument #1 to 'char' (value out of range)" },
  { "char too large", utf8.char, { 65, 0x110000 }, "bad argument #2 to 'char' (value out of range)" },
  { "char fraction", utf8.char, { 1.5 }, "number has no integer representation" },
  { "char string", utf8.char, { "x" }, "number expected" },
  { "len no string", utf8.len, { {} }, "string expected" },
  { "len start", utf8.len, { "abc", 5 }, "initial position out of string" },
  { "len end", utf8.len, { "abc", 1, 4 }, "final position out of string" },
  { "codepoint bad", utf8.codepoint, { "\255" }, "invalid UTF-8 code" },
  { "codepoint before", utf8.codepoint, { "abc", -4 }, "out of range" },
  { "codepoint after", utf8.codepoint, { "abc", 1, 4 }, "out of range" },
  { "offset in a char", utf8.offset, { word, 1, 3 }, "initial position is a continuation byte" },
  { "offset bounds", utf8.offset, { "abc", 1, 5 }, "position out of range" },
  { "codes stray byte", function(s) for _ in utf8.codes(s) do end end, { "a\128" }, "invalid UTF-8 code" },
  { "codes bad", function(s) for _ in utf8.codes(s) do end end, { "a\255" }, "invalid UTF-8 code" },
  { "codes starts inside", function(s) for _ in utf8.codes(s) do end end, { "\128" }, "invalid UTF-8 code" },
}

local seen = {}
for p, c in utf8.codes(word) do seen[#seen + 1] = p .. ":" .. c end
t.eq("codes", table.concat(seen, " "), "1:104 2:233 4:8364 7:128512 11:33")
for _ in utf8.codes("") do t.ok("codes empty", false) end
local chars = {}
for c in word:gmatch(utf8.charpattern) do chars[#chars + 1] = c end
t.eq("charpattern", #chars, 5)
t.eq("charpattern rebuilds", table.concat(chars), word)

for c = 0, 0x10FFFF, 997 do
  local s = utf8.char(c)
  if utf8.codepoint(s) ~= c or utf8.len(s) ~= 1 then t.ok("round trip " .. c, false) end
end
t.done("utf8")
