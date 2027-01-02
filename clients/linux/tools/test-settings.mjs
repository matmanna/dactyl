// run: node clients/linux/tools/test-settings.mjs
import { readFileSync, readdirSync, writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fakeHost } from "./harness.mjs";

const here = new URL("..", import.meta.url).pathname;
const out = mkdtempSync(join(tmpdir(), "settings-"));
writeFileSync(join(out, "package.json"), '{"type":"module"}');
writeFileSync(join(out, "herdr.js"), ["openOverlay", "closeOverlay", "shared", "keys", "exec", "appHome", "home", "readTextFile", "notify", "playSound", "pickFiles", "setShared", "run", "writeTextFile", "window", "spaces", "panes", "terminals"]
  .map((n) => `export const ${n} = (...a) => globalThis.H.${n}(...a);`).join("\n"));
const copy = (from, to) => writeFileSync(join(out, to), readFileSync(from, "utf8").replace(/from "herdr";/g, 'from "./herdr.js";'));
for (const f of ["dactyl-open-settings.js", "dactyl-shortcut.js", "dactyl-once.js", "dactyl-look.js", "dactyl-command.js", "dactyl-desktop.js", "dactyl-host.js", "dactyl-paths.js", "dactyl-tabplace.js"]) copy(`${here}shared/${f}`, f);
for (const f of ["model.js", "rows-terminal.js", "system.js", "rows-behavior.js"]) copy(`${here}mods/dactyl-settings/${f}`, f);

