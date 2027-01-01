// run: node clients/linux/tools/test-motion.mjs
// draws the real top bar and sidebar against stand-ins for herdr-app, then reads back what they asked for
import { readFileSync } from "node:fs";
import { check, fakeClock, fakeHost, finish } from "./harness.mjs";

const here = new URL("..", import.meta.url).pathname;
const load = fakeHost({
  "topbar.js": "mods/dactyl-topbar/main.js", "names.js": "mods/dactyl-topbar/names.js", "sidebar.js": "mods/dactyl-studio-sidebar/main.js", "welcome.js": "mods/dactyl-welcome/main.js",
  "header.js": "mods/dactyl-pane-header/main.js",
});

const theme = { chrome: "#101010", raised: "#202020", hover: "#303030", selected: "#404040", background: "#000000", foreground: "#ffffff", muted: "#999999", dim: "#777777", needs: "#ff7a59", failed: "#f2615a", done: "#6fcf97", accent: "#2f6fd6", border: "#333333" };
const program = { key: "claude", name: "Claude Code", agent: true };
const tab = (id, index) => ({ id, index, name: id, active: index === 0 });
const world = { options: {}, shared: {}, spaces: [], agents: [], panes: [] };
globalThis.H = {
  keys: () => [],
  theme: () => theme, layoutOptions: () => world.options, layout: () => ({}), layouts: () => [], settings: () => ({}), themes: () => [],
  shared: (k) => world.shared[k] ?? null, setShared: (k, v) => { world.shared[k] = v; },
  spaces: () => world.spaces, panes: () => world.panes, agents: () => world.agents, terminals: () => world.terminals ?? [], machines: () => [],
  focused: () => null, window: () => ({ visible: true, active: true, ...world.window, platform: "linux", buttons: false }), checking: () => true,
  home: () => "/h", appHome: () => "/a", props: () => ({}), updates: () => null,
  nextCommand: () => new Promise(() => {}), exec: async () => ({ code: 1, stdout: "", stderr: "" }), readTextFile: async () => null, writeTextFile: async () => {},
  run: () => {}, openOverlay: () => "", closeOverlay: () => {}, notify: () => {}, fetch: async () => null,
};

const clock = fakeClock();
const { timers } = clock;
const cx = { notify() {}, spawn() {}, focus_handle: () => ({ focus() {}, is_focused: () => false }), timer: { after: clock.after, every: () => {} } };
const pass = (ms) => clock.pass(ms, cx);

const motion = await load("dactyl-motion.js");
const icons = await load("dactyl-icons.js");
const bar = await load("dactyl-bar.js");

const walk = (node, seen = []) => {
  if (!node || typeof node !== "object") return seen;
  seen.push(node);
  for (const k of node.kids) walk(k, seen);
  return seen;
};
const idOf = (n) => n.calls.find((c) => c[0] === "id")?.[1];
const has = (n, name) => n.calls.some((c) => c[0] === name);
const moving = (tree) => walk(tree).filter((n) => ["loop", "spin", "frames", "spring", "transition"].some((m) => has(n, m)));
const last = (el, name) => el.calls.filter((c) => c[0] === name).at(-1)?.[1];
const byId = (tree, id) => walk(tree).find((n) => idOf(n) === id);

// the pure parts
check("reduce motion on wins over the desktop", motion.reducedBy("on", false) === true);
check("reduce motion off wins over the desktop", motion.reducedBy("off", true) === false);
check("follow system follows it", motion.reducedBy("system", true) && motion.reducedBy(undefined, true) && !motion.reducedBy("system", undefined));
check("the portal's answer is read", motion.systemReduced("(<uint32 1>,)", "") && !motion.systemReduced("(<uint32 0>,)", "false"));
check("gnome's switch is used without a portal", motion.systemReduced("", "false\n") && !motion.systemReduced("", "true\n") && !motion.systemReduced("", ""));
const arrange = await load("dactyl-arrange.js");
check("a changed choice is copied to the other layouts", arrange.motionChange({ name: "dactyl", value: "system" }, "dactyl", "on"));
check("switching layouts does not copy anything", !arrange.motionChange({ name: "dactyl", value: "on" }, "dactyl-glass", "system") && !arrange.motionChange(null, "dactyl", "on"));
for (const name of arrange.LAYOUTS) {
  const o = JSON.parse(readFileSync(`${here}layout/${name}.json`, "utf8")).options.reduce_motion;
  check(`${name}: has the choice, following the system by default`, o?.default === "system" && o.choices.map((c) => c.value).join() === "system,off,on");
}

