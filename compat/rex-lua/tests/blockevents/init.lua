rex.plugin{ name = "signal", module = "signal" }
rex.block_type{
  name = "test.tally.counter",
  events = { bumped = { n = "integer", by = "string?" } },
  on = { ["test.signal.changed"] = function(self, ev)
    self.cache.lights = (self.cache.lights or 0) + 1
    self.cache.last = ev.payload.color .. " " .. ev.session_id
  end },
  methods = {
    bump = function(self)
      self.state.n = (self.state.n or 0) + 1
      self:emit("bumped", { n = self.state.n, by = "key" })
      return self.state.n
    end,
    heard = function(self) return { lights = self.cache.lights or 0, last = self.cache.last or "" } end,
  },
  keys = { b = function(self) self:call("bump") end },
  draw = function(self, frame) frame:print(1, 1, "count ", self.state.n or 0) end,
}
