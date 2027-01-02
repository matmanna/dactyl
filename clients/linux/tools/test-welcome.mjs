// run: node clients/linux/tools/test-welcome.mjs
// the welcome page and its opening against stand-ins for herdr-app and for setup/bring-over.py
import { readFileSync, readdirSync } from "node:fs";
import { check, eq, fakeClock, fakeHost, finish } from "./harness.mjs";

const theme = { chrome: "#101010", background: "#000000", foreground: "#ffffff", muted: "#999999", dim: "#777777", failed: "#f2615a", done: "#6fcf97", accent: "#2f6fd6", border: "#333333" };
const colors = { ...theme, cursor: "#ffffff" };
const NAMES = ["dactyl", "dactyl-light", "dactyl-glass", "dactyl-gruvbox-dark", "dactyl-rose-pine", "dactyl-alpine-milk", "dactyl-merino-dark", "dactyl-nord"];
const themesOf = (...more) => [...NAMES, ...more].map((name) => ({ name, light: /light|milk/.test(name), colors: { ...colors, background: `#0000${String(10 + [...NAMES, ...more].indexOf(name))}` } }));

let world, ran, applied, files, found, answers;
const shown = () => world.spaces.find((s) => s.active);
const focusedPane = () => world.panes.find((p) => p.tab === shown()?.tabs.find((t) => t.active)?.id);
let made = 0;
let bound = 0;
const newTab = (space, mod) => {
  const id = `t${++made}`;
  for (const t of space.tabs) t.active = false;
  space.tabs.push({ id, active: true });
  world.panes.push({ pane: `p${made}`, tab: id, mod: mod ?? null, program: { key: "shell" } });
};
const newSpace = (name, active = true) => {
  if (active) for (const s of world.spaces) s.active = false;
  const space = { id: `s${++made}`, name: name ?? "~", active, tabs: [] };
  world.spaces.push(space);
  newTab(space);
  return space;
};
const dropTab = (id) => {
  world.panes = world.panes.filter((p) => p.tab !== id);
  for (const s of world.spaces) {
    s.tabs = s.tabs.filter((t) => t.id !== id);
    if (s.tabs.length && !s.tabs.some((t) => t.active)) s.tabs[0].active = true;
  }
  world.spaces = world.spaces.filter((s) => s.tabs.length);
  if (world.spaces.length && !shown()) world.spaces[0].active = true;
};
const COMMANDS = {
  "space.new": (a) => newSpace(a.name), "tab.new": (a) => newTab(world.spaces.find((s) => s.id === a.space) ?? shown(), a.mod),
  "tab.close": (a) => dropTab(a.id), "space.select": (a) => { for (const s of world.spaces) s.active = s.id === a.id; },
  "space.close": (a) => { for (const t of world.spaces.find((s) => s.id === a.id).tabs) dropTab(t.id); },
  "space.rename": (a) => { world.spaces.find((s) => s.id === a.id).name = a.name || "~"; },
  "app.theme": (a) => { world.theme = a.name; }, "pane.focus": () => {},
};
globalThis.window = { sessionStorage: { getItem: (k) => world.session[k] ?? null, setItem: (k, v) => { world.session[k] = v; } }, viewport_size: () => ({ width: 1200, height: 750 }) };
globalThis.H = {
  props: () => ({}), checking: () => false, appHome: () => "/app", home: () => "/h", theme: () => world.themes.find((t) => t.name === world.theme)?.colors ?? theme, themes: () => world.themes,
  run: (name, args = {}) => { ran.push([name, args]); COMMANDS[name]?.(args); return null; },
  // the window gives a new copy each time
  spaces: () => structuredClone(world.spaces), panes: () => world.panes.map((p) => ({ ...p, focused: p === focusedPane() })), agents: () => world.agents,
  machines: () => [{ layout: "ready" }], settings: () => JSON.parse(files["/app/settings.json"] ?? "{}"), layoutOptions: () => world.options, layout: () => ({}),
  shared: (k) => world.shared[k] ?? null, setShared: (k, v) => { world.shared[k] = v; }, window: () => ({ active: true, visible: true }),
  openOverlay: (o) => { ran.push(["overlay", o.mod]); return "o1"; }, closeOverlay: (o) => { ran.push(["closed", o]); }, notify: (n) => { ran.push(["notify", n.title]); }, nextCommand: () => new Promise(() => {}),
  readTextFile: async (path) => files[path] ?? null,
  writeTextFile: async (path, text) => { if (world.denied) throw new Error("Permission denied"); files[path] = text; return null; },
  exec: async (_cmd, args) => {
    if (args.includes("status")) return { code: 0, stdout: JSON.stringify({ overlays: world.overlays ?? [] }), stderr: "" };
    if (args[1] === "find") return { code: 0, stdout: JSON.stringify(found), stderr: "" };
    applied.push(args[2]);
    const said = answers[args[2]] ?? { state: "done" };
    said.does?.();
    return { code: 0, stdout: JSON.stringify({ item: args[2], ...said }) + "\n", stderr: "" };
  },
};

