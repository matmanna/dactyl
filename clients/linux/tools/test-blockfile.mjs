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

const approve = { part: "check", id: "ok", label: "Approve the release", asks: "Approve the release" };
const agreed = m.setOn(approve, {}, true);
eq("an answer stays with its question", [approve, { ...approve, asks: "Delete the old database" }].map((p) => m.isOn(p, agreed)), [true, false]);
for (const [name, part] of [["a field", { part: "field", id: "ok", asks: approve.asks }], ["a list", { ...ideas, id: "ok", asks: approve.asks }], ["a grid", { ...icons, id: "ok", asks: approve.asks }]])
  eq(`an answer to a check is none to ${name}`, m.answers({ parts: [part] }, agreed), m.answers({ parts: [part] }, {}));
const builtIn = { part: "list", id: "toString", ticks: true, items: [{ id: "constructor", text: "constructor" }, { id: "valueOf", text: "valueOf" }] };
eq("names that every object has are only names", [m.answers({ parts: [builtIn] }, {}), m.fieldText({ part: "field", id: "constructor" }, {}), m.about("{constructor}", { name: "x" }, icons, {})],
  [{ toString: { ticked: [], added: [] } }, "", "{constructor}"]);
for (const text of ["", "[]", "{", "null", '{"kept":[1]}', '{"kept":{"ideas":5,"note":["x"]}}', '{"kept":{"ideas":{"kind":"list","ticks":[],"added":{}}}}'])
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
