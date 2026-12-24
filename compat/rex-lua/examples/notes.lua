-- short notes: a text field, a text view, paste, copy and declared options. try: dactyl-block run notes.lua

local heading = rex.tui.style{ bold = true, fg = { light = "blue", dark = "cyan" } }
local dim = rex.tui.style{ dim = true }
local chosen = rex.tui.style{ reverse = true }

local function first_line(text)
  return (text:match("^[^\n]*"))
end

local function add(self, text)
  if text == "" then return end
  table.insert(self.state.notes, text)
  self.state.at = #self.state.notes
  self:set_title(#self.state.notes .. " notes")
  self:emit("added", { text = text })
end

local function move(self, by)
  self.state.at = math.max(1, math.min(#self.state.notes, self.state.at + by))
end

local function open(self)
  local note = self.state.notes[self.state.at]
  if note then self.cache.view = rex.tui.text_view{ text = note } end
end

-- keys go to the text field while one is open, so the block reads every key here
local function typing(self, ev)
  if ev.key == "enter" then
    add(self, self.cache.draft.text)
    self.cache.draft = nil
  elseif ev.key == "esc" then
    self.cache.draft = nil
  else
    self.cache.draft:key(ev)
  end
end

local function listing(self, ev)
  local k = ev.key
  if k == "a" then
    self.cache.draft = rex.tui.field{}
  elseif k == "up" or k == "k" then
    move(self, -1)
  elseif k == "down" or k == "j" then
    move(self, 1)
  elseif k == "enter" then
    open(self)
  elseif k == "y" then
    local note = self.state.notes[self.state.at]
    if note then
      self:copy(note)
      self.cache.status = "copied"
    end
  elseif k == "s" then
    -- the block draws while this waits, and keys pressed meanwhile are handled after it
    self.cache.status = "saving..."
    rex.sleep(1)
    self.cache.status = "saved"
  elseif k == "t" then
    self:after(0.1, function()
      local text = self:input{ title = "Note" }
      if text then add(self, text) end
    end)
  elseif k == "q" then
    self:close()
  end
end

rex.block_type{
  name = "dactyl.examples.notes",
  title = "Notes",
  description = "short notes you can type or paste",
  options = { title = "string?" },
  events = { added = { text = "string" } },

  create = function(self)
    self.state.notes = self.state.notes or { "water the plants\nthe fern on the stairs too\nand the basil" }
    self.state.at = self.state.at or 1
    self.cache.ticks = 0
    local timer
    timer = self:every(0.2, function(block)
      block.cache.ticks = block.cache.ticks + 1
      if block.cache.ticks == 3 then timer:stop() end
    end)
  end,

  draw = function(self, frame)
    if self.cache.view then
      frame:text_view(self.cache.view)
      local last = frame:row(frame.height)
      last:fill()
      last:hints{ { key = "esc", label = "back" }, { key = "j/k", label = "scroll" } }
      return
    end
    frame:print(1, 1, heading(self.options.title or "Notes"), "  ", dim(#self.state.notes .. " notes, "
      .. self.cache.ticks .. " ticks"))
    for n = 1, math.min(#self.state.notes, frame.height - 4) do
      local text = first_line(self.state.notes[n])
      frame:row(n + 2):print(1, 1, n == self.state.at and chosen(text) or text)
    end
    if self.cache.draft then
      frame:row(frame.height - 1):field(self.cache.draft)
    else
      frame:row(frame.height - 1):print(1, 1, dim(self.cache.status or ""))
    end
    frame:row(frame.height):hints{ { key = "a", label = "add" }, { key = "enter", label = "read" },
      { key = "y", label = "copy" }, { key = "s", label = "save" }, { key = "t", label = "ask" },
      { key = "q", label = "quit" } }
  end,

  key = function(self, ev)
    if self.cache.draft then
      typing(self, ev)
    elseif self.cache.view then
      if ev.key == "esc" or ev.key == "q" then
        self.cache.view = nil
      else
        self.cache.view:key(ev)
      end
    else
      listing(self, ev)
    end
  end,

  on = {
    paste = function(self, ev)
      if self.cache.draft then self.cache.draft:insert(ev.text) else add(self, ev.text) end
    end,
  },

  methods = {
    add = { title = "Add", args = { text = "string" }, run = function(self, args) add(self, args.text) end },
    go = {
      title = "Go to a note",
      description = "selects a note by its number",
      args = { type = "object", properties = { n = { type = "integer", minimum = 1 } }, required = { "n" } },
      run = function(self, args)
        self.state.at = math.min(args.n, #self.state.notes)
        return { at = self.state.at, text = self.state.notes[self.state.at] }
      end,
    },
    ask = function(self)
      return { got = self:input{ title = "Answer" } or "" }
    end,
    count = function(self)
      return { notes = #self.state.notes, ticks = self.cache.ticks }
    end,
  },
}
