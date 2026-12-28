local settings = rex.settings or {}
rex.block_type{
  name = "test.duel.game",
  title = "Duel",
  events = { moved = { square = "string" } },
  create = function(self)
    self.state.moves = self.state.moves or {}
    self.at = { x = 1, y = 1 }
  end,
  close = function(self) rex.fs.write("duel-closed.txt", tostring(#self.state.moves)) end,
  key = function(self, ev)
    if ev.key == "right" then self.at.x = self.at.x + 1 return true end
    if ev.key == "enter" then
      local square = string.char(96 + self.at.x) .. self.at.y
      self.state.moves[#self.state.moves + 1] = square
      self:emit("moved", { square = square })
      rex.after(0, function()
        local engine = rex.exec.start(settings.engine, { stdin = true, stdout = function(text)
          self.reply = text:gsub("%s+$", "")
        end })
        engine:write(square .. "\n")
        rex.sleep(30)
      end)
      return true
    end
    return false
  end,
  on = {
    mouse = function(self, ev)
      if ev.kind == "press" and ev.button == "left" then self.at = { x = ev.x, y = ev.y } end
    end,
  },
  methods = {
    ping = function(self) self:emit("moved", { square = "ping" }) end,
    history = { title = "History", run = function(self, _, ctx) return { moves = self.state.moves, ctx = type(ctx) } end },
  },
  draw = function(self, frame)
    frame:print(1, 1, "moves ", table.concat(self.state.moves, " "))
    frame:print(1, 2, "at ", self.at.x, ",", self.at.y, " reply ", self.reply or "-")
  end,
}
