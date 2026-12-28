local S = "com.superlogical.terminal.shell"
local function check(name, ok, detail) print((ok and "ok   " or "FAIL ") .. "layers: " .. name .. (ok and "" or (" -> " .. (type(detail) == "table" and rex.json.encode(detail) or tostring(detail))))) end
local function block(label) return { block = { flavor = S, label = label, options = { command = { "sleep", "600" } } } } end
local function refused(name, code, method, args)
  local v, err = rex.call("session." .. method, args)
  check(name, v == nil and tostring(err):find(code, 1, true) ~= nil, v or err)
end
local function floating()
  local out = {}
  for _, w in ipairs(rex.session.view{}.windows) do
    for _, l in ipairs(w.layers) do if l.kind == "floating" then out[#out + 1] = l end end
  end
  return out
end

refused("no window yet", "conflict", "new_layer", { bounds = { 0, 0, 1, 1 }, layout = block() })
local w = rex.session.new_window{ layout = block() }
local tiled = rex.session.view{}.windows[1].layers[1].layer_id
local a, err = rex.session.new_layer{ bounds = { 0.1, 0.2, 0.5, 0.6 }, layout = block("tool"), focus = true }
check("new_layer", a and a.layer_id:find("^layer:") and #a.block_ids == 1, err)
local view = rex.session.view{}
local l = view.windows[1].layers[2]
check("view lists it over the layout", #view.windows == 1 and l and l.layer_id == a.layer_id and l.kind == "floating" and l.state == nil
  and l.bounds[2] == 0.2 and l.layout.block_id == a.block_ids[1] and l.blocks[1].label == "tool", view)
local d = rex.session.describe_block{ block_id = a.block_ids[1] }
check("its block is placed", d.placement == "placed" and d.layer_id == a.layer_id and d.window_id == w.window_id, d)
check("a pane names the window's own layer", rex.session.describe_block{ block_id = w.block_ids[1] }.layer_id == tiled)

for _, bounds in ipairs{ { 0, 0, 0, 1 }, { 0.6, 0, 0.5, 1 }, { 0, 0, 1 }, { -0.1, 0, 0.5, 0.5 } } do
  refused("bounds " .. table.concat(bounds, " "), "bad_request", "new_layer", { bounds = bounds, layout = block() })
end
refused("no such window", "not_found", "new_layer", { window_id = "window:none", bounds = { 0, 0, 1, 1 }, layout = block() })

local k1 = rex.session.new_layer{ bounds = { 0, 0, 1, 1 }, layout = { split = { direction = "horizontal", ratio = 0.3, before = block(), after = block() } }, idempotency_key = "k" }
local k2 = rex.session.new_layer{ bounds = { 0, 0, 1, 1 }, layout = block(), idempotency_key = "k" }
check("a repeated key makes nothing new", k1.layer_id == k2.layer_id and #floating() == 2)
local split = floating()[2].layout.split
check("a split in a layer", split and split.direction == "horizontal" and split.ratio == 0.3 and split.before.block_id == k1.block_ids[1], floating()[2])

rex.session.raise_layer{ layer_id = a.layer_id }
check("raise_layer", floating()[2].layer_id == a.layer_id)
rex.session.lower_layer{ layer_id = a.layer_id, relative_layer_id = k1.layer_id }
check("lower_layer below another", floating()[1].layer_id == a.layer_id)
refused("raise above itself", "bad_request", "raise_layer", { layer_id = a.layer_id, relative_layer_id = a.layer_id })
refused("raise above the layout", "bad_request", "raise_layer", { layer_id = a.layer_id, relative_layer_id = tiled })

rex.session.resize_layer{ layer_id = a.layer_id, bounds = { 0, 0, 0.5, 0.5 } }
check("resize_layer", floating()[1].bounds[3] == 0.5)
rex.session.set_layer_state{ layer_id = a.layer_id, state = "minimized" }
check("minimized", floating()[1].state == "minimized")
rex.session.set_layer_state{ layer_id = a.layer_id, state = "normal", focus = true }
check("normal with focus raises it", floating()[2].layer_id == a.layer_id and floating()[2].state == nil)
refused("minimized with focus", "bad_request", "set_layer_state", { layer_id = a.layer_id, state = "minimized", focus = true })
refused("another state", "bad_request", "set_layer_state", { layer_id = a.layer_id, state = "hidden" })
refused("the layout minimized", "bad_request", "set_layer_state", { layer_id = tiled, state = "minimized" })
check("the layout normal", rex.session.set_layer_state{ layer_id = tiled, state = "normal" } ~= nil)
refused("close the layout", "bad_request", "close_layer", { layer_id = tiled })
refused("no such layer", "not_found", "close_layer", { layer_id = "layer:none" })

refused("float a window's last block", "conflict", "float_block", { block_id = w.block_ids[1], bounds = { 0, 0, 1, 1 } })
local two = rex.session.new_split{ direction = "horizontal", side = "after", anchor_id = w.block_ids[1], layout = block() }
local f, why = rex.session.float_block{ block_id = two.block_ids[1], bounds = { 0, 0, 0.5, 0.5 } }
check("float_block", f and floating()[3].layer_id == f.layer_id and #rex.session.view{}.windows[1].block_ids == 1, why)
refused("float it twice", "bad_request", "float_block", { block_id = two.block_ids[1], bounds = { 0, 0, 1, 1 } })
rex.session.move_block{ block_id = two.block_ids[1], anchor_block_id = w.block_ids[1], direction = "horizontal", side = "after" }
check("moved back into the layout it is in no layer", #floating() == 2 and #rex.session.view{}.windows[1].block_ids == 2)

rex.session.close_layer{ layer_id = k1.layer_id }
check("close_layer ends its programs", #floating() == 1 and rex.call("terminal.get", { terminal = k1.block_ids[1]:sub(7) }) == nil)
rex.session.close_window{ window_id = w.window_id }
check("closing the window closes its layers", rex.call("terminal.get", { terminal = a.block_ids[1]:sub(7) }) == nil)
