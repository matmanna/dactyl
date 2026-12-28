local count, events = 0, 0
rex.on("block_created", function() events = events + 1 end)
rex.block_type{ name = "test.calm.view", create = function(self) self:every(0.1, function() count = count + 1 end) end,
  methods = { count = function() return count end, events = function() return events end },
  draw = function(_, frame) frame:print(1, 1, count > 2 and "calm" or "starting") end }
