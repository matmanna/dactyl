local Roster = rex.block_type{
  name = "test.crew.roster",
  title = "Roster",
  methods = {
    next = { title = "Next", keys = { "j", "down" }, run = function(self, _, caller)
      self.state.at = (self.state.at or 1) + 1
      self.cache.caller = type(caller)
    end },
  },
}

local heard, loaded = {}, rex.time.now()

rex.on("block_created", function(ctx, ev) heard[#heard + 1] = type(ctx) .. " " .. type(ev) end)
rex.after(0.05, function() heard.started = true end)

function Roster.methods.heard(self) return { count = #heard, first = heard[1] or "", started = heard.started or false } end

function Roster:draw(frame)
  local name = rex.text.truncate("a long name for one row", 10, "…")
  local folder = rex.text.truncate_left("/home/someone/projects/thing", 12, "…")
  frame:print(1, 1, rex.text.pad(name, 12), "|", folder, "|")
  frame:print(1, 2, "at ", self.state.at or 1, " by ", self.cache.caller or "nobody")
  frame:print(1, 3, "age ", math.floor(rex.time.now() - loaded) < 60 and "young" or "old")
  frame:print(1, 4, rex.time.format(0), " ", rex.time.parse("1970-01-02T01:00:00+01:00"))
end
