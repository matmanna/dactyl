// run: node clients/linux/tools/test-shortcuts.mjs
// the Keyboard settings: names, the changes they make to keys.json, and recording, with the window stubbed
import { readFileSync, writeFileSync, mkdtempSync, mkdirSync, readdirSync, existsSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { eq, finish } from "./harness.mjs";

const here = new URL("..", import.meta.url).pathname;
const out = mkdtempSync(join(tmpdir(), "shortcuts-"));
process.on("exit", () => rmSync(out, { recursive: true, force: true }));
writeFileSync(join(out, "package.json"), '{"type":"module"}');
const stubs = {
  herdr: ["keys", "shared", "appHome", "readTextFile", "writeTextFile", "notify", "checking", "layout", "layoutOptions", "setShared", "run", "exec", "focused",
    "home", "openOverlay", "closeOverlay", "window", "spaces", "panes", "terminals", "theme", "props"]
    .map((n) => `export const ${n} = (...a) => globalThis.H.${n}(...a);`).join("\n"),
  "gpui-kit": "export const div = () => {};",
  "gpui-base": "export const v_flex = () => {}, h_flex = () => {}; export const InputState = { new: () => ({ on() {}, focus() {}, set_value() {}, set_selected_range() {}, value: () => '' }) }; export const ScrollHandle = { new: () => ({}) };",
  "dactyl-scroll": "export class Elastic {}",
  "dactyl-field": "import { InputState } from './gpui-base.js'; export const newField = (_cx, o) => InputState.new(o), field = () => {};",
  "dactyl-scrollbar": "export const scrollbar = (_id, area) => area;",
};
for (const [name, text] of Object.entries(stubs)) writeFileSync(join(out, `${name}.js`), text);
const copy = (from) => writeFileSync(join(out, from.split("/").pop()), readFileSync(here + from, "utf8").replace(/from "(herdr|gpui-kit|gpui-base)";/g, 'from "./$1.js";'));
for (const f of ["shared/dactyl-rexkeys.js", "shared/dactyl-close.js", "shared/dactyl-bar.js", "shared/dactyl-rexask.js", "shared/dactyl-repeat.js", "shared/dactyl-desktop.js", "shared/dactyl-host.js", "shared/dactyl-paths.js", "shared/dactyl-shortcut.js", "shared/dactyl-once.js", "shared/dactyl-open-settings.js", "shared/dactyl-arrange.js", "shared/dactyl-motion.js", "shared/dactyl-command.js", "shared/dactyl-save.js", "shared/dactyl-tabs.js", "mods/dactyl-settings/keys-names.js", "mods/dactyl-settings/keys-model.js",
  "mods/dactyl-settings/keys-presets.js", "mods/dactyl-settings/keys-panel.js"]) copy(f);
copy("mods/dactyl-palette/catalog.js");
copy("shared/dactyl-button.js");
const load = (name) => import(join(out, name));
const { nameFor, LISTED } = await load("keys-names.js");
const m = await load("keys-model.js");
const { KeysPanel } = await load("keys-panel.js");
const { COMMANDS, HIDDEN } = await load("catalog.js");

const json = (path) => JSON.parse(readFileSync(here + path, "utf8"));
const ours = json("keys.json");
const herdr = json("setup/herdr-keys.json");
// what merge.py writes as keys-default.json, and as keys.json in a new home
const defaults = {};
for (const scope of new Set([...Object.keys(herdr), ...Object.keys(ours)])) defaults[scope] = { ...herdr[scope], ...ours[scope] };
const fresh = () => JSON.parse(JSON.stringify(defaults));
const spelled = (v) => (typeof v === "string" ? v : JSON.stringify(v));

// names
const guessed = (action) => {
  const n = nameFor(action);
  return n.order >= 900 || /[._:{}]|dactyl-|^$/.test(n.title) || n.title[0] !== n.title[0].toUpperCase();
};
eq("every shipped shortcut has a written name", Object.values(defaults).flatMap(Object.values).map(spelled).filter(guessed), []);
const mods = readdirSync(here + "mods").map((d) => `mods/${d}/mod.json`).filter((p) => existsSync(here + p));
const palette = mods.flatMap((p) => json(p).palette ?? []).map((p) => (p.args ? JSON.stringify(p) : p.command));
eq("every command a mod lists has one", palette.filter(guessed), []);
const source = (p) => readFileSync(here + p, "utf8");
const handled = [...source("shared/dactyl-extra.js").matchAll(/command === "(\w+)"/g), ...source("shared/dactyl-keys.js").matchAll(/command === "(\w+)"/g)]
  .map((x) => `dactyl-topbar.${x[1]}`).filter((c) => !["update_go", "relaunch_go", "worktree_go"].some((s) => c.endsWith(s)));
eq("every top bar command has one", handled.filter(guessed), []);
const stock = [...COMMANDS.map(([command, args]) => (Object.keys(args).length ? JSON.stringify({ command, args }) : command)), ...HIDDEN];
eq("every herdr-app command has one", stock.filter(guessed), []);
eq("every action offered has one", LISTED.filter(guessed), []);
eq("split names", ["dactyl-topbar.split_auto", "dactyl-topbar.split_left"].map((a) => nameFor(a).title), ["Split pane best fit", "Split pane left"]);

// keys
eq("a shifted symbol is one key", [m.norm("ctrl-?"), m.norm("ctrl-shift-/")], ["ctrl-shift-/", "ctrl-shift-/"]);
eq("and is written as the window reports it", m.spell("ctrl-shift-/"), "ctrl-?");
eq("a key sequence", m.chordText("ctrl-b c"), "Ctrl+B then C");
eq("a minus key", m.chordText("ctrl--"), "Ctrl+-");
eq("bare and terminal keys are refused", ["a", "shift-a", "enter", "ctrl-c", "ctrl-[", "ctrl-alt-shift-escape"].map((k) => Boolean(m.refusal(k))), [true, true, true, true, true, true]);
eq("others are taken", ["f5", "ctrl-shift-c", "alt-enter", "ctrl-alt-c", "ctrl-,"].map((k) => m.refusal(k)), [null, null, null, null, null]);

// the list
const list = (file) => m.rows(file, defaults, "dactyl");
const find = (title, file = defaults) => list(file).find((r) => r.title === title);
eq("one row per name", list(defaults).length, new Set(list(defaults).map((r) => r.title)).size);
eq("nothing is changed in a new home", list(fresh()).filter((r) => r.changed).map((r) => r.title), []);
eq("no shipped key does two things", list(defaults).flatMap((r) => r.keys).filter((k, i, all) => all.indexOf(k) !== i), []);
eq("all of an action's keys are on one row", find("Command palette").keys, ["ctrl-shift-p"]);
eq("an action with no key is listed", find("Rename pane").keys, []);
eq("filter by name", m.filterRows(list(defaults), "split best").map((r) => r.title), ["Split pane best fit"]);
eq("filter by key", m.filterRows(list(defaults), "ctrl+alt+enter")[0].title, "Split pane best fit");
eq("a key search is one press", m.filterRows(list(defaults), "ctrl shift t").map((r) => r.title), ["New tab", "Undo close"]);

// changes, each checked against what the window would then do
const run = (file, chord, layout = "dactyl") => {
  const hit = Object.entries({ ...file.global, ...file[`layout:${layout}`] }).find(([k]) => m.norm(k) === chord);
  return hit ? spelled(hit[1]) : null;
};
const zoom = m.assign(fresh(), defaults, "dactyl", find("Zoom pane"), "ctrl-alt-9");
eq("an added key is written", zoom.global["ctrl-alt-9"], "pane.zoom");
eq("and the others stay", find("Zoom pane", zoom).keys, ["ctrl-shift-z", "ctrl-shift-enter", "ctrl-alt-9"]);
eq("the row is marked changed", find("Zoom pane", zoom).changed, true);
const tab = m.assign(fresh(), defaults, "dactyl", find("Close tab"), "ctrl-alt-8", "ctrl-alt-w");
eq("a layout's action is written to every dactyl layout", ["dactyl", "dactyl-glass", "dactyl-frost"].map((l) => run(tab, "ctrl-alt-8", l)),
  Array(3).fill("dactyl-topbar.close_tab"));
eq("the replaced key is gone everywhere", [run(tab, "ctrl-alt-w"), tab.global["ctrl-alt-w"]], [null, undefined]);
eq("the other action is named", m.owner(fresh(), "dactyl", "ctrl-shift-t", find("Zoom pane").id), "New tab");
const moved = m.assign(fresh(), defaults, "dactyl", find("Zoom pane"), "ctrl-shift-t");
eq("moving a key leaves it on one action", [find("Zoom pane", moved).keys.includes("ctrl-shift-t"), find("New tab", moved).keys], [true, []]);
eq("a shifted symbol replaces its other spelling", Object.keys(m.assign(fresh(), defaults, "dactyl", find("Zoom pane"), "ctrl-}").global)
  .filter((k) => m.norm(k) === "ctrl-shift-]"), ["ctrl-}"]);
eq("a terminal key taken for the window leaves the terminal", m.assign(fresh(), defaults, "dactyl", find("Zoom pane"), "ctrl-shift-c").terminal["ctrl-shift-c"], undefined);
const gone = m.remove(fresh(), "dactyl", find("Toggle sidebar").id, "ctrl-shift-s");
eq("removing takes the global and the layout entry", [run(gone, "ctrl-shift-s"), find("Toggle sidebar", gone).keys], [null, ["ctrl-shift-b"]]);
eq("reset puts an action back", list(m.reset(zoom, defaults, "dactyl", find("Zoom pane", zoom))).filter((r) => r.changed), []);
eq("reset after a move says who holds the key", m.taken(moved, "dactyl", find("New tab", moved)).map((t) => t.title), ["Zoom pane"]);
const back = m.reset(moved, defaults, "dactyl", find("New tab", moved));
eq("and takes it back", [find("New tab", back).keys, find("Zoom pane", back).changed], [["ctrl-shift-t"], false]);
const mine = fresh();
mine.global.f9 = "my-notes.open";
mine.global["ctrl-alt-7"] = "pane.zoom";
mine["mod:editor"] = { "ctrl-s": "editor.save" };
mine.terminal["ctrl-alt-6"] = "terminal";
delete mine.global["ctrl-shift-t"];
const reset = m.resetAll(mine, defaults, "dactyl");
eq("reset all puts every default back", list(reset).filter((r) => r.changed && r.group !== "Other").map((r) => r.title), []);
eq("and keeps what it does not understand", [reset.global.f9, reset["mod:editor"], reset.terminal["ctrl-alt-6"]], ["my-notes.open", { "ctrl-s": "editor.save" }, "terminal"]);

// keys of init.lua and its plugins
const command = (id) => `dactyl-topbar.rex_key-key-${id}`;
const plugins = [
  { command: command("ctrl-shift-t"), keys: "ctrl-shift-t", title: "Pick a project" },
  { command: command("ctrl-alt-9"), keys: "ctrl-alt-9", title: "Jump" },
  { command: command("ctrl-shift-t-j"), keys: "ctrl-shift-t j", title: "Jump far" },
  { command: command("h"), keys: "h", title: "In a mode", mode: "resize" },
  { command: command("j"), keys: "j", title: "Bare", typed: true },
];
const withPlugins = (f) => m.rows(f, defaults, "dactyl", plugins);
const plugin = (title, f) => withPlugins(f).find((r) => r.group === "Plugins" && r.title === title);
const jump = fresh();
jump.global["ctrl-alt-9"] = command("ctrl-alt-9");
eq("a plugin's keys are a group of their own", withPlugins(jump).filter((r) => r.group === "Plugins").map((r) => r.title), ["Pick a project", "Jump", "Jump far", "Bare"]);
eq("a plugin's key in place is not a change", [plugin("Jump", jump).keys, plugin("Jump", jump).changed, m.clashes(plugin("Jump", jump))], [["ctrl-alt-9"], false, []]);
eq("a clash names what keeps the key", m.clashes(plugin("Pick a project", jump)), [{ chord: "ctrl-shift-t", title: "New tab" }]);
eq("so does a clash on the first press", m.clashes(plugin("Jump far", jump)), [{ chord: "ctrl-shift-t j", title: "New tab" }]);
const given = m.grant(jump, "dactyl", plugin("Pick a project", jump));
eq("the plugin's key can be chosen instead", [run(given, "ctrl-shift-t"), m.clashes(plugin("Pick a project", given))], [command("ctrl-shift-t"), []]);
eq("the other action can take it back", run(m.reset(given, defaults, "dactyl", withPlugins(given).find((r) => r.title === "New tab")), "ctrl-shift-t"), "tab.new");
eq("resetting every shortcut leaves a plugin's free key", run(m.resetAll(jump, defaults, "dactyl"), "ctrl-alt-9"), command("ctrl-alt-9"));
eq("a removed plugin key comes back with reset", run(m.reset(fresh(), defaults, "dactyl", plugin("Jump", fresh())), "ctrl-alt-9"), command("ctrl-alt-9"));
m.rows(fresh(), defaults, "dactyl");

// recording, through the panel and the file
let disk = {};
globalThis.H = {
  keys: () => [], shared: (k) => (k === "dactyl.rex.actions" ? undefined : "dactyl"), setShared: () => {}, appHome: () => "/h", notify: () => {}, checking: () => true,
  readTextFile: async (p) => disk[p] ?? null,
  writeTextFile: async (p, text, before) => {
    if ((disk[p] ?? null) !== before) throw new Error("stale");
    disk[p] = text;
  },
};
const binds = [];
const cx = { notify() {}, spawn: (f) => f(cx), sleep: async () => {}, bind_keys: (b) => binds.push(...b) };
const screen = { writing: Promise.resolve(), handle: { focus() {}, is_focused: () => true } };
const start = async (file = fresh()) => {
  disk = { "/h/keys.json": JSON.stringify(file), "/h/dactyl/keys-default.json": JSON.stringify(defaults) };
  const panel = new KeysPanel(screen, cx);
  await panel.load();
  return panel;
};
const saved = async () => {
  await screen.writing;
  return JSON.parse(disk["/h/keys.json"]);
};
const row = (panel, title) => panel.rows().find((r) => r.title === title);

let p = await start({ ...fresh(), "mod:editor": { "ctrl-s": "editor.save" } });
p.listen(cx, row(p, "Rename pane"), null);
eq("listening binds the keys the window has", binds.some((b) => b.keystroke === "ctrl-shift-t" && b.context === "DactylRecord"), true);
p.press(cx, "a");
eq("a bare letter is refused and it keeps listening", [Boolean(p.record), p.record.refused], [true, "A: The terminal needs this key for typing"]);
p.press(cx, "escape");
eq("escape cancels", [p.record, await saved().then((f) => f.global["escape"])], [null, undefined]);
p.listen(cx, row(p, "Rename pane"), null);
p.press(cx, "ctrl-alt-r");
let file = await saved();
eq("a recorded key is saved", [file.global["ctrl-alt-r"], file["mod:editor"]], ["pane.rename", { "ctrl-s": "editor.save" }]);
p.listen(cx, row(p, "Rename pane"), null);
p.press(cx, "ctrl-shift-t");
eq("a used key asks first", [p.clash?.title, await saved().then((f) => f.global["ctrl-shift-t"])], ["New tab", "tab.new"]);
const asked = p.cells({ row: row(p, "Rename pane") }).map((c) => c.type);
eq("Cancel is first, as in every dialog, and Enter still moves it", [asked, asked[p.cell]], [["keep", "move"], "move"]);
p.move(cx);
binds.length = 0;
eq("and moves it when told to", await saved().then((f) => f.global["ctrl-shift-t"]), "pane.rename");
await new Promise((done) => setTimeout(done, 20));
eq("the page binds tab and escape again after the save", ["tab", "shift-tab", "escape"].map((k) => binds.some((b) => b.keystroke === k)), [true, true, true]);
p.remove(cx, row(p, "Rename pane"), "ctrl-shift-t");
eq("a removed key leaves the file", await saved().then((f) => f.global["ctrl-shift-t"]), undefined);
p.act(cx, { row: row(p, "Rename pane") }, { type: "reset" });
eq("reset", await saved().then((f) => Object.values(f.global).includes("pane.rename")), false);
p.act(cx, {}, { type: "reset-all" });
eq("reset all asks first", [p.confirm, await saved().then((f) => f.global["ctrl-shift-t"])], [true, undefined]);
p.act(cx, {}, { type: "reset-all-now" });
file = await saved();
eq("then puts it back", [file.global["ctrl-shift-t"], file["mod:editor"]], ["tab.new", { "ctrl-s": "editor.save" }]);
p = await start();
disk["/h/keys.json"] = "{ // mine\n}";
await p.load();
p.save(cx, () => ({}));
await screen.writing;
eq("a file with errors is not written over", disk["/h/keys.json"], "{ // mine\n}");

finish();
