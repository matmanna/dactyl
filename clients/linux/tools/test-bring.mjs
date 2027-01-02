// run: node clients/linux/tools/test-bring.mjs
import { eq, fakeHost, finish } from "./harness.mjs";

let updater, ran, answers, told, written, cards, files;
globalThis.H = {
  appHome: () => "/app", checking: () => false,
  readTextFile: async (path) => (path === "/app/dactyl/updater" ? updater : files[path] ?? null),
  writeTextFile: async (path, text, expected) => {
    if ((files[path] ?? null) !== expected) throw new Error("The file changed outside Herdr");
    files[path] = text; written.push([path, text]);
  },
  openOverlay: (o) => { cards.push(o.mod); return `c${cards.length}`; }, closeOverlay: (o) => { cards.push(`closed ${o}`); }, props: () => ({ run: "7", overlay: "c1" }),
  exec: async (cmd, args) => {
    ran.push([cmd, ...args]);
    const got = answers[["find", "state", "restore"].includes(args[1]) ? args[1] : args[1] === "remove" ? (args.includes("--dry-run") ? "dry" : "remove") : args[2]];
    if (got instanceof Error) throw got;
    return typeof got === "object" && "code" in got ? got : { code: 0, stdout: JSON.stringify(got) + "\n", stderr: "" };
  },
  notify: (n) => { told.push(n); return "o1"; },
};
const load = fakeHost({ "rows-bring.js": "mods/dactyl-settings/rows-bring.js", "copying.js": "mods/dactyl-copying/main.js" });
const { findSetups, bringOver, choicesOf, troubles, stopCopy, settled } = await load("dactyl-bring.js");
const Copying = (await load("copying.js")).default;
const { loadBringRows, bringRows } = await load("rows-bring.js");

const item = (id, kind, more = {}) => ({ id, kind, state: "ready", chosen: true, count: 1, left: 1, names: [], ...more });
const herdr = { id: "herdr", name: "Herdr", items: [
  item("herdr.sessions", "sessions", { count: 3, left: 2, tabs: 5 }), item("herdr.theme", "theme", { names: ["harbor"] }),
  item("herdr.settings", "settings", { font: "Iosevka", font_size: 15 }), item("herdr.keys", "keys", { left: 4, skipped: 2 }),
  item("herdr.machines", "machines", { names: ["box"], chosen: false }),
] };
const rex = { id: "rex", name: "Rex", items: [{ id: "rex.config", kind: "config", state: "automatic", names: [] }, item("rex.plugins", "plugins", { names: ["me/clock"], chosen: false })] };
const idle = (more = {}) => ({ running: false, run: "7", made: 0, total: 0, copied: 0, changed: false, stopped: false, brief: false, ...more });
const reset = (sources = [herdr, rex]) => {
  updater = "/share/clients/linux/setup/update.py\n"; ran = []; told = []; files = {}; written = []; cards = [];
  answers = { find: { version: 1, found: true, ready: 6, sources, unreadable: [] }, state: idle() };
};
let clock = 1000;
Date.now = () => clock;
const wait = (ms) => { clock += ms; };
const settle = async () => { for (let i = 0; i < 20; i++) await new Promise((done) => setImmediate(done)); };
const cx = { spawn: (fn) => fn(cx), notify: () => {} };
const rowsOf = (screen) => {
  const rows = [];
  bringRows(screen, (section, id, title, control, more) => rows.push({ section, id, title, ...control, ...more }));
  return rows;
};

reset();
eq("find is asked for this window's home", [(await findSetups()).ready, ran], [6, [["python3", "/share/clients/linux/setup/bring-over.py", "find", "--json", "--home", "/app"]]]);
for (const [name, change] of Object.entries({
  "no updater": () => { updater = null; }, "windows": () => { updater = "C:\\share\\update.ps1"; }, "an error": () => { answers.find = { code: 1, stdout: "", stderr: "x" }; },
  "no python": () => { answers.find = new Error("not found"); }, "another version": () => { answers.find = { version: 2, sources: [] }; },
})) {
  reset();
  change();
  eq(`${name}: nothing`, await findSetups(), null);
}