const clock = fakeClock();
const focus = { focused: true, focus() {}, is_focused: () => true };
const cx = {
  notify() {}, stop_propagation() {}, bind_keys: () => { bound++; }, focus_handle: () => focus, spawn: (fn) => { fn(cx); }, timer: { after: clock.after, every: clock.every },
  sleep: (ms) => new Promise((done) => clock.after(ms, done)),
};
const turn = async () => { for (let i = 0; i < 12; i++) await new Promise((done) => setImmediate(done)); };
const pass = async (ms) => { for (let left = ms; left > 0; left -= 20) { await turn(); clock.pass(20, cx); } await turn(); };

const load = fakeHost({
  "welcome.js": "mods/dactyl-welcome/main.js", "bring.js": "mods/dactyl-welcome/bring.js", "cards.js": "mods/dactyl-welcome/cards.js",
  "opening.js": "mods/dactyl-opening/main.js", "film.js": "mods/dactyl-opening/film.js", "header.js": "mods/dactyl-pane-header/main.js",
});
const { openWelcome, leaveWelcome, WelcomeWatch, WELCOME } = await load("dactyl-welcome.js");
const { sourcesOf, ready, away, summaryOf, planOf, progressOf } = await load("bring.js");
const { cardsOf } = await load("cards.js");
const Welcome = (await load("welcome.js")).default;

const item = (id, kind, more = {}) => ({ id, kind, state: "ready", chosen: true, count: 1, left: 1, names: [], ...more });
const herdr = { id: "herdr", name: "Herdr", items: [
  item("herdr.sessions", "sessions", { count: 2, left: 2 }), item("herdr.theme", "theme", { names: ["harbor"] }),
  item("herdr.keys", "keys", { left: 4, skipped: 2 }), item("herdr.machines", "machines", { names: ["box"], chosen: false }),
] };
const live = item("rex.sessions", "sessions", { count: 3, left: 3, ways: ["live", "copy"], way: "live" });
const config = { id: "rex.config", kind: "config", state: "automatic", names: [] };
const rex = { id: "rex", name: "Rex", items: [live, config] };
const asleep = { id: "rex", name: "Rex", items: [{ id: "rex.sessions", kind: "sessions", state: "no", why: "not-running", names: [] }, config] };
const setups = (...sources) => ({ version: 1, found: sources.length > 0, ready: 1, sources, unreadable: [] });

const reset = (sources = [], more = {}) => {
  world = { shared: { layout: "main" }, session: {}, options: {}, spaces: [], panes: [], agents: [], themes: themesOf(), theme: "dactyl", ...more };
  ran = []; applied = []; files = { "/app/dactyl/updater": "/share/setup/update.py" }; answers = {}; found = setups(...sources);
  clock.timers.length = 0;
};
const walk = (node, seen = []) => {
  if (!node || typeof node !== "object") return seen;
  seen.push(node);
  for (const k of node.kids ?? []) walk(k, seen);
  return seen;
};
const text = (tree) => walk(tree).flatMap((n) => n.kids.filter((k) => typeof k === "string"));
const start = async (page = new Welcome()) => {
  world.shared["dactyl.welcome.made"] = newSpace("Welcome").id;
  world.shared["dactyl.welcome.open"] = "alone";
  COMMANDS["tab.new"]({ mod: WELCOME });
  dropTab(shown().tabs[0].id);
  page.init({}, cx);
  page.size = { width: 1192, height: 660 };
  await turn();
  return page;
};
const press = async (page, ...keys) => {
  for (const key of keys) {
    page.render(cx);
    if (key === "tab") page.move(1);
    else page.key({ key }, cx);
    await pass(200);
  }
};
const spacesNow = () => world.spaces.map((s) => [s.name, s.tabs.map((t) => world.panes.find((p) => p.tab === t.id).mod ?? "terminal")]);

