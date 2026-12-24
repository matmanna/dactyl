-- shared by the files here: loads ext.lua and counts
local here = arg[0]:match("^(.*/)") or "./"
dofile(here .. "../../ext.lua")

local passed, failed = 0, 0
local t = {}

local function show(v)
  if type(v) == "string" then return string.format("%q", v) end
  if type(v) ~= "table" then return tostring(v) end
  local out = {}
  for i = 1, v.n or #v do out[i] = show(v[i]) end
  return "{" .. table.concat(out, ", ") .. "}"
end

local function same(a, b)
  if a == b then return true end
  if type(a) ~= "table" or type(b) ~= "table" then return false end
  if (a.n or #a) ~= (b.n or #b) then return false end
  for i = 1, a.n or #a do
    if not same(a[i], b[i]) then return false end
  end
  return true
end

function t.ok(name, value, note)
  if value then
    passed = passed + 1
  else
    failed = failed + 1
    print("FAIL " .. name .. (note and (": " .. note) or ""))
  end
end

function t.eq(name, got, want)
  t.ok(name, same(got, want), "got " .. show(got) .. ", want " .. show(want))
end

-- every result of a call, nils included
function t.all(...)
  return { n = select("#", ...), ... }
end

-- rows of { name, function, arguments, wanted results }
function t.rows(rows)
  for _, r in ipairs(rows) do
    t.eq(r[1], t.all(r[2]((table.unpack)(r[3], 1, r[3].n or #r[3]))), r[4])
  end
end

-- rows of { name, function, arguments, part of the error }
function t.errors(rows)
  for _, r in ipairs(rows) do
    local ok, err = pcall(r[2], (table.unpack)(r[3], 1, r[3].n or #r[3]))
    t.ok(r[1], not ok and tostring(err):find(r[4], 1, true) ~= nil, "got " .. tostring(ok) .. " " .. tostring(err))
  end
end

function t.done(what)
  if failed > 0 then
    print(what .. ": " .. failed .. " failed")
    os.exit(1)
  end
  print("ok   " .. what .. ", " .. passed .. " checks")
end

return t
