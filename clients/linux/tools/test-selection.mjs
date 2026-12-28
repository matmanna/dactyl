// run: node clients/linux/tools/test-selection.mjs
// what a script is told about selected text, and a page a script opens
import { check, eq, fakeHost, finish } from "./harness.mjs";

const load = fakeHost();
let now = 1000000;
Date.now = () => now;
const line = (text, wrapped = false) => ({ wrapped, cells: [...text].map((c) => ({ text: c === " " ? "" : c, wide: c === "漢" })) });
const rows = [line("first line  "), line("wraps he", true), line("re"), line("漢 end")];
const world = { terminals: [], file: null, wrote: [], taken: false, ran: [] };
globalThis.H = {
  appHome: () => "/a",
  terminals: () => world.terminals,
  terminalRows: (_t, from, count) => ({ rows: rows.slice(from, from + count) }),
  readTextFile: async () => world.file,
  writeTextFile: async (path, text, expected) => { check("the file is replaced as it was read", path === "/a/dactyl/selection/copied.json" && expected === world.file); world.file = text; world.wrote.push(text); },
  exec: async (...a) => { world.ran.push(a); return { code: 1, stdout: "", stderr: "" }; },
  run: () => {}, shared: () => [], setShared: () => {}, panes: () => [], spaces: () => [], home: () => "/h", checking: () => false,
};
const { selectedText, SelectionWatch } = await load("dactyl-selection.js");
const { openLink } = await load("dactyl-web.js");
const at = (r1, c1, r2, c2) => ({ start: { row: r1, col: c1 }, end: { row: r2, col: c2 } });

eq("part of a row", selectedText("t", at(0, 0, 0, 4)), "first");
eq("rows, without the blanks at their ends", selectedText("t", at(0, 6, 1, 4)), "line\nwraps");
eq("a wrapped row goes on", selectedText("t", at(1, 0, 2, 1)), "wraps here");
eq("selected backwards", selectedText("t", at(0, 4, 0, 0)), "first");
eq("a wide character takes two columns", selectedText("t", at(3, 3, 3, 5)), "end");

const steps = [];
let done;
const cx = { sleep: async (ms) => { now += ms; steps.shift()?.(); }, spawn: (fn) => { done = fn(cx); } };
const watch = new SelectionWatch();
const t = (selection) => [{ address: "t1", selection }];
world.terminals = t(at(0, 0, 0, 4));
steps.push(() => {}, () => {}, () => {}, () => {}, () => { world.terminals = t(at(0, 0, 0, 2)); }, () => { world.terminals = t(at(0, 6, 0, 9)); });
watch.watch(4, cx);
await done;
const told = world.wrote.filter((w) => w !== "{}").map((w) => JSON.parse(w));
check("told once, when the selection rests", told.length === 1 && told[0].text === "line" && told[0].terminal === "t1", world.wrote);
check("what was selected before is not told", !told.some((w) => w.text === "first"), world.wrote);
check("the text is taken off the disk", world.file === "{}", world.file);

const opened = [];
await openLink("https://a.dev/x", { open_url: (u) => opened.push(u) });
check("without a browser block, the system's browser opens it", opened[0] === "https://a.dev/x", opened);

finish();
