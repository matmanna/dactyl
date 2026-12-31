-- calls of plugins that script sessions, against a stand-in window that keeps view.json
local S, T = "com.superlogical.terminal.shell", "com.superlogical.terminal"
local function check(name, ok, detail) print((ok and "ok   " or "FAIL ") .. name .. (ok and "" or (" -> " .. (type(detail) == "table" and rex.json.encode(detail) or tostring(detail))))) end
local function block(...) return rex.layout.block{ flavor = S, options = { command = { ... }, shell = "none" } } end
local function log() return rex.fs.read(rex.args.app .. "/calls.log") or "" end
local function last() return log():match("([^\n]*)\n$") end
local function did(line) return log():find(line, 1, true) ~= nil end
local function fails(name, code, value, err) check(name, value == nil and tostring(err):find(code, 1, true) ~= nil, err) end

local seen = {}
for _, name in ipairs{ "active_window_changed", "block_closed", "terminal.process_changed", "terminal.selection_copied", "terminal.program_status_changed" } do
  rex.on(name, function(ctx, ev) seen[name] = seen[name] or {} table.insert(seen[name], ev) end)
end

local one = rex.session.new_window{ window_label = "one", layout = rex.layout.horizontal(0.5, block("sleep", "600"), block("sleep", "600")) }
local two = rex.session.new_window{ window_label = "two", layout = block("sleep", "600") }
local other = rex.call("session.create", { label = "other", initial_windows = { { layout = block("sleep", "600") }, { layout = block("sleep", "600") } } })
local home = rex.session_id

-- what the window shows
rex.session.focus_block{ block_id = one.block_ids[2] }
local function window(view, id) for _, w in ipairs(view.windows) do if w.window_id == id then return w end end end
local v = rex.session.view{}
check("active_window_id", v.active_window_id == one.window_id, v)
check("focused_block_id is the focused pane", window(v, one.window_id).focused_block_id == one.block_ids[2], v)
check("no zoomed_block_id", window(v, one.window_id).zoomed_block_id == nil)
rex.session.zoom_block{ block_id = one.block_ids[2] }
check("zoomed_block_id", window(rex.session.view{}, one.window_id).zoomed_block_id == one.block_ids[2])
rex.session.zoom_block{ block_id = one.block_ids[2], zoom = false }
check("a layer and a host on each block", rex.session.list_blocks{}.blocks[1].layer_id and rex.session.list_blocks{}.blocks[1].host_id == rex.call("server.status").host_id)

