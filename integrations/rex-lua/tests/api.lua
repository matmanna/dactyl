local T = "com.superlogical.terminal"
local S = T .. ".shell"
local out = {}
local function check(name, ok, detail) out[#out + 1] = (ok and "ok   " or "FAIL ") .. name .. (detail and (" -> " .. tostring(detail)) or "") end
local function j(v) return rex.json.encode(v) end

check("rex.session_id", rex.session_id == "session:rexlua", rex.session_id)
check("rex.block_id nil outside a terminal", rex.block_id == nil)
check("rex.args", rex.args.n == 2 and rex.args.name == "x", j(rex.args))

local w, err = rex.session.new_window{ window_label = "api", layout = rex.layout.horizontal(0.3,
  rex.layout.block{ flavor = S, label = "left" },
  rex.layout.vertical(0.5, rex.layout.block{ flavor = S, options = { command = { "sh" }, cwd = "/tmp", exit = { on_completion = false } } },
    rex.layout.block{ flavor = S, label = "sleeper", options = { command = { "sleep", "600" } } })) }
check("new_window", w and #w.block_ids == 3 and w.window_id ~= nil, err or j(w))
local a, b, c = w.block_ids[1], w.block_ids[2], w.block_ids[3]

local bad, e1 = rex.session.new_window{ layout = rex.layout.block{ flavor = "com.example.none" } }
check("new_window unknown flavor returns nil, err", bad == nil and e1 ~= nil, e1)

local view = rex.session.view{}
check("view", view.windows[1] and #view.windows[1].block_ids == 3 and view.windows[1].label == "api", j(view):sub(1, 200))
local lb = rex.session.list_blocks{}
check("list_blocks", #lb.blocks >= 3, #lb.blocks)
check("list_clients", rex.session.list_clients{} ~= nil)
local d = rex.session.describe_block{ block_id = c }
check("describe_block", d.label == "sleeper" and d.window_id == w.window_id, j(d):sub(1, 160))
check("help", #rex.session.help{}.methods > 10)
check("attach", rex.session.attach{} ~= nil)

check("set_block_label", rex.session.set_block_label{ block_id = b, label = "mid one" } ~= nil)
local h, he = rex.block("mid one")
check("rex.block(label)", h and h.id == b and h.session_id == rex.session_id, he or h.id)
local none, ne = rex.block("nothing here")
check("rex.block(unknown) nil, err", none == nil and ne ~= nil, ne)
check("handle dot call raises", not pcall(function() return h.title{} end))
check("handle as block_id", rex.session.describe_block{ block_id = h }.block_id == b)

check("set_window_label", rex.session.set_window_label{ window_id = w.window_id, label = "renamed" } ~= nil)
check("view shows window label", rex.session.view{}.windows[1].label == "renamed")
check("set_label", rex.session.set_label{ label = "work" } ~= nil and rex.session.view{}.label == "work")

local nb = rex.session.new_block{ flavor = S, label = "loose", options = { command = { "sleep", "600" } } }
check("new_block detached", nb and rex.session.describe_block{ block_id = nb.block_id }.placement == "detached", j(nb))
check("move_block", rex.session.move_block{ block_id = nb.block_id, anchor_id = a, direction = "vertical", side = "after" } ~= nil
  and rex.session.describe_block{ block_id = nb.block_id }.window_id == w.window_id)
check("detach_block", rex.session.detach_block{ block_id = nb.block_id } ~= nil
  and rex.session.describe_block{ block_id = nb.block_id }.placement == "detached")

local sp, se = rex.session.new_split{ anchor_id = a, direction = "horizontal", side = "after", ratio = 0.4,
  layout = rex.layout.block{ flavor = S, options = { command = { "sh", "-c", "sleep 1; exit 7" } } } }
check("new_split", sp and #sp.block_ids == 1, se or j(sp))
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
check("format", scr.text:find("typed%-42") ~= nil, scr.text)
check("block.call input", rex.block.call(T, "input", { block_id = b, parts = { { paste = "cd /usr && echo moved" }, { key = "enter" } } }) ~= nil)
rex.sleep(0.6)
check("pwd", h:pwd{}.pwd ~= nil, h:pwd{}.pwd)
check("title", h:title{}.title ~= nil)
check("size", h:size{}.columns == 200 and h:size{}.rows == 120)
check("process", h:process{}.foreground ~= nil, j(h:process{}):sub(1, 120))
check("program_status", h:program_status{}.records ~= nil)
check("write keys", h:write{ data = "echo k1" } ~= nil and h:write{ data = "\r" } ~= nil)
rex.sleep(0.5)
check("write keys landed", h:format{}.text:find("\nk1") ~= nil)
local wk, wke = h:write{ data = "a$b" }
check("write unsupported char nil, err", wk == nil, wke)
local pe, pm = h:ports{}
check("ports returns nil, err", pe == nil and pm ~= nil, pm)
check("b:event paste", h:event{ type = "paste", text = "echo ev\r" } == true)
check("rex.call block.event", rex.call("block.event", { session_id = rex.session_id, block_id = b, event = { type = "paste", payload = { text = "echo ev2\n" } } }) ~= nil)
rex.sleep(0.5)
check("format full", rex.block.call(T, "format", { block_id = b }).text:find("ev2") ~= nil)
check("rex.call terminal.list passthrough", #rex.call("terminal.list", {}).terminals >= 3)
local un, ue = pcall(rex.call, "nope.method")
check("rex.call unknown raises", un == false, ue)
check("b:close", rex.block(c):close() ~= nil)
check("closed block gone", rex.block(c) == nil)
local z, ze = rex.session.zoom_block{ block_id = a }
check("zoom_block without window nil, err", z == nil, ze)
local sw, swe = rex.session.swap_blocks{ block_id = a, other_block_id = b }
check("swap_blocks nil, err", sw == nil, swe)
check("client.queue raises without window", not pcall(rex.client.queue, "pane.zoom"))
local cp, cpe = rex.client.perform{ action = "pane.zoom" }
check("client.perform nil, err without window", cp == nil, cpe)
check("ui.input unsupported", select(2, rex.ui.input{ title = "x" }) == "unsupported")
check("ui.pick unsupported", select(2, rex.ui.pick{ title = "x", items = { "a" } }) == "unsupported")
check("servers", type(rex.servers()) == "table" and #rex.servers() == 0)
check("server unknown raises", not pcall(rex.server, "studio"))

local r = rex.exec({ "sh", "-c", "cat; echo $FOO $HOME; pwd" }, { cwd = "/tmp", env = { FOO = "bar", HOME = false }, stdin = "in\n" })
check("exec opts", r.ok and r.stdout == "in\nbar\n/tmp\n", j(r))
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
check("config-only names", rex.sleep ~= nil and rex.after ~= nil)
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