// what the rows say
{
  const [h, r] = sourcesOf(setups(herdr, rex));
  eq("a setup in one line, without what is not ticked", [summaryOf(h), summaryOf(r)], ["2 sessions, theme, 4 shortcuts", "3 live sessions, keys and actions"]);
  eq("sessions without names are counted", h.rows[0].detail, "2");
  eq("what is copied, in order", planOf([h, r]).map((p) => p.id), ["herdr.sessions", "herdr.theme", "herdr.keys", "rex.sessions"]);
  r.rows[0].way = "copy";
  eq("new shells are another item", [planOf([r]).map((p) => p.id), summaryOf(r)], [["rex.sessions:copy"], "3 sessions, keys and actions"]);
  eq("a choice stays when it looks again", sourcesOf(setups(rex), [r])[0].rows[0].way, "copy");
  const [off] = sourcesOf(setups(asleep));
  eq("Rex that does not run is said so and asks nothing", [summaryOf(off), ready([off]), away([off])], ["Not running", false, true]);
  const row = h.rows[0];
  eq("an item says how it goes", [
    progressOf(row, new Map(), "herdr.sessions"), progressOf(row, new Map([["herdr.sessions", { state: "done" }]])),
    progressOf(row, new Map([["herdr.sessions", { state: "failed", message: "no room" }]])),
  ], [{ state: "working" }, { state: "done" }, { state: "failed", text: "no room" }]);
}

// the cards
{
  const four = (...a) => cardsOf(...a).slice(0, 4).map((t) => t.name);
  eq("the first four themes", four(themesOf(), "dactyl"), ["dactyl", "dactyl-rose-pine", "dactyl-gruvbox-dark", "dactyl-alpine-milk"]);
  eq("one in use from further down comes first", four(themesOf(), "dactyl-nord")[0], "dactyl-nord");
  eq("Rex's own comes first after Rex", four(themesOf(), "dactyl", true)[0], "dactyl-merino-dark");
  check("one that was brought over is among them", four(themesOf("dactyl-my-harbor"), "dactyl-light").includes("dactyl-my-harbor"));
  check("glass forms are not offered", cardsOf(themesOf(), "dactyl").every((t) => t.name !== "dactyl-glass"));
}

// the opening's square covers the window, then ends on the icon
{
  const { T, PICTURES, pictureFor, square, lift, lid } = await load("film.js");
  const dir = new URL("../mods/dactyl-opening/", import.meta.url);
  const pixels = (name) => {
    const b = readFileSync(new URL(name, dir));
    const [w, h] = b.toString("latin1", 12, 16) === "VP8X" ? [b.readUIntLE(24, 3) + 1, b.readUIntLE(27, 3) + 1] : [b.readUInt16LE(26) & 0x3fff, b.readUInt16LE(28) & 0x3fff];
    return w * h;
  };
  const names = readdirSync(dir).filter((n) => n.endsWith(".webp"));
  eq("there is a picture for every stage and no other", names.sort(), [...PICTURES.map((n) => `icon-${n}.webp`), "mascot.webp", "sky.webp"].sort());
  eq("each stage has its size", PICTURES.map((n) => pixels(`icon-${n}.webp`)), PICTURES.map((n) => n * n));
  const all = names.reduce((sum, n) => sum + pixels(n), 0);
  check("the window keeps few pixels of them", all < 3.2e6, all);
  eq("the largest is drawn over a large window, the smallest at the end", [pictureFor(1200, 1.4), pictureFor(112, 1.4)], [1200, 224]);
  const icon = { x: 544, y: 110, size: 112 };
  const before = square(T.shrink, 1200, 750, icon), after = square(T.end, 1200, 750, icon);
  check("it covers the window before it shrinks", before.x <= 0 && before.y <= 0 && before.x + before.size >= 1200 && before.y + before.size >= 750, before);
  check("it ends where the page has its icon", ["x", "y", "size"].every((k) => Math.abs(after[k] - icon[k]) < 0.5), after);
  check("the mascot is up and awake by then", Math.abs(lift(T.shrink)) < 0.5 && lid(T.shrink) > 0.98);
}