// icon edges
for (const h of [18, 20, 24]) {
  const cards = icons.stackCards(3, h);
  const all = [cards.ring, ...Object.values(cards.front), ...cards.behind.flatMap((c) => Object.values(c))];
  check(`stack at ${h}: whole pixels`, all.every(Number.isInteger) && cards.ring >= 1);
}
check("a see-through row gets no ring around the cards", icons.ringOf("#FFFFFF1A", "#1E1F239C").card === "#00000000" && icons.ringOf("#FFFFFF1A", "#1E1F239C").dot === "#1E1F23");
check("a solid row gets its own color", icons.ringOf("#202020", "#101010").card === "#202020");
const boxes = (tree) => walk(tree).filter((n) => has(n, "absolute") && has(n, "bg"));
check("a lone icon has no ring to mismatch the row", boxes(icons.stack([program], 24)).length === 0 && boxes(icons.deck([program], 20)).length === 0);

// a plugin block's pane
{
  world.terminals = [{ address: "tp", labels: { "dactyl.block": "Clock" } }, { address: "ts" }];
  const pane = { terminal: "tp", title: "tp", program: { key: "program", name: "sh" } };
  const read = icons.asBlock(pane);
  check("a plugin block's pane reads as a block", read.program.key === "dactyl-block" && read.program.name === "Clock" && read.program.icon.endsWith("lua-block.svg"));
  check("and takes the block icon", icons.paneProgram(pane).key === "dactyl-block");
  check("its tab is called by the block's title", icons.tabLabel({ named: false }, pane) === "Clock");
  check("a named tab keeps its name", icons.tabLabel({ named: true, name: "logs" }, pane) === "logs");
  for (const [title, name] of [["\u03c0 - shop", "Pi"], ["\u03c0 - Fix the login - shop", "Fix the login"], ["\u03c0 >", "Pi"], ["\u03c0 > shop", "Pi"],
    ["\u03c0 > Fix the login", "Fix the login"], ["\u03c0 \u2819 Fix the login", "Fix the login"], ["\u03c0 ! Fix the login", "Fix the login"],
    ["\u03c0: Fix the login", "Fix the login"], ["w \u03c0-work > Fix - the login", "Fix - the login"], ["\u2733 Fix the login", "Fix the login"]]) {
    const got = icons.tabLabel({ named: false }, { terminal: "ts", title, cwd: "/h/shop", program: { key: "pi", name: "Pi", agent: true } });
    check(`a tab whose title is ${title} is called ${name}`, got === name, got);
  }
  check("another pane is left alone", icons.asBlock({ terminal: "ts", program: pane.program }).program.name === "sh" && icons.asBlock(null) === null);

  const argv = ["python3", "-B", "/x/rex-lua/plugins.py", "run", "example.demo.flaky", "--title", "Flaky", "--config", "/c"];
  world.terminals = [{ address: "tn", argv, labels: {} }];
  const fresh = { terminal: "tn", title: "tn", program: { key: "python", name: "Python" } };
  check("before the block labels itself it reads as its arguments say", icons.asBlock(fresh).program.name === "Flaky" && icons.tabLabel({ named: false }, fresh) === "Flaky");
  check("a name the person gave still wins", bar.paneLabel(icons.asBlock({ ...fresh, name: "mine" })) === "mine");
  world.terminals = [{ address: "tn", argv, labels: { "dactyl.block": "Renamed" } }];
  clock.now += 200;
  check("the label wins over the arguments", icons.asBlock(fresh).program.name === "Renamed");
  const early = { terminal: "tq", title: "tq", program: { key: "shell", name: "Shell", shell: true } };
  world.shared["dactyl.blocks.starting"] = { title: "Flaky", at: Date.now(), before: ["ts"] };
  check("a pane the window just asked for is named before its terminal is listed", icons.asBlock(early).program.name === "Flaky");
  check("a pane that was already there is not", icons.asBlock({ ...early, terminal: "ts" }).program.name === "Shell");
  world.shared["dactyl.blocks.starting"] = { title: "Flaky", at: Date.now() - 5000, before: [] };
  check("nor is one long after", icons.asBlock(early).program.name === "Shell");
  delete world.shared["dactyl.blocks.starting"];
  world.terminals = [];
}

