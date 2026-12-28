-- one table for all blocks, a worker that runs while there is one, and blocks that change each other
local shared = { score = 0, note = "none", ticks = 0 }
local users, working = {}, false

local function worker()
  if working then return end
  working = true
  local log = assert(io.open("workers.txt", "a"))
  log:write("started\n")
  log:close()
  local handle = assert(rex.exec.start({ "sh", "-c", "while read n; do echo $n; done; echo over >> workers.txt" }, {
    stdin = true, timeout = math.huge, stdout = function(data) shared.ticks = tonumber(data:match("%d+")) end,
  }))
  local n = 0
  while next(users) do
    n = n + 1
    handle:write(n .. "\n")
    rex.sleep(0.1)
  end
  handle:close_stdin()
  handle:wait(2)
  working = false
end

local function side(name)
  local Side = rex.block_type{ name = "test.team." .. name }
  function Side:create()
    self.state.taps = self.state.taps or 0
    users[self.id] = self
    rex.after(0, worker)
  end
  function Side:close()
    users[self.id] = nil
    shared.note = name .. " left"
  end
  function Side:draw(frame)
    local open = 0
    for _ in pairs(users) do open = open + 1 end
    frame:print(1, 1, name, " taps ", self.state.taps, " open ", open)
    frame:print(1, 2, "score ", shared.score, " note ", shared.note)
    frame:print(1, 3, "worker ", shared.ticks > 3 and "runs" or "starts", " mark ", self.mark or "none")
  end
  Side.methods.add = function(_, args)
    shared.score = shared.score + (args.by or 1)
    return shared.score
  end
  Side.methods.stats = function(self)
    return { score = shared.score, taps = self.state.taps, id = self.id,
      cwd = rex.exec({ "pwd" }).stdout:match("[^\n]*") }
  end
  Side.methods.ask = function(_, args)
    local reply = assert(rex.call("block.method", { block_id = args.id, method = "add", args = { by = 10 } }))
    return { got = reply }
  end
  Side.keys.space = function(self) self.state.taps = self.state.taps + 1 end
  Side.keys.m = function(self)
    for id, other in pairs(users) do
      if id ~= self.id then
        other.mark = "from " .. name
        other:redraw()
      end
    end
  end
  Side.keys.s = function()
    shared.note = "sleeping"
    rex.sleep(3)
    shared.note = "awake"
  end
  Side.keys.w = function()
    local co = coroutine.wrap(function()
      rex.sleep(0.2)
      coroutine.yield("one")
      rex.exec({ "sleep", "0.2" })
      return "two"
    end)
    local ok, first = pcall(co)
    shared.note = tostring(ok) .. " " .. first .. " " .. co()
  end
  Side.methods.hold = function()
    rex.exec.start({ "sleep", "271" })
    return rex.lock("held") ~= nil
  end
  Side.keys.e = function() error("a mistake of " .. name) end
  Side.keys.b = function() while true do end end
  Side.keys.o = function()
    rex.exec.start({ "echo", "x" }, { stdout = function() error("a mistake of the plugin") end })
  end
end

side("left")
side("right")