{
  const Opening = (await load("opening.js")).default;
  const open = async (does, ms) => {
    reset();
    const view = new Opening();
    view.init({}, cx);
    await does(view);
    await pass(ms);
    return ran.filter((r) => r[0] === "closed").length;
  };
  eq("a window without a place for panes: the opening ends", await open(() => {}, 12000), 1);
  eq("a key ends it at once, one time", await open((view) => view.end(cx), 3000), 1);
}

// the opening fills the window at every zoom and shape, also when the window changes under it
{
  const Opening = (await load("opening.js")).default;
  const { T } = await load("film.js");
  const { PathBuilder, Background } = await load("gpui.js");
  const chain = new Proxy({}, { get: () => () => chain });
  PathBuilder.fill = PathBuilder.stroke = () => chain;
  Background.linear_gradient = Background.stop = () => null;
  const was = { viewport: window.viewport_size, layout: H.layout, files: files["/app/settings.json"] };
  let size;
  window.viewport_size = () => size;
  window.paint_path = () => new (class { absolute() { return this; } left() { return this; } top() { return this; } size_full() { return this; } })();
  H.layout = () => ({ content: { tab: {} } });
  const view = new Opening();
  reset();
  view.init({}, cx);
  view.there = new Set(["sky", "mascot", "icon-1200"]);
  // where the big pictures are, in window px
  const drawn = (t, zoom) => {
    view.t = t;
    return walk(view.render()).filter((n) => n.kind === "image").map((n) => Object.fromEntries(n.calls.map(([k, v]) => [k, v])))
      .filter((c) => c.left !== undefined && c.w > 100).map((c) => ({ x: c.left * zoom, y: c.top * zoom, w: c.w * zoom, h: c.h * zoom }));
  };
  const covers = (b) => b && b.x <= 0.5 && b.y <= 0.5 && b.x + b.w >= size.width - 0.5 && b.y + b.h >= size.height - 0.5 && Math.abs(b.w - b.h) < 0.5;
  const bare = [];
  for (const zoom of [0.5, 0.8, 1, 1.5]) {
    files["/app/settings.json"] = JSON.stringify({ zoom });
    // one view, as the window is resized while it plays
    for (const [width, height] of [[1235, 740], [2000, 400], [500, 900], [1600, 1000]]) {
      size = { width, height };
      for (const t of [0, T.flat]) if (!covers(drawn(t, zoom)[0])) bare.push([zoom, width, height, t]);
    }
  }
  eq("the picture covers the window, square, at every zoom, shape and size", bare, []);
  files["/app/settings.json"] = '{"zoom":0.8}';
  size = { width: 1200, height: 800 };
  eq("zoomed out, it lands in the middle of the place for panes", view.place(true)?.x, (1500 - 112) / 2);
  view.end(cx);
  await pass(200);
  Object.assign(window, { viewport_size: was.viewport });
  H.layout = was.layout;
  if (was.files === undefined) delete files["/app/settings.json"];
  else files["/app/settings.json"] = was.files;
}

