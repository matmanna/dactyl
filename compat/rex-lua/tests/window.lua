local S = "com.superlogical.terminal.shell"
local function check(name, ok, detail) print((ok and "ok   " or "FAIL ") .. name .. (ok and "" or (" -> " .. tostring(detail)))) end
local function block() return rex.layout.block{ flavor = S, options = { command = { "sleep", "600" } } } end
local function last() return rex.exec{ "tail", "-n", "1", rex.args.log }.stdout:gsub("\n$", "") end
local function focused() return (rex.exec{ "cat", rex.args.focus }.stdout:match('"focused_pane": "p:(t%w+)"')) end
local function addr(id) return id:sub(7) end

local seen = {}
for _, name in ipairs{ "session_created", "session_label_changed", "session_destroyed", "session_view_changed" } do
  rex.on(name, function(_, ev) seen[name] = ev end)
end

local first = rex.session.new_window{ window_label = "one", layout = rex.layout.horizontal(0.5, block(), block()) }
local a, b = first.block_ids[1], first.block_ids[2]
check("new_window focuses its first block", focused() == addr(a), focused())
local second = rex.session.new_window{ window_label = "two", focus = false, layout = block() }
check("new_window focus=false", focused() == addr(a), focused())
check("view names the shown window", rex.session.view{}.active_window_id == first.window_id)
check("list_clients", rex.session.list_clients{}.clients[1].client_id == "client:dactyl-window")

rex.session.focus_next_pane{}
check("focus_next_pane", focused() == addr(b), focused())
rex.session.focus_next_pane{}
check("focus_next_pane stops at the end", focused() == addr(b), focused())
rex.session.focus_next_pane{ wrap = true }
check("focus_next_pane wrap", focused() == addr(a), focused())
rex.session.focus_previous_pane{ wrap = true }
check("focus_previous_pane wrap", focused() == addr(b), focused())
rex.session.focus_direction{ direction = "left" }
check("focus_direction", last() == 'do pane.go {"direction": "left"}', last())
rex.session.focus_direction{ direction = "right", wrap = true }
check("focus_direction wrap", focused() == addr(a), focused())
local bad, why = rex.session.focus_direction{ direction = "sideways" }
check("focus_direction bad direction", bad == nil and why:find("bad_request") ~= nil, why)

rex.session.focus_next_window{}
check("focus_next_window", last() == 'do tab.select {"id": "' .. second.window_id:sub(8) .. '"}', last())
rex.session.focus_window{ window_id = first.window_id }
check("focus_window", last() == 'do tab.select {"id": "' .. first.window_id:sub(8) .. '"}', last())
rex.session.focus_previous_window{ wrap = true }
check("focus_previous_window wrap", last() == 'do tab.select {"id": "' .. second.window_id:sub(8) .. '"}', last())
rex.session.focus_window{ window_id = first.window_id }
rex.session.focus_window{ window_id = second.window_id }
check("focus_window, a window not shown", last() == 'do tab.select {"id": "' .. second.window_id:sub(8) .. '"}', last())
rex.session.zoom_block{ block_id = b }
check("zoom_block", last() == 'do pane.zoom {"pane": "p:' .. addr(b) .. '"}', last())
rex.session.zoom_block{ window_id = first.window_id }
check("zoom_block by window", last() == 'do pane.zoom {"pane": "p:' .. addr(a) .. '"}', last())
local z = rex.session.zoom_block{ block_id = b, zoom = false }
check("zoom_block zoom=false when not zoomed sends nothing", z ~= nil and last() == "ls", last())

rex.session.set_label{ label = "lab" }
rex.after(0.8, function()
  check("session_created", seen.session_created and seen.session_created.session.session_id == rex.session_id, rex.json.encode(seen.session_created or {}))
  check("session_label_changed", seen.session_label_changed and seen.session_label_changed.label == "lab")
  check("session_view_changed", seen.session_view_changed and type(seen.session_view_changed.revision) == "number")
  rex.session.destroy{}
end)
rex.after(2, function()
  check("destroy", #rex.session.list{}.sessions == 0)
  check("session_destroyed", seen.session_destroyed and seen.session_destroyed.session_id == rex.session_id)
  rex.stop(0)
end)
