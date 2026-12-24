-- the three example plugins. add to your init.lua: dofile("/full/path/to/examples/plugins/init.lua")
-- the folder of this file. a plugin's program is named by its absolute path
local dir = assert(debug.getinfo(1, "S").source:match("^@(/.*)/"), "load this file with dofile and its full path")

rex.plugin{
  name = "clock",
  command = { dir .. "/clock.sh" },
  flavors = { { flavor = "example.demo.clock", description = "the time in a list of cities" } },
}

rex.plugin{
  name = "meter",
  command = { dir .. "/meter.py" },
  flavors = { { flavor = "example.demo.meter", description = "how full memory and disks are" } },
}

-- build it first: cd to this folder && go build -o logtail logtail.go
rex.plugin{
  name = "logtail",
  command = { dir .. "/logtail" },
  flavors = { { flavor = "example.demo.logtail", description = "follow a log file and filter it" } },
}
