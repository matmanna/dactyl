// run: node clients/linux/tools/test-sidebar-plus.mjs
// the sidebar's new session button, and blocks opened as a session of their own
import { readFileSync } from "node:fs";
import { eq, finish, fakeHost } from "./harness.mjs";

const tree = JSON.parse(readFileSync(new URL("../layout/dactyl.json", import.meta.url), "utf8"));
const app = { shared: {}, ran: [], open: [], rex: [], notes: [] };
const tab = { id: "a", name: "a", named: true, active: true };
globalThis.window = { viewport_size: () => ({ width: 1400, height: 900 }) };
globalThis.H = {
  spaces: () => [
    { id: "s", name: "shop", folder: "/w", active: true, tabs: [tab] },
    { id: "box/o", name: "docs", folder: "/w", machine: "box", tabs: [{ id: "x", name: "x" }] },
    { id: "rx01234567-1", name: "rex", folder: "/w", tabs: [{ id: "r", name: "r" }] },
  ],
  panes: () => [{ pane: "p1", terminal: "t1", tab: "a", focused: true, program: {} }], terminals: () => [], focused: () => ({ pane: "p1", tab: "a", space: "s" }), layout: () => tree,
  settings: () => ({}), shared: (k) => app.shared[k] ?? null, setShared: (k, v) => { app.shared[k] = v; }, checking: () => false, appHome: () => "/app", home: () => "/home/me",
  props: () => ({}), theme: () => ({}), run: (...a) => app.ran.push(a), openOverlay: (o) => { app.open.push(o); return "o1"; }, closeOverlay() {}, notify: (n) => app.notes.push(n),
  readTextFile: async () => null, writeTextFile: async () => {},
  exec: async (_cmd, args) => { app.rex.push(args); return { code: 0, stdout: args.includes("open") ? '{"argv":["surf"],"title":"surf"}' : '{"argv":["run"]}', stderr: "" }; },
  layoutOptions: () => ({ reduce_motion: "on", bar_tabs: "always" }), keys: () => [], layouts: () => [], commands: () => [], telemetry: () => null, themes: () => [], agents: () => [], machines: () => [],
  window: () => ({ visible: true, active: true, platform: "linux" }), updates: () => null, nextCommand: () => new Promise(() => {}), fetch: async () => null, setWindowTitle() {},
};

const load = fakeHost({ "sidebar.js": "mods/dactyl-studio-sidebar/main.js" });
const cx = { bind_keys() {}, new: (View, props) => ({ View, props }), focus_handle: () => ({ focus() {} }), notify() {}, spawn() {}, sleep: async () => {}, timer: { after() {}, every() {} }, stop_propagation() { app.stopped = true; } };
const all = (node) => (node?.calls ? [node, ...node.kids.flatMap(all)] : []);
const calls = (node, name) => node.calls.filter(([n]) => n === name).map((c) => c[1]);
const { default: Sidebar } = await load("sidebar.js");
const side = new Sidebar();
side.init({}, cx);
const body = side.render(cx);
const button = (id) => all(body).find((n) => calls(n, "id")[0] === id);
const right = (id) => {
  app.open = []; app.ran = []; app.stopped = false;
  button(id).calls.find(([n, way]) => n === "on_mouse_down" && way === "right")?.[2]({}, cx);
  return app.open.map((o) => [o.mod, o.props]);
};
const menuFor = (target) => [["dactyl-menu", { kind: "open", target }]];
eq("a right click on the + opens the menu for a new session", right("new-local"), menuFor({ place: "session" }));
eq("and stays with the button", [app.stopped, app.ran], [true, []]);
eq("on another machine's + it is for that machine", right("new-box"), menuFor({ place: "session", machine: "box" }));
app.ran = [];
button("new-local").calls.find(([n]) => n === "on_click")[1]({}, cx);
button("new-box").calls.find(([n]) => n === "on_click")[1]({}, cx);
eq("a left click makes a session on its own computer, whichever is in view", app.ran, [["space.new", { machine: "" }], ["space.new", { machine: "box" }]]);

const { targetFor, placeCommand, keyIsHere } = await load("dactyl-blocks.js");
eq("a block for a session of its own takes no pane of the shown one", targetFor(H.panes(), H.spaces(), { place: "session" }), { space: null, pane: null });
eq("and is what the session starts with", placeCommand("session", ["run"], targetFor(H.panes(), H.spaces(), { place: "session" })), ["space.new", { machine: "", argv: ["run"] }]);

eq("the key for a new session is named while this computer is in view", [keyIsHere(H.spaces()), keyIsHere([{ active: true, machine: "box" }]), keyIsHere([])], [true, false, true]);

const { startBlock } = await load("dactyl-blockopen.js");
const { startBrowser } = await load("dactyl-web.js");
app.ran = [];
await startBlock({ flavor: "a.b.clock", title: "Clock", options: {} }, { place: "session" });
await startBrowser({ place: "session" });
const sessions = app.rex.filter((a) => a.includes("session")).map((a) => a.slice(a.indexOf("session")));
eq("a block and a page each start a session", [app.ran, sessions], [[], ["run", "surf"].map((p) => ["session", "new", "--unnamed", "--shell", "none", "--cwd", "/home/me", "--focus", "--", p])]);
finish();
