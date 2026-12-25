-- loaded by rex.lua before any script. rex scripts keep io, os, require and debug; native code and bytecode go
local getenv, hidden = os.getenv, {}
for name in (getenv("DACTYL_LUA_HIDDEN") or ""):gmatch("%S+") do hidden[name] = true end
if next(hidden) then
  -- a bare nil would look like an unset variable, so say why once
  function os.getenv(name)
    if hidden[name] then
      hidden[name] = nil
      io.stderr:write("dactyl-lua: " .. name .. " is kept from scripts (DACTYL_LUA_CLEAN_ENV=0 passes it)\n")
    end
    return getenv(name)
  end
end

if getenv("DACTYL_LUA_NATIVE") == "1" then return end

local open, stdin, concat = io.open, io.stdin, table.concat
local type, byte, error, pairs = type, string.byte, error, pairs
local package = package
local real_load, real_loadstring = load, loadstring or load
local why = " (DACTYL_LUA_NATIVE=1 allows it)"

local function refuse(what)
  return function() error(what .. " is off in dactyl lua" .. why, 2) end
end

-- functions that hold an unchecked loader. debug sees no upvalues in them, as in the c functions they replace
local closed = {}
local function close(fn)
  closed[fn] = true
  return fn
end

local BYTECODE = "loading precompiled lua is off in dactyl lua" .. why

local function compiled(chunk)
  return type(chunk) == "string" and byte(chunk, 1) == 27
end

local function checked(loader)
  return function(chunk, ...)
    if compiled(chunk) then return nil, BYTECODE end
    if type(chunk) ~= "function" then return loader(chunk, ...) end
    local first = true
    return loader(function()
      local piece = chunk()
      if first and piece and piece ~= "" then
        first = false
        if compiled(piece) then error(BYTECODE, 0) end
      end
      return piece
    end, ...)
  end
end

load = close(checked(real_load))
if loadstring then loadstring = close(checked(real_loadstring)) end

function loadfile(path, ...)
  local text
  if path == nil then
    text = stdin:read("*a")
  else
    local f, err = open(path, "rb")
    if not f then return nil, "cannot open " .. err end
    text, err = f:read("*a")
    f:close()
    if not text then return nil, "cannot read " .. path .. ": " .. tostring(err) end
  end
  -- the c loader skips a first line starting with # and would then accept bytecode
  text = text:gsub("^#[^\n]*", "")
  if compiled(text) or compiled(text:sub(2)) and byte(text) == 10 then return nil, BYTECODE end
  return real_loadstring(text, path and "@" .. path or "=stdin", ...)
end

local safe_loadfile = close(loadfile)

function dofile(path)
  local chunk, err = safe_loadfile(path)
  if not chunk then error(err, 0) end
  return chunk()
end

local function lua_file(name)
  local part, tried = name:gsub("%.", "/"), {}
  local escaped = part:gsub("%%", "%%%%")
  for template in package.path:gmatch("[^;]+") do
    local path = template:gsub("%?", escaped)
    local f = open(path, "r")
    if f then
      f:close()
      local chunk, err = safe_loadfile(path)
      if not chunk then error("error loading module '" .. name .. "' from file '" .. path .. "':\n\t" .. err, 0) end
      return chunk, path
    end
    tried[#tried + 1] = "\n\tno file '" .. path .. "'"
  end
  return concat(tried)
end

-- keep the preload searcher and ours, the rest load c modules or unchecked files
local searchers = package.searchers or package.loaders
for i = #searchers, 2, -1 do searchers[i] = nil end
searchers[2] = lua_file
package.cpath = ""
package.loadlib = refuse("package.loadlib")
close(dofile)
close(lua_file)
for _, name in ipairs({ "getupvalue", "setupvalue", "upvaluejoin" }) do
  local real = debug and debug[name]
  if real then
    debug[name] = close(function(fn, n, value, ...)
      if closed[fn] or name == "upvaluejoin" and closed[value] then return nil end
      return real(fn, n, value, ...)
    end)
  end
end
if debug and debug.getregistry then debug.getregistry = refuse("debug.getregistry") end

if jit then
  -- a literal like 1LL sets ffi up again unless it already was, so load it once and empty it
  local ok, ffi = pcall(require, "ffi")
  if ok then
    for k in pairs(ffi) do ffi[k] = nil end
  end
  for _, name in ipairs({ "ffi", "string.buffer", "jit.util" }) do
    package.loaded[name] = nil
    package.preload[name] = refuse("require '" .. name .. "'")
  end
end