-- session.select
local target = other.initial_windows[2].window_id
check("queue in a script runs at once", pcall(rex.client.queue, "session.select", { session_id = other.session_id, window_id = target }) and last() == 'do tab.select {"id": "' .. target:sub(8) .. '"}', last())
check("the session was selected first", did('do space.select {"id": "' .. other.session_id:sub(9) .. '"}'))
check("the other session's active window", rex.session.view{ session_id = other.session_id }.active_window_id == target)
local app = rex.call("client.list", { kinds = { "app" }, session_id = other.session_id }).clients
check("client.list by kind and session", #app == 1 and app[1].info.kind == "app" and app[1].principal.transport == "unix" and app[1].connection_state == "connected", app)
check("client.list of another kind", #(rex.call("client.list", { kinds = { "agent" } }).clients) == 0)
check("client.list of a session the window does not show", #(rex.call("client.list", { kinds = { "app" }, session_id = home }).clients) == 0)
check("client.list of an unknown session", #(rex.call("client.list", { session_id = "session:none" }).clients) == 0)
check("ctx and list agree on the client", rex.client_id == app[1].client_id)
local r = rex.call("client.perform", { client_id = app[1].client_id, action = "session.select", args = { session_id = home, window_id = two.window_id }, origin = "api", timeout_ms = 5000 })
check("client.perform", r and r.performed_by == app[1].client_id and last() == 'do tab.select {"id": "' .. two.window_id:sub(8) .. '"}', last())
local function perform(action, args, client) return rex.call("client.perform", { client_id = client, action = action, args = args }) end
local before = log()
fails("an unknown session", "session_not_found", perform("session.select", { session_id = "session:none" }))
fails("an unknown window", "not_found", perform("session.select", { session_id = home, window_id = "window:none" }))
fails("a window of another session", "not_found", perform("session.select", { session_id = home, window_id = target }))
fails("select with nothing", "bad_request", perform("session.select", {}))
fails("an argument the action does not take", "bad_request", perform("pane.zoom", { zoom = true }))
fails("a value that is not a choice", "bad_request", perform("pane.focus", { direction = "sideways" }))
fails("a value of another type", "bad_request", perform("client.scroll.lines", { count = "three" }))
fails("a missing argument", "bad_request", perform("client.tab.goto", {}))
fails("an unknown action", "not_supported", perform("client.mode.set", {}))
fails("an error ends as rex writes it", "(status=400 code=not_supported)", perform("client.mode.set", {}))
fails("an unknown client", "not_found", perform("pane.zoom", {}, "client:none"))
fails("no action", "bad_request", rex.call("client.perform", {}))
check("a refused action does nothing in the window", not log():sub(#before + 1):find("do ", 1, true), log():sub(#before + 1))
check("queue raises what is wrong", not pcall(rex.client.queue, "session.select", { nope = 1 }))
rex.client.queue("client.no_such", { host = "x" })
check("queue skips an action the window does not have", not log():sub(#before + 1):find("do ", 1, true), log():sub(#before + 1))
fails("asked for now it is refused", "not_supported", perform("client.no_such"))
fails("client.host.connect to an unknown host", "not_found", perform("client.host.connect", { host = "nowhere" }))
perform("client.scroll.lines", { count = -3 })
check("a number is passed on", last() == 'do terminal.scroll {"lines": -3}', last())
perform("client.tab.move", { direction = "backward" })
check("client.tab.move", last() == 'do tab.move {"by": -1}', last())
perform("pane.split", { direction = "left" })
check("pane.split left", last() == "do dactyl-topbar.split_left", last())
perform("client.mode.enter", { name = "size", once = true })
check("client.mode.enter", last() == "do dactyl-topbar.rex_mode-once-size", last())
perform("client.navigate.back")
check("client.navigate.back", last() == "do dactyl-topbar.back", last())
for action, command in pairs{ ["client.close"] = "close", ["client.toolbar.reveal"] = "reveal_bar", ["client.pane_header.reveal"] = "reveal_headers", ["session.refresh"] = "refresh" } do
  perform(action)
  check(action, last() == "do dactyl-topbar." .. command, last())
end
rex.call("client.perform", { action = "pane.zoom", block_id = one.block_ids[1] })
check("an action on a block", last() == 'do pane.zoom {"pane": "p:' .. one.block_ids[1]:sub(7) .. '"}', last())
rex.session.focus_block{ block_id = one.block_ids[1] }
check("pane.resize", perform("pane.resize", { direction = "right", amount = 10 }) ~= nil)
local ratio = window(rex.session.view{}, one.window_id).layers[1].layout.split.ratio
check("pane.resize moves the divider by a share of the split", math.abs(ratio - 0.6) < 0.001, ratio)
fails("pane.resize with no divider that way", "refused", perform("pane.resize", { direction = "up" }))
check("pane.balance", perform("pane.balance") ~= nil)
ratio = window(rex.session.view{}, one.window_id).layers[1].layout.split.ratio
check("pane.balance makes the panes the same size", math.abs(ratio - 0.5) < 0.001, ratio)
fails("pane.balance takes no argument", "bad_request", perform("pane.balance", { amount = 1 }))
perform("pane.focus_next")
check("pane.focus_next", last() == "do dactyl-topbar.pane_next", last())
perform("client.palette.toggle")
check("client.palette.toggle opens dactyl's palette", last() == 'do mod.open {"name": "dactyl-palette"}', last())
local info = rex.call("client.inspect", { client_id = rex.client_id })
check("client.inspect", info and info.client.client_id == rex.client_id and #info.actions > 40, info)
fails("client.inspect of no client", "bad_request", rex.call("client.inspect", {}))
fails("client.inspect of an unknown client", "not_found", rex.call("client.inspect", { client_id = "client:none" }))

-- a page
perform("client.url.open", { url = "https://example.com/a?b=c.d" })
check("client.url.open goes the way of a link", last() == "do dactyl-topbar.open_url:https://example.com/a?b=c.d", last())
fails("client.url.open without a scheme", "bad_request", perform("client.url.open", { url = "example.com" }))
fails("client.url.open needs a url", "bad_request", perform("client.url.open", {}))

-- the server
local version = rex.call("server.version")
check("server.version", type(version.rex_version) == "string" and version.api_revision > 10 and (version.platform:find("linux_") or version.platform:find("darwin_")) == 1, version)
local status = rex.call("server.status")
check("server.status", status.pid and status.instance_id and status.host_id and status.session_count == 2 and status.started_at:find("^%d+%-%d%d%-%d%dT") and status.config.generation, status)
check("server.whoami", rex.call("server.whoami").principal.transport == "unix")
local before_reload = status.config.generation
check("server.config_reload", rex.call("server.config_reload").generation == before_reload + 1)
check("client.keymap", rex.call("client.keymap").config.exists == false)

-- processes, status and input
local p = rex.block.call(T, "process", { block_id = one.block_ids[1] })
check("process", p.foreground.name == "sleep" and p.foreground.argv0 == "sleep" and p.foreground.path and p.foreground.user_id and p.foreground.cwd and p.ancestors == nil, p)
local mode = rex.block.call(T, "input_mode", { block_id = one.block_ids[1] })
check("input_mode", mode and mode.signals == true and mode.echo == true and mode.canonical == true, mode)
local full = rex.block.call(T, "format", { block_id = one.block_ids[1] })
check("format without a limit has no id", full.id == nil and full.total == nil)
local sh = rex.session.new_split{ anchor_id = two.block_ids[1], direction = "horizontal", side = "after",
  layout = block("sh", "-c", [[printf 'one\303\251two\n'; printf '\033]7501;id=job/step:state=working:progress=40\033\\'; printf '\033]7501;state=working:app=build\033\\'; sh -c 'sleep 600; :'; :]]) }
rex.sleep(1)
local sid = sh.block_ids[1]
local part = rex.block.call(T, "format", { block_id = sid, max_bytes = 4 })
check("format in parts", part.id and part.content == "one" and part.total >= 8 and part.eof == false, part)
local rest = rex.block.call(T, "blob_read", { block_id = sid, id = part.id, offset = 3 })
check("blob_read", rest.data:sub(1, 5) == "\195\169two" and rest.eof == true and rest.total == part.total, rest)
fails("blob_read of another block", "not_found", rex.block.call(T, "blob_read", { block_id = one.block_ids[1], id = part.id }))
local deep = rex.block.call(T, "process", { block_id = sid })
check("ancestors end with the first program", deep.foreground.name ~= "sleep" and true or deep.ancestors[#deep.ancestors].pid == deep.child.pid, deep)

local records = rex.block.call(T, "program_status", { block_id = sid }).records
check("program_status", #records == 2 and records[1].id == nil and records[1].state == "working" and records[1].app == "build", records)
check("a record below it", records[2].id == "job/step" and records[2].progress == 40 and records[2].effective_app == "build" and records[2].app == nil, records)
check("when and by whom", records[1].updated_at:find("^%d+%-%d%d%-%d%dT.*Z$") and records[1].owner.pid, records)

fails("an unknown block method", "code=method_not_found", rex.call("block.method", { block_id = sid, method = "no_such" }))
rex.block.call(T, "write", { block_id = one.block_ids[1], data = "" })
check("block.event takes rex's key names", rex.call("block.event", { block_id = one.block_ids[1], event = { type = "key", payload = { key = "key_z", mods = "ctrl", text = "", action = "press" } } }) ~= nil)
check("and a release", rex.call("block.event", { block_id = one.block_ids[1], event = { type = "key", payload = { key = "key_z", action = "release" } } }) ~= nil)

-- attaching
local at = rex.session.attach{ session_id = other.session_id }
check("attach gives the view", at.view.session_id == other.session_id and at.client_id, at)
fails("attach to nothing", "session_not_found", rex.session.attach{ session_id = "session:none" })
fails("attach_all needs a scope", "bad_request", rex.call("session.attach_all", {}))
check("detach", rex.session.detach{ session_id = other.session_id } ~= nil)

-- more of the window's actions
for action, line in pairs{ ["client.sidebar.toggle"] = 'do layout.toggle {"id": "sidebar"}', ["client.tab.unread"] = "do dactyl-topbar.unread",
  ["pane.go_to"] = "do dactyl-topbar.go", ["pane.insert_path"] = "do dactyl-topbar.insert_path", ["pane.minimize_all_floating"] = "do dactyl-topbar.float_min_all" } do
  perform(action)
  check(action, last() == line, last())
end
local wide = rex.session.new_window{ window_label = "wide", layout = rex.layout.horizontal(0.5, block("sleep", "600"), block("sleep", "600")) }
rex.session.focus_block{ block_id = wide.block_ids[2] }
local r, err = perform("pane.move_to_new_tab")
local after = rex.session.view{}
local alone
for i, w in ipairs(after.windows) do if w.window_id == wide.window_id then alone = after.windows[i + 1] end end
check("pane.move_to_new_tab", r and alone and #alone.blocks == 1 and alone.blocks[1].block_id == wide.block_ids[2] and #window(after, wide.window_id).blocks == 1, err or after)
check("and the window shows it", after.active_window_id == (alone or {}).window_id, after.active_window_id)
fails("a pane that is alone already", "conflict", perform("pane.move_to_new_tab"))
r, err = perform("pane.new_floating")
local floats = window(rex.session.view{}, alone.window_id).layers
check("pane.new_floating", r and #floats == 2 and floats[2].kind == "floating", err or floats)
r, err = perform("client.tab.move_to_next_session")
local there = window(rex.session.view{ session_id = other.session_id }, alone.window_id)
check("client.tab.move_to_next_session", r and there and #there.layers == 2, err or there)
check("the window goes with it", did('do tab.select {"id": "' .. alone.window_id:sub(8) .. '"}'))
fails("there is no session after the last", "refused", perform("client.tab.move_to_next_session"))
perform("client.tab.move_to_previous_session")
check("client.tab.move_to_previous_session", window(rex.session.view{}, alone.window_id) ~= nil)
rex.session.close_window{ window_id = alone.window_id }
rex.session.close_window{ window_id = wide.window_id }
local generation = rex.call("server.status").config.generation
check("client.config.reload", perform("client.config.reload") and rex.call("server.status").config.generation == generation + 1)

-- another server
check("an unknown server raises", not pcall(rex.server, "nowhere"))

rex.after(0.6, function()
  local ids = {}
  for _, ev in ipairs(seen.active_window_changed or {}) do ids[ev.window_id] = true end
  check("active_window_changed", ids[two.window_id] and ids[one.window_id], seen.active_window_changed)
  check("not for a session this script does not hear", not ids[target], seen.active_window_changed)
  check("process_changed", seen["terminal.process_changed"] and seen["terminal.process_changed"][1].generation == 1, seen["terminal.process_changed"])
  local reports = {}
  for _, ev in ipairs(seen["terminal.program_status_changed"] or {}) do reports[ev.id] = ev end
  check("program_status_changed", reports[""] and reports[""].record.app == "build" and reports["job/step"].record.progress == 40 and reports[""].reason == "report", reports)
  check("the window is asked to watch selections", did("do dactyl-topbar.watch_selection:60"))
  local mode = rex.exec{ "sh", "-c", 'stat -c %a "$1" 2>/dev/null || stat -f %Lp "$1"', "sh", rex.args.app .. "/dactyl/selection" }
  check("only this user can read selections", tostring(mode.stdout):match("^%d+") == "700", mode)
  rex.fs.write(rex.args.app .. "/dactyl/selection/copied.json", rex.json.encode({ terminal = sid:sub(7), text = "picked", at = 1 }))
end)
rex.after(1.4, function()
  local got = (seen["terminal.selection_copied"] or {})[1]
  check("selection_copied", got and got.text == "picked" and got.bytes == 6 and got.block_id == sid, got)
  rex.session.close_window{ window_id = one.window_id }
end)
rex.after(2, function() rex.session.destroy{} end)
rex.after(3, function()
  local why = {}
  for _, ev in ipairs(seen.block_closed or {}) do why[ev.block_id] = ev.reason end
  check("block_closed by request", why[one.block_ids[1]] == "request", why)
  check("block_closed with its session", why[two.block_ids[1]] == "session", why)
  rex.session.destroy{ session_id = other.session_id }
  rex.stop(0)
end)
