// run: node clients/linux/tools/test-slide.mjs
// the real top bar and sidebar on a layout that takes commands a moment late, as the window does
import { readFileSync } from "node:fs";
import { check, finish } from "./harness.mjs";
import { world, load, clock, last, calls, byId } from "./drawn.mjs";

const here = new URL("..", import.meta.url).pathname;
const shipped = JSON.parse(readFileSync(`${here}layout/dactyl.json`, "utf8"));
const LATE = 3;
let size = { width: 1200, height: 700 };
let zoom = 1;
let layouts, sent, sheets, drawn, answer, live = 0, holds = null, held, cores, core = null, slow = 0, frozen = false, until = 0, loose;
globalThis.window = { viewport_size: () => size };
const seek = (n, id) => (n.id === id ? n : (n.children ?? []).map((c) => seek(c, id)).find(Boolean));
const tree = () => layouts[world.shared.layout];
const at = (id) => seek(tree(), id);
const side = () => at("sidebar");

// what the sheet is laid out at, in layout px
const beside = () => size.width / zoom - (side().hidden ? 0 : side().size.px + 1);
const sheet = () => at("sheet")?.size?.px ?? beside() - 8;

function command(name, args) {
  sent.push([name, args]);
  const into = world.shared.layout;
  clock.after(LATE, () => {
    const node = seek(layouts[into], args.id);
    if (!node) return;
    if (name === "layout.resize") node.size = args.weight ? { weight: args.weight } : { px: args.px };
    else if (name === "layout.hide" || name === "layout.show") node.hidden = name === "layout.hide";
    else if (name === "layout.toggle") node.hidden = !node.hidden;
    if (sheets.at(-1) !== sheet()) {
      sheets.push(sheet());
      if (clock.now >= until) loose.push(clock.now);
    }
    drawn.push({ left: size.width / zoom - beside(), right: size.width / zoom - beside() + sheet() });
  });
}
Object.assign(globalThis.H, {
  readTextFile: async (path) => (path.endsWith("settings.json") && core ? JSON.stringify({ core }) : null),
  exec: async (command, args) => {
    if (args[0] !== "hold-size" || holds === null) return { code: 1, stdout: "", stderr: "" };
    held.push(args[2]);
    cores.push(command);
    if (frozen) {
      await new Promise((done) => clock.after(200, done));
      throw new Error("timed out");
    }
    if (slow) await new Promise((done) => clock.after(slow, done));
    if (command === "/gone") throw new Error("no such file");
    if (!holds) until = clock.now + Number(args[2]);
    return { code: holds, stdout: "", stderr: "" };
  },
  layout: () => tree(), settings: () => ({ zoom }), run: command,
  nextCommand: () => new Promise((done) => { answer = done; }),
});
const cxFor = (mine) => ({
  notify() {}, stop_propagation() {}, propagate() {}, bind_keys() {}, focus_handle: () => ({ focus() {}, is_focused: () => false }),
  timer: { after: (ms, f) => clock.after(ms, () => mine === live && f(cxFor(mine))), every() {} },
  sleep: (ms) => new Promise((done) => clock.after(ms, () => mine === live && done())),
  spawn(work) { work(cxFor(mine)); },
});
const settle = async () => { for (let i = 0; i < 30; i++) await null; };
const wait = async (ms) => { for (let i = 0; i < ms; i++) { clock.pass(1); await settle(); } };

