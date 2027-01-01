// run: node clients/linux/tools/test-copied.mjs
// when Copied shows after a mouse selection, where, and what it says
import { check, eq, fakeClock, fakeHost, finish } from "./harness.mjs";

const clock = fakeClock();
const load = fakeHost({ "copied.js": "mods/dactyl-copied/main.js" });
const line = (text, wrapped = false) => ({ wrapped, cells: [...text].map((c) => ({ text: c === " " ? "" : c, wide: false })) });
const rows = [line("secret one"), line("secret two"), line("a long", true), line("er row"), line("      ")];
const layout = { type: "column", children: [{ size: { px: 52 } }, { content: { tab: "active", pane: { gap: 8 } } }] };
const world = { kept: {}, settings: {}, options: {}, tab: "a", terminals: [], opened: [], closed: [], read: 0, props: null, pointer: null, panes: [{ pane: "p1", tab: "a" }] };
globalThis.window = { viewport_size: () => ({ width: 1000, height: 700 }), mouse_position: () => world.pointer };
globalThis.H = {
  appHome: () => "/a", checking: () => false, settings: () => world.settings, theme: () => ({}), layout: () => layout, layoutOptions: () => world.options,
  shared: (k) => world.kept[k], setShared: (k, v) => { world.kept[k] = v; },
  panes: () => world.panes, spaces: () => [{ active: true, tabs: [{ id: world.tab, active: true }] }],
  terminals: () => world.terminals, focused: () => ({ tab: world.tab, pane: "p1", terminal: world.terminals[0]?.address, selection: world.terminals[0]?.selection ?? null }),
  terminalRows: (_t, from, count) => { world.read++; return { rows: rows.slice(from, from + count) }; },
  openOverlay: (o) => { world.opened.push(o); return `o${world.opened.length}`; }, closeOverlay: (id) => { world.closed.push(id); },
  props: () => world.props,
};
const c = await load("dactyl-copied.js");
const heads = await load("dactyl-heads.js");
const head = (pane, x, y, width, height = 32, cx) => heads.headAt(pane, { button: "left", bounds: { x, y, width, height } }, cx);
head("p1", 0, 52, 1000);
const cx = { timer: clock };
const at = (r1, c1, r2, c2) => ({ start: { row: r1, col: c1 }, end: { row: r2, col: c2 } });
const mouse = new c.MouseCopies();
const set = (selection) => { world.terminals = [{ address: "t1", selection }]; };
const down = (how) => mouse.press({ button: "left", click_count: 1, position: { x: 20, y: 400 }, modifiers: {}, ...how }, cx);
// what shows after a press, what happens meanwhile, and the release
function shown(during, { position = { x: 20, y: 400 }, ...how } = {}) {
  const had = world.opened.length;
  down(how);
  during();
  check("nothing shows before the button is let go", world.opened.length === had);
  mouse.release({ position });
  return world.opened.slice(had).map((o) => o.props.amount);
}

