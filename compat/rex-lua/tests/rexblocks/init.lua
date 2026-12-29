rex.plugin{ name = "board", module = "board" }
rex.plugin{ name = "roster", module = "roster" }
rex.plugin{ name = "meters", module = "meters", settings = { interval = 0.1, label = "fast" }, env = { METER_NAME = "from env" } }
rex.plugin{ name = "deck", module = "deck" }
rex.plugin{ name = "ask-card", module = "card" }
rex.plugin{ name = "duel", module = "duel", settings = { engine = { "sh", "-c", "read a; echo reply $a; read b" } } }
rex.plugin{ name = "panes", module = "panes" }
rex.plugin{ name = "table", module = "table_view" }
rex.plugin{ name = "late", module = "late" }
rex.plugin{ name = "broken", module = "broken" }
