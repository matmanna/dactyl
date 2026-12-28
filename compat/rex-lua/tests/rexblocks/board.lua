local Board = rex.block_type{ name = "test.pack.board", title = "Board" }

local function clamp(n, low, high) return math.max(low, math.min(high, n)) end

function Board:create()
  self.rows = { "alpha", "beta", "gamma" }
  self.state.at = self.state.at or 1
end

function Board:move(by) self.state.at = clamp(self.state.at + by, 1, #self.rows) end

function Board.keys:down() self:move(1) end
function Board.keys:up() self:move(-1) end
Board.keys.j = Board.keys.down
Board.keys.k = Board.keys.up
function Board.keys:escape() self.note = "escaped" end
Board.keys["shift+g"] = function(self) self.note = "capital" end

Board.methods.pick = {
  description = "Select a row",
  args = { row = "integer", note = "string?" },
  run = function(self, args)
    self.state.at = clamp(args.row, 1, #self.rows)
    self.note = args.note
    return { row = self.rows[self.state.at] }
  end,
}

function Board:draw(frame)
  local bold = rex.tui.style{ bold = true }
  frame:print(1, 1, bold, "Board", " ", self.note or "")
  for i, row in ipairs(self.rows) do
    frame:row(i + 1):print(1, 1, (i == self.state.at and "> " or "  ") .. row)
  end
end
