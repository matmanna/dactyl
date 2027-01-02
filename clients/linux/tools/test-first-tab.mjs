// run: node clients/linux/tools/test-first-tab.mjs
// a session's second tab: the row of the first comes out of the session's row, then the new one joins it
import { eq, finish } from "./harness.mjs";
import { world, tab, draw, cx, clock, byId, calls, last } from "./drawn.mjs";

world.options = {};
const one = { id: "s1", name: "shop", active: true, index: 0, folder: "/h/shop", tabs: [tab("one", 0)] };
const two = { ...one, tabs: [{ ...tab("one", 0), active: false }, { ...tab("new", 1), active: true }] };
const other = { id: "s2", name: "blog", active: false, index: 1, folder: "/h/blog", tabs: [tab("three", 0)] };
const show = (...spaces) => { world.spaces = spaces; return side(); };

world.spaces = [one, other];
const side = await draw("sidebar.js");
const rows = (tree) => ["one", "new"].filter((id) => byId(tree, `tab-${id}`));
const box = (tree, id = "s1") => byId(tree, `tabs-${id}`);
const lit = (tree, id) => calls(byId(tree, `tab-${id}`), "bg").length > 0;
const height = (tree) => [last(box(tree), "h"), last(byId(tree, "-ungrouped-body"), "h")];
const settle = () => { clock.pass(2000, cx); return side(); };

side();
eq("a lone tab is its session's row", rows(settle()), []);
let tree = show(two, other);
eq("opening a second, the first comes out alone", rows(tree), ["one"]);
eq("still selected, as the session's row was", lit(tree, "one"), true);
eq("the list makes room for one row", height(tree), [30, 102]);
eq("which is uncovered from under the session's row", calls(box(tree), "overflow_hidden").length, 1);
eq("without fading in", calls(byId(tree, "slot-one"), "opacity"), []);
clock.pass(100, cx);
eq("it stays alone through a draw in between", rows(side()), ["one"]);
clock.pass(200, cx);
tree = side();
eq("then the new one joins it", rows(tree), ["one", "new"]);
eq("and takes the selection", [lit(tree, "one"), lit(tree, "new")], [false, true]);
eq("only the new one fades in", [calls(byId(tree, "slot-one"), "opacity").length, calls(byId(tree, "slot-new"), "opacity").length > 0], [0, true]);
eq("with room for both", height(settle()), [60, 132]);

show(one, other); settle();
eq("closed and opened again, it goes the same way", rows(show(two, other)), ["one"]);
show(one, other);
eq("a second tab closed while the first is alone leaves no row", rows(settle()), []);

const away = { ...two, active: false };
show({ ...one, active: false }, { ...other, active: true }); settle();
show(away, { ...other, active: true });
eq("a session that is folded away stays shut", last(box(settle()), "h"), 0);
eq("and unfolds whole when it is chosen", rows(show(two, other)), ["one", "new"]);

world.options = { reduce_motion: "on" };
show(one, other); settle();
eq("with reduced motion both are there at once", rows(show(two, other)), ["one", "new"]);
finish();
