local seen = {}
local function note(name) return function(ctx, ev)
  seen[#seen + 1] = name .. " " .. rex.json.encode({ block = ctx.block_id, origin = ctx.origin, type = ev.type, name = ev.name,
    exit_code = ev.exit_code, title = ev.title, pwd = ev.pwd, window_id = ev.window_id and "w" or nil, label = ev.label, reason = ev.reason,
    fg = ev.foreground and ev.foreground.name, revision = ev.revision and "n" or nil })
end end
for _, name in ipairs{ "block_created", "block_closed", "window_created", "window_closed", "window_label_changed",
  "terminal.child_exited", "com.superlogical.terminal.title_changed", "terminal.pwd_changed", "terminal.process_changed",
  "dactyl.finished" } do rex.on(name, note(name)) end
local views, blocks = 0, 0
rex.on("session_view_changed", function() views = views + 1 end)
rex.on("block_event", function() blocks = blocks + 1 end)
rex.on("terminal.title_changed", function(ctx, ev)
  local d = rex.session.describe_block{}
  error("handler failure on purpose")
end)
rex.after(0.1, function()
  local w = rex.session.new_window{ window_label = "ev", layout = rex.layout.block{ flavor = "com.superlogical.terminal.shell",
    options = { command = { "sh", "-c", "printf '\\033]0;hello title\\007'; cd /usr; sleep 0.5; exec sleep 0.7" } } } }
  rex.session.set_window_label{ window_id = w.window_id, label = "ev2" }
end)
rex.after(3, function()
  local all = table.concat(seen, "\n")
  -- each word has to be in the same event
  local function check(name, ...)
    for _, line in ipairs(seen) do
      local ok = line:sub(1, #name + 1) == name .. " "
      for _, word in ipairs{ ... } do ok = ok and line:find(word, 1, true) ~= nil end
      if ok then return print("ok   " .. name) end
    end
    print("FAIL " .. name .. " -> " .. (all:gsub("\n", " | ")))
  end
  check("block_created", '"label":"shell"')
  check("block_closed", '"reason":"exit"')
  check("window_created", '"window_id":"w"')
  check("window_closed", '"window_id":"w"')
  check("window_label_changed", '"label":"ev2"')
  check("terminal.child_exited", '"exit_code":0')
  check("com.superlogical.terminal.title_changed", '"title":"hello title"')
  check("terminal.pwd_changed", '/usr"')
  check("terminal.process_changed", '"fg":"sleep"')
  check("dactyl.finished", '"exit_code":0')
  print((views > 0 and "ok   " or "FAIL ") .. "session_view_changed")
  print((blocks > 0 and "ok   " or "FAIL ") .. "block_event")
  rex.stop(0)
end)
