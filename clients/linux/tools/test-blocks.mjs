// run: node clients/linux/tools/test-blocks.mjs
import { parseBlocks, refusal, restartable, restartArgs, printArgs, blockRows, targetFor, placeCommand, directArgs, parseProblem, editorArgs, shortReason } from "../shared/dactyl-blocks.js";
import { fieldsOf, initialValues, checkValues, fullPath, choiceName } from "../shared/dactyl-blockform.js";
import { eq, fakeHost, finish } from "./harness.mjs";

const shell = { flavor: "com.superlogical.terminal.shell", title: "Shell", state: "available" };
const listed = (types, creators) => parseBlocks(JSON.stringify({ block_types: [shell, ...types], creators }));
const clock = { flavor: "example.demo.clock", title: "Clock", description: "the time", state: "available", plugin: "clock" };
const files = { flavor: "example.demo.files", title: "example.demo.files", description: "a file list", state: "available" };

eq("the shell alone is an empty list", listed([]), []);
eq("text that is not the list is null", [parseBlocks("nope"), parseBlocks("{}"), parseBlocks("")], [null, null, null]);
eq("titles, with one made from a bare flavor", listed([clock, files]).map((b) => b.title), ["Clock", "Files"]);
eq("available has no reason", listed([clock])[0].reason, null);
eq("and nothing to refuse", refusal(listed([clock])[0]), null);
eq("the window asks for the program only", printArgs(listed([clock])[0]), ["block", "new", "example.demo.clock", "--print"]);

for (const [reason, word] of [["plugin_crashed", "Crashed"], ["plugin_failed", "Stopped"], ["plugin_disabled", "Turned off"], ["ui_unsupported", "Not supported"], ["other", "Unavailable"]]) {
  const b = listed([{ ...clock, state: `unavailable: ${reason}` }])[0];
  const again = reason === "plugin_crashed" || reason === "plugin_failed";
  eq(`${reason} is shown as ${word}`, [b.reason, shortReason(b), restartable(b), refusal(b)?.title ?? null], [reason, word, again, again ? null : "Clock is unavailable"]);
}
const stopped = listed([{ ...clock, state: "unavailable: plugin_failed" }])[0];
eq("restart calls the server", restartArgs(stopped), ["api", "call", "server.plugin_restart", '{"name":"clock"}']);
eq("and the row says so", blockRows([stopped]).map((r) => [r.label, r.note]), [["Restart Clock", "Stopped"]]);

const schema = (s) => [{ flavors: [{ flavor: clock.flavor, options_schema: s }] }];
const filled = listed([clock], schema({ required: ["city"], properties: { city: { default: "Oslo" } } }))[0];
eq("a required option with a default is passed", printArgs(filled), ["block", "new", clock.flavor, '{"city":"Oslo"}', "--print"]);
const stuck = listed([clock], schema({ required: ["path"], properties: { path: { type: "string" } } }))[0];
eq("one without a default is asked for, not refused", [stuck.needs, refusal(stuck)], [["path"], null]);
eq("a schema of true asks for nothing", [listed([clock], schema(true))[0].needs, listed([clock], schema(true))[0].fields], [[], []]);

