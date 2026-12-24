local function join(dir, name)
  return (dir == "/" and "" or dir) .. "/" .. name
end

local function refresh(self)
  local entries, err = rex.fs.list(self.state.dir)
  self.error = err
  self.entries = {}
  local folders, files = {}, {}
  local want = (self.state.filter or ""):lower()
  for _, e in ipairs(entries or {}) do
    local hidden = e.name:sub(1, 1) == "." and not self.state.hidden
    if not hidden and e.name:lower():find(want, 1, true) then
      table.insert(e.is_dir and folders or files, e)
    end
  end
  for _, group in ipairs{ folders, files } do
    for _, e in ipairs(group) do self.entries[#self.entries + 1] = e end
  end
  self.index = 1
  for i, e in ipairs(self.entries) do
    if e.name == self.state.selected then self.index = i end
  end
end

local function select_at(self, i)
  local n = #self.entries
  self.index = math.max(1, math.min(i, n))
  self.state.selected = self.entries[self.index] and self.entries[self.index].name
end

local function go(self, dir, selected)
  self.state.dir, self.state.selected, self.state.filter = dir, selected, nil
  self.filtering = false
  refresh(self)
  select_at(self, self.index)
end

local function parent(self)
  local up, name = self.state.dir:match("^(.*)/([^/]+)$")
  if up then go(self, up == "" and "/" or up, name) end
end

local function open(self)
  local e = self.entries[self.index]
  if not e then return end
  local path = join(self.state.dir, e.name)
  if e.is_dir then return go(self, path) end
  self:emit("picked", { path = path })
  self.message = path
end

local function resolve(base, path)
  path = path:gsub("^~", os.getenv("HOME") or "~")
  if path:sub(1, 1) ~= "/" then path = join(base, path) end
  path = path:gsub("(.)/+$", "%1")
  return path
end

rex.block_type{
  name = "dactyl.files",
  title = "Files",
  description = "browse folders with the keyboard",

  init = function(self, options)
    local here = os.getenv("PWD") or "/"
    self.entries, self.index = {}, 1
    self.state.dir = resolve(here, self.state.dir or options.working_dir or here)
    refresh(self)
    select_at(self, self.index)
  end,

  draw = function(self)
    local items = {}
    for i, e in ipairs(self.entries) do
      items[i] = { text = e.name .. (e.is_dir and "/" or ""), style = e.is_dir and "accent" or nil }
    end
    local view = { rex.tui.text(self.state.dir, { style = "bold" }) }
    if self.filtering or self.state.filter then
      view[#view + 1] = rex.tui.input{ label = "filter: ", value = self.state.filter or "" }
    end
    view[#view + 1] = rex.tui.list{ items = items, selected = self.index }
    view[#view + 1] = rex.tui.text(self.error or self.message or (#items == 0 and "nothing here" or ""), { style = "dim" })
    view[#view + 1] = rex.tui.hints{
      { key = "enter", label = "open" }, { key = "h", label = "up" }, { key = "/", label = "filter" },
      { key = ".", label = "hidden" }, { key = "q", label = "quit" },
    }
    return view
  end,

  on_key = function(self, key)
    self.message = nil
    if not self.filtering then return false end
    local filter = self.state.filter or ""
    if key == "enter" then
      self.filtering = false
    elseif key == "esc" then
      self.filtering, self.state.filter = false, nil
    elseif key == "backspace" then
      filter = filter:gsub("[^\128-\191][\128-\191]*$", "")
      self.state.filter = filter
    elseif key == "space" then
      self.state.filter = filter .. " "
    elseif #key == 1 or key:byte(1) >= 128 then
      self.state.filter = filter .. key
    else
      return false
    end
    refresh(self)
    select_at(self, self.index)
    return true
  end,

  keys = {
    up = "up", k = "up", down = "down", j = "down", pageup = "page_up", pagedown = "page_down",
    home = "first", g = "first", ["end"] = "last", G = "last",
    enter = "open", right = "open", l = "open", left = "parent", h = "parent", backspace = "parent",
    ["/"] = "start_filter", ["."] = "toggle_hidden", r = "reload", esc = "clear_filter", q = "quit",
  },

  methods = {
    up = function(self) select_at(self, self.index - 1) end,
    down = function(self) select_at(self, self.index + 1) end,
    page_up = function(self) select_at(self, self.index - 10) end,
    page_down = function(self) select_at(self, self.index + 10) end,
    first = function(self) select_at(self, 1) end,
    last = function(self) select_at(self, #self.entries) end,
    open = open,
    parent = parent,
    reload = function(self)
      refresh(self)
      select_at(self, self.index)
    end,
    start_filter = function(self) self.filtering = true end,
    clear_filter = function(self)
      self.state.filter = nil
      refresh(self)
    end,
    toggle_hidden = function(self)
      self.state.hidden = not self.state.hidden
      refresh(self)
      select_at(self, self.index)
    end,
    go_to = function(self, args)
      if type(args.path) ~= "string" then return nil, "go_to takes a path" end
      local path = resolve(self.state.dir, args.path)
      local found = rex.fs.stat(path, { follow = true })
      if not found or found.type ~= "dir" then return nil, "not a folder: " .. path end
      go(self, path)
      return { dir = self.state.dir }
    end,
    filter = function(self, args)
      self.state.filter = args.text and args.text ~= "" and tostring(args.text) or nil
      refresh(self)
      select_at(self, 1)
      return { count = #self.entries }
    end,
    current = function(self)
      local e = self.entries[self.index]
      return { dir = self.state.dir, name = e and e.name, count = #self.entries }
    end,
    quit = function(self) self:close() end,
  },
}
