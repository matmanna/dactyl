-- helpers.lua on its own: widths, cutting, times and locks
local here = arg[0]:match("^(.*/)") or "./"
local rex = {}
local columns, clusters = dofile(here .. "../../helpers.lua")(rex, function() return { v = 1.5 } end, false, {})
local passed, failed = 0, 0
local function is(name, got, want)
  if got == want then passed = passed + 1 return end
  failed = failed + 1
  print("FAIL helpers " .. name .. ": " .. tostring(got) .. ", wanted " .. tostring(want))
end

local family = "\240\159\145\168\226\128\141\240\159\145\169\226\128\141\240\159\145\167"
for _, w in ipairs{ { "", 0 }, { "abc", 3 }, { "木の扉", 6 }, { "🚪", 2 }, { "🚀", 2 }, { "e\204\129", 1 },
  { "\226\152\130", 1 }, { "\226\152\130\239\184\143", 2 }, { family, 2 }, { "🇫🇷", 2 }, { "🇫🇷🇩🇪", 4 }, { "👍🏽", 2 },
  { "…", 1 }, { "│", 1 }, { "ｆ", 2 } } do
  is("width of " .. w[1], rex.text.width(w[1]), w[2])
end
is("clusters", #clusters("a" .. family .. "e\204\129"), 3)
is("columns", columns("a木"), 3)
is("pad", rex.text.pad("木", 4) .. "|", "木  |")
is("pad longer", rex.text.pad("abcd", 2), "abcd")
is("truncate", rex.text.truncate("abcdef", 4), "abcd")
is("truncate with a mark", rex.text.truncate("abcdef", 4, "…"), "abc…")
is("truncate what fits", rex.text.truncate("abcd", 4, "…"), "abcd")
is("truncate before half a character", rex.text.truncate("木の扉", 4, "…"), "木…")
is("truncate to nothing", rex.text.truncate("abc", 0, "…"), "")
is("truncate_left", rex.text.truncate_left("abcdef", 4, "…"), "…def")
is("truncate_left wide", rex.text.truncate_left("木の扉", 3), "扉")
is("format", rex.time.format(951782400.9), "2000-02-29T00:00:00Z")
is("format out of range", (rex.time.format(1e18)), nil)
is("format not a number", (rex.time.format(0 / 0)), nil)
for _, seconds in ipairs{ 0, 86399, 951782400, 1709210096, 4102444800, -86400 } do
  is("there and back", rex.time.parse(rex.time.format(seconds)), seconds)
end
is("parse an offset", rex.time.parse("1970-01-01T01:30:00+01:30"), 0)
is("parse a fraction", rex.time.parse("1970-01-01T00:00:01.25Z"), 1.25)
for _, bad in ipairs{ "", "1970-01-01", "1970-01-01T00:00:00", "1970-02-30T00:00:00Z", "1970-01-01T24:00:00Z", "x" } do
  local got, why = rex.time.parse(bad)
  is("parse refuses " .. bad, got == nil and type(why), "string")
end
local lock = rex.lock("a")
is("lock", lock ~= nil, true)
is("lock again", select(2, rex.lock("a")), "busy")
lock:release()
local second = rex.lock("a")
lock:release()
is("an old handle does not free a new lock", (rex.lock("a")), nil)
second:release()
is("free", rex.lock("a") ~= nil, true)

print("helpers passed: " .. passed .. ", failed: " .. failed)
if failed > 0 then os.exit(1) end
