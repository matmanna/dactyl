local Light = rex.block_type{ name = "test.signal.light", events = { changed = { color = "string" }, asked = {} } }
local bumps, every = {}, 0

rex.on("test.tally.bumped", function(ctx, ev) bumps[#bumps + 1] = { n = ev.n, creator = ev.creator_name, origin = ctx.origin } end)
rex.on("block_event", function(_, ev) if ev.name == "changed" then every = every + 1 end end)

function Light.methods.turn(self, args)
  self.state.color = args.color or "green"
  self:emit("changed", { color = self.state.color })
end
Light.methods.heard = function() return { bumps = bumps, count = #bumps, changed = every } end
-- waits for an event of the other block type
Light.methods.await = function()
  local ev = rex.wait("test.tally.bumped", nil, 8)
  return { n = ev and ev.n or -1 }
end
function Light:draw(frame) frame:print(1, 1, "light ", self.state.color or "off") end