set(null);
eq("one line", shown(() => set(at(0, 0, 0, 5))), [""]);
eq("the old selection still in place", shown(() => {}), []);
eq("a click that drops the selection", shown(() => set(null)), []);
set(null);
eq("several lines", shown(() => set(at(0, 0, 1, 5))), ["2 lines"]);
eq("the same lines again", shown(() => { set(null); clock.pass(1, cx); set(at(0, 0, 1, 5)); }), ["2 lines"]);
set(null);
eq("a wrapped row is one line", shown(() => set(at(2, 0, 3, 5))), [""]);
set(null);
eq("only blanks", shown(() => set(at(4, 0, 4, 3))), []);
set(null);
eq("selected upwards", shown(() => set(at(1, 5, 0, 0))), ["2 lines"]);
eq("another tab with an old selection", shown(() => { world.tab = "b"; set(at(0, 1, 0, 3)); }), []);
world.tab = "a";
const moved = () => { clock.pass(1, cx); set(at(0, 2, 1, 3)); };
const old = () => set(at(0, 0, 0, 5));
old();
eq("an old selection whose rows change under the press", shown(moved), []);
old();
eq("the same with a double click", shown(moved, { click_count: 2 }), []);
old();
eq("with three clicks that selected nothing before", shown(moved, { click_count: 3 }), []);
set(null);
world.panes = [{ pane: "p1", tab: "a" }, { pane: "p2", tab: "a" }];
head("p1", 0, 52, 496); head("p2", 504, 52, 496);
const shift = (x, y, then = () => {}) => { old(); mouse.press({ button: "left", click_count: 1, position: { x, y }, modifiers: { shift: true } }, cx); moved(); then(); const had = world.opened.length; mouse.release({ position: { x, y } }); return world.opened.length - had; };
eq("shift on the line between two panes", shift(500, 300), 0);
eq("the same when the line was dragged to the side", shift(500, 300, () => { head("p1", 0, 52, 696); head("p2", 704, 52, 296); }), 0);
head("p1", 0, 52, 496); head("p2", 504, 52, 496);
eq("shift on the header", shift(100, 70), 0);
eq("shift in the other pane", shift(600, 300), 0);
eq("shift in the pane itself extends", shift(100, 300), 1);
set(null);
eq("a double click", shown(() => set(at(0, 0, 0, 5)), { click_count: 2 }), [""]);
eq("and a third one takes the line", shown(() => set(at(0, 0, 0, 9)), { click_count: 3 }), [""]);
set(null);
world.panes = [{ pane: "p1", tab: "a" }];
head("p1", 0, 52, 1000);
eq("another button", shown(() => set(at(0, 0, 0, 5)), { button: "right" }), []);
set(null);
world.read = 0;
eq("a long selection has no number", shown(() => set(at(0, 0, 4000, 5))), [""]);
check("and is not read", world.read === 0, world.read);

set(null);
world.settings = { copy_on_select: false };
eq("copy when you select is off", shown(() => set(at(0, 0, 0, 5))), []);
world.settings = {};
set(null);
world.kept[c.SHOW] = false;
eq("the switch is off", shown(() => set(at(0, 0, 0, 5))), []);
world.kept[c.SHOW] = true;

const prior = world.opened.length;
check("each one took the place of the one before", world.closed.length === prior - 1 && world.closed.at(-1) === `o${prior - 1}`, world.closed);
clock.pass(c.SHOWN, cx);
c.copied();
check("one that is long gone is not closed again", world.closed.length === prior - 1, world.closed);
check("it never takes the keyboard", world.opened.every((o) => o.kind === "window" && !o.key));
check("the copied text is nowhere", !/secret|long/.test(JSON.stringify([world.opened, world.kept])));

eq("in the middle at the top when the pane is not known", c.placeFor(1000, 1, { x: 20, y: 400 }), { x: 434, y: 64 });
eq("zoom", c.placeFor(1000, 2), { x: 368, y: 128 });
check("a window smaller than it", c.placeFor(100).x === 0);
const buttons = (x, wide) => x + wide - 166;
const over = (p, q) => q.x >= p.x && q.x < p.x + c.WIDTH && q.y >= p.y && q.y < p.y + c.HEIGHT;
for (const [x, wide] of [[0, 1000], [0, 496], [504, 496], [300, 340], [700, 300]]) {
  const head = [x, 52, wide, 32];
  const p = c.placeFor(1000, 1, null, head);
  check(`in a pane of ${wide} px it stays in the pane`, p.x >= x && p.x + c.WIDTH <= x + wide, p);
  check("and off the header's buttons", p.x + c.WIDTH <= buttons(x, wide) || p.y >= 84, p);
  for (const q of [{ x: p.x + 5, y: p.y + 5 }, { x: p.x + c.WIDTH - 2, y: p.y + 20 }]) {
    const n = c.placeFor(1000, 1, q, head);
    check("beside a pointer that is there", !over(n, q) && (n.x + c.WIDTH <= buttons(x, wide) || n.y >= 84), [q, n]);
  }
}
eq("a hidden header has no buttons to keep off", c.placeFor(1000, 1, null, [504, 52, 496, 0]), { x: 686, y: 63 });
world.pointer = { x: 500, y: 75 };
c.copied({ pane: "p1" });
check("a copy from the keyboard keeps off the pointer too", !over(world.opened.at(-1).at, world.pointer), world.opened.at(-1).at);
world.pointer = null;
head("p1", 504, 52, 496);
c.copied({ pane: "p1" });
check("it is in the pane that was copied from", world.opened.at(-1).at.x >= 504, world.opened.at(-1).at);
clock.pass(1000, cx);
heads.headSized("p1", { width: 800, height: 32 });
eq("a header that changed size has to say its place again", heads.headOf("p1"), null);
world.options = { pane_headers: "split" };
eq("a pane on its own without a header", heads.headOf("p1"), [0, 52, 1000, 0]);
world.options = {};
world.kept[c.SHOW] = false;
check("with the switch off the caller hears that nothing showed", c.copied() === false);
world.kept[c.SHOW] = true;

