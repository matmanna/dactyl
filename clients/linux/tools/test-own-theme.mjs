// run: node clients/linux/tools/test-own-theme.mjs
import { check, eq, fakeClock, finish, fakeHost } from "./harness.mjs";

const mod = "mods/dactyl-own-theme/";
const load = fakeHost({ "main.js": `${mod}main.js`, "model.js": `${mod}model.js`, "apply.js": `${mod}apply.js` });
const m = await load("model.js");

const found = ["now/dark", "own/Pine Desk", "own/Paper Boat", "shipped/Alba", "shipped/Paper", "shipped/Zinc"].map((id) => ({ id, name: id === "now/dark" ? "Pine Desk" : id.split("/")[1], light: false, colors: {} }));
const names = (groups) => groups.map((g) => [g.title, g.items.map((i) => i.name)]);
eq("the themes in use come first", names(m.groupsOf(found, "")), [["In use in Ghostty", ["Pine Desk"]], ["Your Ghostty themes", ["Pine Desk", "Paper Boat"]], ["Shipped with Ghostty", ["Alba", "Paper", "Zinc"]]]);
eq("the filter drops empty groups", names(m.groupsOf(found, "PAP")), [["Your Ghostty themes", ["Paper Boat"]], ["Shipped with Ghostty", ["Paper"]]]);
const lines = m.linesOf(m.groupsOf(found, ""), 2, 60);
eq("lines of tiles under their headings", lines.map((l) => l.title ?? [l.from, l.items.length]), ["In use in Ghostty", [0, 1], "Your Ghostty themes", [1, 2], "Shipped with Ghostty", [3, 2], [5, 1]]);
eq("only so many are drawn", m.linesOf(m.groupsOf(found, ""), 2, 3).filter((l) => l.items).length, 2);
eq("arrows move between lines", [m.moved(lines, 0, "down"), m.moved(lines, 2, "down"), m.moved(lines, 4, "down"), m.moved(lines, 5, "up")], [1, 4, 5, 3]);
eq("arrows stop at the ends", [m.moved(lines, 0, "left"), m.moved(lines, 5, "right"), m.moved(lines, 5, "down"), m.moved(lines, 0, "up")], [0, 5, 5, -1]);

const ansi = Array.from({ length: 16 }, (_v, i) => `#0000${i.toString(16)}0`);
const file = { background: "#101010", foreground: "#EEEEEE", cursor: "#FF0000", selection: "#222222", ansi, colors: { accent: "#3366FF" } };
const start = m.valuesOf(file, {});
eq("an unchanged background keeps cursor and selection", m.colorsOf(start.fields, start.kept), { background: "#101010", foreground: "#EEEEEE", accent: "#3366FF", ansi, cursor: "#FF0000", selection: "#222222" });
check("another background drops them", !("cursor" in m.colorsOf({ ...start.fields, background: "#fff" }, start.kept)));
const shown = { background: "#10101000", foreground: "#EEEEEE", accent: "#3366FF", ...Object.fromEntries(ansi.map((c, i) => [`ansi${i}`, c])) };
eq("a theme with no file starts from what the window shows", m.colorsOf(m.valuesOf(null, shown).fields, { background: "" }), { background: "#101010", foreground: "#EEEEEE", accent: "#3366FF", ansi });
eq("tiles reach the other edge at any width", [726, 634, 300, 90].map(m.gridIn), [{ columns: 7, tile: 100 }, { columns: 6, tile: 102 }, { columns: 2, tile: 148 }, { columns: 1, tile: 90 }]);
eq("tab reaches every color once", [m.FIELDS.length, new Set(m.FIELDS).size], [19, 19]);

const theme = (name, light, more = {}) => ({ name, light, colors: { background: "#111111", foreground: "#EEEEEE", accent: "#3366FF", chrome: "#222222", ...more } });
const world = {};
const wear = (name) => { world.pair[world.themes.find((t) => t.name === name).light ? "light" : "dark"] = world.layout.startsWith("dactyl-") ? name.replace("dactyl", world.layout) : name; };
const reset = (over = {}) => Object.assign(world, { layout: "dactyl", themes: [theme("dactyl", false), theme("dactyl-light", true)], pair: { light: "dactyl-light", dark: "dactyl" },
  settings: { dark: true, appearance: "dark" }, saved: null, shared: {}, asked: [], reply: {}, closed: 0, opened: [], props: {}, code: 0, files: {}, told: [], next: null }, over);
