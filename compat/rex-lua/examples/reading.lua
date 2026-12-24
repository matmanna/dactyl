-- a reading list: method keys, self:input and the frame. try: dactyl-block run reading.lua

local bold = rex.tui.style{ bold = true }
local dim = rex.tui.style{ dim = true }
local chosen = rex.tui.style{ reverse = true }

local function items(self)
  if not self.state.items then
    self.state.items = { { text = "the lua manual" }, { text = "a tide table" } }
    self.state.at = 1
  end
  return self.state.items
end

local function move(self, by)
  self.state.at = math.max(1, math.min(#items(self), self.state.at + by))
end

rex.block_type{
  name = "dactyl.examples.reading",
  title = "Reading list",
  description = "a short list you can add to",

  draw = function(self, frame)
    local list = items(self)
    frame:print(1, 1, bold("Reading list"), "  ", dim(#list .. " items"))
    local room = math.max(1, frame.height - 3)
    local top = math.max(0, self.state.at - room)
    for n = 1, math.min(room, #list - top) do
      local item, row = list[top + n], frame:row(n + 2)
      local line = (item.done and "[x] " or "[ ] ") .. item.text
      if top + n == self.state.at then
        row:fill(chosen)
        row:print(1, 1, chosen(line))
      else
        row:print(1, 1, item.done and dim(line) or line)
      end
    end
    frame:row(frame.height):hints{ { key = "a", label = "add" }, { key = "space", label = "done" },
      { key = "r", label = "rename" }, { key = "d", label = "remove" }, { key = "q", label = "quit" } }
  end,

  methods = {
    up = { title = "Up", keys = { "up", "k" }, run = function(self) move(self, -1) end },
    down = { title = "Down", keys = { "down", "j" }, run = function(self) move(self, 1) end },
    add = {
      title = "Add",
      keys = "a",
      args = { text = "string" },
      -- a key leaves the argument out, so the block asks for it
      run = function(self, args)
        local text = args.text or self:input{ title = "Add" }
        if not text or text == "" then return end
        table.insert(items(self), { text = text })
        self.state.at = #self.state.items
      end,
    },
    rename = {
      title = "Rename",
      keys = "r",
      run = function(self)
        local item = items(self)[self.state.at]
        local text = item and self:input{ title = "Rename " .. item.text }
        if text and text ~= "" then item.text = text end
      end,
    },
    done = {
      title = "Done",
      keys = "space",
      run = function(self)
        local item = items(self)[self.state.at]
        if item then item.done = not item.done or nil end
      end,
    },
    remove = {
      title = "Remove",
      keys = "d",
      run = function(self)
        table.remove(items(self), self.state.at)
        move(self, 0)
      end,
    },
    current = function(self)
      local item = items(self)[self.state.at]
      return { count = #self.state.items, text = item and item.text, done = item and item.done or false }
    end,
    quit = { title = "Quit", keys = "q", run = function(self) self:close() end },
  },
}
