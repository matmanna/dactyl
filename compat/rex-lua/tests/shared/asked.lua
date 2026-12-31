-- what a plugin hears from outside its blocks
local heard = { ports = {}, copies = {}, answers = 0 }
rex.on("client_perform_requested", function(_, ev)
  local ok, err = rex.client.reply{ call_id = ev.call_id, result = { word = ev.args.word:upper() } }
  heard.answers = heard.answers + (ok and 1 or 0)
  heard.problem = err or heard.problem
end)
rex.on("terminal.clipboard_written", function(ctx, ev)
  local got, err = rex.block(ctx.block_id):clipboard_read{ id = ev.id }
  heard.copies[#heard.copies + 1] = got and got.data or err
end)
rex.on("terminal.ports_changed", function(ctx, ev) heard.ports[#heard.ports + 1] = ctx.block_id end)
rex.block_type{ name = "test.asked.view",
  methods = {
    name = function() return { rex.client.set_label{ label = "plugin" } ~= nil, rex.client.keymap{ actions = { { name = "up" } } } ~= nil } end,
    wrong = function() local _, err = rex.client.set_label{ label = ("x"):rep(65) } return err end,
    unknown = function() local _, err = rex.call("client.perform", { client_id = "client:lua-0", action = "x" }) return err end,
    heard = function() return heard end,
  },
  on_key = function(self) self.pressed = (self.pressed or 0) + 1 end,
  draw = function(self, frame) frame:print(1, 1, "keys ", self.pressed or 0) end }
