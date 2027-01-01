-- the calls that move windows, list folders and ports, and read what a program copied
local function check(name, ok, detail)
  print((ok and "ok   " or "FAIL ") .. name .. (ok and "" or " -> " .. tostring(detail)))
end
local function shell(script) return rex.layout.block{ flavor = "shell", options = { command = { "sh", "-c", script }, shell = "none" } } end
local function said(err, code) return type(err) == "string" and err:find(code, 1, true) ~= nil end
local dir = rex.args.dir
local S = rex.session

local one, problem = S.create{ label = "one", initial_windows = { { window_label = "stays", layout = shell("sleep 600") }, { window_label = "goes", layout = rex.layout.horizontal(0.5, shell("sleep 600"), shell("sleep 600")) } } }
if not one then error(problem, 0) end
local two = S.create{ label = "two", initial_windows = { { window_label = "first", layout = shell("sleep 600") }, { window_label = "last", layout = shell("sleep 600") } } }
local goes, first, last = one.initial_windows[2], two.initial_windows[1], two.initial_windows[2]
local over = S.new_layer{ session_id = one.session_id, window_id = goes.window_id, bounds = { 0.2, 0.2, 0.5, 0.5 }, layout = shell("sleep 600") }
local function labels(sid)
  local out = {}
  for _, w in ipairs((S.view{ session_id = sid } or { windows = {} }).windows) do out[#out + 1] = w.label end
  return table.concat(out, " ")
end
local moved, err = S.transfer_window{ session_id = one.session_id, window_id = goes.window_id, to_session_id = two.session_id, before_window_id = last.window_id }
check("a window moves to another session, before one of its windows", moved and labels(one.session_id) == "stays" and labels(two.session_id) == "first goes last",
  tostring(err) .. " " .. labels(one.session_id) .. " / " .. labels(two.session_id))
local view
for _, w in ipairs(S.view{ session_id = two.session_id }.windows) do if w.window_id == goes.window_id then view = w end end
check("it keeps its id, its blocks and what floats over it", view and #view.layers == 2 and view.layers[2].layer_id == over.layer_id and #view.blocks >= 2, rex.json.encode(view))
check("its blocks are the other session's", rex.call("target.resolve", { block = goes.block_ids[1] }).session_id == two.session_id)
_, err = S.transfer_window{ session_id = two.session_id, window_id = goes.window_id, to_session_id = two.session_id }
check("not into the session it is in", said(err, "bad_request"), err)
_, err = S.transfer_window{ session_id = two.session_id, window_id = goes.window_id, to_session_id = "session:nothere" }
check("not into one that does not exist", said(err, "session_not_found"), err)
_, err = S.transfer_window{ session_id = two.session_id, window_id = goes.window_id, to_session_id = one.session_id, before_window_id = first.window_id }
check("not before a window of a third place", said(err, "not_found"), err)
local empty = S.create{ label = "new" }
_, err = S.transfer_window{ session_id = two.session_id, window_id = goes.window_id, to_session_id = empty.session_id }
check("into a session made without a window", err == nil and labels(empty.session_id) == "goes" and S.view{ session_id = empty.session_id }.label == "new", err)
_, err = S.transfer_window{ session_id = one.session_id, window_id = one.initial_windows[1].window_id, to_session_id = two.session_id }
local left = {}
for _, s in ipairs(S.list().sessions) do left[s.session_id] = true end
check("a session ends with its last window", err == nil and not left[one.session_id], err)

local owned = S.own_block{ session_id = two.session_id, block_ids = { first.block_ids[1] }, mode = "take" }
check("own_block answers, and names no owner", owned and owned.blocks[1].block_id == first.block_ids[1] and owned.blocks[1].owner == nil, rex.json.encode(owned))
check("own_block takes all of a session's blocks", #S.own_block{ session_id = two.session_id, mode = "request" }.blocks == 3)
_, err = S.own_block{ session_id = two.session_id, mode = "steal" }
check("own_block wants a mode it knows", said(err, "bad_request"), err)
_, err = S.own_block{ session_id = two.session_id, mode = "take", block_ids = 5 }
check("own_block wants a list of blocks", said(err, "bad_request"), err)

local b = rex.block(first.block_ids[1])
local function names(r)
  local out = {}
  for _, e in ipairs(r.entries) do out[#out + 1] = e.name .. (e.file and "=" or "") .. (e.symlink and "@" or "") end
  table.sort(out)
  return r.status .. " " .. table.concat(out, " ")
end
check("list_dir gives folders, hidden ones too", names(b:list_dir{ path = dir }) == "ok .hid One link@ two", names(b:list_dir{ path = dir }))
check("list_dir gives files when asked", names(b:list_dir{ path = dir, files = true }) == "ok .hid One file.txt= link@ two", names(b:list_dir{ path = dir, files = true }))
check("a prefix does not look at case", names(b:list_dir{ path = dir, prefix = "o" }) == "ok One")
local cut = b:list_dir{ path = dir, limit = 2 }
check("a limit cuts the list", #cut.entries == 2 and cut.truncated == true and b:list_dir{ path = dir }.truncated == false)
check("a folder that is not there", b:list_dir{ path = dir .. "/none" }.status == "missing")
check("a file is no folder", b:list_dir{ path = dir .. "/file.txt" }.status == "not_dir")
check("home by its short name", b:list_dir{ path = "~" }.path == b:list_dir{}.home)
check("the whole of a terminal's method by its long name", rex.block.call("com.superlogical.terminal", "list_dir", { block_id = first.block_ids[1], path = dir }).path == dir)

local quiet = b:ports()
check("no ports", quiet.status == "ok" and #quiet.ports == 0 and #quiet.processes == 0, rex.json.encode(quiet))
_, err = rex.call("block.method", { block_id = first.block_ids[1], method = "clipboard_read" })
check("a copy nobody listened for is not read", said(err, "not_found"), err)
_, err = b:clipboard_read{ max_bytes = "x" }
check("a size that is no number is refused", said(err, "bad_request"), err)

local heard, copies, hosts = {}, {}, 0
rex.on("terminal.ports_changed", function(ctx, ev) heard[#heard + 1] = { ctx.block_id, ev } end)
rex.on("terminal.clipboard_written", function(ctx, ev) copies[#copies + 1] = { ctx.block_id, ev } end)
rex.on("hosts_changed", function(_, ev) hosts = hosts + (#ev.hash > 0 and 1 or 0) end)
local listener, writer
rex.after(0.1, function()
  listener = S.new_window{ session_id = two.session_id, layout = shell("exec python3 -c 'import socket,time; a=socket.create_server((\"127.0.0.1\",0)); b=socket.create_server((\"::1\",0),family=socket.AF_INET6); time.sleep(4); a.close(); b.close(); time.sleep(600)'") }
  writer = S.new_window{ session_id = two.session_id, layout = shell("sleep 0.5; printf '\\033]52;c;aGVsbG8gdGhlcmU=\\007'; sleep 600") }
end)
rex.session.attach{ session_id = two.session_id }
rex.after(3, function()
  local r = rex.block(listener.block_ids[1]):ports()
  local a, z = r.ports[1] or {}, r.ports[2] or {}
  check("ports of both kinds of address", r.status == "ok" and #r.ports == 2 and (a.address == "127.0.0.1" and z.address == "::1" or a.address == "::1" and z.address == "127.0.0.1"), rex.json.encode(r))
  check("a port has its protocol, process and time", a.protocol == "tcp" and a.port < z.port and a.pid == r.processes[1].pid and #r.processes == 1
    and tostring(a.first_seen_at):match("^%d+%-%d+%-%d+T") ~= nil and r.processes[1].name:lower():match("^python") ~= nil, rex.json.encode(r))
  local c = rex.block(writer.block_ids[1])
  local got = c:clipboard_read{}
  check("a copy this script heard is read", got and got.data == "hello there" and got.total == 11 and got.eof == true and got.id == copies[1][2].id, rex.json.encode(got))
  check("and in parts", c:clipboard_read{ id = got.id, offset = 6 }.data == "there" and c:clipboard_read{ max_bytes = 5 }.eof == false)
  local _, no = rex.block(listener.block_ids[1]):clipboard_read{}
  check("not from another terminal", said(no, "not_found"), no)
end)
rex.after(9, function()
  local opened, closed = heard[1] or { nil, { ports = {} } }, heard[#heard]
  check("ports_changed when a program starts to listen, and when it stops", #heard == 2 and opened[1] == listener.block_ids[1] and #opened[2].ports == 2 and #closed[2].ports == 0,
    rex.json.encode(heard))
  check("hosts_changed stays quiet while no host changes", hosts == 0)
  rex.stop(0)
end)
