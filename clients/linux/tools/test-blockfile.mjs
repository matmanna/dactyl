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

let kept = m.tick(ideas, {}, ideas.items[0]);
kept = m.add(ideas, kept, "  Third ");
eq("ticks and added items are the answer", m.answers(block, kept).ideas, { ticked: ["a", "b", "Third"], added: ["Third"] });
eq("an item that is done stays as it is", m.tick(ideas, kept, ideas.items[2]), kept);
eq("the same item is not added twice", m.add(ideas, kept, "Third"), kept);
eq("an added item goes with its tick", m.answers(block, m.tick(ideas, kept, m.listItems(ideas, kept).at(-1))).ideas.added, []);
const grown = { ...ideas, items: [...ideas.items, { id: "d", text: "Third" }] };
eq("an added item that the file has now is not there twice", m.listItems(grown, kept).filter((i) => i.text === "Third").length, 1);

const marked = m.mark(icons, kept, icons.items[0], "yes");
eq("a mark moves the picture to its filter", m.filters(icons, marked).map((f) => [f.id, f.count]), [["", 2], ["-", 0], ["yes", 1], ["no", 1]]);
eq("the same mark again takes it back", m.stateOf(icons, m.mark(icons, marked, icons.items[0], "yes"), icons.items[0]), null);
eq("a new version of the picture waits again", m.stateOf(icons, marked, { ...icons.items[0], picture: { src: "9.png" } }), null);

eq("the text lists what was ticked", m.textToSend(block, kept, "Build:\n{ideas}"), "Build:\n- First\n- Second\n- Third");
eq("and the pictures with a mark, with their files", m.textToSend(block, marked, "{icons:yes}|{icons:no}"), "- X (x.png)|- y.png");
eq("nothing chosen is nothing to send", m.textToSend(block, {}, "Draw again: {icons:yes}"), null);
eq("one of two that is empty says so", m.textToSend(block, { note: "hi" }, "{icons:yes} {note}"), "(none) hi");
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