globalThis.H = {
  shared: (k) => (k === "layout" ? world.layout : world.shared[k]),
  setShared: (k, v) => {
    world.shared[k] = v;
    // the top bar carries out a wish
    if (k === "dactyl.look.want" && v?.pick) wear(v.pick);
  },
  run: (_command, { name }) => { world.next = name; },
  layouts: () => ["dactyl", "dactyl-glass", "dactyl-frost", "main"], notify: (n) => world.told.push(n.title),
  themes: () => world.themes, theme: () => shown, settings: () => world.settings, appHome: () => "/app", home: () => "/home/ada", checking: () => false,
  layoutOptions: () => ({ reduce_motion: "on" }), window: () => ({ visible: true, focused: true }), props: () => world.props,
  closeOverlay: () => { world.closed++; }, openOverlay: (o) => world.opened.push(o),
  readTextFile: async (path) => (path in world.files ? JSON.stringify(world.files[path]) : path.endsWith("updater") ? "/src/clients/linux/setup/update.py\n" : path === `/app/layouts/.state/${world.layout}.json` ? JSON.stringify({ theme: world.pair })
    : path.endsWith("settings.json") ? '{"zoom": 1}' : path.includes("/themes/") ? JSON.stringify(file) : null),
  writeTextFile: async (path, text) => { if (path in world.files) world.files[path] = JSON.parse(text); else world.saved = JSON.parse(text); },
  exec: async (cmd, args) => {
    const asked = JSON.parse(args.at(-1));
    world.asked.push({ cmd, script: args[1], ...asked });
    if (asked.do === "remove") world.themes = world.themes.filter((t) => t.name !== asked.name);
    const said = typeof world.reply === "function" ? world.reply(asked) : world.reply;
    return { code: world.code, stdout: said === null ? "" : JSON.stringify(said), stderr: said === null ? "Traceback\nit broke\n" : "" };
  },
};
const cx = { sleep: async () => { if (world.next) { wear(world.next); world.next = null; } }, notify() {}, focus_handle: () => ({ focus() {} }), bind_keys() {}, timer: { after() {}, every() {} }, spawn: (f) => { cx.last = f(cx); } };
const a = await load("apply.js");

reset({ reply: { ok: 1 } });
await a.ask({ do: "found" });
eq("the tool beside the updater is asked", [world.asked[0].cmd, world.asked[0].script], ["python3", "/src/clients/linux/setup/import-theme.py"]);
world.reply = { error: "no", field: "name" };
eq("a refusal names its field", await a.ask({}).catch((e) => [e.message, e.field]), ["no", "name"]);
world.reply = null;
eq("a crash says its last line", await a.ask({}).catch((e) => e.message), "it broke");

const made = (name, light) => ({ name, light, colors: theme(name, light).colors });
reset();
world.themes.push(theme("dactyl-my-pine", false));
await a.putOn(cx, made("dactyl-my-pine", false));
eq("a dark theme goes on in a dark window", [world.pair.dark, world.saved], ["dactyl-my-pine", null]);
world.themes.push(theme("dactyl-my-paper", true));
await a.putOn(cx, made("dactyl-my-paper", true));
eq("a light one turns the window light and keeps the other settings", [world.pair.light, world.saved], ["dactyl-my-paper", { zoom: 1, appearance: "light" }]);
world.settings = { dark: false, appearance: "light" };
world.themes = world.themes.map((t) => (t.name === "dactyl-my-pine" ? theme(t.name, true) : t));
await a.putOn(cx, made("dactyl-my-pine", true));
eq("an edit from dark to light leaves the dark half", world.pair, { light: "dactyl-my-pine", dark: "dactyl" });
reset({ settings: { dark: true, appearance: "system" } });
world.themes.push(theme("dactyl-my-paper", true));
await a.putOn(cx, made("dactyl-my-paper", true));
eq("a window that follows the system keeps doing so, and says where the theme went", [world.pair.light, world.saved, world.told], ["dactyl-my-paper", null, ["Paper is now your light theme"]]);
reset();
eq("a theme the window never lists is said", await a.putOn(cx, made("dactyl-my-lost", false)).catch((e) => e.message), "The theme was saved, but the window did not find it");
reset({ pair: { light: "dactyl-light", dark: "dactyl-my-pine" }, shared: { "dactyl.look.back": { dark: "dactyl-my-pine", light: "dactyl-black" } } });
world.themes.push(theme("dactyl-my-pine", false));
await a.takeAway(cx, "dactyl-my-pine");
eq("removing the theme in use puts Dactyl's on first", [world.pair.dark, world.asked.map((x) => [x.do, x.name]), world.shared["dactyl.look.back"]], ["dactyl", [["remove", "dactyl-my-pine"]], { light: "dactyl-black" }]);
reset({ layout: "dactyl-glass", pair: { light: "dactyl-glass-light", dark: "dactyl-glass-my-pine" } });
world.themes.push(theme("dactyl-my-pine", false), theme("dactyl-glass", false), theme("dactyl-glass-my-pine", false));
await a.takeAway(cx, "dactyl-my-pine");
eq("on glass too", world.pair.dark, "dactyl-glass");
reset({ layout: "main", pair: { light: "paper", dark: "dactyl-my-pine" } });
world.themes.push(theme("dactyl-my-pine", false));
await a.takeAway(cx, "dactyl-my-pine");
eq("a layout that is not Dactyl's gets time to let go", [world.pair.dark, world.asked.length], ["dactyl", 1]);
reset({ layout: "main", pair: { light: "paper", dark: "dactyl-my-pine" } });
world.themes.push(theme("dactyl-my-pine", false), theme("dactyl-my-fir", false));
await a.putOn(cx, made("dactyl-my-fir", false));
await a.takeAway(cx, "dactyl-my-pine", made("dactyl-my-fir", false));
eq("a rename there keeps the theme on", world.pair.dark, "dactyl-my-fir");
const saved = () => ({ "/app/layouts/.state/dactyl-glass.json": { theme: { light: "dactyl-glass-light", dark: "dactyl-glass-my-pine" } }, "/app/layouts/dactyl.json": { title: "Dactyl", theme: { light: "dactyl-light", dark: "dactyl-my-pine" } },
  "/app/layouts/main.json": { theme: { light: "paper", dark: "dactyl-my-pine" } }, "/app/layouts/dactyl-frost.json": { theme: { dark: "dactyl-frost-my-pine-2" } } });
