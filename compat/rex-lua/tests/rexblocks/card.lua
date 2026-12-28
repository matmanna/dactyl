if not (rex.block_type and rex.tui) then return {} end
local Card = rex.block_type{ name = "test.ask-card.card", title = "Card" }

local function type_in(ch)
  return function(self) self.cache.text = (self.cache.text or "") .. ch end
end
for code = 33, 126 do
  if code ~= 47 then Card.keys[string.char(code)] = type_in(string.char(code)) end
end
Card.keys.page_up = function(self) self.cache.page = "up" end
Card.keys.page_down = function(self) self.cache.page = "down" end
Card.keys["/"] = function(self)
  local answer = self:input{ title = "Reason", text = "" }
  self.cache.reason = answer or "cancelled"
end

function Card:create()
  local left = 3
  local ticker
  ticker = self:every(0.05, function(block)
    left = left - 1
    block.cache.left = left
    if left == 0 then ticker:stop() end
  end)
end

function Card.on:paste(ev) self.cache.pasted = ev.text end
function Card.on:focus(ev) self.cache.focus = tostring(ev.focused) end

function Card:draw(frame)
  local c = self.cache
  local body, footer = frame:cut_bottom(2)
  body:print(1, 1, "text ", c.text or "", " page ", c.page or "-", " left ", c.left or "-")
  body:print(1, 2, "pasted ", c.pasted or "-", " focus ", c.focus or "-", " reason ", c.reason or "-")
  footer:row(1):print(1, 1, rex.tui.style{ underline = "curly", link = "https://example.com/a" }("docs"))
  footer:row(2):hints{ { key = "y", label = "allow" } }
end
