// run: node clients/linux/tools/test-tabdrag.mjs
// where a dragged tab lands, when a press becomes a drag, and what calls it off
import { TabDrag, SLOP, gapAt, placeOf, hiddenAt, middleOf, joinAt } from "../shared/dactyl-tabdrag.js";
import { fakeHost, eq, finish } from "./harness.mjs";

const W = [100, 100, 60, 100];
eq("left of the first middle is before it", [gapAt(W, 0), gapAt(W, 49)], [0, 0]);
eq("past a middle is after that tab", [gapAt(W, 50), gapAt(W, 149), gapAt(W, 150), gapAt(W, 231)], [1, 1, 2, 3]);
eq("past the last tab is the end", gapAt(W, 900), 4);
eq("no tabs", gapAt([], 10), 0);

eq("the middle half joins, the outer quarters do not", [0, 7, 8, 15, 22, 23, 29].map((y) => middleOf(y, 30)), [false, false, true, true, true, false, false]);
eq("also in a row made small by zoom", [5, 6, 17, 18].map((y) => middleOf(y, 24)), [false, true, true, false]);
eq("the tab whose middle is under the pointer", [10, 25, 90, 150, 220, 250, 900, -5].map((x) => joinAt(W, x)), [null, 0, null, 1, 2, null, null, null]);

const T = [{ id: "a" }, { id: "b" }, { id: "c" }, { id: "d" }];
eq("right: the place of the tab it passes", [placeOf(T, "a", 2), placeOf(T, "a", 4)], [2, 4]);
eq("left: the place of the tab it lands before", [placeOf(T, "d", 0), placeOf(T, "c", 1)], [1, 2]);
eq("either side of itself changes nothing", [placeOf(T, "b", 1), placeOf(T, "b", 2)], [null, null]);
eq("a tab that has closed goes nowhere", placeOf(T, "x", 1), null);
const away = [{ id: "a" }, { id: "s", settled: true }, { id: "b" }, { id: "c" }];
eq("tabs put away are counted, not landed on", [placeOf(away, "a", 2), placeOf(away, "c", 1)], [3, 3]);

eq("the middle of the bar scrolls nothing", hiddenAt(W, 50, 200, 100), null);
eq("the right end brings in the next tab cut off", hiddenAt(W, 0, 220, 215), 2);
eq("the left end brings in the one before", hiddenAt(W, 150, 200, 5), 1);
eq("nothing hidden, nothing to bring in", [hiddenAt(W, 0, 360, 355), hiddenAt(W, 0, 360, 2)], [null, null]);

const move = (x, y = 20, button = "left") => ({ pressed_button: button, position: { x: x + 300, y }, local_position: { x, y }, bounds: { width: 360, height: 40 } });
const ids = T.map((t) => t.id);
const start = (id = "a", x = 50) => { const d = new TabDrag(); d.press(id, "s", { x: x + 300, y: 20 }); return d; };
const to = (d, ...where) => { d.move(move(...where)); d.aim("s", ids, W, 0); return d; };

let d = to(start(), 50 + SLOP - 1);
eq("a small move is still a click", [d.on, d.moved, d.drop("s", T)], [false, false, null]);
d = start();
eq("a longer one begins the drag, once", [d.move(move(80)), d.move(move(90)), d.moved], [true, false, true]);
d = to(start(), 195);
eq("the mark is where it lands", [d.gap, d.drop("s", T)], [2, { id: "a", index: 2 }]);
eq("the click that ends a drag is not a selection", [d.moved, d.id], [true, null]);
d.press("a", "s", { x: 0, y: 0 });
eq("the next press is", d.moved, false);
d = to(start(), 80);
eq("over its own place there is no mark", [d.on, d.gap, d.drop("s", T)], [true, null, null]);
d = to(start(), 195, 200);
eq("below the bar it lands nowhere", [d.on, d.gap, d.drop("s", T)], [true, null, null]);
d = to(to(start(), 195, 200), 195);
eq("back over the bar it lands again", d.gap, 2);
d = to(start(), 5000);
eq("past the end of the bar is the last place", d.drop("s", T), { id: "a", index: 4 });
d = to(start(), 195); d.stop();
eq("escape calls it off", [d.gap, d.drop("s", T)], [null, null]);
d = to(start(), 195); d.move(move(195, 20, null));
eq("a release the window never heard of calls it off", [d.on, d.drop("s", T)], [false, null]);
d = to(start(), 195); d.aim("s", ["b", "c", "d"], W, 0);
eq("the dragged tab closing calls it off", d.id, null);
d = to(start(), 195); d.aim("other", ids, W, 0);
eq("another session being shown calls it off", d.id, null);
d = to(start(), 170); d.aim("s", ["a", "c", "d"], [100, 60, 100], 0);
eq("another tab closing moves the mark", [d.gap, d.drop("s", [T[0], T[2], T[3]])], [2, { id: "a", index: 2 }]);
d = start("a", 10); d.move(move(100)); d.aim("s", ids, W, 150);
eq("a scrolled bar counts what is scrolled away", d.gap, 3);

