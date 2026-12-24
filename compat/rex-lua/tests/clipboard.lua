-- clipboard text reaches only a script that names the event
local ask = rex.args.ask == "yes"
local bells, clips, texts = 0, 0, {}
rex.on("block_event", function(_, ev)
  if ev.name == "bell" then bells = bells + 1 end
  if ev.name == "clipboard_written" then clips = clips + 1 end
end)
rex.on("terminal.bell", function() end)
if ask then rex.on("terminal.clipboard_written", function(_, ev) texts[#texts + 1] = ev.payload.text end) end
rex.after(0.1, function()
  rex.session.new_window{ layout = rex.layout.block{ flavor = "com.superlogical.terminal.shell",
    options = { command = { "sh", "-c", "sleep 0.3; printf '\\033]52;c;aGVsbG8=\\007\\a'; sleep 1" } } } }
end)
rex.after(2.5, function()
  local got = table.concat(texts, ",")
  local ok = bells == 1 and (ask and got == "hello" and clips == 1 or not ask and got == "" and clips == 0)
  print((ok and "ok   " or "FAIL ") .. (ask and "clipboard text when asked for" or "no clipboard text by default")
    .. (ok and "" or " -> bells " .. bells .. " clips " .. clips .. " text " .. got))
  rex.stop(0)
end)
