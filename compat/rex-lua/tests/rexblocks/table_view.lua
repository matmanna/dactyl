local Table = rex.block_type{ name = "test.table.view" }
local paint = rex.tui.style
if os.getenv("TABLE_SLOW") then local till = os.clock() + 1 while os.clock() < till do end end
local rows = {}
for i = 1, 30 do rows[i] = { tostring(i), "item " .. i .. (i == 3 and " with a long name" or ""), { paint{ fg = "red" }("p"), i % 4 } } end
local notes = { { name = "one.md", size = 9 }, { name = "a longer name.md", size = 1200 } }
local reader = rex.tui.text_view{ text = "alpha\nbeta gamma delta\n\nlast", line_numbers = true }

local function pick(self, n) self.state.at = self.cache.list:move(self.state.at or 1, n) end

Table.keys = {
  j = function(self) pick(self, 1) end, k = function(self) pick(self, -1) end,
  J = function(self) pick(self, 100) end, K = function(self) pick(self, -100) end,
  s = function(self) self.cache.list:scroll(5) end,
  n = function(self) self.cache.narrow = true end,
  e = function(self) self.state.said = tostring(self:input{ title = "Name", text = self.state.said or "old" }) end,
  w = function() reader.line_numbers = not reader.line_numbers end,
}
Table.on = { mouse = function(self, ev)
  if ev.kind == "press" then self.cache.hit = tostring(self.cache.list:at(ev.x, ev.y)) end
end }
Table.methods.info = function(self)
  local l = self.cache.list
  return { top = l.top, height = l.height, selected = l.selected, kind = tostring(l), home = self.cache.home,
    outside = l:at(1, 1) == nil and l:at(40, 3) == nil and l:at(1, 8) == nil, first = l:at(1, 2) }
end
Table.methods.size = function(self) return { width = self.width, height = self.height } end
Table.methods.bad = function(self, args)
  self.cache.bad = args
end

function Table:draw(frame)
  self.cache.home = rex.fs.home_dir()
  local head, rest = frame:cut_top(1)
  local left, right = rest:cut_left(self.cache.narrow and 14 or 34)
  local main, foot = left:cut_top(6)
  self.cache.list = main:list{ items = rows, columns = { { width = 3, align = "right" }, "auto", 2 },
    selected = self.state.at or 1, last = self.cache.list }
  foot:list{ items = notes, columns = { { max_width = 8 }, { align = "right", min_width = 6 } },
    row = function(note) return { note.name, paint{ dim = true }(note.size) } end }
  if self.cache.bad then
    local ok, why = pcall(foot.list, foot, { items = { { "a", "b" } }, columns = self.cache.bad.columns })
    self.cache.why = ok and "drawn" or why:match("frame:list: (.*)")
  end
  head:print(1, 1, "hit ", self.cache.hit or "-", " said ", self.state.said or "-", " ", self.cache.why or "")
  local text, more = right:cut_top(6)
  text:cut_left(12):text_view(reader)
  more:list{ items = { paint{ fg = "green" }("ready"), "plain", { text = "old", style = "bold" } }, selected = 1 }
end