// rows: opening, closing, moving
{
  const s = new motion.Slots();
  const items = (...ids) => ids.map((id) => ({ id, data: id }));
  const phases = () => s.list.map((e) => `${e.id}:${e.phase}`).join(" ");
  s.update("a", items("x", "y"), cx);
  check("nothing moves on window start", phases() === "x:live y:live");
  clock.now += 5000;
  for (const id of ["x", "y"]) s.measured(id, 100, cx);
  s.update("a", items("x", "y", "z"), cx);
  check("a new tab starts with no width", phases() === "x:live y:live z:enter");
  s.measured("z", 80, cx);
  check("and grows once measured", s.list[2].phase === "grow");
  pass(400);
  s.update("a", items("x", "z"), cx);
  check("a closed tab stays to shrink", phases() === "x:live y:exit z:live");
  pass(30);
  check("then shrinks", s.list[1].phase === "shrink");
  pass(400);
  check("then is gone", phases() === "x:live z:live");
  s.update("a", items("z", "x"), cx);
  check("a moved tab starts where it was", s.list.map((e) => `${e.phase} ${e.by}`).join() === "shift 100,shift -80");
  pass(30);
  check("then slides", s.list.every((e) => e.phase === "slide"));
  pass(400);
  s.update("b", items("q"), cx);
  check("another session is just shown", phases() === "q:live");
  s.update("b", items("q", "r"), cx, true);
  check("hidden or reduced, nothing moves", phases() === "q:live r:live");
  for (let i = 0; i < 10; i++) s.update("b", items("q", "r", ...Array.from({ length: i + 1 }, (_v, n) => `n${n}`)), cx);
  pass(1000);
  check("ten opened at once all settle", s.list.length === 12 && s.list.every((e) => e.phase === "live"));
}

// the hop settles
{
  const h = new motion.Hops();
  clock.now += 5000;
  h.see("t", "blocked", cx);
  check("no hop for what was already there", timers.length === 0);
  h.see("t", "working", cx);
  h.see("t", "blocked", cx);
  pass(20);
  check("it hops when it starts to need you", h.up.has("t"));
  pass(2000);
  check("and then rests", !h.up.has("t") && timers.length === 0);
}

// the drawn mods
const spaces = [
  { id: "s1", name: "shop", active: true, index: 0, folder: "/h/shop", tabs: [tab("one", 0), tab("two", 1)] },
  { id: "s2", name: "blog", active: false, index: 1, folder: "/h/blog", tabs: [tab("three", 0)] },
];
const panes = ["one", "two", "three"].map((id) => ({ pane: `p-${id}`, tab: id, terminal: `t-${id}`, program, focused: id === "one" }));
const agent = (id, space, status) => ({ address: `t-${id}`, tab: id, space, status, space_name: space, program });
const Topbar = (await load("topbar.js")).default;
const Sidebar = (await load("sidebar.js")).default;

const draw = (View) => {
  const view = new View();
  view.init({}, cx);
  return () => view.render(cx);
};
world.spaces = spaces;
world.panes = panes;
world.options = { bar_tabs: "always", reduce_motion: "off" };
world.agents = [agent("one", "s1", "working"), agent("two", "s1", "idle"), agent("three", "s2", "idle")];
const views = { bar: draw(Topbar), side: draw(Sidebar) };
for (const v of Object.values(views)) v();
clock.now += 5000;
world.agents = [agent("one", "s1", "working"), agent("two", "s1", "blocked"), agent("three", "s2", "blocked")];
for (const v of Object.values(views)) v();
check("with motion on, something moves", moving(views.bar()).length > 0 && moving(views.side()).length > 0);
pass(2000);