const motion = await load("dactyl-motion.js");
const Topbar = (await load("topbar.js")).default;
const Sidebar = (await load("sidebar.js")).default;
let view;
const draw = () => {
  const el = view.render(cxFor(live));
  calls(el, "on_size_change").at(-1)[0]({ width: Math.floor(beside() * zoom), height: 52 }, cxFor(live));
  return el;
};
// a second one stands for a reload: the timers of the first are lost
const start = async () => {
  live++;
  clock.timers = clock.timers.filter((t) => t.at <= clock.now + LATE);
  view = new Topbar();
  view.init({}, cxFor(live));
  await settle();
  draw();
};
const press = async (ms = 600) => { draw(); answer("layout"); await settle(); draw(); await wait(ms); draw(); await wait(5); };
const fresh = async ({ width = 1200, px = 272, hidden = false, change } = {}) => {
  live++;
  clock.timers = [];
  clock.now += 5000;
  layouts = { dactyl: structuredClone(shipped), "dactyl-frost": structuredClone(shipped) };
  for (const l of Object.values(layouts)) { Object.assign(seek(l, "sidebar"), { hidden, size: { px } }); change?.(l); }
  size = { width, height: 700 };
  sent = [];
  sheets = [];
  drawn = [];
  held = [];
  until = 0;
  loose = [];
  cores = [];
  world.options = { reduce_motion: "off", sidebar: "left", bar: "top" };
  world.window = {};
  world.shared = { layout: "dactyl", "dactyl.sidebar.option": "left", "dactyl.welcomed": true };
  await start();
  await wait(20);
  sheets = [sheet()];
  drawn = [];
};
const steps = () => sent.filter(([name, a]) => name === "layout.resize" && a.id === "sidebar").length;
const clean = () => !at("sheet")?.size?.px && !world.shared[motion.SIDE];

for (const z of [1, 1.25]) {
  zoom = z;
  await fresh();
  const [open, shut] = [1200 / z - 281, 1200 / z - 8];
  await press();
  check(`zoom ${z}: closing gives the terminal one new width`, side().hidden && clean() && sheets.join() === [open, shut].join() && steps() > 5, sheets);
  await press();
  check(`zoom ${z}: and so does opening`, !side().hidden && clean() && sheets.join() === [open, shut, open].join(), sheets);
}
zoom = 1;

// where the terminal ends: 1192 is the margin's edge, and more than that is outside
for (const z of [0.8, 1, 1.25]) {
  zoom = z;
  await fresh({ px: 300 });
  const end = 1200 / z - 8;
  for (const [what, back] of [["closing", 1], ["opening", -1]]) {
    drawn = [];
    await press();
    const lefts = drawn.map((d) => d.left);
    check(`zoom ${z}, ${what}: the terminal never ends short of the window's edge`, drawn.every((d) => d.right >= end - 0.01), drawn);
    check("its width is the one it has without a sidebar", drawn.slice(0, back > 0 ? undefined : -1).filter((d) => d.left < 300).every((d) => Math.abs(d.right - d.left - end) < 0.01), drawn.map((d) => d.right - d.left));
    check("its left edge goes one way", lefts.every((x, i) => !i || (x - lefts[i - 1]) * back <= 0.01), lefts);
    const rest = lefts.filter((x) => x > 1 && x < 300).map((x) => (x - lefts.at(-1)) * z);
    check("in whole window pixels from where it ends", rest.length > 5 && rest.every((x) => Math.abs(x - Math.round(x)) < 0.01), rest);
    check("and its last step is a small one", Math.abs(lefts.at(-1) - lefts.findLast((x) => Math.abs(x - lefts.at(-1)) > 0.01)) <= 2, lefts.slice(-4));
    check("it is at rest at the window's edge", Math.abs(drawn.at(-1).right - end) < 0.01 && clean(), drawn.at(-1));
  }
}
zoom = 1;

