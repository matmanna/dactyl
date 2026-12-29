// run: node clients/linux/tools/test-repeat.mjs
// the periodic checks of the mods against stand-ins for herdr-app: when they run, and what they start
import { check, fakeClock, fakeHost, finish } from "./harness.mjs";

const load = fakeHost({ "topbar.js": "mods/dactyl-topbar/main.js", "sidebar.js": "mods/dactyl-studio-sidebar/main.js" });

const world = { window: {}, shared: {}, files: {}, ran: [], reads: [], notes: [], options: {} };
const theme = new Proxy({}, { get: () => "#101010" });
globalThis.H = {
  theme: () => theme, layoutOptions: () => world.options, layout: () => ({}), settings: () => ({}), themes: () => [], layouts: () => [],
  // the app hands a value back as its own copy, keys sorted
  shared: (k) => (k in world.shared ? JSON.parse(world.shared[k]) : null),
  setShared: (k, v) => {
    const sorted = (x) => (Array.isArray(x) ? x.map(sorted) : x && typeof x === "object" ? Object.fromEntries(Object.keys(x).sort().map((n) => [n, sorted(x[n])])) : x);
    world.sets = (world.sets ?? 0) + (k === "dactyl.rex.servers");
    world.shared[k] = JSON.stringify(sorted(v) ?? null);
  },
  window: () => ({ visible: true, active: true, platform: "linux", buttons: false, ...world.window }), checking: () => false,
  spaces: () => [], panes: () => [], agents: () => [], terminals: () => [], machines: () => [], focused: () => null, updates: () => null,
  home: () => "/h", appHome: () => "/a", props: () => ({}), nextCommand: () => new Promise(() => {}),
  exec: async (cmd, args) => { world.ran.push([cmd, ...args].join(" ")); return { code: 0, stdout: args.includes("state-dir") ? "/rex\n" : cmd === "sh" ? "/run" : "", stderr: "" }; },
  readTextFile: async (path) => { world.reads.push(path); return world.files[path] ?? null; }, writeTextFile: async () => {},
  run() {}, openOverlay: () => "", closeOverlay() {}, setWindowTitle: (t) => { (world.titles ??= []).push(t); }, notify: (n) => world.notes.push(n), fetch: async () => null,
};

const clock = fakeClock();
const cx = { notify() {}, bind_keys() {}, focus_handle: () => ({ focus() {}, is_focused: () => false }), timer: { after: clock.after, every: () => {} } };
cx.sleep = (ms) => new Promise((done) => clock.after(ms, done));
cx.spawn = (body) => { Promise.resolve(body(cx)); };
const settle = () => new Promise((done) => setImmediate(done));
const pass = async (ms) => { for (let at = 0; at < ms; at += 50) { clock.pass(50, cx); await settle(); } };

const { repeat, wake, behind } = await load("dactyl-repeat.js");
{
  let turns = 0;
  repeat(cx, 1000, () => { turns++; });
  await settle();
  check("it runs at once", turns === 1);
  await pass(3000);
  check("then once a period", turns === 4, turns);
  world.window = { visible: false };
  await pass(5000);
  check("and not while the window is hidden", turns === 4, turns);
  wake(cx);
  await settle();
  check("a draw while hidden does not run it", turns === 4);
  world.window = {};
  wake(cx);
  wake(cx);
  await settle();
  check("the first draw once it is back runs it, one time", turns === 5, turns);
  await pass(1000);
  check("and it goes on", turns === 6, turns);
  wake(cx);
  await settle();
  check("a draw with nothing skipped runs nothing", turns === 6);
  let front = 0;
  repeat(cx, 1000, () => { front++; }, behind);
  world.window = { active: false };
  await pass(3000);
  check("work for a window in front waits for focus", front === 1 && turns === 9, [front, turns]);
  world.window = {};
}

// the drawn mods, both in one window
const Topbar = (await load("topbar.js")).default;
const Sidebar = (await load("sidebar.js")).default;
const views = [Topbar, Sidebar].map((View) => { const v = new View(); v.init({}, cx); return v; });
const draw = async () => { for (const v of views) v.render(cx); await settle(); };
await draw();
await draw();
check("the desktop shows the window as Dactyl, told once", JSON.stringify(world.titles) === '["Dactyl"]', world.titles);
const reads = (path) => world.reads.filter((p) => p === path).length;
const started = (name) => world.ran.filter((c) => c.startsWith(name)).length;
const LIST = "/rex/servers.json";
const rexhost = await load("dactyl-rexhost.js");

world.files[LIST] = JSON.stringify({ servers: [{ id: "aa", name: "build", target: "me@build", want: true }] });
world.files["/rex/aa.status.json"] = JSON.stringify({ state: "connected" });
await pass(2500);
check("every mod sees the servers the top bar read", rexhost.servers()[0]?.name === "build" && rexhost.serverName("aa") === "build" && rexhost.serverOf({ id: "rxaaaaaaaa-1" }).state === "disconnected");
check("a wanted server is started again once", started("python3 -B /a/dactyl/rex/dactyl-rex resume") === 1);
world.reads = [];
world.sets = 0;
await pass(10000);
check("one mod reads the list, every 2 s", reads(LIST) === 5, reads(LIST));
check("an unchanged list is not shared again", world.sets === 0, world.sets);
world.files["/rex/aa.status.json"] = JSON.stringify({ state: "failed", reason: "gone" });
await pass(2000);
check("a changed one is, once", world.sets === 1 && rexhost.servers()[0].state === "failed");

world.ran = [];
await pass(60000);
check("in front, the desktop's motion setting is read every 15 s", started("gdbus") === 4 && started("gsettings") === 4, [started("gdbus"), started("gsettings")]);
world.window = { active: false };
await draw();
world.ran = [];
world.reads = [];
await pass(60000);
check("behind another window it is not read", started("g") === 0, world.ran);
check("the server list still is", reads(LIST) === 30, reads(LIST));
world.shared["dactyl.notices.missed"] = JSON.stringify([{ title: "Done" }]);
world.window = {};
await draw();
check("back in front it is read at once, one time", started("gdbus") === 1, world.ran);
check("and a missed notice is shown at once", world.notes.length === 1 && world.notes[0].title === "Done");

world.window = { visible: false, active: false };
await draw();
world.reads = [];
world.ran = [];
await pass(60000);
check("hidden, the mods read and start nothing", world.reads.length === 0 && world.ran.length === 0, [world.reads, world.ran]);
world.files["/rex/aa.status.json"] = JSON.stringify({ state: "connected" });
world.window = {};
await draw();
await settle();
check("shown again, the first draw reads everything", ["/a/programs.json", LIST, "/run/dactyl-plugins/changes.json"].every((p) => reads(p) > 0) && started("gdbus") === 1, [world.reads, world.ran]);
check("and the state is the current one", rexhost.servers()[0].state === "connected");

finish();
