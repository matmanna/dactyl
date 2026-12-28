local interval = rex.settings.interval
local users, stats = {}, { samples = 0, lines = 0, exit = "running" }
local running = false

local function worker()
  if running then return end
  running = true
  local handle = assert(rex.exec.start({ "sh", "-c", "while read n; do echo got $n; done" }, {
    stdin = true, timeout = math.huge, stderr = false,
    stdout = function(chunk) for _ in chunk:gmatch("\n") do stats.lines = stats.lines + 1 end end,
  }))
  while next(users) do
    handle:write("one\n")
    stats.samples = stats.samples + 1
    rex.sleep(interval)
  end
  handle:close_stdin()
  local ended = handle:wait(5)
  stats.exit = ended and "ended" or "stuck"
  running = false
end

local function meter(name, title, draw)
  local Meter = rex.block_type{ name = name, title = title, draw = draw }
  function Meter:create()
    self.since = rex.time.monotonic()
    self.taps = 0
    users[self.id] = self
    rex.after(0, worker)
    self:every(0.1, function(block) block.ticks = (block.ticks or 0) + 1 end)
  end
  function Meter:close() users[self.id] = nil end
  Meter.keys.space = function(self) self.taps = self.taps + 1 end
  Meter.keys.backspace = function(self) self.taps = 0 end
  Meter.keys.x = function(self) users[self.id] = nil end
  Meter.methods.stats = function(self) return { samples = stats.samples, lines = stats.lines, exit = stats.exit, ticks = self.ticks } end
  -- plugin timers form one queue, so this one waits for the worker
  Meter.keys.p = function() rex.after(0, function() stats.queued = stats.exit end) end
  return Meter
end

local function screen(self, frame)
  frame:print(1, 1, rex.settings.label, " ", os.getenv("METER_NAME") or "no env")
  frame:print(1, 2, "samples ", stats.samples > 3 and "many" or "few", ", lines ", stats.lines > 3 and "many" or "few")
  frame:print(1, 3, "taps ", self.taps, ", worker ", stats.exit, ", queued ", stats.queued or "none")
  frame:print(1, 4, "up ", rex.time.monotonic() - self.since >= 0 and "yes" or "no")
end

meter("test.meters.cpu", "CPU", screen)
meter("test.meters.memory", "Memory", screen)
meter("test.meters.disk", "Disk", screen)