// a core that holds sizes back: only the sidebar is resized, and the terminal keeps to the window's edge
for (const z of [0.8, 1, 1.25]) {
  zoom = z;
  holds = 0;
  await fresh({ px: 300 });
  for (const [what, back] of [["closing", 1], ["opening", -1]]) {
    drawn = [];
    await press();
    const lefts = drawn.map((d) => d.left);
    check(`zoom ${z}, held, ${what}: the terminal always ends at the window's edge`, drawn.length > 5 && drawn.every((d) => Math.abs(d.right - 1200 / z + 8) < 0.01), drawn);
    check("its left edge goes one way", lefts.every((x, i) => !i || (x - lefts[i - 1]) * back <= 0.01), lefts);
  }
  check("sizes were held at each start and let go at each end, and the sheet was left alone", held.join() === "600,30,600,30" && clean() && !side().hidden && side().size.px === 300 && !sent.some(([, a]) => a.id === "sheet"), sent);
  await press(60);
  await press();
  check("turned back in the middle it opens again, held anew", held.slice(4).join() === "600,600,30" && !side().hidden && side().size.px === 300 && clean());
}
zoom = 1;
holds = 2;
await fresh({ px: 300 });
await press();
check("an older core gets the slide with one new width", held.join() === "600" && side().hidden && sheets.length === 2, sheets);
holds = 0;
const { panes } = world;
for (const [tab, asked] of [["one", 0], ["three", 1]]) {
  world.panes = panes.map((p) => (p.tab === tab ? { ...p, terminal: "studio/t1" } : p));
  await fresh({ px: 300 });
  await press();
  check(asked ? "one in another tab does not matter" : "so does a tab with a terminal on another machine", held.length === asked * 2 && side().hidden && (sheets.length === 2) === !asked, sheets);
}
world.panes = panes;
await fresh({ px: 300 });
world.options = { ...world.options, reduce_motion: "on" };
await press();
check("without motion nothing is held", held.length === 0 && side().hidden);
await fresh({ px: 300, change: (l) => { l.gap = 6; } });
await press();
check("a plain hide lets the sizes go at once", side().hidden && held.join() === "600,30");
await fresh({ px: 300 });
await press(60);
await start();
await wait(20);
check("so does a mod that starts in the middle of a slide", side().hidden && held.join() === "600,30");
slow = 80;
await fresh({ px: 300 });
await press(800);
check("a core that answers late lets go later", side().hidden && held.join() === "600,80", held);
slow = 25;
const many = [];
for (let gap = 150; gap <= 300; gap += 2) {
  await fresh({ px: 300 });
  await press(gap);
  await press(1500);
  if (loose.length > 2 || side().hidden || side().size.px !== 300 || !clean() || held.at(-1) !== "30") many.push([gap, loose.length, held.join()]);
}
check("a second press near the end of a slide keeps its own hold", !many.length, many);
slow = 0;
await fresh({ px: 300 });
frozen = true;
const from = clock.now;
for (let i = 0; i < 4; i++) await press(95);
await wait(300);
check("presses do not queue up behind a core that does not answer", !side().hidden && clean() && loose.at(-1) - from < 900 && held.filter((ms) => ms === "600").length === 1, [loose.map((t) => t - from), held]);
frozen = false;
held = [];
await press();
check("it is left alone for a while", side().hidden && !held.length, held);
await wait(5000);
await press();
check("then asked again", !side().hidden && held.join() === "600,30", held);
await fresh({ px: 300 });
holds = 2;
await press(60);
holds = 0;
await press();
check("a hold that came too late for its slide is let go", !side().hidden && clean() && held.join() === "600,600,30", held);
await fresh({ px: 300 });
await press(60);
tree().gap = 6;
await press();
check("a slide that is cut short lets go of the newer hold", !side().hidden && held.join() === "600,600,30", held);
core = "/gone";
holds = 2;
await fresh({ px: 300 });
await press();
holds = 0;
await press();
check("a core that is gone gets today's slide, and a hold it may have heard is ended", !side().hidden && clean() && cores.at(-1) === "/gone" && held.at(-1) === "30", [cores, held]);
core = "/new";
await press();
cores = [];
await press();
check("its path is looked up again", cores.length === 2 && cores.every((c) => c === "/new"), cores);
core = null;
holds = null;

await fresh({ px: 300, hidden: true });
await press(60);
await press();
check("opening turned back does not resize the terminal", side().hidden && clean() && sheets.length === 1, sheets);
await fresh({ px: 300.5 });
await press();
await press();
check("a width that is not whole comes to an end too", !side().hidden && side().size.px === 300.5 && clean(), side().size);

await fresh({ px: 300 });
await press();
size = { width: 340, height: 700 };
await wait(500);
sheets = [sheet()];
await press();
check("a window of 340 opens it at 280, in one step for the terminal", side().size.px === 280 && sheets.length === 2, sheets);
await press();
size = { width: 300, height: 700 };
await wait(500);
await press();
check("one of 300 at 240", side().size.px === 240 && !side().hidden, side().size.px);
size = { width: 1200, height: 700 };
await wait(1200);
draw();
check("a wide one gives it the width it had first", side().size.px === 300 && world.shared["dactyl.sidebar.state"].px === 300, side().size.px);

await fresh({ px: 300, hidden: true });
draw();
answer("layout");
await wait(60);
size = { width: 500, height: 700 };
view.fold.resized();
await wait(5);
check("the window's own fold keeps out of a slide", Boolean(world.shared[motion.SIDE]) && !world.shared["dactyl.sidebar.folded"] && !side().hidden);

