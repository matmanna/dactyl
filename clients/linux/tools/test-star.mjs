// run: node clients/linux/tools/test-star.mjs
import { check, eq, fakeHost, finish } from "./harness.mjs";

const FILE = "/app/dactyl/star.json";
const MINUTE = 60000;
const pause = () => new Promise((done) => setImmediate(done));

let now, file, denied, front, overlays, page, prefs, chrome, told, asked, opened, onRead, raced;
globalThis.H = {
  appHome: () => "/app", home: () => "/h", checking: () => false,
  readTextFile: async (path) => {
    if (path !== FILE) return null;
    if (denied === "read") throw new Error("Permission denied");
    onRead?.();
    return file;
  },
  writeTextFile: async (path, text, expected) => {
    if (denied) throw new Error("Permission denied");
    if (path !== FILE) throw new Error(`wrote ${path}`);
    if (file !== expected && !raced) throw new Error("File changed");
    file = text;
    return null;
  },
  exec: async (_cmd, args) => { asked.push(args.at(-1)); return overlays === null ? { code: 1, stdout: "" } : { code: 0, stdout: JSON.stringify({ overlays }) }; },
  notify: (n) => { told.push(n); return "o1"; },
  shared: (key) => (key === "dactyl.notify" ? prefs : undefined), window: () => ({ active: front, visible: front }),
  theme: () => ({ chrome }), terminals: () => [], settings: () => ({}), machines: () => [], spaces: () => [], panes: () => (page ? [{ mod: "dactyl-welcome" }] : []), updates: () => ({}),
};

// local time, so it is read back as the same day in every zone
const RealDate = Date;
globalThis.Date = class extends RealDate { constructor(...a) { super(...(a.length ? a : [now])); } static now() { return now; } };
const at = (day, hour = 10) => new RealDate(2026, 11, day, hour).getTime();

const load = fakeHost({ "system.js": "mods/dactyl-settings/system.js", "rows-system.js": "mods/dactyl-settings/rows-system.js" });
const { plan, localDay, watchStar, openStar, REPO } = await load("dactyl-star.js");
const { systemRows } = await load("rows-system.js");

const reset = (stored = null) => {
  file = stored && JSON.stringify(stored);
  denied = null; front = true; overlays = []; prefs = undefined; chrome = "#101114"; told = []; asked = []; opened = []; onRead = null; raced = false;
};

// a window's timers run when pass() reaches them
const sleeping = [];
const cx = {
  spawn: (fn) => fn(cx), open_url: (url) => opened.push(url),
  sleep: (ms) => new Promise((done) => sleeping.push({ at: now + ms, done })),
};
const settle = async () => { for (let i = 0; i < 10; i++) await pause(); };
const pass = async (ms) => {
  const until = now + ms;
  await settle();
  for (;;) {
    sleeping.sort((a, b) => a.at - b.at);
    if (!sleeping.length || sleeping[0].at > until) break;
    const next = sleeping.shift();
    now = next.at;
    next.done();
    await settle();
  }
  now = until;
};
const start = async (day, hour, windows = 1) => {
  sleeping.length = 0;
  now = at(day, hour);
  for (let i = 0; i < windows; i++) watchStar(cx);
  await settle();
};
const state = () => JSON.parse(file);

now = at(9, 23);
eq("a day is the local date", localDay(), "2026-12-09");
eq("the day rule", [null, { first: "2026-12-09" }, { first: "2026-12-08" }, { first: "2026-12-10" }].map((s) => plan(s, "2026-12-09")), ["record", "wait", "due", "record"]);
eq("shown, starred or damaged is never", [{ first: "2026-12-01", shown: "2026-12-02" }, { first: "2026-12-01", starred: "2026-12-01" }, {}, { first: 5 }].map((s) => plan(s, "2026-12-09")), Array(4).fill("never"));

reset();
await start(10);
eq("the first start is written down", state(), { first: "2026-12-10" });
await pass(8 * 60 * MINUTE);
eq("nothing on the first day, and the window is not asked", [told.length, asked.length], [0, 0]);
await start(11);
await pass(2 * MINUTE);
eq("nothing right after a start on the second day", told.length, 0);
await pass(2 * MINUTE);
eq("then one notice", told, [{ title: "Star Dactyl on GitHub", body: "Any support is appreciated :)", level: "info", timeout: 15000, icon: "mods/dactyl-toast/star.svg", action: { name: "dactyl-topbar.star" } }]);
eq("it is written down", state().shown, "2026-12-11");
await pass(8 * 60 * MINUTE);
for (const day of [11, 12, 20]) { await start(day); await pass(60 * MINUTE); }
eq("never a second one", told.length, 1);