const all = fieldsOf({
  required: ["name", "count"],
  properties: {
    color: { type: "string", enum: ["red", "green"], default: "green" },
    count: { type: "integer", minimum: 1, description: "how many rows" },
    folder: { type: "string", format: "path" },
    loud: { type: "boolean", default: false },
    name: { type: "string" },
    ratio: { type: "number", title: "Share" },
    tags: { type: "array" },
  },
});
eq("required ones first, in their order", all.map((f) => f.name), ["name", "count", "color", "folder", "loud", "ratio", "tags"]);
eq("a control for each type", all.map((f) => f.kind), ["text", "integer", "choice", "path", "boolean", "number", "json"]);
eq("labels and descriptions", [all[0].label, all[5].label, all[1].about], ["Name", "Share", "how many rows"]);
const labelled = fieldsOf({ properties: { size: { enum: ["s", "l"], enumNames: ["Small", "Large"], show_when: { on: true } } } })[0];
eq("a choice can have a name, and a condition", [choiceName(labelled, 1), choiceName(all[2], 1), labelled.when, all[2].when], ["Large", "green", { on: true }, null]);
eq("a type's settings are kept apart from its options", listed([{ ...clock, settings_schema: { properties: { size: {} } } }, files]).map((b) => [b.fields.length, b.settings.map((f) => f.name)]), [[0, ["size"]], [0, []]]);
const start = initialValues(all);
eq("defaults are filled in", [start.name, start.color, start.loud], ["", 1, false]);
eq("a default lost on the way to null is still none", initialValues(all.map((f) => ({ ...f, fallback: f.fallback ?? null }))), start);
eq("empty required fields are not ready, and named", [checkValues(all, start).ready, checkValues(all, start).empty], [false, ["name", "count"]]);
const done = { ...start, name: "a b", count: "3", folder: "~/x", ratio: "0.5", tags: '["a"]' };
eq("what is sent", checkValues(all, done, { home: "/h/u", cwd: "/w" }), {
  options: { name: "a b", count: 3, color: "green", folder: "/h/u/x", loud: false, ratio: 0.5, tags: ["a"] }, errors: {}, empty: [], ready: true,
});
eq("empty optional fields are left out", Object.keys(checkValues(all, { ...start, name: "n", count: "1", color: -1 }).options), ["name", "count", "loud"]);
eq("wrong types are named", checkValues(all, { ...done, count: "1.5", ratio: "x", tags: "{}" }).errors,
  { count: "Not a whole number", ratio: "Not a number", tags: "Not a JSON list" });
eq("and a minimum", checkValues(all, { ...done, count: "0" }).errors, { count: "1 or more" });
eq("and hold the block back", checkValues(all, { ...done, ratio: "x" }).ready, false);
eq("a switch with no default is sent once touched", [
  checkValues(fieldsOf({ properties: { on: { type: "boolean" } } }), { on: null }).options,
  checkValues(fieldsOf({ properties: { on: { type: "boolean" } } }), { on: false }).options,
], [{}, { on: false }]);
eq("paths are made whole", [fullPath("a/b", "/h", "/w"), fullPath("./a", "/h", "/w/"), fullPath("/etc", "/h", "/w"), fullPath("~", "/h", "/w")], ["/w/a/b", "/w/a", "/etc", "/h"]);

const report = (issues) => JSON.stringify({ path: "/h/.config/dactyl/init.lua", exists: true, issues });
eq("init.lua's first error, without folders", parseProblem(report([{ level: "warning", at: "a", text: "b" }, { level: "error", at: "init.lua", text: "/h/.config/dactyl/init.lua:29: '}' expected\nmore" }])),
  { file: "init.lua", path: "/h/.config/dactyl/init.lua", line: "init.lua:29: '}' expected" });
eq("one with no line number gets the place", parseProblem(report([{ level: "error", at: "init.lua:27", text: "bad name" }])).line, "init.lua:27: bad name");
eq("no error, or not the report, is nothing", [parseProblem(report([])), parseProblem("nope")], [null, null]);
const wrong = { file: "init.lua", path: "/h/init.lua", line: "x" };
eq("it opens in the editor", editorArgs(wrong).argv.at(-1), "/h/init.lua");
eq("a menu names it even with no blocks", blockRows([], wrong).map((r) => [r.label, r.head]), [["init.lua has an error", "Blocks"]]);

const many = (n) => listed(Array.from({ length: n }, (_v, i) => ({ flavor: `a.b${i}`, title: `B${i}`, state: "available" })));
eq("no blocks, no group", blockRows([]), []);
eq("the first row carries the heading", blockRows(many(2)).map((r) => [r.label, r.head]), [["B0", "Blocks"], ["B1", ""]]);
eq("five fit", blockRows(many(5)).map((r) => r.label), ["B0", "B1", "B2", "B3", "B4"]);
eq("more than five end with a way to the rest", blockRows(many(9)).map((r) => [r.label, r.note]).slice(-2), [["B3", ""], ["More blocks...", "5"]]);

const spaces = [{ id: "s1", active: true, tabs: [{ id: "a", active: true }, { id: "b" }] }, { id: "s2", machine: "vps", tabs: [{ id: "c", active: true }] }];
const panes = [
  { pane: "1", tab: "a", terminal: "t1" }, { pane: "2", tab: "a", terminal: "t2", focused: true }, { pane: "3", tab: "a", terminal: null, mod: "x" },
  { pane: "4", tab: "c", terminal: "vps/t1", focused: true },
];
eq("beside the focused pane of the shown tab", targetFor(panes, spaces).pane.pane, "2");
eq("or beside the pane that was asked for", targetFor(panes, spaces, { pane: "1" }).pane.pane, "1");
eq("a tab with only a mod pane still takes one beside it", targetFor([panes[2]], spaces).pane.pane, "3");
eq("the asked pane's own session", targetFor(panes, spaces, { pane: "4" }).space.machine, "vps");
eq("a session asked for", targetFor(panes, spaces, { space: "s2" }).space.id, "s2");
eq("no pane, no anchor", targetFor([], spaces).pane, null);