world.panes = [{ pane: "p1", tab: "a" }, { pane: "p2", tab: "a" }];
head("p1", 0, 52, 496); head("p2", 504, 52, 496);
clock.pass(1000, cx);
const quick = (x, y, said) => {
  heads.headSized("p1", { width: 300, height: 32 }); heads.headSized("p2", { width: 300, height: 32 });
  const had = world.opened.length;
  old();
  // the app refuses a cx after the call it was for
  const own = { timer: clock };
  mouse.press({ button: "left", click_count: 1, position: { x, y }, modifiers: { shift: true } }, own);
  own.timer = null;
  if (said) { head("p1", 0, 52, 496, 32, cx); head("p2", 504, 52, 496, 32, cx); }
  set(at(0, 2, 1, 3));
  mouse.release({ position: { x, y } });
  clock.pass(100, cx);
  const count = world.opened.length - had;
  clock.pass(1000, cx);
  return count;
};
eq("a quick shift-click before the headers have said their places", quick(100, 300, true), 1);
eq("a quick one on the line", quick(500, 300, true), 0);
eq("a quick one in the other pane", quick(600, 300, true), 0);
eq("places that are never said", quick(100, 300, false), 0);
{
  head("p1", 0, 52, 496); head("p2", 504, 52, 496);
  const { setShared } = globalThis.H;
  let writes = 0;
  globalThis.H.setShared = (k, v) => { writes++; setShared(k, v); };
  for (const id of ["p1", "p2"]) heads.headSized(id, { width: 300, height: 32 }, cx);
  clock.pass(1000, cx);
  for (const id of ["p1", "p2"]) heads.headSized(id, { width: 300, height: 32 }, cx);
  clock.pass(1000, cx);
  eq("headers that changed size together are one write", [writes, heads.headOf("p1"), heads.headOf("p2")], [1, null, null]);
  head("p1", 0, 52, 496, 32, cx); head("p2", 504, 52, 496, 32, cx);
  clock.pass(1, cx);
  eq("and so is what they say at the next press", [writes, heads.headOf("p1"), heads.headOf("p2")], [2, [0, 52, 496, 32], [504, 52, 496, 32]]);
  head("p1", 0, 52, 496, 32, cx); head("p2", 504, 52, 496, 32, cx);
  clock.pass(1, cx);
  eq("a press that changes nothing writes nothing", writes, 2);
  globalThis.H.setShared = setShared;
}
world.panes.reverse();
eq("panes that changed places", [heads.headOf("p1"), heads.paneAt({ x: 100, y: 300 })], [null, undefined]);
c.copied({ pane: "p1" });
check("the sign is then in the middle, under the headers", world.opened.at(-1).at.x === 434 && world.opened.at(-1).at.y >= 84, world.opened.at(-1).at);
world.panes.reverse();
eq("and back", heads.headOf("p1"), [0, 52, 496, 32]);
world.options = { sidebar: "right" };
eq("the sidebar on the other side", heads.headOf("p1"), null);
world.options = {};

const { default: Copied } = await load("copied.js");
world.props = { overlay: "mine", amount: "2 lines" };
const view = new Copied();
view.init({}, cx);
clock.pass(c.SHOWN - 1, cx);
check("it stays long enough to read", !world.closed.includes("mine"));
clock.pass(1, cx);
check("and goes by itself", world.closed.includes("mine"));
const drawn = view.render();
eq("what it says", drawn.kids.map((k) => k.kids[0]), ["Copied", "2 lines"]);

finish();
