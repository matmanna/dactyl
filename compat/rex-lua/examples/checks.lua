local shell = "com.superlogical.terminal.shell"
local lines = rex.args.cmds or { "true", "ls /nonexistent" }
if type(lines) == "string" then lines = { lines } end

local function block(line)
  return rex.layout.block{
    flavor = shell,
    label = line,
    options = { command = { "sh", "-c", line }, exit = { on_completion = false } },
  }
end

local window, err = rex.session.new_window{ window_label = "checks", layout = block(lines[1]) }
if err ~= nil then error(err, 0) end
local ids = { window.block_ids[1] }

for i = 2, #lines do
  local split, why = rex.session.new_split{
    anchor_id = ids[#ids],
    direction = "vertical",
    side = "after",
    layout = block(lines[i]),
  }
  if why ~= nil then error(why, 0) end
  ids[#ids + 1] = split.block_ids[1]
end

local report = {}
local failed = 0
for i, id in ipairs(ids) do
  local ev = rex.wait("terminal.child_exited", { block_id = id }, rex.args.timeout or 120)
  local entry = { cmd = lines[i], exit_code = ev and ev.exit_code or "timeout" }
  if entry.exit_code ~= 0 then
    failed = failed + 1
    local screen = rex.block(id):format{}
    entry.output = screen and screen.content or nil
  end
  report[i] = entry
end

if failed == 0 or rex.args.keep == false then
  rex.session.close_window{ window_id = window.window_id }
end

return { window_id = window.window_id, failed = failed, checks = report }
