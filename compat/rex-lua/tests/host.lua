local function check(name, ok) print((ok and "ok   " or "FAIL ") .. name) end

local odd = { plain = "a b", ["q\"k"] = "tab\there \\ \"end\"\1", list = { -1, 2.5, 0 }, [7] = true }
local text = rex.json.encode(odd)
check("json escapes and mixed keys", text == [[{"7":true,"list":[-1,2.5,0],"plain":"a b","q\"k":"tab\there \\ \"end\"\u0001"}]])
local back = rex.json.decode(' { "a" : [ 1 , "x\\ny" ] , "b" : "" } ')
check("json decode with spaces", back.a[1] == 1 and back.a[2] == "x\ny" and back.b == "")

local address = rex.call("terminal.run", { argv = { "sleep", "600" }, no_parent = true }).address
local n, seen = 300, {}
rex.on("dactyl.labels", function(_, ev)
  seen[#seen + 1] = tonumber(ev.labels.n)
  if #seen < n then return end
  local ordered = true
  for i = 1, n do ordered = ordered and seen[i] == i end
  check("a burst of events arrives whole and in order", ordered)
  rex.call("block.close", { block_id = address })
  rex.stop(0)
end)
for i = 1, n do rex.call("terminal.label", { terminal = address, labels = { n = tostring(i) } }) end
rex.after(20, function() check("a burst of events arrives, got " .. #seen, false) rex.stop(1) end)
