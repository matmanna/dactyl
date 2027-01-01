// run: node clients/linux/tools/test-blockfile.mjs
// what a person does in a block file, and the text that goes to an agent
import { readFileSync } from "node:fs";
import { check, eq, fakeHost, finish } from "./harness.mjs";
import * as m from "../mods/dactyl-block-file/model.js";

const ideas = { part: "list", id: "ideas", ticks: true, add: "New", items: [{ id: "a", text: "First" }, { id: "b", text: "Second", ticked: true }, { id: "c", text: "Old", done: true }] };
const icons = { part: "grid", id: "icons", states: [{ id: "yes", label: "Yes" }, { id: "no" }], items: [
  { id: "x", name: "X", file: "x.png", picture: { src: "1.png", size: [64, 32] } }, { id: "y", name: "y.png", file: "y.png", state: "no", picture: { src: "2.png" } }] };
const note = { part: "field", id: "note" };
const block = { parts: [ideas, { part: "row", parts: [note] }], foot: [icons] };

let kept = m.setTick(ideas, {}, ideas.items[0], true);
kept = m.add(ideas, kept, "  Third ");
eq("ticks and added items are the answer", m.answers(block, kept).ideas, { ticked: ["a", "b", "Third"], added: ["Third"] });
eq("an item that is done stays as it is", m.setTick(ideas, kept, ideas.items[2], true), kept);
eq("the same item is not added twice", m.add(ideas, kept, "Third"), kept);
eq("an added item goes with its tick", m.answers(block, m.setTick(ideas, kept, m.listItems(ideas, kept).at(-1), false)).ideas.added, []);
const grown = { ...ideas, items: [...ideas.items, { id: "d", text: "Third" }] };
eq("an added item that the file has now is there once and keeps its tick", m.answers({ parts: [grown] }, kept).ideas, { ticked: ["a", "b", "d"], added: [] });
eq("and its tick can be taken away", m.answers({ parts: [grown] }, m.setTick(grown, kept, grown.items[3], false)).ideas.ticked, ["a", "b"]);
const reworded = { ...ideas, items: [{ id: "a", text: "Something else" }] };
eq("a tick is for the words that were ticked", m.answers({ parts: [reworded] }, kept).ideas.ticked, ["Third"]);

const marked = m.setMark(icons, {}, icons.items[0], "yes");
eq("a mark moves the picture to its filter", m.filters(icons, marked).map((f) => [f.id, f.count]), [["", 2], ["-", 0], ["yes", 1], ["no", 1]]);
eq("a mark can be taken back", m.stateOf(icons, m.setMark(icons, marked, icons.items[0], null), icons.items[0]), null);
eq("a new version of the picture waits again", m.stateOf(icons, marked, { ...icons.items[0], picture: { src: "9.png" } }), null);
eq("so does one whose state says something else now", m.stateOf({ ...icons, states: [{ id: "yes", label: "Delete" }] }, marked, icons.items[0]), null);

const approve = { part: "check", id: "ok", label: "Approve the release" };
const agreed = m.setOn(approve, {}, true);
eq("a check stays with its label, and comes back with it", [approve, { ...approve, label: "Delete the old database" }, approve].map((p) => m.isOn(p, agreed)), [true, false, true]);
for (const [name, part] of [["a field", { part: "field", id: "ok" }], ["a list", { ...ideas, id: "ok" }], ["a grid", { ...icons, id: "ok" }]])
  eq(`an answer to a check is none to ${name}`, m.answers({ parts: [part] }, agreed), m.answers({ parts: [part] }, {}));

const all2 = [(k) => m.setText(note, k, "my words"), (k) => m.add(ideas, k, "Mine"), (k) => m.setTick(ideas, k, ideas.items[0], true), (k) => m.setMark(icons, k, icons.items[0], "yes")].reduce((k, f) => f(k), agreed);
const relabelled = { title: "Another", parts: [{ ...ideas, label: "Another" }, { ...note, label: "Another" }, { ...icons, label: "Another" }, approve] };
eq("another title or label clears nothing", [m.answers(relabelled, all2), m.cleared({ title: "T", parts: [ideas, note, icons, approve] }, relabelled, all2)],
  [{ ideas: { ticked: ["a", "b", "Mine"], added: ["Mine"] }, note: "my words", icons: { yes: ["x"], no: ["y"] }, ok: true }, 0]);
