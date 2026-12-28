-- rex.server on a machine called box, which has no sessions yet
local S, T = "com.superlogical.terminal.shell", "com.superlogical.terminal"
local bad = {}
local function check(name, ok, detail) if not ok then bad[#bad + 1] = name .. ": " .. (type(detail) == "table" and rex.json.encode(detail) or tostring(detail)) end end
local function block(...) return rex.layout.block{ flavor = S, options = { command = { ... }, shell = "none" } } end
local box = rex.server("box")
local made, why = box.call("session.create", { label = "there", initial_windows = { { layout = block("sleep", "600") } } })
check("create", made and made.session_id, why)
if not made then return bad end
local id = made.initial_windows[1].block_ids[1]
check("ids are that server's own", not id:find("/"), id)
local listed = box.session.list{}.sessions
local names = {}
for _, s in ipairs(listed) do names[s.session_id] = s.label end
check("session.list", names[made.session_id] == "there", listed)
local r, err = box.session.view{}
check("no session is filled in", r == nil and err:find("bad_request", 1, true), err)
check("view", box.session.view{ session_id = made.session_id }.windows[1].blocks[1].block_id == id)
local split = box.session.new_split{ session_id = made.session_id, anchor_id = id, direction = "horizontal", side = "after", layout = block("sh", "-c", "echo over-there; sleep 600") }
check("new_split", split and #split.block_ids == 1, split)
rex.sleep(0.7)
local b = box.block(split.block_ids[1])
check("a handle", b and tostring(b:format{}.content):find("over-there", 1, true), b)
local p = box.block.call(T, "process", { session_id = made.session_id, block_id = id })
check("process", p.foreground and p.foreground.name == "sleep" and p.ancestors == nil, p)
r, err = box.call("client.list")
check("client.list is refused", r == nil and err:find("not_supported", 1, true), err)
check("server.status", box.call("server.status").session_count >= 1 and box.call("server.status").host_id ~= rex.call("server.status").host_id)
check("server.version", box.call("server.version").api_revision)
r, err = box.session.attach{ session_id = "session:none" }
check("attach to nothing", r == nil and err:find("session_not_found", 1, true), err)
check("attach", box.session.attach{ session_id = made.session_id }.view.session_id == made.session_id)
check("destroy", box.session.destroy{ session_id = made.session_id } ~= nil)
rex.sleep(0.3)
for _, s in ipairs(box.session.list{}.sessions) do check("gone", s.session_id ~= made.session_id, s) end
return #bad == 0 and "ok" or bad
