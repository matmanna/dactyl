// run: node clients/linux/tools/test-copied.mjs
// when Copied shows after a mouse selection, where, and what it says
import { check, eq, fakeClock, fakeHost, finish } from "./harness.mjs";

const clock = fakeClock();
const load = fakeHost({ "copied.js": "mods/dactyl-copied/main.js" });
const line = (text, wrapped = false) => ({ wrapped, cells: [...text].map((c) => ({ text: c === " " ? "" : c, wide: false })) });
const rows = [line("secret one"), line("secret two"), line("a long", true), line("er row"), line("      ")];
const world = { kept: {}, settings: {}, tab: "a", terminals: [], opened: [], closed: [], read: 0, props: null };
globalThis.window = { viewport_size: () => ({ width: 1000, height: 700 }) };
globalThis.H = {
  appHome: () => "/a", checking: () => false, settings: () => world.settings, theme: () => ({}),
  shared: (k) => world.kept[k], setShared: (k, v) => { world.kept[k] = v; },
  terminals: () => world.terminals, focused: () => ({ tab: world.tab, terminal: world.terminals[0]?.address, selection: world.terminals[0]?.selection ?? null }),
  terminalRows: (_t, from, count) => { world.read++; return { rows: rows.slice(from, from + count) }; },
  openOverlay: (o) => { world.opened.push(o); return `o${world.opened.length}`; }, closeOverlay: (id) => { world.closed.push(id); },
  props: () => world.props,
};
const c = await load("dactyl-copied.js");
const cx = { timer: clock };
const at = (r1, c1, r2, c2) => ({ start: { row: r1, col: c1 }, end: { row: r2, col: c2 } });
const mouse = new c.MouseCopies();
const set = (selection) => { world.terminals = [{ address: "t1", selection }]; };
const down = (button = "left") => mouse.press({ button, click_count: 1 }, cx);
// what shows after a press, what happens meanwhile, and the release
function shown(during, { button, position = { x: 20, y: 400 } } = {}) {
  const had = world.opened.length;
  down(button);
  during();
  check("nothing shows before the button is let go", world.opened.length === had);
  mouse.release({ position });
  return world.opened.slice(had).map((o) => o.props.amount);
}

set(null);
eq("one line", shown(() => set(at(0, 0, 0, 5))), [""]);
eq("the old selection still in place", shown(() => {}), []);
eq("a click that drops the selection", shown(() => set(null)), []);
eq("several lines", shown(() => set(at(0, 0, 1, 5))), ["2 lines"]);
eq("the same lines again", shown(() => { set(null); clock.pass(1, cx); set(at(0, 0, 1, 5)); }), ["2 lines"]);
eq("a wrapped row is one line", shown(() => set(at(2, 0, 3, 5))), [""]);
eq("only blanks", shown(() => set(at(4, 0, 4, 3))), []);
eq("selected upwards", shown(() => set(at(1, 5, 0, 0))), ["2 lines"]);
eq("another tab with an old selection", shown(() => { world.tab = "b"; set(at(0, 1, 0, 3)); }), []);
set(null);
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

const far = c.placeFor(1000, 1, { x: 20, y: 400 });
eq("in the middle at the top", far, { x: 434, y: 64 });
const near = c.placeFor(1000, 1, { x: 500, y: 80 });
check("beside a pointer that is there", near.x > 500 && near.x + c.WIDTH <= 1000, near);
eq("zoom", c.placeFor(1000, 2), { x: 368, y: 128 });
check("a window smaller than it", c.placeFor(100).x === 0);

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
