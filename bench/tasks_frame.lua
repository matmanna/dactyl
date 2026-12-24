-- the task board of examples/tasks.lua, drawn with frame:print and frame:list. bench/blocks.py --frame runs it
local declare = rex.block_type
local bold, dim = rex.tui.style{ bold = true }, rex.tui.style{ dim = true }

rex.block_type = function(def)
  local widgets = def.draw
  local index = {}
  def.draw = function(self, frame)
    local tree = widgets(self)
    local head, second, list, updated = tree[1], tree[2], tree[3], tree[4]
    for i = #index + 1, list.count do index[i] = i end
    for i = #index, list.count + 1, -1 do index[i] = nil end
    frame:list{ items = index, selected = list.selected, row = function(_, i)
      local item = list.row(i)
      return { text = item.text, style = item.style }
    end }
    for n = frame.height - 3, frame.height do frame:row(n):fill() end
    frame:row(frame.height - 2):print(1, 1, bold(head.text), "  ", list.selected, "  ", dim(updated.text))
    frame:row(frame.height - 1):print(1, 1, second.text or second.label .. second.value .. "_")
    -- the list runs under these rows, so the selected one is repeated here to keep every change on screen
    local chosen = list.selected > 0 and list.row(list.selected).text or ""
    frame:row(frame.height - 3):print(1, 1, chosen)
    frame:row(frame.height):hints(tree[5].hints)
  end
  declare(def)
end

dofile("@TASKS@")
rex.block_type = declare