eq("the choices", choicesOf(herdr).map((c) => [c.ids.join(" "), c.label, c.chosen]), [
  ["herdr.sessions", "2 sessions as new shells", true], ["herdr.theme herdr.settings", "Theme harbor, Iosevka 15", true],
  ["herdr.keys", "4 shortcuts, 2 left out", true], ["herdr.machines", "1 machine: box", false]]);
eq("only what is ready is a choice", choicesOf(rex).map((c) => c.label), ["1 plugin: me/clock"]);

const live = { id: "rex", name: "Rex", items: [item("rex.sessions", "sessions", { count: 2, left: 2, ways: ["live", "copy"], way: "live" })] };
eq("sessions of Rex go two ways", choicesOf(live).map((c) => [c.ids[0], c.label, c.chosen]), [
  ["rex.sessions", "2 sessions, still running in Rex", true], ["rex.sessions:copy", "2 sessions as new shells", false]]);
eq("and the row says what closing does", rowsOf({ setups: { sources: [live] } })[0].message, "A running session closed here also ends in Rex");

reset([herdr, { id: "rex", name: "Rex", items: [rex.items[0]] }]);
const screen = { writing: Promise.resolve(), load: async () => {} };
eq("no row before it is known", rowsOf(screen), []);
await loadBringRows(screen, cx);
const [row, ...rest] = rowsOf(screen);
eq("a row for a source with a choice", [row.section, row.title, row.type, row.options.length, rest.length], ["about", "Copy from Herdr", "pick", 4, 0]);

ran = [];
answers["herdr.theme"] = { code: 1, stdout: JSON.stringify({ item: "herdr.theme", state: "failed", why: "no-window", message: "Open the Dactyl window first" }), stderr: "" };
answers["herdr.settings"] = { item: "herdr.settings", state: "done", count: 2 };
row.set(cx, "look");
row.set(cx, "keys");
await settle();
eq("one that fails does not stop the next, and one runs at a time", ran.map((r) => r[3]).filter((a) => a !== "--home"), ["herdr.theme", "herdr.settings", "--json"]);
eq("and is said", told, [{ title: "Not everything was copied", body: "Open the Dactyl window first", level: "error" }]);
told = [];
answers["herdr.keys"] = { item: "herdr.keys", state: "done", count: 4 };
rowsOf(screen)[0].set(cx, "keys");
await settle();
eq("a copy that worked", told, [{ title: "Copied from Herdr", body: "4 shortcuts, 2 left out", level: "success" }]);

answers["herdr.sessions"] = { code: 1, stdout: "", stderr: "this is already running for this window\n" };
const lines = [];
await bringOver(["herdr.sessions", "herdr.keys"], (l) => lines.push(l.state));
eq("each result is told as it comes", lines, ["failed", "done"]);
eq("a second copy says it has to wait", (await bringOver(["herdr.sessions"]))[0].message, "Something else is still being copied");
answers["herdr.sessions"] = { code: 1, stdout: "", stderr: "Traceback\nPermissionError: [Errno 13] Permission denied: '/h/x'\n" };
const [raw] = await bringOver(["herdr.sessions"]);
eq("an error of the tool itself is a sentence, with the rest for the log", [raw.message, raw.detail.includes("/h/x")], ["Could not be copied", true]);
eq("troubles", troubles([
  { state: "done" }, { state: "partly", failed: 1, detail: "no such folder" },
  { state: "failed", machines: [{ name: "box", state: "done" }, { name: "shop", state: "failed", why: "needs-dactyl-core" }, { name: "den", state: "failed", message: "timed out" }] },
]), ["1 session could not be made", "shop needs dactyl-core. Use Add a machine over SSH", "den: timed out"]);