const before = { title: "T", parts: [{ ...ideas, items: [{ id: "a", text: "First" }, { id: "Two", text: "Two" }] }, icons, approve] };
const given = m.setTick(ideas, all2, { id: "Two", text: "Two" }, true);
const now = (change) => ({ title: "T", parts: [{ ...before.parts[0], ...change.list }, { ...icons, ...change.grid }, { ...approve, ...change.check }] });
eq("answers that are cleared are counted", [{ list: { items: [{ id: "a", text: "Other" }, { id: "New", text: "New" }] } }, { list: { items: [{ id: "a", text: "First" }] } }, { check: { label: "Delete" } },
  { grid: { states: [{ id: "yes", label: "Delete" }, { id: "no" }] } }, { grid: { items: [{ ...icons.items[0], picture: { src: "9.png" } }] } }].map((c) => m.cleared(before, now(c), given)), [2, 0, 1, 1, 0]);

const pick = (...items) => ({ title: "T", parts: [{ part: "list", id: "l", ticks: true, items }] });
const told = (was, on, then) => m.cleared(was, then, m.setTick(was.parts[0], {}, was.parts[0].items[0], on));
const ready = { id: "a", text: "One", ticked: true };
eq("so is one that the person took the tick from", [told(pick(ready), false, pick({ ...ready, text: "Other" })), told(pick(ready), false, pick({ id: "a", text: "Other" })),
  told(pick({ id: "One", text: "One", ticked: true }), false, pick({ id: "Other", text: "Other", ticked: true })), told(pick(ready), true, pick({ id: "a", text: "Other" })), told(pick({ id: "a", text: "One" }), true, pick({ id: "a", text: "One", done: true }))], [1, 0, 1, 1, 0]);
const two = pick({ id: "One", text: "One" }, { id: "Two", text: "Two" });
const first = m.setTick(two.parts[0], {}, two.parts[0].items[0], true);
const later = pick({ id: "1", text: "Zero" }, { id: "2", text: "One" }, { id: "3", text: "Two" });
eq("a tick stays with its words when the item gets an id", [m.answers(later, first).l.ticked, m.cleared(two, later, first)], [["2"], 0]);
eq("and not when two items have them", m.answers(pick({ id: "1", text: "One" }, { id: "2", text: "One" }), first).l.ticked, []);
eq("it can be taken away there", m.answers(later, m.setTick(later.parts[0], first, later.parts[0].items[1], false)).l.ticked, []);
const shown = (src, state) => ({ title: "T", parts: [{ ...icons, items: [{ ...icons.items[1], state, picture: { src } }] }] });
const unmarked = shown("2.png", "no");
eq("a mark that was taken away and is back is counted", m.cleared(unmarked, shown("9.png", "no"), m.setMark(unmarked.parts[0], {}, unmarked.parts[0].items[0], null)), 1);

let many = {};
for (let i = 0; i < 400; i++) many = m.setTick({ ...ideas, items: [{ id: "a", text: `v${i}` }] }, many, { id: "a", text: `v${i}` }, true);
eq("answers to old words are kept up to a limit", [Object.keys(many.ticks.ideas).length, Object.keys(many.ticks.ideas).at(-1)], [202, "a\nv399"]);
const huge = { ...given, text: { note: "kept", gone: "\u4e2d".repeat(400000) } };
const small = m.written("/f", block, huge);
eq("a file that would be too long keeps the answers to what is there now", [small.length < 9000, m.answers(block, m.keptFrom(small))], [true, m.answers(block, huge)]);
eq("a field holds as much as fits", m.fieldText(note, m.setText(note, {}, "x".repeat(m.FIELD + 9))).length, m.FIELD);
const fields = Array.from({ length: 12 }, (_, i) => ({ part: "field", id: `f${i}` }));
let full = {};
for (const f of fields) full = m.setText(f, full, "x".repeat(m.FIELD));
let why = null;
try { m.written("/f", { parts: fields }, full); } catch (e) { why = e.message; }
eq("answers that the window could not read again are not written", why, "They are too long");
const builtIn = { part: "list", id: "toString", ticks: true, items: [{ id: "constructor", text: "constructor" }, { id: "valueOf", text: "valueOf" }] };
eq("names that every object has are only names", [m.answers({ parts: [builtIn] }, {}), m.fieldText({ part: "field", id: "constructor" }, {}), m.about("{constructor}", { name: "x" }, icons, {})],
  [{ toString: { ticked: [], added: [] } }, "", "{constructor}"]);