for (const [what, when] of [["at once", 1], ["in the middle", 60], ["near the end", 130]]) {
  for (const name of ["layout.hide", "layout.toggle"]) {
    await fresh({ hidden: true, px: 310 });
    draw();
    answer("layout");
    await wait(when);
    // the window runs commands in the order it got them
    command(name, { id: "sidebar" });
    await wait(600);
    draw();
    await wait(5);
    check(`${name} ${what} while it opens stands`, side().hidden && clean() && side().size.px === 310 && world.shared["dactyl.sidebar.state"].hidden, side());
  }
}
await fresh({ hidden: true, px: 310 });
await press(60);
world.options = { ...world.options, sidebar: "hidden" };
draw();
await wait(30);
check("so does, at once, the choice of a hidden sidebar in the settings", side().hidden && clean() && side().size.px === 310);
await wait(600);
await press(60);
world.options = { ...world.options, sidebar: "left" };
await press(60);
world.shared["dactyl.sidebar.option"] = "hidden";
world.options = { ...world.options, tab_numbers: true };
draw();
await wait(600);
check("and the choice of a shown one while it closes", !side().hidden && clean() && side().size.px === 310);

await fresh({ px: 310 });
draw();
answer("layout");
await wait(40);
command("layout.hide", { id: "sidebar" });
await wait(20);
await press();
check("hidden while it closes, then asked for: it opens", !side().hidden && side().size.px === 310 && clean());

for (const gap of [150, 160, 170, 180, 190, 200, 210, 220, 230, 240]) {
  await fresh({ px: 310 });
  draw();
  answer("layout");
  await wait(gap);
  await press();
  check(`pressed again ${gap} ms later: open at the width it had`, !side().hidden && side().size.px === 310 && clean(), side());
}

const own = {
  "no sheet": (l) => { seek(l, "sheet").id = "content"; },
  "a bar over the whole window": (l) => {
    const work = seek(l, "work");
    const tabs = work.children.shift();
    Object.assign(l, { type: "column", children: [tabs, { id: "low", type: "row", divider: { width: 1 }, children: l.children }] });
  },
  "a gap": (l) => { l.gap = 6; },
  "a sheet of a fixed width": (l) => { seek(l, "sheet").size = { px: 500 }; },
};
for (const [name, change] of Object.entries(own)) {
  await fresh({ change });
  const kept = JSON.stringify(at("sheet")?.size);
  sent = [];
  await press();
  check(`an own layout with ${name}: plain hide`, side().hidden && side().size.px === 272 && sent.length === 1 && sent[0][0] === "layout.hide", sent);
  await press();
  check("and plain show", !side().hidden && side().size.px === 272 && sent.length === 2 && sent[1][0] === "layout.show" && JSON.stringify(at("sheet")?.size) === kept, sent);
}

await fresh({ px: 310 });
await press(60);
await start();
await wait(20);
check("a mod that starts in the middle of a slide ends it", side().hidden && side().size.px === 310 && clean(), side());

await fresh({ px: 310 });
at("sheet").size = { px: 700 };
world.shared[motion.LOOSE] = { dactyl: 1 };
await wait(1000);
check("the next look takes a width that a slide left", clean() && !("dactyl" in world.shared[motion.LOOSE]));
at("sheet").size = { px: 700 };
await wait(1000);
check("and leaves one that none did", at("sheet").size.px === 700);

await fresh({ px: 310 });
await press(60);
world.shared.layout = "dactyl-frost";
check("a slide belongs to its layout", motion.sliding() === null);
sent = [];
await wait(20);
check("it ends when the layout is switched, without a step in the other", side().hidden && side().size.px === 310 && steps() === 1, sent);
world.shared.layout = "dactyl";
await wait(1000);
check("the one it began in is mended when it is back", clean());

await fresh({ px: 310 });
await press(60);
const sidebar = new Sidebar();
sidebar.init({}, cxFor(live));
const panel = byId(sidebar.render(cxFor(live)), "dactyl-studio");
check("the sidebar draws its content at full width from the moving edge", last(panel, "w") === 310 && last(panel, "right") === 0 && last(panel, "opacity") === 0);
finish();