// many sessions
const big = { id: "term", name: "Herdr in the terminal", items: [item("herdr-terminal.sessions", "sessions", { count: 87, left: 87, terminals: 190 })] };
eq("the choice says how many terminals", choicesOf(big)[0].label, "87 sessions (190 terminals) as new shells");
reset([big]);
answers.find.large = 20;
answers.find.in_use = true;
await loadBringRows(screen, cx);
let asked;
screen.openPick = (_cx, row) => { asked = row; };
ran = [];
rowsOf(screen)[0].set(cx, "sessions");
await settle();
eq("many are asked about, Cancel first, and nothing runs", [ran, asked.title, asked.message, asked.options.map((o) => o.label)],
  [[], "Copy 87 sessions?", "This opens 190 terminals, and each starts a shell", ["Cancel", "Copy 87 sessions (190 terminals)"]]);
wait(1000);
asked.set(cx, "no");
await settle();
eq("cancel copies nothing", ran, []);
answers["herdr-terminal.sessions"] = { item: "herdr-terminal.sessions", state: "done", count: 87 };
rowsOf(screen)[0].set(cx, "sessions");
asked.set(cx, "yes");
await settle();
eq("a second press of the same click copies nothing", ran, []);
wait(1000);
asked.set(cx, "yes");
await settle();
eq("yes copies, under an id it can be stopped by", [ran[0].slice(2, 5), /^\d+$/.test(ran[0][5])], [["apply", "herdr-terminal.sessions", "--run"], true]);
eq("a card shows, and is left to close itself", cards, ["dactyl-copying"]);

reset([{ ...herdr, items: [herdr.items[0], herdr.items[1]] }]);
answers.find.in_use = true;
await loadBringRows(screen, cx);
eq("in a used window sessions are not the first choice", rowsOf(screen)[0].options.map((o) => o.value), ["look", "sessions"]);

// taking a copy back
const sure = settled();
eq("a press right after the button shows does not count", [sure(), (wait(100), sure())], [false, false]);
wait(1000);
eq("one that comes on its own does", sure(), true);

reset();
answers.state = idle({ copied: 3, changed: true });
await loadBringRows(screen, cx);
let last = rowsOf(screen)[0];
eq("copies can be taken back", [last.title, last.note, last.label, last.aside.label], ["Copies", "3 sessions copied", "Remove copied sessions", "Restore theme and settings"]);
answers.dry = { removed: 1, used: 1, changed: 1, unknown: 0 };
answers.remove = { removed: 1, used: 1, changed: 1, unknown: 0 };
ran = []; told = []; asked = null;
last.press(cx);
await settle();
eq("removing counts first and asks, Cancel first", [ran.map((r) => r[2]), ran[0].includes("--dry-run"), asked.title, asked.message, asked.options.map((o) => o.label)],
  [["remove"], true, "Remove 1 session?", "Their history goes. 1 kept: typed in or running something. 1 kept: changed since", ["Cancel", "Remove 1 session"]]);
ran = [];
asked.set(cx, "yes");
await settle();
eq("a yes right after the question does nothing", ran, []);
wait(1000);
asked.set(cx, "no");
await settle();
eq("nor does Cancel", ran, []);
wait(1000);
asked.set(cx, "yes");
await settle();
eq("a yes of its own removes and says what stayed", [ran[0].slice(2, 3), ran[0].includes("--dry-run"), told[0]?.title, told[0]?.body],
  [["remove"], false, "Removed 1 session", "1 kept: typed in or running something. 1 kept: changed since"]);

answers.restore = { restored: 1, kept: ["theme"] };
told = [];
rowsOf(screen)[0].aside.press(cx);
await settle();
eq("restore says what was kept", told[0], { title: "Theme and settings restored", body: "Kept what you changed since: theme", level: "success" });
answers.restore = { restored: 0, kept: ["theme"] };
told = [];
rowsOf(screen)[0].aside.press(cx);
await settle();
eq("and says when nothing was put back", told[0]?.title, "Nothing restored");