const settled = views.side();
const clipped = walk(settled).filter((n) => has(n, "overflow_hidden") && /-body$|^tabs-s1$/.test(idOf(n) ?? ""));
check("open folds do not cut the icons off", Boolean(byId(settled, "tabs-s1")) && clipped.length === 0);
check("a folded session's tabs stay clipped", has(byId(settled, "tabs-s2"), "overflow_hidden"));
check("no icon loops for ever", moving(settled).every((n) => !n.calls.some((c) => c[0] === "loop" && c[1] === "top")));

// a closing row is drawn again from what it was, and herdr-app takes each element only once
const redraws = () => { try { for (let i = 0; i < 3; i++) { views.side(); views.bar(); pass(30); } return true; } catch (e) { console.log(e.message); return false; } };
world.spaces = [{ ...spaces[0], tabs: [tab("one", 0), tab("two", 1), tab("five", 2)] }, spaces[1]];
redraws();
pass(2000);
redraws();
world.spaces = spaces;
check("a closing tab can be drawn while it closes", redraws());
pass(2000);
world.spaces = [spaces[0]];
check("a closing session can be drawn while it closes", redraws());
pass(2000);
world.spaces = spaces;
redraws();
pass(2000);

// a folded session's rows are not built, and are there again when it opens
{
  const rows = () => walk(byId(views.side(), "tabs-s1")).map(idOf).filter((id) => /^tab-(?!back|x)/.test(id ?? ""));
  const slots = () => walk(byId(views.side(), "tabs-s1")).filter((n) => /^slot-/.test(idOf(n) ?? ""));
  const fold = (list = world.spaces) => {
    const button = byId(views.side(), "fold-s1");
    world.spaces = list;
    button.calls.find((c) => c[0] === "on_click")[1]({}, { ...cx, stop_propagation() {} });
  };
  const height = () => last(byId(views.side(), "tabs-s1"), "h");
  for (const motionOption of ["off", "on"]) {
    const name = motionOption === "on" ? "reduce motion: " : "";
    world.options = { bar_tabs: "always", reduce_motion: motionOption };
    world.spaces = spaces;
    redraws();
    pass(2000);
    check(`${name}an open session lists its tabs`, rows().join() === "tab-one,tab-two");
    fold();
    check(`${name}they stay drawn while it closes`, rows().length === 2 && height() === 0);
    pass(1000);
    check(`${name}then the box is empty`, Boolean(byId(views.side(), "tabs-s1")) && slots().length === 0 && height() === 0);
    fold([{ ...spaces[0], tabs: [tab("one", 0), tab("two", 1), tab("six", 2)] }, spaces[1]]);
    check(`${name}it opens with every tab whole, one that came meanwhile too`, rows().join() === "tab-one,tab-two,tab-six" && height() === 90
      && slots().every((n) => !has(n, "h") && !has(n, "opacity")));
    pass(1000);
    fold();
    views.side();
    pass(1000);
    fold(spaces);
    check(`${name}and opens when a tab left at the same moment`, rows().join() === "tab-one,tab-two" && height() === 60);
    pass(1000);
  }
  world.options = { bar_tabs: "always", reduce_motion: "off" };
  world.shared["dactyl.sidebar.mode"] = "activity";
  views.side();
  world.spaces = [{ ...spaces[0], tabs: [tab("one", 0), tab("two", 1), tab("six", 2)] }, spaces[1]];
  views.side();
  delete world.shared["dactyl.sidebar.mode"];
  check("after activity the tabs are just there", rows().join() === "tab-one,tab-two,tab-six" && slots().every((n) => !has(n, "h")));
  world.spaces = spaces;
  redraws();
  pass(2000);
}

