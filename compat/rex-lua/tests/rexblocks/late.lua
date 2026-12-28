local Late = rex.block_type{ name = "test.late.view" }

function Late.keys:g()
  self.asked = true
  rex.exec.start({ "sh", "-c", "sleep 0.2; echo arrived" }, { stdout = function(text) self.got = text:gsub("%s+$", "") end })
end

-- the output comes while this draw is under way, after it has read what it shows
function Late:draw(frame)
  local shown = self.got or "nothing"
  local busy = rex.time.monotonic() + (self.asked and not self.got and 0.5 or 0)
  while rex.time.monotonic() < busy do end
  frame:print(1, 1, "got ", shown)
end