for (const text of ["", "[]", "{", "null", '{"kept":[1]}', '{"kept":{"ideas":5,"note":["x"]}}', '{"kept":{"ticks":{"ideas":[]},"added":{"ideas":{}},"text":[]}}'])
  eq(`saved answers that read ${text || "nothing"}`, m.answers(block, m.keptFrom(text)), m.answers(block, {}));

const shared = JSON.parse(readFileSync(new URL("blockfile-answers.json", import.meta.url), "utf8"));
for (const c of shared) eq(`as the command line: ${c.name}`, m.answers(c.block, c.kept), c.answers);

const keys = new m.Keys();
keys.down("enter", 0);
eq("a held key is not quiet, nor right after it is up", [keys.quiet(1000), (keys.up("enter", 1000), keys.quiet(1300)), keys.quiet(1700)], [false, false, true]);
eq("without a key there is nothing to wait for", new m.Keys().quiet(0), true);

eq("the text lists what was ticked", m.textToSend(block, kept, "Build:\n{ideas}"), "Build:\n- First\n- Second\n- Third");
eq("and the pictures with a mark, with their files", m.textToSend(block, marked, "{icons:yes}|{icons:no}"), "- X (x.png)|- y.png");
eq("line breaks at the end are not sent", m.textToSend(block, kept, "Go\n{note}{icons:no}\n\n"), "Go\n(none)- y.png");
eq("nothing chosen is nothing to send", m.textToSend(block, {}, "Draw again: {icons:yes}"), null);
eq("one of two that is empty says so", m.textToSend(block, m.setText(note, {}, "hi"), "{icons:yes} {note}"), "(none) hi");
eq("text about the chosen picture", m.about("{name} {size} {state}\n{note}", icons.items[0], icons, marked), "X 64 x 32 Yes\n");

const spaces = [{ id: "s", tabs: [{ id: "t1" }, { id: "t2" }] }, { id: "o", tabs: [{ id: "t3" }] }];
const pane = (pane, tab, key, more) => ({ pane, tab, terminal: `T${pane}`, program: { key, name: key, agent: false }, ...more });
const all = [pane("1", "t3", "claude"), pane("2", "t2", "codex"), pane("3", "t2", "claude"), pane("4", "t1", "zsh"), pane("5", "t1", "claude", { terminal: "box/T5" })];
const sent = (to) => m.agentFor(all, spaces, "t1", to)?.pane ?? null;
eq("the nearest agent of this session, never a shell or another machine", [sent(), sent("claude"), sent("gemini")], ["2", "3", null]);
const names = readFileSync(new URL("../../../compat/rex-cli/agentprompts.py", import.meta.url), "utf8").match(/^AGENTS = \{(.*)\}/m)[1].match(/\w+/g);
eq("the same agents as the command line", m.AGENTS, names);

eq("less is better", [m.change({ change: -7 }, { better: "lower" }), m.change({ change: 7 }, { better: "lower" }), m.change({ change: 7 }, {})].map((c) => c.tone), ["good", "bad", "dim"]);
eq("a picture keeps its shape", [m.contain([200, 100], 100, 100), m.contain([10, 20], 100, 100)], [[100, 50], [50, 100]]);
check("a flat or short line has points that can be drawn", [[5, 5, 5], [1]].every((p) => m.sparkPoints(p).flat().every(Number.isFinite)));

globalThis.H = new Proxy({}, { get: () => () => null });
const { asBlock } = await fakeHost()("dactyl-icons.js");
eq("its pane is a block with the title as its name", asBlock({ mod: "dactyl-block-file", name: "Ideas" }).program?.name, "Ideas");
finish();