// the window stops a draw that takes too long, and each spaces() is a copy of the whole list
{
  const asked = (n) => {
    world.spaces = Array.from({ length: n }, (_v, i) => ({ ...spaces[1], id: `m${i}`, index: i, active: i === 0, tabs: [tab(`m${i}a`, 0), tab(`m${i}b`, 1)] }));
    const { spaces: list } = globalThis.H;
    let calls = 0;
    globalThis.H.spaces = () => { calls++; return list(); };
    draw(Sidebar)();
    globalThis.H.spaces = list;
    return calls;
  };
  check("more sessions do not ask for the session list more often", asked(40) === asked(4));
  world.spaces = spaces;
}

world.options = { bar_tabs: "always", reduce_motion: "on" };
world.agents = [agent("one", "s1", "working"), agent("two", "s1", "idle"), agent("three", "s2", "idle")];
for (const v of Object.values(views)) v();
world.agents = [agent("one", "s1", "working"), agent("two", "s1", "blocked"), agent("three", "s2", "blocked")];
for (const [name, v] of Object.entries(views)) check(`reduce motion: nothing in the ${name} moves`, moving(v()).length === 0 && timers.length === 0);
world.spaces = [{ ...spaces[0], tabs: [tab("one", 0), tab("two", 1), tab("four", 2)] }, spaces[1]];
check("reduce motion: a new tab is just there", moving(views.bar()).length === 0 && moving(views.side()).length === 0 && Boolean(byId(views.bar(), "tb-tab-four")));
world.options = { bar_tabs: "always", reduce_motion: "system" };
world.shared["dactyl.motion.system"] = true;
check("follow system: the desktop's choice applies", moving(views.bar()).length === 0 && moving(views.side()).length === 0);
const welcome = draw((await load("welcome.js")).default)();
check("reduce motion: the welcome card and mascot are still, eyes open", moving(welcome).length === 0 && walk(welcome).some((n) => has(n, "h") && n.calls.some((c) => c[0] === "h" && c[1] === 11)));
world.options = { reduce_motion: "off" };
check("the welcome moves otherwise", moving(draw((await load("welcome.js")).default)()).length > 0);

// working marks: each step redraws the window, so all of them step together, and only in a window in front
{
  const { workingDots } = await load("dactyl-status.js");
  const Header = (await load("header.js")).default;
  const was = { panes: world.panes, props: globalThis.H.props };
  world.panes = [{ pane: "p1", status: "working", program, cwd: "/h", focused: true }];
  globalThis.H.props = () => ({ pane: "p1" });
  const header = draw(Header);
  const marks = { dots: () => workingDots(theme), spinner: header };
  const steps = (tree) => walk(tree).flatMap((n) => n.calls.filter((c) => c[0] === "frames"));
  for (const [name, mark] of Object.entries(marks)) {
    const seen = steps(mark());
    check(`the ${name} move in shared steps, not 30 times a second`, seen.length > 0 && seen.every((c) => c[1].length === motion.STEPS && c[2] === motion.STEP)
      && !walk(mark()).some((n) => has(n, "loop") || has(n, "spin")));
  }
  const levels = (dot) => Array.from({ length: motion.STEPS }, (_, i) => dot.kids.filter((k) => k.calls.find((c) => c[0] === "frames")[1][i]).map((k) => last(k, "opacity")));
  const [first, middle, third] = workingDots(theme).kids.map(levels);
  check("a dot shows one brightness in each step", [first, middle, third].every((d) => d.every((shown) => shown.length === 1)));
  check("the middle dot is dim when the outer two are bright", first[3][0] === 1 && middle[3][0] === 0.3 && middle[0][0] === 1 && String(first) === String(third));
  const turns = steps(header()).map((c) => c[1].map((text) => text !== ""));
  check("the spinner shows one turn in each step", turns.length === motion.STEPS && turns[0].every((_, i) => turns.filter((t) => t[i]).length === 1));
  for (const [state, change] of [["unfocused", { active: false }], ["hidden", { visible: false }]]) {
    world.window = change;
    check(`in a window that is ${state} they hold still and stay drawn`, moving(marks.dots()).length === 0 && marks.dots().kids.length === 3 && moving(header()).length === 0
      && walk(header()).some((n) => n.kind === "svg" && String(n.args[0]).endsWith("spinner-0.svg")));
  }
  world.window = {};
  world.options = { reduce_motion: "off" };
  const { asleep } = await load("dactyl-status.js");
  const mascot = () => asleep(theme, "Nothing");
  const swing = steps(mascot());
  check("the sleeping mascot moves in slow steps, not 30 times a second", swing.length === 5 && swing.every((c) => c[1].length === motion.SLOW_STEPS && c[2] === motion.SLOW_STEP)
    && !walk(mascot()).some((n) => has(n, "loop") || has(n, "spin")));
  check("and shows its marks at one height in each step", swing[0][1].every((_, i) => swing.filter((c) => c[1][i]).length === 1));
  for (const [name, change, option] of [["an unfocused window", { active: false }, "off"], ["a hidden window", { visible: false }, "off"], ["reduce motion", {}, "on"]]) {
    world.window = change;
    world.options = { reduce_motion: option };
    check(`${name}: it holds still`, moving(mascot()).length === 0 && walk(mascot()).filter((n) => has(n, "bg")).length > 10);
  }
  world.window = {};
  world.options = { reduce_motion: "on" };
  check("reduce motion: they hold still in front too", moving(marks.dots()).length === 0 && moving(header()).length === 0);
  world.options = { reduce_motion: "off" };
  world.panes = was.panes;
  globalThis.H.props = was.props;
}