const pine = ["dactyl-my-pine", "dactyl-glass-my-pine"].map((n) => theme(n, false));
reset({ files: saved(), themes: [...pine, theme("dactyl", false)] });
await a.takeAway(cx, "dactyl-my-pine");
eq("no layout is left naming a theme that is gone", Object.values(world.files), [{ theme: { light: "dactyl-glass-light", dark: "dactyl-glass" } }, { title: "Dactyl", theme: { light: "dactyl-light", dark: "dactyl" } },
  { theme: { light: "paper", dark: "dactyl" } }, { theme: { dark: "dactyl-frost-my-pine-2" } }]);
reset({ files: saved(), themes: [...pine, theme("dactyl", false), theme("dactyl-my-fir", false), theme("dactyl-glass-my-fir", false)] });
await a.takeAway(cx, "dactyl-my-pine", made("dactyl-my-fir", false));
eq("a renamed theme keeps its place in the other layouts", Object.values(world.files).slice(0, 3).map((f) => f.theme.dark), ["dactyl-glass-my-fir", "dactyl-my-fir", "dactyl-my-fir"]);

const Panel = (await load("main.js")).default;
const texts = (el, out = []) => { if (typeof el === "string") out.push(el); for (const k of el?.kids ?? []) texts(k, out); return out; };
const colors = { ...theme("x", false).colors, selected: "#333333", muted: "#AAAAAA", accent_foreground: "#FFFFFF", border: "#444444" };
const preview = { colors, light: false, background: "#111111", foreground: "#EEEEEE", ansi, changed: {}, faint: [1, 12] };
const replies = (themesFound) => (asked) => (asked.do === "found" ? { ghostty: themesFound.length > 0, themes: themesFound } : asked.do === "preview" ? preview : asked.do === "add" ? made("dactyl-my-pine", false) : { error: "Give it a name with letters or digits", field: "name" });
const open = async (props, reply) => { reset({ props, reply }); const p = new Panel(); p.init(null, cx); await cx.last; return p; };

let p = await open({}, replies(found));
let said = texts(p.render(cx));
check("it opens at Ghostty's themes", ["From Ghostty", "Your colors", "In use in Ghostty", "Choose a theme file"].every((x) => said.includes(x)) && !said.includes("Your themes"), said);
world.themes.push(theme("dactyl-my-pine", false));
p.focus("grid");
p.enter(cx);
await cx.last;
eq("enter adds the chosen one, puts it on and closes", [world.asked.at(-1).from, world.pair.dark, world.closed], ["now/dark", "dactyl-my-pine", 1]);