// the sky is there at once, and the mascot moves as soon as its own picture is
{
  const Opening = (await load("opening.js")).default;
  const { T } = await load("film.js");
  const was = { layout: H.layout, paint: window.paint_path };
  let shapes = 0;
  window.paint_path = () => (shapes++, new (class { absolute() { return this; } left() { return this; } top() { return this; } size_full() { return this; } })());
  H.layout = () => ({ content: { tab: {} } });
  reset();
  const view = new Opening();
  view.init({}, cx);
  const pictures = () => walk(view.render()).filter((n) => n.kind === "image").map((n) => String(n.args[0]).split("/").pop());
  eq("the first frame draws the sky's colors and asks for the mascot only", [pictures(), shapes], [["mascot.webp"], 2]);
  await pass(100);
  eq("nothing moves without the mascot", view.t, 0);
  view.there.add("mascot");
  await pass(30);
  check("with it the rise begins", view.t > T.rise && view.t < T.rise + 0.06, view.t);
  const before = view.t;
  clock.now += 500;
  await pass(6);
  check("a busy window slows the rise and does not jump it", view.t - before < 0.08, view.t - before);
  view.end(cx);
  await pass(200);
  const bare = new Opening();
  bare.init({}, cx);
  await pass(2200);
  check("a mascot that never comes does not keep the sky away", walk(bare.render()).filter((n) => n.kind === "image").some((n) => String(n.args[0]).endsWith("sky.webp")));
  bare.end(cx);
  await pass(200);
  const slow = new Opening(), places = [];
  slow.place = (late) => (places.push(late), null);
  slow.init({}, cx);
  slow.there = new Set(["mascot", "sky", "icon-1200"]);
  for (let i = 0; i < 60 && !places.length; i++) { clock.now += 120; await pass(6); }
  eq("a slow rise leaves the page its time to say where the icon is", places[0], false);
  slow.end(cx);
  await pass(200);
  H.layout = was.layout;
  window.paint_path = was.paint;
}

// the page is laid out for the room it has at every zoom
{
  reset();
  const page = await start();
  const laid = (zoom) => {
    files["/app/settings.json"] = JSON.stringify({ zoom });
    page.size = { width: 1192 * zoom, height: 660 * zoom };
    return page.measure({ icon: true, gap: 0, blocks: [[200]], foot: 40 });
  };
  eq("the same room before zoom gives the same places", [laid(0.5), laid(0.8), laid(1.5), laid(3)], Array(4).fill(laid(1)));
  delete files["/app/settings.json"];
}

// the tab
reset();
cx.spawn(openWelcome);
await pass(200);
eq("a first start has the page and nothing else", spacesNow(), [["Welcome", [WELCOME]]]);
cx.spawn(openWelcome);
await pass(200);
eq("asking again shows the same page", spacesNow().length, 1);
cx.spawn((cx) => leaveWelcome(cx));
await pass(200);
eq("leaving gives a terminal, named after its folder", spacesNow(), [["~", ["terminal"]]]);
cx.spawn(openWelcome);
await pass(200);
cx.spawn((cx) => leaveWelcome(cx));
await pass(200);
eq("opened later, it goes without a trace", spacesNow(), [["~", ["terminal"]]]);

// a page left open by the last run, which herdr-app may drop with its session a little later
for (const [name, late] of [["with its session still there", false], ["whose session goes by itself", true]]) {
  const { welcomeOnce } = await fakeHost()("dactyl-welcome.js");
  reset([], { shared: { layout: "main", "dactyl.first_run": false, "dactyl.welcome.open": "alone" } });
  newSpace("Welcome");
  if (!late) { COMMANDS["tab.new"]({ mod: WELCOME }); dropTab(shown().tabs[0].id); }
  eq(`a page left open ${name}: no opening`, welcomeOnce(cx), false);
  await pass(300);
  if (late) dropTab(world.spaces[0].tabs[0].id);
  await pass(3000);
  eq(`a page left open ${name}: a terminal`, spacesNow(), [["~", ["terminal"]]]);
}

// another layout starts the top bar again in the same window, with the page open
{
  reset([], { shared: { layout: "dactyl", "dactyl.first_run": false } });
  newSpace("Welcome");
  (await fakeHost()("dactyl-welcome.js")).welcomeOnce(cx);
  COMMANDS["tab.new"]({ mod: WELCOME });
  world.shared["dactyl.welcome.open"] = true;
  const open = spacesNow();
  for (const look of ["dactyl-glass", "dactyl"]) {
    world.shared.layout = look;
    eq(`switched to ${look}: not a first start`, (await fakeHost()("dactyl-welcome.js")).welcomeOnce(cx), false);
    await pass(3000);
    eq(`switched to ${look}: the page stays`, spacesNow(), open);
  }
  reset([], { shared: { layout: "dactyl", "dactyl.first_run": true } });
  eq("a first start", (await fakeHost()("dactyl-welcome.js")).welcomeOnce(cx), true);
  world.shared.layout = "dactyl-glass";
  eq("it is still one after a switch", (await fakeHost()("dactyl-welcome.js")).welcomeOnce(cx), true);
  eq("and no longer after a restart", (await fakeHost()("dactyl-welcome.js")).welcomeOnce(cx), false);
}