reset();
await start(10, 22);
await pass(10 * 60 * MINUTE);
eq("a window left open shows it on the next day", [told.length, state().shown], [1, "2026-12-11"]);

reset({ first: "2026-12-10" });
await start(5);
await pass(60 * MINUTE);
eq("a clock moved back starts the count again", [told.length, state()], [0, { first: "2026-12-05" }]);
await start(6);
await pass(60 * MINUTE);
eq("and still ends in one notice", told.length, 1);

reset({ first: "2026-12-10" });
await start(11, 10, 2);
await pass(60 * MINUTE);
eq("two windows at once show one", told.length, 1);
reset({ first: "2026-12-10" });
raced = true;
await start(11, 10, 2);
await pass(60 * MINUTE);
eq("also when both writes went through", told.length, 1);
reset({ first: "2026-12-10" });
await start(11);
await pass(3 * MINUTE + 3500);
eq("a crash before it appears", [told.length, state().shown], [0, "2026-12-11"]);
await start(12);
await pass(60 * MINUTE);
eq("does not bring it back", told.length, 0);

for (const [name, how, stored] of [["a file that cannot be written", "write", { first: "2026-12-01" }], ["a file that cannot be read", "read", { first: "2026-12-01" }], ["no file, and none can be made", "write", null]]) {
  reset(stored);
  denied = how;
  for (const day of [10, 11, 12]) { await start(day); await pass(60 * MINUTE); }
  eq(`${name}: nothing`, told.length, 0);
}
for (const text of ["{", "[]", "3", ""]) {
  reset();
  file = text;
  await start(11);
  await pass(60 * MINUTE);
  eq(`damaged ${JSON.stringify(text)}: nothing, and it is left alone`, [told.length, file], [0, text]);
}

const bad = {
  "the welcome": () => { page = true; }, "the what's new card": () => { overlays = ["dactyl-whats-new"]; }, "another notice": () => { overlays = ["dactyl-toast"]; },
  "a window in the back": () => { front = false; }, "notices in the window turned off": () => { prefs = { window: false }; }, "a window that does not answer": () => { overlays = null; },
};
for (const [name, make] of Object.entries(bad)) {
  reset({ first: "2026-12-10" });
  make();
  await start(11);
  await pass(60 * MINUTE);
  const before = [told.length, state().shown];
  front = true; overlays = []; prefs = undefined; page = false;
  await pass(6 * MINUTE);
  eq(`${name}: it waits for a calm moment`, [before, told.length], [[0, undefined], 1]);
}
reset({ first: "2026-12-10" });
await start(11);
onRead = () => { if (file?.includes("shown")) overlays = ["dactyl-toast"]; };
await pass(4 * MINUTE);
eq("a notice that comes in between goes first", [told.length, state().shown], [0, "2026-12-11"]);
onRead = null; overlays = [];
await pass(6 * MINUTE);
eq("and this one follows", told.length, 1);

reset({ first: "2026-12-10" });
chrome = "#f4f4f5";
await start(11);
await pass(5 * MINUTE);
eq("a light theme has the darker star", told[0].icon, "mods/dactyl-toast/star-light.svg");

reset({ first: "2026-12-10" });
now = at(10);
const rows = [];
systemRows({ system: null, read: (_k, v) => v, person: {} }, [], (section, id, title, control) => rows.push({ section, id, title, ...control }));
const row = rows.find((r) => r.id === "star");
eq("About has the row", [row.section, row.title, row.label], ["about", "Star Dactyl on GitHub", "Open page"]);
row.press(cx);
await settle();
eq("it opens the repository", opened, [REPO]);
eq("and is remembered", state(), { first: "2026-12-10", starred: "2026-12-10" });
await start(11);
await pass(60 * MINUTE);
eq("who followed it is not asked", told.length, 0);
reset();
now = at(10);
denied = "write";
openStar(cx);
await settle();
check("the link opens when nothing can be written", opened.length === 1);
finish();