p = await open({}, replies([]));
await p.show(cx, "ghostty");
said = texts(p.render(cx));
check("with no Ghostty there is only the file", said.includes("From a file") && said.includes("Choose a theme file") && !said.some((x) => /in use|shipped/i.test(x)), said);
await p.show(cx, "colors");
said = texts(p.render(cx));
check("its own colors show a preview and what is hard to read", said.includes("storefront") && said.includes("Hard to read on this background: Red, Bright blue"), said);
const paints = (el, id) => (el?.calls?.some((c) => c[0] === "id" && c[1] === id) ? el.calls.find((c) => c[0] === "bg")[1] : el?.kids?.map((k) => paints(k, id)).find(Boolean));
p.seen = { ...preview, background: "#6A6A72" };
eq("the preview is on the background the window will have", paints(p.render(cx), "ot-sample"), "#111111");
const greyed = (asked) => (asked.do === "preview" ? { ...preview, changed: { background: "#606068", accent: "#99AAFF" } } : replies([])(asked));
world.reply = greyed;
p.dirty = false;
await p.show(cx, "colors");
eq("a start keeps its background and takes the readable accent", [p.values.background, p.values.accent, p.seen.changed], ["#101010", "#99AAFF", { background: "#606068" }]);
await p.look(cx);
said = texts(p.render(cx));
check("another window background is said like text and accent", said.includes("Hard to read on, so the window uses #606068") && said.includes("Hard to see on this background, so #99AAFF is used"), said);
world.reply = replies([]);
world.themes.push(theme("dactyl-my-pine", false));
p.name = "Tide";
p.values.accent = "#12";
p.dirty = true;
await p.show(cx, "ghostty");
await p.show(cx, "mine");
await p.edit(cx, "dactyl-my-pine");
p.values.accent = "#ABCDEF";
p.dirty = true;
await p.show(cx, "mine");
await p.show(cx, "colors");
eq("what was typed is there again after other tabs and an edit", [p.name, p.values.accent, p.dirty, world.asked.at(-1).colors.accent], ["Tide", "#12", true, "#12"]);
world.themes.pop();
p.save(cx);
await cx.last;
check("a refused name is said at the name", texts(p.render(cx)).includes("Give it a name with letters or digits") && p.at === "name" && !world.closed);
const stops = p.stops();
for (let i = 0; i < stops.length; i++) p.step(1);
eq("tab comes round to where it started", p.at, "name");

p = await open({ view: "mine", back: true }, replies(found));
check("the list of your themes is not offered while there are none", p.view === "ghostty");
world.themes.push(theme("dactyl-my-pine", false));
await p.show(cx, "mine");
p.at = "row-0-1";
p.enter(cx);
check("removing asks first, with the keyboard on Keep", texts(p.render(cx)).includes("Remove Pine?") && p.at === "row-0-0" && !world.asked.some((x) => x.do === "remove"));
const named = (el, id) => (el?.calls?.some((c) => c[0] === "id" && c[1] === id) ? el : el?.kids?.map((k) => named(k, id)).find(Boolean));
const click = (id) => named(p.render(cx), id).calls.find((c) => c[0] === "on_click")[1]({}, cx);
const filled = (id) => named(p.render(cx), id).calls.some((c) => c[0] === "bg");
eq("the button that removes leads, and only while it asks", [filled("ot-row-0-1"), filled("ot-row-0-0")], [true, false]);
// the window closes an overlay on escape unless the page took the key
const taking = (el) => el?.calls?.find((c) => c[0] === "on_action" && c[1] === "dactyl-step-back") ?? el?.kids?.map(taking).find(Boolean);
taking(p.render(cx))?.[2]({}, { ...cx, stop_propagation() {} });
check("nothing to take back leaves escape to the window", !taking(p.render(cx)));
check("escape takes the question back", p.asking === null && !world.closed && !filled("ot-row-0-1"));
const clock = fakeClock();
click("ot-row-0-1");
click("ot-close");
check("so does a click on Esc", p.asking === null && !world.closed);
click("ot-row-0-1");
clock.pass(150, cx);
click("ot-row-0-1");
check("the second click of a double click removes nothing", p.asking === "dactyl-my-pine" && !p.busy);
clock.pass(500, cx);
click("ot-row-0-1");
await cx.last;
eq("a later one does", world.asked.filter((x) => x.do === "remove").map((x) => x.name), ["dactyl-my-pine"]);
world.themes.push(theme("dactyl-my-pine", false));
await p.show(cx, "mine");
await p.edit(cx, "dactyl-my-pine");
click("ot-close");
await cx.last;
check("a click on Esc leaves an edit for the list, as the key does", p.view === "mine" && !p.editing && !world.closed);
await p.show(cx, "ghostty");
p.at = "filter";
p.query = "pap";
click("ot-close");
check("and clears the filter first", p.query === "" && !world.closed);
p.leave(cx);
eq("it goes back to settings when it came from there", world.opened.map((o) => o.mod), ["dactyl-settings"]);

finish();