// what someone else opens while the page comes and goes stays
const makeSpace = COMMANDS["space.new"];
reset();
COMMANDS["space.new"] = (a) => { newSpace("api"); makeSpace(a); };
cx.spawn(openWelcome);
await pass(200);
eq("a session made at the same moment stays", spacesNow(), [["api", ["terminal"]], ["Welcome", [WELCOME]]]);
reset();
COMMANDS["space.new"] = (a) => { makeSpace(a); world.panes.push({ pane: "split", tab: world.spaces[0].tabs[0].id, mod: null }); };
cx.spawn(openWelcome);
await pass(200);
COMMANDS["space.new"] = makeSpace;
eq("a first tab that was split stays", spacesNow(), [["Welcome", ["terminal", WELCOME]]]);
reset();
newSpace("Welcome");
cx.spawn(openWelcome);
await pass(200);
const watch = new WelcomeWatch();
watch.see(cx);
cx.spawn((cx) => leaveWelcome(cx));
await pass(100);
watch.see(cx);
await pass(400);
eq("a session the person named Welcome keeps its name", spacesNow(), [["Welcome", ["terminal"]]]);
reset();
newSpace("site");
cx.spawn(openWelcome);
await pass(200);
COMMANDS["tab.new"]({});
cx.spawn((cx) => leaveWelcome(cx));
await pass(200);
eq("only the page's own tab closes", spacesNow(), [["site", ["terminal", "terminal"]]]);

// nothing found
reset();
let page = await start();
eq("with nothing found the look comes first", [page.step, text(page.render(cx)).includes("Back")], ["look", false]);
await press(page, "tab", "right");
eq("an arrow picks the next theme at once", [world.theme, JSON.parse(files["/app/settings.json"]).appearance], ["dactyl-rose-pine", "dark"]);
page.choose("sidebar", "left", cx);
page.finish(cx);
await pass(300);
eq("a choice made just before closing is saved", JSON.parse(files["/app/settings.json"]).layouts?.dactyl, { sidebar: "left" });
eq("and a terminal is there", spacesNow(), [["~", ["terminal"]]]);

reset([], { denied: true });
page = await start();
page.choose("bar", "bottom", cx);
page.finish(cx);
await pass(300);
eq("a choice that cannot be saved does not keep the page open", spacesNow(), [["~", ["terminal"]]]);
check("and says so", ran.some((r) => r[0] === "notify" && r[1] === "Not saved"));

// a setup
let said;
const arrive = (...names) => () => { for (const n of names) newSpace(n, false); };
reset([herdr, rex]);
page = await start();
eq("a setup that is found comes first", page.step, "bring");
answers = { "herdr.sessions": { state: "done", does: arrive("site", "api") }, "rex.sessions": { state: "done", does: () => newSpace("lantern") } };
await pass(2000);
bound = 0;
await press(page, "enter");
await pass(1000);
check("tab is bound again, as shortcuts that came over made the window forget it", bound > 0);
eq("enter brings everything over, one after the other", applied, ["herdr.sessions", "herdr.theme", "herdr.keys", "rex.sessions"]);
check("the page comes back when Rex's sessions take its place", ran.some((r) => r[0] === "pane.focus"));
eq("then the look", page.step, "look");
COMMANDS["space.select"]({ id: world.spaces[0].id });
await press(page, "escape");
eq("escape goes back", page.step, "bring");
page.finish(cx);
await pass(300);
eq("done lands in the first session that came over", [shown().name, spacesNow().map((s) => s[0])], ["site", ["site", "api", "lantern"]]);

