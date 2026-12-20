local path = rex.args.log or "exits.log"
local limit = rex.args.count
local seen = 0
local failures = 0

local function append(line)
  local f = assert(io.open(path, "a"))
  f:write(os.date("%H:%M:%S "), line, "\n")
  f:close()
end

local labels = {}
for _, b in ipairs(rex.session.list_blocks{}.blocks or {}) do labels[b.block_id] = b.label end

rex.on("block_created", function(ctx, ev)
  labels[ev.block_id] = ev.label
end)

rex.on("terminal.child_exited", function(ctx, ev)
  seen = seen + 1
  local label = labels[ctx.block_id] or ctx.block_id
  append(string.format("%s (%s) exited with %d", label, ctx.block_id, ev.exit_code))
  if ev.exit_code ~= 0 then
    failures = failures + 1
    if rex.args.notify then
      rex.exec{ "notify-send", "dactyl", label .. " failed with " .. ev.exit_code }
    end
  end
  if limit and seen >= limit then rex.stop(failures > 0 and 1 or 0) end
end)

rex.every(rex.args.every or 60, function()
  append(string.format("watching, %d exits so far, %d failed", seen, failures))
end)
