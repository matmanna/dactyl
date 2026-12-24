local source = [[
local panes = {}
for i = 1, 60 do
  panes[i] = { name = "pane" .. i, command = { "sh", "-c", "echo " .. i }, size = { ratio = (i % 8 + 1) / 10 },
    env = { LANG = "C", N = tostring(i) }, restart = i % 3 == 0 }
end
return { theme = "plain", history_mb = 5, keys = { split = "ctrl+d", close = "ctrl+w", zoom = "ctrl+z" },
  workspaces = { { label = "web", panes = panes }, { label = "api", panes = { panes[1], panes[2] } } } }
]]

local schema = {
  theme = "string", history_mb = "number", keys = { "map", "string" },
  workspaces = { "list", { label = "string", panes = { "list", {
    name = "string", command = { "list", "string" }, size = { ratio = "number" }, env = { "map", "string" }, restart = "boolean" } } } },
}

local function validate(value, rule, path, errors)
  if type(rule) == "string" then
    if type(value) ~= rule then errors[#errors + 1] = path .. ": expected " .. rule end
    return 1
  end
  if type(value) ~= "table" then
    errors[#errors + 1] = path .. ": expected a table"
    return 1
  end
  local n = 0
  if rule[1] == "list" then
    for i, v in ipairs(value) do n = n + validate(v, rule[2], path .. "[" .. i .. "]", errors) end
  elseif rule[1] == "map" then
    for k, v in pairs(value) do n = n + validate(v, rule[2], path .. "." .. k, errors) end
  else
    for k, r in pairs(rule) do n = n + validate(value[k], r, path .. "." .. k, errors) end
    for k in pairs(value) do
      if not rule[k] then errors[#errors + 1] = path .. ": unknown " .. k end
    end
  end
  return n
end

local load = loadstring or load

local function round()
  local config = assert(load(source, "=config"))()
  local errors = {}
  local checked = validate(config, schema, "config", errors)
  config.history_mb = "5"
  validate(config, schema, "config", errors)
  return checked * 1000 + #errors * 100 + #errors[1] + #config.workspaces[1].panes
end

local rounds = tonumber(os.getenv("BENCH_ROUNDS") or "") or 420
local start, sum = os.clock(), nil
for _ = 1, rounds do
  local got = round()
  assert(sum == nil or got == sum, "rounds differ")
  sum = got
end
print(string.format("%.4f %.0f", os.clock() - start, sum))
