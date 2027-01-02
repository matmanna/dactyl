// run: node clients/linux/tools/test-tabclick.mjs
// middle click closes a tab and a double click renames it, in the sidebar and in the top bar; the side buttons go back and forward
import { eq, finish } from "./harness.mjs";
import { world, draw, load, byId, calls, fire, ran, clock, cx } from "./drawn.mjs";

world.options.bar_tabs = "always";
const bar = await draw("topbar.js"), side = await draw("sidebar.js");
const at = (click_count) => ({ click_count, position: { x: 0, y: 0 } });
const middle = (view, id) => { fire(byId(view(), id), "on_mouse_down", "middle"); fire(byId(view(), id), "on_mouse_up", "middle"); return ran(); };
const left = {
  side: (id, n) => { fire(byId(side(), id), "on_mouse_down", "left", at(n)); fire(byId(side(), id), "on_mouse_up", "left", at(n)); return ran(); },
  bar: (id, n) => { fire(byId(bar(), id), "on_mouse_down", "left", at(n)); fire(byId(bar(), id), "on_click", at(n)); return ran(); },
};
bar(); side(); ran();

eq("sidebar: middle click closes the tab", middle(side, "tab-two"), ["tab.close two"]);
eq("top bar: too", middle(bar, "tb-tab-two"), ["tab.close two"]);
eq("sidebar: the row of a session's only tab closes that tab", middle(side, "space-s2"), ["space.close s2"]);
eq("the row above listed tabs closes nothing", middle(side, "space-s1"), []);
const closer = (id) => byId(side(), `space-x-${id}`);
const over = (id, on) => calls(byId(side(), `space-${id}`), "on_hover")[0][0](on, cx);
eq("a session's close button waits for the pointer", Boolean(closer("s1")), false);
over("s1", true);
fire(closer("s1"), "on_click");
eq("and closes the session under it, not its tab", [ran(), Boolean(closer("s2"))], [["space.close s1"], false]);
fire(byId(side(), "space-s1"), "on_mouse_down", "left", at(1));
eq("it is gone while a row is dragged", Boolean(closer("s1")), false);
fire(byId(side(), "space-s1"), "on_mouse_up", "left", at(1));
over("s1", false);
ran();
fire(byId(side(), "tab-one"), "on_mouse_down", "middle");
fire(byId(side(), "tab-two"), "on_mouse_up", "middle");
eq("letting go over another tab closes neither", ran(), []);
fire(byId(side(), "tab-one"), "on_mouse_down_out");
fire(byId(side(), "tab-one"), "on_mouse_up", "middle");
eq("nor does a press that began elsewhere", ran(), []);

fire(byId(side(), "tab-one"), "on_mouse_down", "left", at(1));
eq("sidebar: nor does one while a row is dragged", middle(side, "tab-two"), []);
fire(byId(side(), "tab-two"), "on_mouse_move", { pressed_button: null });
eq("one let go elsewhere is not dragged any more", middle(side, "tab-two"), ["tab.close two"]);
fire(byId(bar(), "tb-tab-one"), "on_mouse_down", "left", at(1));
eq("top bar: nor while a tab is dragged", middle(bar, "tb-tab-two"), []);
fire(byId(bar(), "tb-tabs"), "on_window_mouse_move", { pressed_button: null, position: { x: 0, y: 0 } });

world.terminals = world.terminals.map((t) => (t.address === "t-two" ? { ...t, foreground: { name: "npm", argv: ["npm", "test"] } } : t));
eq("a running program is asked about first", [middle(side, "tab-two"), world.shared["dactyl.confirm"]?.body], [["mod.open dactyl-confirm"], "npm test is still running. Closing ends it."]);
eq("top bar: too", middle(bar, "tb-tab-two"), ["mod.open dactyl-confirm"]);
over("s1", true);
fire(closer("s1"), "on_click");
eq("a session's close button too", [ran(), world.shared["dactyl.confirm"]?.title], [["mod.open dactyl-confirm"], "Close session?"]);
over("s1", false);

eq("sidebar: one click chooses, the second renames", [left.side("tab-two", 1), left.side("tab-two", 2)], [["tab.select two"], ["tab.rename two"]]);
eq("top bar: too", [left.bar("tb-tab-two", 1), left.bar("tb-tab-two", 2)], [["tab.select two"], ["tab.rename two"]]);
eq("a session's row renames the session", [left.side("space-s2", 1), left.side("space-s2", 2)], [["space.select s2"], ["mod.open dactyl-confirm"]]);
eq("which asks in our own dialog", [world.shared["dactyl.confirm"].title, world.shared["dactyl.confirm"].args], ["Rename session", { id: "s2" }]);
eq("a second click that lands on another row chooses it", [left.side("space-s2", 1), left.side("space-s1", 2)], [["space.select s2"], ["space.select s1"]]);

const { KeyCommands } = await load("dactyl-keys.js");
const pressed = [];
KeyCommands.prototype.run = (command) => pressed.push(command);
for (const hidden of [false, true]) {
  world.options.bar_hidden = hidden;
  for (const button of ["back", "forward"]) fire(byId(bar(), "dactyl-topbar"), "on_window_mouse_up", button);
  clock.pass(50, cx);
  eq(`the side buttons go back and forward${hidden ? " with the bar hidden" : ""}`, pressed.splice(0), ["back", "forward"]);
}

const { onTab } = await load("dactyl-tabs.js");
const { div } = await load("gpui.js");
const release = (over, noted = null) => {
  world.shared["dactyl.overlay.pressed"] = noted;
  over(onTab(div(), () => {}));
  return again();
};
const again = () => {
  fire(byId(bar(), "dactyl-topbar"), "on_window_mouse_up", "back");
  clock.pass(50, cx);
  return pressed.splice(0);
};
const hears = (el) => fire(el, "on_window_mouse_up", "back");
const press = (button) => (el) => fire(el.kids[0], "on_mouse_down_out", { button });
eq("a card in the sidebar leaves them alone", release(hears), ["back"]);
world.props = { overlay: "o1" };
eq("under an overlay they do nothing", release(hears), []);
eq("nor when the press closed it", release(press("back")), []);
eq("the next press goes back at once", again(), ["back"]);
eq("a time noted before the clock was set back does not count", release(() => {}, Date.now() + 3600000), ["back"]);
eq("another button's press does not count", release(press("left")), ["back"]);
finish();
