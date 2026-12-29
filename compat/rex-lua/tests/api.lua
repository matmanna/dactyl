local T = "com.superlogical.terminal"
local S = T .. ".shell"
local out = {}
local function check(name, ok, detail) out[#out + 1] = (ok and "ok   " or "FAIL ") .. name .. (detail and (" -> " .. tostring(detail)) or "") end
local function j(v) return rex.json.encode(v) end

check("rex.session_id before any session", rex.session_id:match("^session:sp%x+$") ~= nil, rex.session_id)
check("rex.block_id nil outside a terminal", rex.block_id == nil)
check("rex.args", rex.args.n == 2 and rex.args.name == "x", j(rex.args))

local w, err = rex.session.new_window{ window_label = "api", layout = rex.layout.horizontal(0.3,
  rex.layout.block{ flavor = S, label = "left" },
  rex.layout.vertical(0.5, rex.layout.block{ flavor = S, options = { command = { "sh" }, cwd = "/tmp", exit = { on_completion = false } } },
    rex.layout.block{ flavor = S, label = "sleeper", options = { command = { "sleep", "600" } } })) }
check("new_window", w and #w.block_ids == 3 and w.window_id:match("^window:tb") ~= nil and w.block_ids[1]:match("^block:t") ~= nil, err or j(w))
local sessions = rex.call("session.list").sessions
check("session.list", #sessions == 1 and sessions[1].session_id == rex.session_id, j(sessions))
local doc = rex.call("doc.get", { name = "herdr-app" }).value
local root = doc.spaces[1].tabs[1].root
check("new_window draws the layout", root.type == "row" and root.children[1].size.weight == 0.3 and root.children[2].type == "column"
  and root.children[2].children[1].size.weight == 0.5, j(root))
local a, b, c = w.block_ids[1], w.block_ids[2], w.block_ids[3]

local bad, e1 = rex.session.new_window{ layout = rex.layout.block{ flavor = "com.example.none" } }
check("new_window unknown flavor returns nil, err", bad == nil and e1 ~= nil, e1)

local view = rex.session.view{}
check("view", view.windows[1] and #view.windows[1].block_ids == 3 and view.windows[1].label == "api", j(view):sub(1, 200))
local tiled = view.windows[1].layers[1]
local tree = tiled.layout.split
check("view has the layout tree", tiled.kind == "tiled" and #tiled.blocks == 3 and tree.direction == "horizontal" and tree.ratio == 0.3
  and tree.before.block_id == a and tree.after.split.before.block_id == b and tree.after.split.direction == "vertical", j(tiled.layout))
check("a split of the view can be an anchor", tree.split_id:find("^split:") ~= nil and tree.after.split.split_id:find("^split:") ~= nil, tree.split_id)
local lb = rex.session.list_blocks{}
check("list_blocks", #lb.blocks >= 3, #lb.blocks)
check("list_clients", rex.session.list_clients{} ~= nil)
local d = rex.session.describe_block{ block_id = c }
check("describe_block", d.label == "sleeper" and d.window_id == w.window_id and d.placement == "placed", j(d):sub(1, 160))
check("block ids without the prefix", rex.session.describe_block{ block_id = c:sub(7) }.block_id == c)
check("session by label", rex.session.view{ session_id = rex.session.view{}.label }.session_id == rex.session_id)
local nos, noe = rex.session.view{ session_id = "session:nothing-here" }
check("unknown session nil, err", nos == nil and noe:find("session_not_found") ~= nil, noe)
check("help", #rex.session.help{}.methods > 10)
check("attach", rex.session.attach{} ~= nil)

check("set_block_label", type(rex.session.set_block_label{ block_id = b, label = "mid one" }.revision) == "number")
local h, he = rex.block("mid one")
check("rex.block(label)", h and h.id == b and h.session_id == rex.session_id, he or h.id)
local none, ne = rex.block("nothing here")
check("rex.block(unknown) nil, err", none == nil and ne ~= nil, ne)
check("handle dot call raises", not pcall(function() return h.title{} end))
check("describe_block has the block by itself", rex.session.describe_block{ block_id = b }.block.block_id == b)
check("a command is reported without the shell around it", h:process{}.child.argv[1] == "sleep" or h:process{}.child.argv[1] == "sh", j(h:process{}.child))
local bad_command, bce = rex.session.new_block{ flavor = S, options = { command = "htop" } }
check("command as a string is refused", bad_command == nil and bce:find("list of strings") ~= nil, bce)
local plain = rex.session.new_block{ flavor = S, options = { command = { "sleep", "600" }, shell = "none" } }
local plain_argv = rex.block(plain.block_id):process{}.child.argv
check("shell = none starts the command itself", #plain_argv == 2 and plain_argv[1] == "sleep", j(plain_argv))
rex.block(plain.block_id):close()
local shelled = rex.session.new_block{ flavor = S, options = { command = { "sleep", "600" }, shell = "sh" } }
check("a command runs through a login shell", j(rex.call("terminal.get", { terminal = shelled.block_id }).argv):find('"-l"', 1, true) ~= nil)
rex.block(shelled.block_id):close()
for _, shell in ipairs{ "none", "sh" } do
  local own = rex.session.new_block{ flavor = S, options = { command = { "sh", "-c", 'echo "at $REX_BLOCK"; exec sleep 600' }, shell = shell } }
  local screen
  for _ = 1, 50 do
    screen = rex.block(own.block_id):format{ format = "text" }.content
    if screen:find("at ") then break end
    rex.sleep(0.1)
  end
  check("shell = " .. shell .. ": REX_BLOCK names the block", screen:find("at " .. own.block_id, 1, true) ~= nil, screen)
  rex.block(own.block_id):close()
end
local missing, me = rex.session.new_block{ flavor = S, options = { command = { "no-such-program-here" }, shell = "none" } }
check("a program that is not there is an error", missing == nil and me ~= nil, j(missing))
check("handle as block_id", rex.session.describe_block{ block_id = h }.block_id == b)

check("set_window_label", rex.session.set_window_label{ window_id = w.window_id, label = "renamed" } ~= nil)
check("view shows window label", rex.session.view{}.windows[1].label == "renamed")
check("set_label", rex.session.set_label{ label = "work" } ~= nil and rex.session.view{}.label == "work")

local nb = rex.session.new_block{ flavor = S, label = "loose", options = { command = { "sleep", "600" } } }
check("new_block detached", nb and rex.session.describe_block{ block_id = nb.block_id }.placement == "detached", j(nb))
local function weights(id)
  local function find(node, parent)
    if node.content and node.content.terminal == id:sub(7) then return node, parent end
    for _, child in ipairs(node.children or {}) do
      local n, p = find(child, node)
      if n then return n, p end
    end
  end
  for _, space in ipairs(rex.call("doc.get", { name = "herdr-app" }).value.spaces) do
    for _, tab in ipairs(space.tabs) do
      local n, p = find(tab.root)
      if n then return n, p, tab end
    end
  end
end
check("move_block", rex.session.move_block{ block_id = nb.block_id, anchor_block_id = a, direction = "vertical", side = "after", ratio = 0.7 } ~= nil
  and rex.session.describe_block{ block_id = nb.block_id }.window_id == w.window_id)
local node, parent = weights(nb.block_id)
check("move_block places it under the anchor", parent.type == "column" and parent.children[1].content.terminal == a:sub(7)
  and math.abs(node.size.weight - 0.3) < 1e-9, j(parent))
check("resize_pane", rex.session.resize_pane{ direction = "vertical", before_block_id = a, after_block_id = nb.block_id, ratio = 0.6 } ~= nil
  and math.abs(weights(a).size.weight - 0.6) < 1e-9 and math.abs(weights(nb.block_id).size.weight - 0.4) < 1e-9)
local rz, rze = rex.session.resize_pane{ direction = "horizontal", before_block_id = a, after_block_id = nb.block_id, ratio = 0.6 }
check("resize_pane wrong axis nil, err", rz == nil, rze)
check("detach_block", rex.session.detach_block{ block_id = nb.block_id } ~= nil
  and rex.session.describe_block{ block_id = nb.block_id }.placement == "detached" and weights(nb.block_id) == nil)
local listed
for _, one in ipairs(rex.session.list_blocks{}.blocks) do
  if one.block_id == nb.block_id then listed = one end
end
check("list_blocks has the detached one", listed and listed.placement == "detached")

local sp, se = rex.session.new_split{ anchor_id = a, direction = "horizontal", side = "after", ratio = 0.4,
  layout = rex.layout.block{ flavor = S, options = { command = { "sh", "-c", "sleep 1; exit 7" } } } }
check("new_split", sp and #sp.block_ids == 1 and sp.anchor_block_id == a and sp.split_ids[1]:match("^split:") ~= nil and type(sp.revision) == "number", se or j(sp))
local by_split = rex.session.new_split{ anchor_id = sp.split_ids[1], direction = "vertical", side = "before",
  layout = rex.layout.block{ flavor = S, options = { command = { "sleep", "600" } } } }
check("new_split beside a split", by_split and #by_split.block_ids == 1, by_split and j(by_split))
if by_split then rex.block(by_split.block_ids[1]):close() end
local ev, ctx = rex.wait("terminal.child_exited", { block_id = sp.block_ids[1] }, 20)
check("wait child_exited table filter", ev and ev.exit_code == 7 and ev.type == "block_event" and ev.name == "child_exited"
  and ev.payload.exit_code == 7 and ctx.block_id == sp.block_ids[1] and ctx.origin == "event", j(ev))
local closed = rex.wait("block_closed", function(e) return e.block_id == sp.block_ids[1] end, 10)
check("wait block_closed function filter, reason exit", closed and closed.reason == "exit", j(closed))
local t0 = os.time()
local nothing, why = rex.wait("terminal.bell", nil, 1)
check("wait timeout", nothing == nil and why == "timeout", why)

check("write line", h:write{ data = "echo typed-$((40+2))\r" } ~= nil)
rex.sleep(0.6)
local scr = h:format{ area = { from = { tag = "active", x = 0, y = 0 } } }
check("format", scr.content:find("typed%-42") ~= nil, scr.content)
check("block.call input", rex.block.call(T, "input", { block_id = b, parts = { { paste = "cd /usr && echo moved" }, { key = "enter" } } }) ~= nil)
rex.sleep(0.6)
check("block.call input landed", h:format{}.content:find("\nmoved\n") ~= nil, h:format{}.content)
check("pwd", h:pwd{}.pwd == "/usr", h:pwd{}.pwd)
check("title", h:title{}.title ~= nil)
check("size", h:size{}.columns == 200 and h:size{}.rows == 120)
check("process", h:process{}.foreground ~= nil, j(h:process{}):sub(1, 120))
check("program_status", h:program_status{}.records ~= nil)
check("write keys", h:write{ data = "echo k1" } ~= nil and h:write{ data = "\r" } ~= nil)
rex.sleep(0.5)
check("write keys landed", h:format{}.content:find("\nk1") ~= nil)
check("write any character", h:write{ data = "echo 'q$b'" } ~= nil and h:write{ data = "\r" } ~= nil)
rex.sleep(0.5)
check("write any character landed", h:format{}.content:find("\nq%$b") ~= nil)
check("ports of a quiet terminal", #h:ports{}.ports == 0)
local html, hm = h:format{ format = "html" }
check("format html", html and html.format == "html" and html.content:find("<div") ~= nil, hm)
check("format vt", h:format{ format = "vt" }.content:find("\r\n") ~= nil)
check("modes", h:modes{}.alt_screen == false)
check("set_theme", h:set_theme{ background = "#102030" } ~= nil)
check("set_theme bad colour nil, err", h:set_theme{ background = "red" } == nil)
check("resize", h:resize{ columns = 100, rows = 30 }.columns == 100 and h:size{}.rows == 30)
h:resize{ columns = 200, rows = 120 }
check("resume records", #h:program_resume_records{}.records == 0)
check("clear", h:clear{} ~= nil and h:reset{} ~= nil)
check("b:event paste", h:event{ type = "paste", text = "echo ev\r" } == true)
check("rex.call block.event", rex.call("block.event", { session_id = rex.session_id, block_id = b, event = { type = "paste", payload = { text = "echo ev2\n" } } }) ~= nil)
rex.sleep(0.5)
check("format full", rex.block.call(T, "format", { block_id = b }).content:find("ev2") ~= nil)
check("a paste is not submitted", rex.block.call(T, "format", { block_id = b }).content:find("\nev2") == nil)
h:write{ data = "\3" }
for _, name in ipairs{ "terminal.desktop_notification", "terminal.progress_report", "terminal.clipboard_written" } do rex.wait(name, nil, 0.1) end
h:write{ data = "printf '\\a\\033]9;built\\007\\033]9;4;1;40\\007\\033]52;c;aGVsbG8=\\007'\r" }
check("event bell", rex.wait("terminal.bell", nil, 5) ~= nil)
local note_ev = rex.wait("terminal.desktop_notification", nil, 5)
check("event desktop_notification", note_ev and note_ev.payload.body == "built", j(note_ev))
local prog = rex.wait("terminal.progress_report", nil, 5)
check("event progress_report", prog and prog.payload.state == "set" and prog.payload.progress == 40, j(prog))
local clip = rex.wait("terminal.clipboard_written", nil, 5)
check("event clipboard_written", clip and clip.payload.text == "hello", j(clip))
rex.wait("client_joined", nil, 0.1)
local viewer = rex.exec.start({ "script", "-qc", "dcore attach " .. b:sub(7), "/dev/null" }, { timeout = 4 })
check("event client_joined", rex.wait("client_joined", nil, 5) ~= nil)
check("event client_connected", rex.wait("client_connected", nil, 5) ~= nil)
local clients = rex.session.list_clients{}.clients
check("list_clients names an attached client", #clients == 1 and clients[1].info.kind == "cli", j(clients))
viewer:kill("SIGTERM")
check("event client_disconnected", rex.wait("client_disconnected", nil, 5) ~= nil)
check("event client_left", rex.wait("client_left", nil, 5) ~= nil)
local ini = rex.session.new_block{ flavor = S, options = { command = { "sh" }, initial_input = "echo ini-$((6*7)) 'a$b'" } }
rex.sleep(0.5)
rex.block.call(T, "input", { block_id = ini.block_id, parts = { { key = "enter" } } })
rex.sleep(0.5)
local typed = rex.block.call(T, "format", { block_id = ini.block_id }).content
check("initial_input with any character", typed:find("ini%-42 a%$b") ~= nil, typed)
rex.call("block.close", { block_id = ini.block_id })
check("rex.call terminal.list passthrough", #rex.call("terminal.list", {}).terminals >= 3)
local un, ue = pcall(rex.call, "nope.method")
check("rex.call unknown raises", un == false, ue)
check("b:close", rex.block(c):close() ~= nil)
check("closed block gone", rex.block(c) == nil)
local z, ze = rex.session.zoom_block{ block_id = a }
check("zoom_block without window nil, err", z == nil, ze)
local _, pa = weights(a)
local before_a, before_b = j(select(1, weights(a)).size), j(select(1, weights(b)).size)
check("swap_blocks", rex.session.swap_blocks{ block_id = a, other_block_id = b } ~= nil
  and j(select(1, weights(b)).size) == before_a and j(select(1, weights(a)).size) == before_b)
local two = rex.session.new_window{ window_label = "second", layout = rex.layout.block{ flavor = S, options = { command = { "sleep", "600" } } } }
local function order()
  local names = {}
  for _, one in ipairs(rex.session.view{}.windows) do names[#names + 1] = one.window_id end
  return names
end
check("move_window", rex.session.move_window{ window_id = two.window_id, before_window_id = w.window_id } ~= nil and order()[1] == two.window_id, j(order()))
check("move_window to the end", rex.session.move_window{ window_id = two.window_id } ~= nil and order()[2] == two.window_id, j(order()))
check("block.close a window", rex.call("block.close", { window_id = two.window_id }) ~= nil and #order() == 1, j(order()))
check("client.queue raises without window", not pcall(rex.client.queue, "pane.zoom"))
local cp, cpe = rex.client.perform{ action = "pane.zoom" }
check("client.perform nil, err without window", cp == nil, cpe)
check("ui.input unsupported", select(2, rex.ui.input{ title = "x" }) == "unsupported")
check("ui.pick unsupported", select(2, rex.ui.pick{ title = "x", items = { "a" } }) == "unsupported")
check("servers", type(rex.servers()) == "table" and #rex.servers() == 0)
check("server unknown raises", not pcall(rex.server, "studio"))

local r = rex.exec({ "sh", "-c", "cat; echo $FOO $HOME; pwd" }, { cwd = "/tmp", env = { FOO = "bar", HOME = false }, stdin = "in\n" })
check("exec opts", r.ok and r.stdout:gsub("/private/", "/") == "in\nbar\n/tmp\n", j(r))
local r2 = rex.exec({ "sleep", "30" }, { timeout = 0.5 })
check("exec timeout", r2.timed_out and r2.code == -1 and r2.signal == "SIGTERM" and not r2.ok, j(r2))
local r3, e3 = rex.exec{ "/no/such/program" }
check("exec missing program nil, err", r3 == nil and e3 ~= nil, e3)
local r4 = rex.exec({ "sh", "-c", "echo x; echo y >&2" }, { stdout = false })
check("exec stdout=false", r4.stdout == "" and r4.stderr == "y\n")
local r5 = rex.exec({ "env" }, { clear_env = true, env = { ONLY = "1" } })
check("exec clear_env", r5.stdout == "ONLY=1\n", r5.stdout)

local got = {}
local p = assert(rex.exec.start({ "sh", "-c", "read l; echo got:$l; sleep 0.2; echo two" }, { stdin = true, stdout = function(d) got[#got + 1] = d end }))
check("exec.start pid/running", type(p.pid) == "number" and p:running() == true)
check("h:write", p:write("hello\n") == true)
local pr = p:wait()
check("exec.start stream + wait", pr.ok and table.concat(got) == "got:hello\ntwo\n", j(got))
local q = assert(rex.exec.start{ "sleep", "30" })
local qw, qe = q:wait(0.3)
check("h:wait timeout", qw == nil and qe == "timeout")
q:kill("SIGINT")
local qr = q:wait()
check("h:kill", qr.signal == "SIGINT" and not q:running(), j(qr))
local q2 = assert(rex.exec.start({ "cat" }, { stdin = true }))
q2:write("abc"); q2:close_stdin()
check("h:close_stdin", q2:wait().stdout == "abc")
local big = string.rep("0123456789", 100000)
check("exec with input larger than the pipes", rex.exec({ "cat" }, { stdin = big }).stdout == big)
check("exec ends a command that does not read its input", rex.exec({ "sleep", "30" }, { stdin = big, timeout = 0.3 }).timed_out)
check("exec when the command stops reading", rex.exec({ "head", "-c", "3" }, { stdin = big }).stdout == "012")
local q3 = assert(rex.exec.start({ "cat" }, { stdin = true }))
check("h:write larger than the pipes", q3:write(big) == true)
q3:close_stdin()
check("h:write larger than the pipes arrives", q3:wait().stdout == big)
local q4 = assert(rex.exec.start({ "sleep", "30" }, { stdin = true, timeout = 0.3 }))
check("h:write to a command that ended", q4:write(big) == nil)

local rs, rse = rex.exec.session({ "sh", "-c", "pwd; echo $PAGER" }, { block = a })
check("exec.session", rs and rs.ok and rs.output:find("cat") ~= nil, rse or j(rs))
local rs2 = rex.exec.session({ "sh", "-c", "exit 3" }, { cwd = "/tmp" })
check("exec.session nonzero", rs2.code == 3 and not rs2.ok)

check("json", rex.json.encode({ a = { 1, 2 }, b = {} }) == '{"a":[1,2],"b":{}}' and rex.json.decode('{"x":[1,null,"\\u00e9"],"y":null}').x[2] == "é")
check("json indent", rex.json.encode({ a = 1 }, { indent = true }) == '{\n  "a": 1\n}')
check("json encode function nil, err", rex.json.encode({ f = print }) == nil)
check("json decode bad nil, err", rex.json.decode("{") == nil)
rex.log("warn", "a log line")
check("os.execute raises", not pcall(os.execute, "true"))
rex.bind("cmd+d", "pane.split")
rex.set("resume.trust.codex", false)
check("match", rex.match.uuid{ prefix = "T-" }.prefix == "T-" and rex.match.under("~/x").dir == "~/x" and rex.match.any ~= nil)

local fired = {}
local t1 = rex.after(0.2, function(c) fired[#fired + 1] = "after:" .. c.origin end)
local n = 0
local t2
t2 = rex.every(0.1, function() n = n + 1; if n == 3 then t2:cancel(); fired[#fired + 1] = "every x3" end end)
local t3 = rex.after(5, function() fired[#fired + 1] = "never" end)
t3:cancel()
check("timer active", t1:active() and not t3:active())
rex.after(0.8, function()
  check("timers fired", j(fired) == '["every x3","after:timer"]' or j(fired) == '["after:timer","every x3"]', j(fired))
  rex.session.close_window{ window_id = w.window_id }
  rex.block(nb.block_id):close()
  rex.sleep(0.3)
  check("close_window", rex.session.view{}.windows[1] == nil)
  print(table.concat(out, "\n"))
  rex.stop(0)
end)
