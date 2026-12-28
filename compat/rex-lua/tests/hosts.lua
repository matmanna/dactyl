-- blocks on another host, from this server. test.sh runs it with a stand-in ssh behind rex.args.at
local S = "com.superlogical.terminal.shell"
local bad = {}
local function check(name, ok, detail) if not ok then bad[#bad + 1] = name .. ": " .. (type(detail) == "table" and rex.json.encode(detail) or tostring(detail)) end end
local function refused(name, code, ok, err) check(name, ok == nil and tostring(err):find(code, 1, true), err) end
local at = rex.args.at

refused("an endpoint that is not ssh", "not_supported", rex.call("hosts.put", { host = { label = "far", endpoints = { "https://far.example" } } }))
refused("two endpoints", "not_supported", rex.call("hosts.put", { host = { label = "far", endpoints = { at, at } } }))
refused("no endpoint", "bad_request", rex.call("hosts.put", { host = { label = "far" } }))
local put, why = rex.call("hosts.put", { host = { label = "far", endpoints = { at } } })
check("hosts.put", put and put.host.id, why)
if not put then return bad end
local id = put.host.id
check("again is the same host", rex.call("hosts.put", { host = { label = "far", endpoints = { at } } }).host.id == id)
refused("another address for it", "not_supported", rex.call("hosts.put", { host = { label = "far", endpoints = { "ssh://elsewhere" } } }))
check("the endpoint is listed as it was given", rex.call("hosts.list").hosts[1].endpoints[1] == at, rex.call("hosts.list"))

local empty = rex.call("session.create", { label = "waits" })
check("a session with no window", empty and #empty.initial_windows == 0, empty)
local function label()
  for _, s in ipairs(rex.call("session.list").sessions) do if s.session_id == empty.session_id then return s.label end end
end
check("is listed", label() == "waits", label())
check("and has no blocks", #rex.call("session.list_blocks", { session_id = empty.session_id }).blocks == 0)
local gone = rex.call("session.create", { label = "gone" })
rex.call("session.destroy", { session_id = gone.session_id })
refused("one that was destroyed", "session_not_found", rex.call("session.list_blocks", { session_id = gone.session_id }))

local function far(host) return { block = { flavor = S, host = host, options = { size = { columns = 91, rows = 17 } } } } end
refused("an unknown host", "not_found", rex.call("session.new_window", { session_id = empty.session_id, layout = far("nowhere") }))
local made
for _ = 1, 50 do
  made, why = rex.call("session.new_window", { session_id = empty.session_id, layout = far(id) })
  if made or not tostring(why):find("has not been reached", 1, true) then break end
  rex.sleep(0.1)
end
check("its first window is on the host", made and made.block_ids[1]:find("^block:far/"), made or why)
if not made then return bad end
check("the label is kept", label() == "waits", label())
local b = rex.call("session.list_blocks", { session_id = empty.session_id }).blocks[1]
check("the block names its host", b.host == id and b.availability.state == "available", b)
local size = rex.call("block.method", { session_id = empty.session_id, block_id = b.block_id, method = "size" })
check("it has the size asked for", size.columns == 91 and size.rows == 17, size)
local beside = rex.call("session.new_split", { session_id = empty.session_id, anchor_id = b.block_id, direction = "horizontal", side = "after", layout = far("far") })
check("a split by the host's label", beside and beside.block_ids[1]:find("^block:far/"), beside)
rex.call("block.close", { session_id = empty.session_id, block_id = beside.block_ids[1] })
local loose = rex.call("session.new_block", { session_id = empty.session_id, flavor = S, host = id })
check("a block in no window", loose and loose.block_id:find("^block:far/"), loose)
rex.call("block.close", { session_id = empty.session_id, block_id = loose.block_id })
return #bad == 0 and empty.session_id or bad
