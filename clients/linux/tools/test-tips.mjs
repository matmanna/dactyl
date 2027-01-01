// run: node clients/linux/tools/test-tips.mjs
// every icon button says its name, with its key where it has one, and only links show the hand
import { readFileSync, readdirSync } from "node:fs";
import { eq, finish } from "./harness.mjs";
import { world, draw, walk, last, calls, said, byId, load } from "./drawn.mjs";

world.shared.layout = "dactyl";
world.keys = [
  { section: "global", keys: "ctrl-shift-t", action: "tab.new" }, { section: "global", keys: "ctrl-shift-n", action: "space.new" },
  { section: "global", keys: "ctrl-,", action: "mod.open:dactyl-settings" }, { section: "layout:dactyl", keys: "ctrl-alt-w", action: "dactyl-topbar.close_tab" },
  { section: "layout:dactyl", keys: "ctrl-shift-s", action: "dactyl-topbar.layout" }, { section: "global", keys: "ctrl-shift-d", action: "pane.split:right" },
];
world.window = { buttons: true };

const nameless = (tree) => walk(tree).filter((n) => calls(n, "on_click").length && !said(n).length && walk(n).some((x) => x.kind === "svg") && !last(n, "tooltip")).map((n) => last(n, "id"));
const tips = (tree, ids) => ids.map((id) => last(byId(tree, id), "tooltip"));

const sidebar = (await draw("sidebar.js"))();
eq("sidebar: no icon button without a name", nameless(sidebar), []);
eq("with its key", tips(sidebar, ["new-local", "f-theme", "f-settings", "fold-s1", "tab-x-one"]),
  ["New session (Ctrl+Shift+N)", "Theme", "Settings (Ctrl+,)", "Hide tabs", "Close tab (Ctrl+Alt+W)"]);

Object.assign(world.spaces[0].tabs[1], { name: "a name that is longer than its tab", named: true });
world.options.bar_tabs = "always";
const bar = (await draw("topbar.js"))();
eq("top bar: no icon button without a name", nameless(bar), []);
eq("with its key", tips(bar, ["tb-sidebar", "tb-new", "tb-ports", "tb-close"]), ["Hide sidebar (Ctrl+Shift+S)", "New tab (Ctrl+Shift+T)", "Ports", "Close"]);
eq("a name cut off can be read whole", tips(bar, ["tb-tab-one", "tb-tab-two"]), [undefined, "a name that is longer than its tab"]);

world.props = { pane: "p-one" };
const view = new (await load("header.js")).default();
view.init();
view.hovered = true;
const header = view.render({ spawn() {} });
eq("pane header: no icon button without a name", nameless(header), []);
eq("with its key", tips(header, ["dh-r-p-one"]), ["Split right (Ctrl+Shift+D)"]);

const root = new URL("..", import.meta.url).pathname;
const files = ["mods", "shared"].flatMap((d) => readdirSync(root + d, { recursive: true }).filter((n) => n.endsWith(".js")).map((n) => `${d}/${n}`));
eq("the hand is for links to web pages", files.filter((n) => readFileSync(root + n, "utf8").includes("cursor_pointer")).sort(), ["mods/dactyl-telemetry/main.js", "mods/dactyl-whats-new/tour.js"]);
finish();