let bad = 0;
const check = (name, got, want) => {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${ok ? "" : ` got ${JSON.stringify(got)}`}`);
  if (!ok) bad++;
};

const m = await import(join(out, "model.js"));
const o = await import(join(out, "dactyl-open-settings.js"));
const s = await import(join(out, "dactyl-shortcut.js"));

check("an unknown section opens the first", ["keyboard", undefined, "nope"].map(m.sectionId), ["keyboard", "appearance", "appearance"]);

const rows = [
  { section: "appearance", title: "Zoom", words: "size bigger" },
  { section: "terminal", title: "Line height" },
  { section: "notifications", title: "Sounds", note: "When an agent needs you" },
];
const titles = (q, section) => m.filterRows(rows, q, section).map((r) => r.title);
check("a section shows its own rows", titles("", "terminal"), ["Line height"]);
check("search looks everywhere", titles("bigger", "terminal"), ["Zoom"]);
check("search reads notes and section names", [titles("agent", "about"), titles("notif", "about")], [["Sounds"], ["Sounds"]]);
check("every word has to match", titles("zoom height", "about"), []);

check("steps from a value off the list", [m.stepped([1, 2, 3], 1.5, 1), m.stepped([1, 2, 3], 1.5, -1)], [2, 1]);
check("steps stop at the ends", [m.stepped([1, 2], 2, 1), m.stepped([1, 2], 1, -1)], [2, 1]);
check("a number a hair off is the same choice", [m.same(1.600000023, 1.6), m.turned([1, 1.6, 3], 1.600000023, 1)], [true, 3]);
check("enter wraps, arrows do not", [m.turned(["a", "b"], "b", 1, true), m.turned(["a", "b"], "b", 1)], ["a", "b"]);

const themes = [
  { name: "dactyl", light: false }, { name: "dactyl-light", light: true }, { name: "dactyl-charcoal", light: false },
  { name: "dactyl-glass", light: false }, { name: "dactyl-frost-light", light: true }, { name: "paper", light: true },
];
const groups = (layout, appearance, picked = {}) => m.themeGroups(themes, layout, appearance, picked);
const offered = (layout, appearance) => groups(layout, appearance).map((g) => [g.half, g.items.map((c) => c.label)]);
const solid = [["dark", ["Dactyl", "Charcoal"]], ["light", ["Dactyl"]]];
check("every look lists every palette", ["dactyl", "dactyl-glass", "dactyl-frost"].map((l) => offered(l, "system")), [solid, solid, solid]);
check("light or dark keeps only that group", [offered("dactyl-glass", "dark"), offered("dactyl", "light")], [[solid[0]], [solid[1]]]);
check("another layout lists its own themes too", offered("main", "light"), [["light", ["Dactyl", "Paper"]]]);
check("glass marks the palette it shows", groups("dactyl-glass", "dark", { dark: "dactyl-glass" })[0].items.map((i) => i.current), [true, false]);
const lines = (query, columns) => m.themeRows(groups("dactyl", "system"), query, columns).map((r) => [r.title, r.items.map((i) => i.label)]);
check("previews wrap into rows", lines("", 1), [["Dark theme", ["Dactyl"]], ["", ["Charcoal"]], ["Light theme", ["Dactyl"]]]);
check("the card has as many previews beside each other at every zoom", [0.5, 0.8, 1, 1.25, 3].map((z) => m.fitted(760 * z, z)), Array(5).fill({ narrow: false, icons: false, short: false, columns: 5 }));
check("a small window has fewer", [m.fitted(500), m.fitted(500, 0.8)], [{ narrow: true, icons: false, short: false, columns: 4 }, { narrow: false, icons: false, short: false, columns: 4 }]);
check("a smaller one has the sections as icons, a low one no heading", [m.fitted(440), m.fitted(550, 1, 380), m.fitted(700, 1, 280)].map((f) => [f.narrow, f.icons, f.short]), [[true, true, false], [true, true, false], [false, false, true]]);
check("a name searched for leaves that preview", lines("charc", 5), [["Dark theme", ["Charcoal"]], ["Light theme", ["Dactyl"]]]);
check("the search finds them by name", m.filterRows(m.themeRows(groups("dactyl", "dark"), "charcoal", 5), "charcoal", "about").length, 1);

const withAdd = (query, half = "system") => m.themeRows(groups("dactyl", half), query, 5, "Add your own").map((r) => [r.title, r.items.map((i) => i.label)]);
check("adding your own comes once, after the last theme", withAdd(""), [["Dark theme", ["Dactyl", "Charcoal"]], ["Light theme", ["Dactyl", "Add your own"]]]);
check("it is there with one half as well", withAdd("", "dark"), [["Dark theme", ["Dactyl", "Charcoal", "Add your own"]]]);
const search = (q) => m.filterRows(m.themeRows(groups("dactyl", "system"), q, 5, "Add your own"), q, "about").map((r) => r.items.map((i) => i.label));
check("the search finds it alone", ["ghostty", "custom theme", "import", "colors"].map(search), Array(4).fill([["Add your own"]]));
check("a search for all themes keeps it last", search("theme"), [["Dactyl", "Charcoal"], ["Dactyl", "Add your own"]]);

const nav = m.navItems(m.SECTIONS);
check("sections are set apart in three groups", nav.filter((n) => n.gap).map((n) => n.id), ["terminal", "about"]);
check("every section has its own icon", [new Set(nav.map((n) => n.icon)).size, nav.some((n) => n.icon === "dot")], [nav.length, false]);
check("only blocks is marked beta", nav.filter((n) => n.beta).map((n) => n.id), ["blocks"]);
const more = m.navItems([["terminal", "T"], ["agents", "A"], ["server", "S"], ["later", "C"], ["about", "B"]]);
check("sections added later draw, known or not", more.map((n) => [n.icon, n.gap]), [["terminal", false], ["bot", false], ["plug", false], ["dot", false], ["info", true]]);
for (const n of nav.concat(more)) readFileSync(`${here}mods/dactyl-settings/${n.icon}.svg`);

check("a write makes the parents it needs", m.withPath({ a: 1 }, "layouts.dactyl.bar", "top"), { a: 1, layouts: { dactyl: { bar: "top" } } });
check("undefined takes the key out", m.withPath({ sounds: { enabled: false, done: "x" } }, "sounds.enabled", undefined), { sounds: { done: "x" } });

const r = await import(join(out, "rows-terminal.js"));
check("only what is off is kept", [r.withChoice({ done: false }, "needs", false), r.withChoice({ done: false }, "done", true)], [{ done: false, needs: false }, {}]);
check("a chosen sound is listed by its file name", r.soundChoices("/a/bell.mp3", "/q.mp3").map((c) => c.label), ["Default", "Silent", "bell.mp3", "Choose an MP3 file"]);
check("silent is not listed twice", r.soundChoices("/q.mp3", "/q.mp3").length, 3);
check("a web link choice shows before it is saved", [r.linksWith({ open: "browser", pane: [] }, "open", "outside").open, r.linksWith({ open: "browser", pane: [] }, "pane", "localhost, example.com,").pane], ["outside", ["localhost", "example.com"]]);
check("a shell set by hand is still offered", r.shellChoices(["/bin/sh"], ["nu", "-l"]).map((c) => c.label), ["Your login shell", "/bin/sh", "nu -l"]);

const opened = [];
const closed = [];
let open = null;
globalThis.H = { openOverlay: (spec) => opened.push(spec), closeOverlay: (id) => closed.push(id), shared: () => open };
o.openSettings("terminal");
open = "mod-dactyl-settings";
o.openSettings("about");
check("opens at the section asked for", opened.map((x) => [x.mod, x.props.section]), [["dactyl-settings", "terminal"], ["dactyl-settings", "about"]]);
check("an open one is replaced, not stacked", closed, ["mod-dactyl-settings"]);
const spec = JSON.parse(readFileSync(`${here}mods/dactyl-settings/mod.json`, "utf8")).overlay;
const window = (x) => [x.kind, x.width, x.height, x.frame];
check("the key and the palette open it the same way", window(opened[0]), window(spec));

const binds = [{ section: "global", keys: "ctrl-,", action: JSON.stringify({ command: "mod.open", args: { name: "dactyl-settings" } }) }];
check("menus can say which key opens it", s.boundChord(binds, "dactyl", "mod.open", { name: "dactyl-settings" }), "ctrl-,");

const y = await import(join(out, "system.js"));
check("how long the server has run", [y.uptime(5000), y.uptime(61000), y.uptime(7500000), y.uptime(273600000)],
  ["less than a minute", "1 minute", "2 hours 5 minutes", "3 days 4 hours"]);
const debug = y.debugText({ dactyl: "1.0.0", app: "0.1.21", server: { name: "dactyl-core", version: "0.1.23" }, system: "Linux 6.1 x86_64",
  desktop: "/home/someone", session: "x11", layout: "my-work-layout", sessions: 2, programs: 1, machines: 0, errors: 0 });
check("debug details carry no free text", [/home|someone|work/.test(debug), debug.includes("layout other"), debug.includes("desktop unknown, x11")], [false, true, true]);
check("a reset keeps the server choice and leaves usage data off", y.resetSettings({ core: "/x/hc", zoom: 2, telemetry: true }), { telemetry: false, core: "/x/hc" });
const { behaviorRows } = await import(join(out, "rows-behavior.js"));
const specs = JSON.parse(readFileSync(`${here}layout/dactyl.json`, "utf8")).options;
const made = [];
const sets = [];
const active = Object.fromEntries(Object.entries(specs).map(([k, v]) => [k, v.default]));
behaviorRows((section, id, title, control, more) => made.push({ section, id, title, ...control, ...more }), specs, active, (_cx, id, v) => sets.push([id, v]));
check("every behavior row has a layout option and a section", made.filter((r) => !r.title || !o.SECTIONS.some(([s]) => s === r.section)).map((r) => r.id), []);
check("the rows", made.map((r) => r.id), ["bar_hidden", "pane_headers", "activity_view", "tab_numbers", "tab_icons", "tabs_fill", "pane_fade", "pane_outline", "ask_close", "ask_window"]);
check("defaults are what the window did before", made.map((r) => r.value), [false, "always", "below", false, true, false, "light", false, "running", "shortcut"]);
const noted = (win) => { let note; behaviorRows((_s, id, _t, _c, more) => { if (id === "bar_hidden") note = more.note; }, specs, active, () => {}, win); return note; };
check("hiding the bar says what goes with it only where the bar has the window's buttons", [Boolean(noted({ buttons: true })), noted({ buttons: false }), noted()], [true, undefined, undefined]);
made.find((r) => r.id === "tab_numbers").set({}, true);
check("a row writes its option", sets, [["tab_numbers", true]]);
const main = JSON.parse(readFileSync(`${here}layout/dactyl.json`, "utf8"));
const own = main.children[1].children[1].children[1].children[0];
check("pane fade off, light and strong", ["off", "light", "strong"].map((v) => (specs.pane_fade.set[v]?.[own.id] ?? own).content.pane.veil), [0, 0.15, 0.4]);

const world = { shared: {}, closed: 0 };
const quiet = { reduce_motion: "on" };
globalThis.H = new Proxy({
  shared: (k) => world.shared[k], setShared() {}, checking: () => true, settings: () => ({}), layoutOptions: () => quiet, props: () => ({ section: "terminal" }),
  theme: () => ({ foreground: "#EEEEEE", popover: "#222222", hover: "#333333", selected: "#444444", border: "#555555" }), themes: () => [], layouts: () => [], window: () => ({}),
  closeOverlay: () => { world.closed++; },
}, { get: (t, k) => t[k] ?? (() => []) });
const files = Object.fromEntries(readdirSync(`${here}mods/dactyl-settings`).filter((f) => f.endsWith(".js")).map((f) => [f, `mods/dactyl-settings/${f}`]));
const { default: Settings } = await fakeHost(files)("main.js");
const cx = { notify() {}, focus_handle: () => ({ focus() {} }), bind_keys() {}, timer: { after() {}, every() {} }, spawn() {}, stop_propagation() {} };
const named = (el, id) => (el?.calls?.some((c) => c[0] === "id" && c[1] === id) ? el : el?.kids?.map((k) => named(k, id)).find(Boolean));
const acting = (el) => el?.calls?.find((c) => c[0] === "on_action" && ["dactyl-step-back", "dactyl-back"].includes(c[1])) ?? el?.kids?.map(acting).find(Boolean);
// the window closes an overlay on escape unless the page took the key
const key = (p) => { const own = acting(p.render(cx)); if (own) own[2]({}, cx); else if (p.keys.record) p.key({ key: "escape", keystroke: "escape" }, cx); else world.closed++; };
const ways = { "the key": key, "a click on Esc": (p) => named(p.render(cx), "set-close").calls.find((c) => c[0] === "on_click")[1]({}, cx) };
for (const [way, leave] of Object.entries(ways)) {
  const page = () => { const p = new Settings(); p.init(null, cx); world.closed = 0; return p; };
  const seen = [];
  const p = page();
  p.query = "zoom";
  leave(p);
  seen.push([p.query, world.closed]);
  leave(p);
  seen.push(world.closed);
  const k = page();
  k.section = "keyboard";
  k.keys.record = { id: "x" };
  leave(k);
  seen.push([k.keys.record, world.closed]);
  k.keys.query = "tab";
  leave(k);
  seen.push([k.keys.query, world.closed]);
  check(`${way} clears a search before it closes`, seen, [["", 0], 1, [null, 0], ["", 0]]);
}

process.exit(bad ? 1 : 0);
