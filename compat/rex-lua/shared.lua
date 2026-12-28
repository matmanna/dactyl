-- one lua state for all blocks of a plugin. each block's callbacks run in order in a coroutine of their own, those of the
-- plugin's timers and rex.on in another, and a call that waits lets the others go on
--
-- a line to the host is a request as rex.lua sends it, with its number in rq. ">3 {...}" is for the pane of block 3, "+3"
-- says that a callback of that block begins ("+0" one of the plugin's own), "!3" that one goes on and "." that none runs. an answer has the request's rq, and
-- later = true in place of one says that it comes when what was asked for is over
local real_yield, real_resume, create, status = coroutine.yield, coroutine.resume, coroutine.create, coroutine.status
local isyieldable, getinfo = coroutine.isyieldable, debug.getinfo
local remove = table.remove
local WAIT = {}

return function(k)
  local encode, decode, input, output, live = k.encode, k.decode, k.input, k.output, k.live
  -- lines that came while an answer was read for
  local inbox, first, last = {}, 1, 0
  local number = 0
  -- rq -> the fiber that waits for it, or true while a caller that cannot be paused does
  local waits, answers = {}, {}
  local blocks, listening, started, running = {}, {}, false, nil
  local fibers = setmetatable({}, { __mode = "k" })
  local stale, refreshing = false, false
  local dispatch, settle

  local function write(...)
    output:write(...)
    output:write("\n")
    output:flush()
  end

  local function encoded(msg)
    local text, err = encode(msg)
    if not text then error(err, 0) end
    return text
  end

  local function to_pane(n, msg) write(">", n, " ", encoded(msg)) end

  local function next_number()
    number = number + 1
    return number
  end

  local function read()
    local line = input:read("*l")
    if not line then os.exit(130) end
    return assert(decode(line))
  end

  local function keep(m)
    last = last + 1
    inbox[last] = m
  end

  local function take()
    if first <= last then
      local m = inbox[first]
      inbox[first], first = nil, first + 1
      return m
    end
    write(".")
    return read()
  end

  local function open_blocks()
    local out = {}
    for _, b in pairs(blocks) do out[#out + 1] = b end
    return out
  end

  -- ---- waiting

  -- lua 5.1 cannot say whether a c function, a metamethod or an iterator is in the way of a yield
  local function can_yield()
    if not running then return false end
    if isyieldable then return isyieldable() end
    local level = 2
    while true do
      local at, above = getinfo(level, "Sn"), getinfo(level + 1, "S")
      if not at then return true end
      if at.what == "C" or at.name == "(for generator)" then return false end
      if above and above.what ~= "tail" and at.what ~= "tail" and at.namewhat == "" then return false end
      level = level + 1
    end
  end

  -- waits where it was called. what else happens goes on, and a wait that began meanwhile in the same way ends first
  local function nested(rq)
    local before, was = k.save(), running
    waits[rq], running = true, nil
    while answers[rq] == nil do
      dispatch(take())
      settle()
    end
    local reply = answers[rq]
    answers[rq], waits[rq], running = nil, nil, was
    k.enter(before)
    return reply
  end

  local function await(rq)
    while not started do
      local m = read()
      if m.rq == rq then return m end
      keep(m)
    end
    if can_yield() then return real_yield(WAIT, rq) end
    return nested(rq)
  end

  -- a coroutine the plugin made passes on that its code waits
  local function relay(co, ok, mark, ...)
    if ok and mark == WAIT then return relay(co, real_resume(co, await((...)))) end
    return ok, mark, ...
  end
  local function resumed(co, ...) return relay(co, real_resume(co, ...)) end
  local function raised(ok, ...)
    if not ok then error((...), 0) end
    return ...
  end
  coroutine.resume = resumed
  function coroutine.wrap(fn)
    local co = create(fn)
    return function(...) return raised(resumed(co, ...)) end
  end
  function coroutine.yield(...)
    local co = coroutine.running()
    if not co or fibers[co] then error("attempt to yield from outside a coroutine", 2) end
    return real_yield(...)
  end

  -- lua 5.1 cannot wait inside pcall
  local guarded = pcall
  if not isyieldable then
    function guarded(fn, ...)
      local co = create(fn)
      fibers[co] = true
      return resumed(co, ...)
    end
  end

  -- a request to the host, for block n or for the plugin
  local function ask(n, op, msg)
    msg = msg or {}
    local rq = next_number()
    -- a command that a block's own callback starts ends with the block
    msg.op, msg.rq, msg.block, msg.own = op, rq, n, live.holder() and true or nil
    write(encoded(msg))
    while true do
      local m = read()
      if m.rq == rq then
        if m.later then return await(rq) end
        return m
      end
      keep(m)
    end
  end

  k.connect(function(op, msg)
    local n = live.here and live.here.number
    if op == "block_log" and blocks[n] then
      msg.op = op
      to_pane(n, msg)
      return { ok = true }
    end
    return ask(n, op, msg)
  end)

  -- ---- fibers

  local function blame(why)
    write(encoded{ op = "block_log", text = why })
    for _, b in ipairs(open_blocks()) do
      if b.drive.blame then b.drive.blame(why) end
    end
    stale = true
  end

  local function idle(b) return b.readers[1] ~= nil end

  -- runs a fiber until it waits or ends
  local function step(f, ...)
    local before, was = k.save(), running
    k.enter(f.place)
    running = f
    write(f.going and "!" or "+", not f.plugin and f.number or 0)
    f.going = true
    local ok, mark, rq = real_resume(f.co, ...)
    f.place, running = k.save(), was
    k.enter(before)
    if f.plugin then stale = true end
    if status(f.co) == "dead" then
      if not ok then blame(tostring(mark)) end
      if f.after then f.after() end
    elseif mark == WAIT then
      waits[rq], f.rq = f, rq
      local b = f.main
      if b and not idle(b) and not b.fiber_draws then b.wanted = true end
    end
  end

  local function fiber(place, fn, fields)
    local f = fields or {}
    f.co, f.place = create(fn), { current = place.current, here = place.here, drawing = false }
    fibers[f.co] = true
    return f
  end

  local function answer(rq, m)
    local f = waits[rq]
    if f == true then
      answers[rq] = m
    elseif f then
      waits[rq], f.rq = nil, nil
      step(f, m)
    end
  end

  -- which block the running code belongs to. a block that has closed gives its place to one that is open
  function live.mark() return k.save() end
  function live.holder() return running and not running.plugin and running.number or nil end
  local function open_place(place)
    local n = place and place.here and place.here.number
    if n and blocks[n] then return place end
    local _, b = next(blocks)
    return b and b.place or { current = {} }
  end

  -- ---- the plugin's own callbacks, one at a time

  local queue, busy = {}, false
  local function plugin_call(place, fn, a, b) queue[#queue + 1] = { place = place, fn = fn, a = a, b = b } end

  local function run_queue()
    while queue[1] and not busy do
      busy = true
      local call = remove(queue, 1)
      step(fiber(open_place(call.place), function()
        local ok, err = guarded(call.fn, call.a, call.b)
        if not ok then blame(tostring(err)) end
      end, { plugin = true, after = function() busy = false end }))
    end
  end

  -- what a command wrote is given to its function in order, also while the callback that started it waits
  function live.callback(fn)
    local place, parts, held = k.save(), {}, false
    local function next_part()
      while parts[1] and not held do
        held = true
        local data = remove(parts, 1)
        local at = open_place(place)
        step(fiber(at, function()
          local ok, err = guarded(fn, data)
          if not ok then blame(tostring(err)) end
        end, { plugin = true, number = at.here and at.here.number, after = function() held = false end }))
      end
    end
    return function(data)
      parts[#parts + 1] = data
      next_part()
    end
  end

  -- ---- blocks

  local IN_PROMPT = { input = true, size = true, ["end"] = true }
  local function mail_for(b, asking)
    for i, m in ipairs(b.mail) do
      if not asking or IN_PROMPT[m.kind] then
        remove(b.mail, i)
        if m.timer then m.timer._queued = nil end
        return m
      end
    end
  end

  -- a message for a block waits until its last callback is over. of two that ask, the prompt opened last is first
  local function deliver(b, m)
    b.mail[#b.mail + 1] = m
    if next(blocks, (next(blocks))) then stale = true end
    for i = #b.readers, 1, -1 do
      local found = mail_for(b, b.readers[i].asking)
      if found then
        local rq = remove(b.readers, i).rq
        if type(waits[rq]) == "table" then waits[rq].going = false end
        return answer(rq, { ok = true, v = found })
      end
    end
  end

  local function next_message(b, msg)
    if msg.state ~= nil or msg.changed or msg.removed then
      to_pane(b.number, { op = "block_state", state = msg.state, changed = msg.changed, removed = msg.removed })
    end
    local found = mail_for(b, msg.input)
    if found then return { ok = true, v = found } end
    local how = msg.input and "input" or "all"
    if b.asked ~= how then
      b.asked = how
      to_pane(b.number, { op = "block_next", input = msg.input })
    end
    local rq = next_number()
    b.readers[#b.readers + 1] = { rq = rq, asking = msg.input }
    return await(rq)
  end

  local function draw(b, msg)
    if msg.tree ~= nil then
      local text = encoded{ msg.tree, msg.problem or false }
      if text == b.shown and not b.partial then msg.tree = nil else b.shown = text end
    end
    if msg.tree == nil and msg.state == nil and not msg.changed and not msg.removed then return { ok = true } end
    msg.op, msg.rq = "block_draw", msg.tree ~= nil and next_number() or nil
    to_pane(b.number, msg)
    if not msg.rq then return { ok = true } end
    local main = running == b.fiber
    b.fiber_draws = main or b.fiber_draws
    local reply = await(msg.rq)
    if main then b.fiber_draws = false end
    b.partial = type(reply.v) == "table" and reply.v.want ~= nil
    return reply
  end

  local function start(b, msg)
    local names = {}
    b.events = {}
    for _, event in ipairs(msg.events or {}) do b.events[event], names[#names + 1] = true, event end
    msg.op, msg.events, msg.redraw, msg.files = "block_start", nil, nil, nil
    to_pane(b.number, msg)
    if names[1] then write(encoded{ op = "listen", block = b.number, events = names }) end
    return { ok = true }
  end

  -- sent to the pane, with nothing to wait for
  local ONE_WAY = { block_title = true, block_copy = true, block_reply = true, block_prompt = true, block_log = true }
  local OWN = { block_next = next_message, block_draw = draw, block_start = start }

  local function forget(n)
    blocks[n] = nil
    for _, t in pairs(k.timers) do
      if t._own == n then t:cancel() end
    end
    live.unlock(n)
  end

  -- ends the coroutine that calls it
  local function close(b, op, msg)
    if blocks[b.number] then
      forget(b.number)
      msg.op, msg.block = op, b.number
      write(encoded(msg))
    end
    real_yield()
  end

  local function open_block(opened)
    local n = opened.number
    opened.here = opened.here or {}
    opened.here.number = n
    local place = { here = opened.here,
      current = { session_id = opened.session_id, block_id = opened.block_id, client_id = opened.client_id } }
    local b = { number = n, place = place, mail = {}, readers = {} }
    blocks[n] = b
    b.drive = {
      number = n, id = opened.block_id, pcall = guarded,
      request = function(op, msg)
        msg = msg or {}
        if OWN[op] then return OWN[op](b, msg) end
        if not ONE_WAY[op] then return ask(n, op, msg) end
        msg.op = op
        to_pane(n, msg)
        return { ok = true }
      end,
      finish = function(code) close(b, "closed", { code = code }) end,
      fail = function(text) close(b, "refused", { text = text }) end,
      redraw = function() b.wanted = true end,
      plugin_call = function(fn, a, e) plugin_call(place, fn, a, e) end,
    }
    b.fiber = fiber(place, function()
      local ok, err = guarded(k.run, opened, listening, b.drive)
      if not ok then b.drive.fail(tostring(err)) end
    end, { number = n, main = b })
    step(b.fiber)
  end

  local function redraw(b, size)
    if not b.drive.draw then return end
    if b.drawing then
      b.again, b.size = true, size or b.size
      return
    end
    b.drawing = true
    step(fiber(b.place, function() b.drive.draw(size) end, { number = b.number, after = function()
      b.drawing = false
      if b.again and blocks[b.number] then
        local late = b.size
        b.again, b.size = false, nil
        redraw(b, late)
      end
    end }))
  end

  local function leave(b)
    b.leaving = true
    step(fiber(b.place, b.drive.leave, { number = b.number }))
  end

  local function stop(b)
    if b.leaving then return end
    b.leaving = true
    if idle(b) or b.fiber_draws or not b.drive.leave then return deliver(b, { kind = "end" }) end
    -- its callback waits for something else, and is given up
    local f = b.fiber
    if f.rq then waits[f.rq], f.rq = nil, nil end
    leave(b)
  end

  function rex.stop()
    local b = blocks[live.here and live.here.number]
    if not b then error("rex.stop: no block is open", 2) end
    leave(b)
    if can_yield() then real_yield() end
  end

  -- ---- what the host says

  local function timer(t)
    if not t or not t._active or t._queued then return end
    t._queued = true
    if blocks[t._own] then return deliver(blocks[t._own], { kind = "timer", id = t._id, timer = t }) end
    if not t._every then
      t._active = false
      k.timers[t._id] = nil
    end
    plugin_call(t._place, function()
      t._queued = nil
      if t._every and not t._active then return end
      local at = open_place(t._place).current
      return t._fn{ session_id = at.session_id, block_id = at.block_id, origin = "timer" }
    end)
  end

  local function event(m)
    local heard = blocks[m.to[1]]
    for _, n in ipairs(m.to) do
      local b, names = blocks[n], {}
      for _, name in ipairs(m.names) do
        if b and b.events and b.events[name] then names[#names + 1] = name end
      end
      if names[1] then deliver(b, { kind = "event", names = names, ev = m.ev, ctx = m.ctx, core = true }) end
    end
    for _, name in ipairs(m.names) do
      for _, fn in ipairs(k.handlers[name] or {}) do plugin_call(heard and heard.place, fn, m.ctx, m.ev) end
    end
  end

  function dispatch(m)
    local b = blocks[m.to]
    if m.rq then
      answer(m.rq, m)
    elseif m.cb then
      local fn = k.callbacks[m.cb]
      if fn then fn(m.data) end
    elseif m.timer then
      timer(k.timers[m.timer])
    elseif m.names then
      event(m)
    elseif m.open then
      open_block(m.open)
    elseif m.refresh then
      stale, refreshing = false, false
      for _, open in ipairs(open_blocks()) do redraw(open) end
    elseif not b then
      return
    elseif m.mail then
      b.asked = nil
      deliver(b, m.mail)
    elseif m.size then
      b.shown = nil
      if not idle(b) then redraw(b, m.size) end
      deliver(b, { kind = "size", width = m.size.width, height = m.size.height })
    elseif m["end"] then
      stop(b)
    elseif m.forget then
      forget(m.to)
    end
  end

  -- what follows from the message that was handled: the plugin's next callbacks, and drawings
  function settle()
    run_queue()
    for _, b in ipairs(open_blocks()) do
      if b.wanted then
        b.wanted = false
        redraw(b)
      end
    end
    -- any callback may have changed what the other blocks show. the host says when, so that this has a rate
    if stale and not refreshing then
      refreshing = true
      write(encoded{ op = "refresh" })
    end
  end

  local declared, why = k.load()
  if not declared then
    write(encoded{ op = "load_failed", text = why })
    return read()
  end
  listening, declared.op, started = declared.listening, "loaded", true
  write(encoded(declared))
  while true do
    dispatch(take())
    settle()
  end
end
