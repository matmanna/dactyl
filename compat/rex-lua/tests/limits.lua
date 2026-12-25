-- smoke.sh runs these with limits of 1 s for an action and 0.5 s for a key
local function spin()
  while true do end
end

rex.action{ name = "busy", title = "Busy", run = spin }
rex.action{ name = "sleeps", title = "Sleeps", run = function() rex.sleep(30) end }
rex.action{ name = "runs", title = "Runs", run = function() rex.exec({ "sleep", "30" }) end }
rex.action{ name = "quick", title = "Quick", run = function()
  local left = rex.time_left()
  rex.sleep(0.6)
  return left > 0.5 and left <= 1 and rex.time_left() < left and "in time" or "wrong time left"
end }

rex.action{ name = "feeds", title = "Feeds", run = function()
  rex.exec({ "sleep", "30" }, { stdin = string.rep("x", 1000000) })
end }
rex.action{ name = "lists", title = "Lists", args = { items = "array" }, run = function(_, args)
  return "got " .. #args.items
end }

rex.bind("ctrl+b", spin)
rex.bind("ctrl+s", function() rex.sleep(30) end)
rex.bind("ctrl+q", "quick")

rex.log("info", "while the file loads")
rex.action{ name = "logs", title = "Logs", run = function() rex.log("warn", "from the action") end }
rex.bind("ctrl+l", function() rex.log("from the key") end)
