local unpack = table.unpack or unpack
local player = rex.block_type{
  name = "test-music.deck.player",
  title = "Player",
  repeats = { "left", "right" },
  keys = {},
  on = {},
}

local held = {}
local style = rex.tui.style{ fg = "#ff8800", bold = true }

local function run()
  for block in pairs(held) do
    local process = assert(rex.exec.start({ "sh", "-c", "echo track one; sleep 0.3; echo track two; exit 3" }, {
      stdout = function(text)
        held[block].track = text:match("(track %a+)%s*$")
        block:set_title(held[block].track)
        block:after(0.1, function() held[block].later = "later" end)
      end,
    }))
    local result = process:wait()
    held[block].code = result.code
    local listed = rex.exec({ "sh", "-c", "sleep 0.3; printf listed" })
    held[block].listed = listed.stdout
  end
end

function player:create()
  held[self] = { volume = self.state.volume or 5, presses = {} }
  rex.after(0.01, run)
end

local function change(by)
  return function(self)
    held[self].volume = held[self].volume + by
    self.state.volume = held[self].volume
  end
end
player.keys["shift+left"] = change(-1)
player.keys["shift+right"] = change(1)
player.keys["shift+s"] = function(self) held[self].shuffled = true end
player.keys["ctrl+z"] = function(self) held[self].undone = true end

local function mouse(self, ev)
  local hint = held[self].hints:at(ev.x, ev.y)
  if ev.kind == "press" then held[self].hit = tostring(hint) end
end
player.on.mouse = mouse

function player:draw(frame)
  local d = held[self]
  local spans = { style("vol "), tostring(d.volume), d.shuffled and " shuffled" or "", d.undone and " undone" or "" }
  frame:print(1, 1, unpack(spans))
  frame:print(1, 2, d.track or "silence", " ", d.code or "-", " ", d.listed or "-", " ", d.later or "-")
  frame:print(1, 3, "hit ", d.hit or "none")
  local _, bottom = frame:cut_bottom(1)
  local _, right = bottom:cut_left(20)
  d.hints = right:hints{ { key = "space", label = "play" }, { key = "S", label = "shuffle" } }
end