const { div } = await load("gpui.js");
const ran = [];
globalThis.H.run = (name) => ran.push(name);
timers.length = 0;
world.shared = {};

// overlays
{
  const a = new motion.Appear(cx, motion.MENU);
  const before = a.on(div());
  check("an overlay starts clear and a little low", last(before, "opacity") === 0 && last(before, "top") === motion.MENU.by);
  pass(30);
  const after = a.on(div());
  check("and ends in place", last(after, "opacity") === 1 && last(after, "top") === 0 && timers.length === 0);
  world.options = { reduce_motion: "on" };
  check("reduce motion: an overlay is just there", new motion.Appear(cx).on(div()).calls.length === 0 && timers.length === 0);
  world.options = { reduce_motion: "off" };
}

// the sidebar: one layout change per toggle
{
  globalThis.H.layout = () => ({ children: [{ id: "sidebar", size: { px: 272 } }, { id: "work" }] });
  const side = new motion.SideSlide();
  const left = () => last(side.on(div(), cx), "left");
  motion.toggleSide(true, cx);
  check("hiding slides out before the column closes", left() === -272 && ran.length === 0);
  pass(motion.SIDE_OUT + 10);
  check("then closes it once", ran.join() === "layout.hide");
  ran.length = 0;
  motion.toggleSide(false, cx);
  check("showing opens the column at once, content still away", ran.join() === "layout.show" && left() === -272);
  pass(30);
  check("then slides in", left() === 0);
  ran.length = 0;
  for (let i = 0; i < 6; i++) { motion.toggleSide(true, cx); clock.now += 5; }
  pass(1000);
  check("an even run of quick toggles leaves it shown", ran.length === 0 && left() === 0);
  for (let i = 0; i < 5; i++) { motion.toggleSide(true, cx); clock.now += 5; }
  pass(1000);
  check("an odd run hides it once", ran.join() === "layout.hide");
  ran.length = 0;
  globalThis.H.layout = () => ({ children: [{ id: "work" }, { id: "sidebar", size: { px: 272 } }] });
  motion.toggleSide(true, cx);
  check("on the right it leaves to the right", left() === 272);
  pass(1000);
  ran.length = 0;
  world.options = { reduce_motion: "on" };
  motion.toggleSide(true, cx);
  check("reduce motion: hidden at once, nothing pending", ran.join() === "layout.hide" && timers.length === 0 && side.on(div(), cx).calls.length === 0);
}

finish();