const to = targetFor(panes, spaces);
eq("split right", placeCommand("right", ["x"], to), ["pane.split", { direction: "right", pane: "2", argv: ["x"] }]);
eq("split down", placeCommand("down", ["x"], to), ["pane.split", { direction: "down", pane: "2", argv: ["x"] }]);
eq("new tab", placeCommand("tab", ["x"], to), ["tab.new", { space: "s1", argv: ["x"] }]);
eq("with no session, a new one", placeCommand("right", ["x"], targetFor([], [])), ["space.new", { argv: ["x"] }]);
eq("a session with nothing to split gets a tab", placeCommand("right", ["x"], { space: { id: "s1" }, pane: null }), ["tab.new", { space: "s1", argv: ["x"] }]);

const direct = (place, where) => directArgs(place, ["x"], where, "/h");
eq("a split needs no help", [direct("right", to), direct("down", to)], [null, null]);
eq("a tab is started by dactyl, in the focused pane's folder", direct("tab", { space: { id: "s1" }, pane: { pane: "2", cwd: "/w" } }), ["window", "new", "-s", "s1", "--shell", "none", "--cwd", "/w", "--focus", "--", "x"]);
eq("and a session", direct("session", targetFor(panes, spaces, { place: "session" })), ["session", "new", "--unnamed", "--shell", "none", "--cwd", "/h", "--focus", "--", "x"]);
eq("as is the first one", direct("right", targetFor([], [])).slice(0, 3), ["session", "new", "--unnamed"]);

const wanting = { flavor: "x", title: "Log", fields: [
  { name: "level", label: "Level", kind: "choice", choices: ["info", "warning"], required: true },
  { name: "lines", label: "Lines", kind: "integer", min: null, max: null },
] };
const kept = { "dactyl.blocks": [wanting], "dactyl.blocks.form": { flavor: "x", at: Date.now() } };
globalThis.H = { shared: (k) => kept[k] ?? null, setShared() {}, checking: () => false, settings: () => ({}), layoutOptions: () => ({ reduce_motion: "on" }), props: () => ({}), window: () => ({}),
  theme: () => ({ foreground: "#EEEEEE", popover: "#222222" }), panes: () => [], spaces: () => [], home: () => "/home/me" };
const { default: Form } = await fakeHost({ "main.js": "mods/dactyl-block-form/main.js" })("main.js");
const started = [];
const cx = { notify() {}, focus_handle: () => ({ focus() {} }), bind_keys() {}, timer: { after() {}, every() {} }, spawn: (f) => started.push(f) };
const form = new Form();
form.init(null, cx);
const named = (el, id) => (el?.calls?.some((c) => c[0] === "id" && c[1] === id) ? el : el?.kids?.map((k) => named(k, id)).find(Boolean));
const text = (el) => (typeof el === "string" ? el : Array.isArray(el) ? el.map(text).join(" ") : el?.kids ? text(el.kids) : "");
const press = () => named(form.render(), "bf-open").calls.find((c) => c[0] === "on_click")[1]({}, cx);
const faded = () => named(form.render(), "bf-open").calls.find((c) => c[0] === "opacity")[1];
eq("a form that is not filled in says nothing yet, and Open is not faded", [text(form.render()).includes("Needs a value"), faded()], [false, 1]);
form.at = 1;
press();
eq("Open goes to the field that needs a value and says so", [form.at, text(form.render()).includes("Needs a value"), started.length], [0, true, 0]);
form.values.level = 0;
form.values.lines = "many";
press();
eq("or to the one that is wrong", [form.at, text(form.render()).includes("Needs a value"), started.length], [1, false, 0]);
form.values.lines = "5";
press();
eq("and starts the block once it can", [started.length, faded()], [1, 0.4]);
let focused = 0;
form.inputs.lines.focus = () => { focused++; };
await started[0](cx);
eq("a start that fails gives the keyboard back to the field", [Boolean(form.error), form.at, focused], [true, 1, 1]);

finish();