reset([herdr]);
page = await start();
answers = { "herdr.sessions": { state: "done", does: arrive("site", "api") } };
await press(page, "enter");
await pass(1000);
world.agents = [{ space: world.spaces.find((s) => s.name === "api").id }];
page.finish(cx);
await pass(300);
eq("or in one where an agent runs", shown().name, "api");

// a window that is being used, and one with many sessions to copy
reset([herdr]);
found = { ...found, in_use: true, large: 20 };
page = await start();
await pass(2000);
await press(page, "enter", "enter");
eq("in a used window Enter alone copies nothing", [applied, page.step], [[], "bring"]);

const many = { id: "term", name: "Herdr in the terminal", items: [item("herdr-terminal.sessions", "sessions", { count: 87, left: 87, terminals: 190 })] };
reset([many]);
found = { ...found, large: 20 };
page = await start();
await pass(2000);
await press(page, "enter");
const words = () => text(page.render(cx));
check("many sessions are asked about first, and the button names them", !applied.length && words().includes("This opens 190 terminals, and each starts a shell") && words().includes("Copy 87 sessions (190 terminals)"), words());
await press(page, "enter");
eq("Enter on the question cancels", [applied, page.confirm], [[], false]);
answers = { "herdr-terminal.sessions": { state: "stopped", count: 3 } };
page.bring(cx, true);
await pass(1000);
eq("a stopped copy stays on the page, and can be carried on", [applied, page.step, page.copying, page.lines.size], [["herdr-terminal.sessions"], "bring", false, 0]);

reset([herdr]);
page = await start();
answers = { "herdr.keys": { state: "failed", message: "Could not be copied" } };
await press(page, "enter");
await pass(1000);
said = text(page.render(cx));
eq("a failure stays on the page with its reason", [page.step, ...["Shortcuts: could not be copied", "Try again", "Continue"].map((x) => said.includes(x))], ["bring", true, true, true]);
applied = []; answers = {};
page.bring(cx);
await pass(1000);
eq("trying again copies only what failed", [applied, page.step], [["herdr.keys"], "look"]);

reset([herdr]);
page = await start();
await press(page, "tab", "space");
said = text(page.render(cx));
check("space takes the tick away", said.includes("Nothing chosen"), said);
await press(page, "tab", "enter");
eq("Choose opens the items", page.step, "from-herdr");
const clickBack = () => walk(page.render(cx)).find((n) => n.calls.some((c) => c[0] === "id" && c[1] === "welcome-back"))?.calls.find((c) => c[0] === "on_click")[1](null, cx);
clickBack();
await pass(300);
eq("its back button goes back", page.step, "bring");
check("the first page has none", clickBack() === undefined && !text(page.render(cx)).includes("Back"));
page.go("look", cx);
await pass(300);
eq("the look has one, once", text(page.render(cx)).filter((x) => x === "Back").length, 1);
clickBack();
await pass(300);
page.go("from-herdr", cx);
await pass(300);
page.at = null;
await press(page, "tab", "space", "escape", "enter");
await pass(600);
eq("only what is ticked is copied", applied, ["herdr.sessions"]);

const says = async (...sources) => {
  reset(sources);
  return text((await start()).render(cx)).find((x) => x.endsWith("comes with you"));
};
eq("the page says whose setup comes along", [await says(herdr), await says(herdr, { ...herdr, id: "ghostty", name: "Ghostty" }), await says(herdr, { ...herdr, id: "rex", name: "Rex" }, { ...herdr, id: "ghostty", name: "Ghostty" })],
  ["Your Herdr setup comes with you", "Your Herdr and Ghostty setup comes with you", "Your Herdr, Rex and Ghostty setup comes with you"]);

// plugins and machines
const more = { id: "rex", name: "Rex", items: [live, item("rex.plugins", "plugins", { names: ["me/clock"], chosen: false })] };
reset([herdr, more]);
page = await start();
page.go("from-herdr", cx);
await pass(300);
for (const r of page.sources[0].rows) r.on = false;
page.go("bring", cx);
await pass(300);
await press(page, "tab", "space");
eq("a tick on a source leaves machines out", page.sources[0].rows.filter((r) => r.on).map((r) => r.kind), ["sessions", "look", "keys"]);
reset([{ ...more, items: [more.items[1]] }]);
page = await start();
await press(page, "tab", "space");
eq("a source with only plugins opens its items", [page.step, page.sources[0].rows[0].on], ["from-rex", false]);

