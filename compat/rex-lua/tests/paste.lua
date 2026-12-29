-- a paste event never runs a command, whatever shell is at the prompt
local T = "com.superlogical.terminal"
local function check(name, ok, detail) print((ok and "ok   " or "FAIL ") .. "paste: " .. name .. (ok and "" or (" -> " .. tostring(detail)))) end
local function have(program) return rex.exec{ "sh", "-c", "command -v " .. program }.ok end
local rc = os.tmpname()
local function inputrc(value) local f = io.open(rc, "w") f:write("set enable-bracketed-paste " .. value .. "\n") f:close() end
local function until_(f) for _ = 1, 50 do if f() then return true end rex.sleep(0.1) end return false end

local function try(name, command, marked)
  local made, err = rex.session.new_block{ flavor = T .. ".shell", options = { command = command, shell = "none" } }
  if not made then return check(name, false, err) end
  local b = rex.block(made.block_id)
  local function screen() return b:format{ format = "text" }.content end
  local function on()
    for _, m in ipairs(b:modes{}.modes) do if m.mode == 2004 then return m.on == true end end
    return false
  end
  check(name .. ": starts", until_(function() return screen():find("%S") and on() == marked end), screen())
  local function paste(text) return rex.call("block.event", { block_id = b.id, event = { type = "paste", payload = { text = text } } }) end
  local sent, why = paste("echo one-$((1+1))\n")
  check(name .. ": one line arrives", sent and until_(function() return screen():find("echo one-$((1+1))", 1, true) end), why or screen())
  rex.sleep(0.4)
  check(name .. ": and waits", not screen():find("one-2", 1, true), screen())
  b:write{ data = "\r" }
  check(name .. ": enter runs it", until_(function() return screen():find("one-2", 1, true) end), screen())
  until_(function() return on() == marked end)
  for label, text in pairs{ ["two lines"] = "echo two-$((1+1))\necho three-$((1+1))\n", ["a control key"] = "echo two-$((1+1))\15" } do
    sent, why = paste(text)
    rex.sleep(0.4)
    check(name .. ": " .. label .. ": not run", not screen():find("two-2", 1, true) and not screen():find("three-2", 1, true), screen())
    if marked then check(name .. ": " .. label .. ": sent", sent ~= nil, why)
    else check(name .. ": " .. label .. ": refused", sent == nil and tostring(why):find("paste_refused", 1, true) and not screen():find("two-", 1, true), why or screen()) end
    b:write{ data = "\3" }
    rex.sleep(0.3)
  end
  b:close()
end

inputrc("on")
-- bracketed paste came with bash 4.4. the one of a mac is 3.2
local old = rex.exec{ "bash", "-c", "[ $((BASH_VERSINFO[0] * 100 + BASH_VERSINFO[1])) -lt 404 ]" }.ok
if old then print("skip paste: bash is too old to mark what is pasted")
else try("bash", { "env", "INPUTRC=" .. rc, "bash", "--norc", "--noprofile" }, true) end
inputrc("off")
try("bash, bracketed paste off", { "env", "INPUTRC=" .. rc, "bash", "--norc", "--noprofile" }, false)
try("bash without line editing", { "bash", "--norc", "--noprofile", "--noediting" }, false)
if have("dash") then try("dash", { "dash" }, false) else print("skip paste: no dash here") end
if have("zsh") then try("zsh", { "zsh", "-f" }, true) end
os.remove(rc)
