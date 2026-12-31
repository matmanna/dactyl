// run: node clients/linux/tools/test-bring.mjs
import { eq, fakeHost, finish } from "./harness.mjs";

let updater, ran, answers, told;
globalThis.H = {
  appHome: () => "/app", checking: () => false,
  readTextFile: async (path) => (path === "/app/dactyl/updater" ? updater : null),
  exec: async (cmd, args) => {
    ran.push([cmd, ...args]);
    const got = answers[args[1] === "find" ? "find" : args[2]];
    if (got instanceof Error) throw got;
    return typeof got === "object" && "code" in got ? got : { code: 0, stdout: JSON.stringify(got) + "\n", stderr: "" };
  },
  notify: (n) => { told.push(n); return "o1"; },
};
const load = fakeHost({ "rows-bring.js": "mods/dactyl-settings/rows-bring.js" });
const { findSetups, bringOver, choicesOf, troubles } = await load("dactyl-bring.js");
const { loadBringRows, bringRows } = await load("rows-bring.js");

const item = (id, kind, more = {}) => ({ id, kind, state: "ready", chosen: true, count: 1, left: 1, names: [], ...more });
const herdr = { id: "herdr", name: "Herdr", items: [
  item("herdr.sessions", "sessions", { count: 3, left: 2, tabs: 5 }), item("herdr.theme", "theme", { names: ["harbor"] }),
  item("herdr.settings", "settings", { font: "Iosevka", font_size: 15 }), item("herdr.keys", "keys", { left: 4, skipped: 2 }),
  item("herdr.machines", "machines", { names: ["box"], chosen: false }),
] };
const rex = { id: "rex", name: "Rex", items: [{ id: "rex.config", kind: "config", state: "automatic", names: [] }, item("rex.plugins", "plugins", { names: ["me/clock"], chosen: false })] };
const reset = (sources = [herdr, rex]) => {
  updater = "/share/clients/linux/setup/update.py\n"; ran = []; told = [];
  answers = { find: { version: 1, found: true, ready: 6, sources, unreadable: [] } };
};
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
eq("one that fails does not stop the next, and one runs at a time", ran.map((r) => r[3]), ["herdr.theme", "herdr.settings", "--json"]);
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
eq("an error of the tool itself is a sentence, with the rest for the log", [raw.message, raw.detail.includes("/h/x")], ["This could not be copied", true]);
eq("troubles", troubles([
  { state: "done" }, { state: "partly", failed: 1, detail: "no such folder" },
  { state: "failed", machines: [{ name: "box", state: "done" }, { name: "shop", state: "failed", why: "needs-dactyl-core" }, { name: "den", state: "failed", message: "timed out" }] },
]), ["1 session could not be made", "shop needs dactyl-core. Use Add a machine over SSH", "den: timed out"]);
finish();