reset([herdr]);
page = await start();
page.render(cx);
page.key({ key: "enter", is_held: true }, cx);
await pass(300);
eq("a key held down from the opening copies nothing", applied, []);
page.bring(cx);
page.bring(cx);
await pass(1000);
eq("two quick presses copy once", applied, ["herdr.sessions", "herdr.theme", "herdr.keys"]);

reset([rex]);
page = await start();
page.go("look", cx);
await pass(300);
eq("someone from Rex starts in Merino Dark", world.theme, "dactyl-merino-dark");
reset([rex]);
page = await start();
world.shared["dactyl.welcome.open"] = true;
page.go("look", cx);
await pass(300);
eq("someone who opens the page later keeps their theme", world.theme, "dactyl");
reset([rex]);
files["/app/settings.json"] = '{"appearance":"dark"}';
page = await start();
page.go("look", cx);
await pass(300);
eq("unless they chose a look before", world.theme, "dactyl");

reset();
world.shared["dactyl.opening"] = { at: clock.now };
page = await start();
world.shared["dactyl.opening"] = null;
let taken = 0;
page.handle = { focus() { taken++; }, is_focused: () => true };
page.render(cx);
await pass(300);
check("an opening that ends before the page is drawn hands over the keyboard", taken > 0);

// asked for again, as the command palette does
{
  const props = globalThis.H.props;
  const films = () => ran.filter((r) => r[0] === "overlay" && r[1] === "dactyl-opening").length;
  const ask = async () => {
    globalThis.H.props = () => ({ overlay: "o2" });
    new Welcome().init({}, cx);
    globalThis.H.props = props;
    await pass(200);
  };
  reset();
  newSpace("site");
  await ask();
  eq("Welcome in the palette plays the opening and opens the page", [films(), spacesNow()], [1, [["site", ["terminal", WELCOME]]]]);
  await ask();
  eq("asking twice plays one opening", films(), 1);

  reset([herdr]);
  page = await start();
  page.go("look", cx);
  await pass(300);
  await ask();
  page.render(cx);
  await pass(100);
  eq("a page that is open goes back to the step with the icon", [films(), page.step, world.shared["dactyl.welcome.icon"]?.size > 0], [1, "bring", true]);
  const first = world.shared["dactyl.opening"].at;
  world.shared["dactyl.opening"] = world.shared["dactyl.welcome.icon"] = null;
  await ask();
  page.render(cx);
  await pass(100);
  eq("every opening hears where the icon is", [world.shared["dactyl.opening"].at > first, world.shared["dactyl.welcome.icon"]?.size > 0], [true, true]);

  reset([herdr]);
  page = await start();
  page.go("look", cx);
  await ask();
  await pass(300);
  page.render(cx);
  eq("asked while the page turns, it goes back after", page.step, "bring");

  reset([], { options: { reduce_motion: "on" } });
  newSpace("site");
  await ask();
  eq("reduce motion: the page opens without it", [films(), spacesNow()], [0, [["site", ["terminal", WELCOME]]]]);
}

reset([], { overlays: ["dactyl-palette"] });
page = await start();
await pass(2000);
let has = false;
page.handle = { focus() { has = true; }, is_focused: () => has };
await pass(1000);
eq("the page leaves the keyboard to what is over it", has, false);
world.overlays = ["dactyl-toast"];
await pass(1000);
eq("and takes it back after", has, true);

{
  const Header = (await load("header.js")).default;
  globalThis.H.props = () => ({ pane: world.panes[0].pane });
  let stopped = 0;
  new Header().render({ spawn() {} }).calls.find((c) => c[0] === "on_mouse_down")[2](null, { stop_propagation() { stopped++; } });
  globalThis.H.props = () => ({});
  eq("a press on the empty header leaves the keyboard on the page", stopped, 1);
}

reset([], { options: { reduce_motion: "on" } });
page = await start();
check("reduce motion: the page is still", walk(page.render(cx)).every((n) => !n.calls.some((c) => ["spring", "transition"].includes(c[0]))));

finish();