answers.restore = { restored: 0, kept: [], unread: ["settings"] };
told = [];
rowsOf(screen)[0].aside.press(cx);
await settle();
eq("and names a file that could not be read", told[0]?.body, "Left alone, could not be read: settings");

answers.state = idle({ running: true, copied: 2, run: "7" });
await loadBringRows(screen, cx);
last = rowsOf(screen)[0];
written = [];
last.press(cx);
await settle();
eq("a running copy can be stopped", [last.label, last.aside, written], ["Stop", undefined, [["/app/dactyl/bring-over.stop", "7"]]]);
await stopCopy("8");
eq("and the next one too, over the stop left from before", files["/app/dactyl/bring-over.stop"], "8");
answers.state = idle({ copied: 2, run: "7", stopped: false, made: 1, total: 9 });
await loadBringRows(screen, cx);
eq("a killed one is not running", rowsOf(screen)[0].label, "Remove copied sessions");

// the card
const text = (node, out = []) => {
  if (typeof node === "string") out.push(node);
  else if (Array.isArray(node)) node.forEach((n) => text(n, out));
  else if (node && typeof node === "object") Object.values(node.children ?? node).forEach((n) => text(n, out));
  return out;
};
const card = () => {
  const c = new Copying();
  c.run = "7"; c.quiet = 0; c.state = null;
  return c;
};
cards = [];
let c = card();
c.see(idle({ running: false }));
eq("before the lock is taken nothing is decided", [cards, c.quiet], [[], 1]);
c.see(idle({ running: true, made: 1, total: 3 }));
c.see(idle({ made: 3, total: 3, brief: true, copied: 3 }));
eq("between two sources it stays", cards, []);
c.see(idle({ made: 3, total: 3, brief: true, copied: 3 }));
eq("a small copy into a new window leaves by itself", cards, ["closed c1"]);
for (const [name, end] of Object.entries({ "a stopped one": { stopped: true, brief: true, made: 1, total: 3 }, "a killed one": { brief: true, made: 1, total: 3 }, "a large one": { made: 30, total: 30 } })) {
  cards = [];
  c = card();
  for (let i = 0; i < 8; i++) c.see(idle({ copied: end.made, ...end }));
  eq(`${name} stays`, cards, []);
}
cards = [];
c = card();
for (let i = 0; i < 8; i++) c.see(idle({ run: "6", copied: 2 }));
eq("a card for a copy that never started goes", cards[0], "closed c1");

cards = [];
c = card();
c.done = { title: "Removed 2 sessions" };
c.see(idle({ running: true, run: "8", total: 2 }));
eq("a card left from before starts over for a new copy", [c.done, c.run], [null, "8"]);

answers.dry = { removed: 2, used: 0, changed: 0, unknown: 0 };
answers.remove = { removed: 2, used: 0, changed: 0, unknown: 0 };
c = card();
c.quiet = 2;
c.state = idle({ copied: 2, made: 2, total: 2 });
ran = [];
c.ask(cx);
await settle();
eq("the card asks before it removes", [ran.map((r) => r.includes("--dry-run")), c.asking.said.removed], [[true], 2]);
ran = [];
c.remove(cx);
await settle();
eq("a press on the way in removes nothing", [ran, Boolean(c.asking)], [[], true]);
wait(1000);
c.remove(cx);
await settle();
eq("a later one removes", [ran.length, c.done.title], [1, "Removed 2 sessions"]);
reset();
answers["a.sessions"] = { item: "a.sessions", state: "stopped", count: 4 };
ran = [];
await bringOver(["a.sessions", "b.theme"], undefined, "9");
eq("nothing else starts after a stop", ran.map((r) => r[3]), ["a.sessions"]);
finish();
