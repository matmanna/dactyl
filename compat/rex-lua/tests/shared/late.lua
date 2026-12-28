local slow = false
local Late = rex.block_type{ name = "test.late.view" }

-- the output is for this block, and comes while the other one draws
Late.keys.g = function(self)
  slow = true
  rex.exec.start({ "sh", "-c", "sleep 0.2; echo arrived" }, { stdout = function(text)
    self.got = text:gsub("%s+$", "")
    slow = false
  end })
end
Late.keys.x = function(self) self.busy = true end

function Late:draw(frame)
  local shown = self.got or "nothing"
  local ends = os.clock() + (slow and self.busy and 0.6 or 0)
  while os.clock() < ends do end
  frame:print(1, 1, "got ", shown, self.busy and " busy" or "")
end
