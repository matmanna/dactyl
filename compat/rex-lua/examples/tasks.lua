-- a task board over made-up data. try: dactyl-block run tasks.lua --options '{"count": 4000}'

local PROJECTS = { "lighthouse", "orchard", "tidepool", "paper kite", "night train", "greenhouse" }
local VERBS = { "sketch", "wire up", "measure", "rewrite", "test", "label", "paint", "ship", "sort", "repair" }
local THINGS = { "the map view", "the intro screen", "the seed list", "the tide table", "the parts order",
  "the sign up form", "the night mode", "the search box", "the water timer", "the export button" }

-- each order ends on the id, so equal tasks keep one place
local SORTS = {
  { name = "due", less = function(a, b) if a.due ~= b.due then return a.due < b.due end return a.id < b.id end },
  { name = "priority", less = function(a, b)
    if a.priority ~= b.priority then return a.priority < b.priority end
    return a.id < b.id
  end },
  { name = "title", less = function(a, b) if a.title ~= b.title then return a.title < b.title end return a.id < b.id end },
  { name = "progress", less = function(a, b)
    if a.progress ~= b.progress then return a.progress > b.progress end
    return a.id < b.id
  end },
}

local function make_tasks(count)
  local tasks = {}
  for id = 1, count do
    -- plain arithmetic in place of math.random, so every run and lua version makes the same board
    local n = (id * 7919 + 13) % 10007
    local title = VERBS[n % #VERBS + 1] .. " " .. THINGS[math.floor(n / 10) % #THINGS + 1] .. " #" .. id
    local project = PROJECTS[math.floor(n / 100) % #PROJECTS + 1]
    tasks[id] = { id = id, title = title, project = project, priority = n % 3 + 1, due = n % 60,
      progress = n % 101, search = title .. " " .. project }
  end
  return tasks
end

-- the rows on screen depend only on the sort, the filter and the grouping, so they are kept until one changes
local function rows(self)
  local sort, filter, grouped = SORTS[self.state.sort], (self.state.filter or ""):lower(), self.state.grouped
  local key = sort.name .. "\0" .. filter .. "\0" .. tostring(grouped)
  if self.shown and self.shown.key == key then return self.shown end

  local order = self.orders[sort.name]
  if not order then
    order = {}
    for i, task in ipairs(self.tasks) do order[i] = task end
    table.sort(order, sort.less)
    self.orders[sort.name] = order
  end

  local found = {}
  for _, task in ipairs(order) do
    if filter == "" or task.search:find(filter, 1, true) then found[#found + 1] = task end
  end

  -- a grouped board has a heading row, a string, above each project's tasks
  local list = found
  if grouped then
    local groups = {}
    for _, task in ipairs(found) do
      local group = groups[task.project]
      if not group then group = {}; groups[task.project] = group end
      group[#group + 1] = task
    end
    list = {}
    for _, project in ipairs(PROJECTS) do
      local group = groups[project]
      if group then
        list[#list + 1] = project .. " (" .. #group .. ")"
        for _, task in ipairs(group) do list[#list + 1] = task end
      end
    end
  end

  local at = {}
  for i, row in ipairs(list) do
    if type(row) == "table" then at[row.id] = i end
  end
  self.shown = { key = key, list = list, at = at, count = #found }
  return self.shown
end

-- the selected row: the selected task while it is listed, else the first task
local function selected(self)
  local shown = rows(self)
  local i = shown.at[self.state.selected]
  if i then return i end
  for n, row in ipairs(shown.list) do
    if type(row) == "table" then return n end
  end
  return 0
end

local function move(self, by)
  local list = rows(self).list
  local i, step = selected(self), by > 0 and 1 or -1
  local left = math.abs(by)
  local n = i + step
  while left > 0 and n >= 1 and n <= #list do
    if type(list[n]) == "table" then i, left = n, left - 1 end
    n = n + step
  end
  if list[i] then self.state.selected = list[i].id end
end

local function toggle(self)
  local task = rows(self).list[selected(self)]
  if not task then return end
  local key = tostring(task.id)
  self.state.done[key] = not self.state.done[key] or nil
  self.state.selected = task.id
end

-- what a sync with a server might do: a few tasks move forward
local function update(self)
  self.updates = self.updates + 1
  for i = 1, math.min(25, #self.tasks) do
    local task = self.tasks[(self.updates * 31 + i * 157) % #self.tasks + 1]
    task.progress = (task.progress + 7) % 101
  end
  self.orders.progress = nil
  if self.shown and SORTS[self.state.sort].name == "progress" then self.shown = nil end
end

local function line(self, row)
  if type(row) == "string" then return { text = row, style = "accent" } end
  local done = self.state.done[tostring(row.id)]
  local wide = math.max(16, (self.width or 80) - 38)
  local text = string.format("[%s] %-" .. math.min(wide, 60) .. "s %-11s p%d %3dd %3d%%",
    done and "x" or " ", row.title, row.project, row.priority, row.due, row.progress)
  return { text = text, style = done and "dim" or nil }
end

rex.block_type{
  name = "dactyl.tasks",
  title = "Tasks",
  description = "a task board over made-up projects",

  -- options: count (tasks), every (seconds between background updates, 0 for none),
  -- all_rows (build every row on each draw, to compare with the row function)
  init = function(self, options)
    self.tasks = make_tasks(tonumber(options.count) or 40)
    self.orders, self.updates = {}, 0
    self.state.done = self.state.done or {}
    self.state.sort = SORTS[self.state.sort] and self.state.sort or 1
    local every = tonumber(options.every) or 3
    if every > 0 then rex.every(every, function() update(self) end) end
  end,

  draw = function(self)
    local shown = rows(self)
    local at = selected(self)
    local sorted = "sorted by " .. SORTS[self.state.sort].name .. (self.state.grouped and ", grouped by project" or "")
    local second = rex.tui.text(sorted, { style = "dim" })
    if self.filtering or self.state.filter then
      second = rex.tui.input{ label = "filter: ", value = (self.state.filter or "") .. (self.filtering and "" or "  (esc clears)") }
    end

    local function row(i) return line(self, shown.list[i]) end
    local list
    if self.options.all_rows then
      local items = {}
      for i = 1, #shown.list do items[i] = row(i) end
      list = rex.tui.list{ items = items, selected = at }
    else
      -- dactyl's virtual list: row is called only for the rows in view
      list = rex.tui.list{ count = #shown.list, row = row, selected = at }
    end

    return {
      rex.tui.text(shown.count .. " of " .. #self.tasks .. " tasks", { style = "bold" }),
      second,
      list,
      rex.tui.text(self.updates == 0 and "" or "updated " .. self.updates .. " times", { style = "dim" }),
      rex.tui.hints{
        { key = "space", label = "done" }, { key = "/", label = "filter" }, { key = "s", label = "sort" },
        { key = "p", label = "projects" }, { key = "q", label = "quit" },
      },
    }
  end,

  on_key = function(self, key)
    if not self.filtering then return false end
    local filter = self.state.filter or ""
    if key == "enter" then
      self.filtering = false
    elseif key == "esc" then
      self.filtering, self.state.filter = false, nil
    elseif key == "backspace" then
      self.state.filter = filter:gsub("[^\128-\191][\128-\191]*$", "")
    elseif key == "space" then
      self.state.filter = filter .. " "
    elseif #key == 1 or key:byte(1) >= 128 then
      self.state.filter = filter .. key
    else
      return false
    end
    return true
  end,

  keys = {
    up = "up", k = "up", down = "down", j = "down", pageup = "page_up", pagedown = "page_down",
    home = "first", ["end"] = "last", space = "toggle", x = "toggle", ["/"] = "start_filter",
    esc = "clear_filter", s = "next_sort", p = "group", u = "refresh", q = "quit",
  },

  methods = {
    up = function(self) move(self, -1) end,
    down = function(self) move(self, 1) end,
    page_up = function(self) move(self, -10) end,
    page_down = function(self) move(self, 10) end,
    first = function(self) move(self, -#rows(self).list) end,
    last = function(self) move(self, #rows(self).list) end,
    toggle = toggle,
    start_filter = function(self) self.filtering = true end,
    clear_filter = function(self) self.state.filter = nil end,
    next_sort = function(self) self.state.sort = self.state.sort % #SORTS + 1 end,
    group = function(self) self.state.grouped = not self.state.grouped or nil end,
    refresh = update,
    current = function(self)
      local row = rows(self).list[selected(self)]
      return { id = row and row.id, title = row and row.title, count = rows(self).count }
    end,
    quit = function(self) self:close() end,
  },
}