d = to(start(), 150);
eq("the middle of another tab is the target, with no line", [d.onto, d.gap, d.drop("s", T)], ["b", null, { id: "a", onto: "b" }]);
d = to(start(), 110);
eq("its edge only reorders, and here that is its own place", [d.onto, d.gap], [null, null]);
d = to(start(), 190);
eq("the far edge puts it after", [d.onto, d.gap], [null, 2]);
d = to(start("c", 230), 5);
eq("the first place stays reachable", [d.onto, d.drop("s", T)], [null, { id: "c", index: 1 }]);
d = to(start(), 355);
eq("and the last", [d.onto, d.drop("s", T)], [null, { id: "a", index: 4 }]);
d = to(start(), 50);
eq("a tab does not join itself", [d.onto, d.gap], [null, null]);
d = to(start(), 150, 50);
eq("under the bar there is a line and no target", [d.onto, d.gap], [null, 2]);
d = to(start(), 150, 200);
eq("far under it, neither", [d.onto, d.gap], [null, null]);
d = start(); d.move(move(150)); d.aim("s", ids, W, 0, () => false);
eq("a tab that cannot be joined reorders, with the line", [d.onto, d.gap, d.drop("s", T)], [null, 2, { id: "a", index: 2 }]);
d = start(); d.move(move(150)); d.aim("s", ids, W, 0, (id) => id !== "b");
eq("the check is asked about the tab under the pointer", d.onto, null);
d = to(start(), 150); d.stop();
eq("escape forgets the target", [d.onto, d.drop("s", T)], [null, null]);
d = to(start(), 150);
eq("a target put away meanwhile is not joined", d.drop("s", [T[0], { id: "b", settled: true }, T[2], T[3]]), null);

const app = { ran: [], spaces: [] };
globalThis.H = {
  props: () => app.props, spaces: () => app.spaces, panes: () => [], terminals: () => [], run: (...a) => app.ran.push(a), closeOverlay() {},
  shared: (k) => (k === "layout" ? "dactyl" : undefined), checking: () => true, settings: () => ({}), layoutOptions: () => ({}), appHome: () => "/app", readTextFile: async () => null,
  keys: () => [-1, 1].map((by) => ({ section: "global", keys: by < 0 ? "ctrl-shift-up" : "ctrl-shift-down", action: JSON.stringify({ command: "tab.move", args: { by } }) })),
};
const load = fakeHost({ "menu.js": "mods/dactyl-menu/main.js" });
const { default: Menu } = await load("menu.js");
const menu = (tabs, id = "a") => {
  app.spaces = [{ id: "s", tabs }];
  app.props = { kind: "tab", target: { id, space: "s" } };
  return new Menu().items().filter((i) => /^Move tab (left|right)$/.test(i.label));
};
eq("the tab menu moves a tab, with its keys", menu(T).map((i) => [i.label, i.key]), [["Move tab left", "Ctrl+Shift+Up"], ["Move tab right", "Ctrl+Shift+Down"]]);
menu(T, "b").forEach((i) => i.go());
eq("the tab that was clicked, not the shown one", app.ran, [["tab.move", { id: "b", by: -1 }], ["tab.move", { id: "b", by: 1 }]]);
eq("a lone tab has nowhere to go", [menu([{ id: "a" }]).length, menu([{ id: "a" }, { id: "b", settled: true }]).length], [0, 0]);
eq("a tab put away is not moved", menu([...T, { id: "s", settled: true }], "s").length, 0);
finish();
