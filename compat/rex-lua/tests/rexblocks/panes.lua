local Panes = rex.block_type{
  name = "test.panes.view",
  options = { path = "string?" },
}
local filter = rex.tui.field{ text = "query" }
local reader = rex.tui.text_view{ text = "one two three four five\nsix" }

function Panes:create()
  self.lock = rex.lock("panes")
  self.again, self.why = rex.lock("panes")
end

function Panes:key(ev)
  if ev.key == "u" then self.lock:release() self.lock:release() self.free = rex.lock("panes") ~= nil end
end

function Panes:draw(frame)
  local head, rest = frame:cut_top(1)
  local left, right = rest:cut_left(12)
  local middle, side = right:cut_right(10)
  head:fill(rex.tui.style{ bg = "blue" })
  head:print(1, 1, "head ", self.options.path or "none")
  head:print_right(1, rex.tui.style{ bold = true }("right"), "!")
  left:list{ items = { "first item that is too long", "second", "third" }, selected = 2 }
  middle:text_view(reader)
  middle:row(5):field(filter)
  middle:row(6):print(1, 1, "家", " ", "👨‍👩‍👧", "|")
  for i, line in ipairs(rex.text.wrap("wrap these words", 10)) do side:print(1, i, line) end
  side:print(-1, 4, "clip left and right")
  side:row(5):print(1, 1, tostring(self.lock ~= nil), " ", self.why)
  side:row(6):print(1, 1, self.free and "freed" or "held")
  side:apply(rex.tui.style{ italic = true })
end
