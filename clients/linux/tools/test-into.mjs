// run: node clients/linux/tools/test-into.mjs
// a tab or a pane dragged onto another session of the sidebar, and the same move from the menus
import { readFileSync } from "node:fs";
import { eq, check, finish, fakeHost } from "./harness.mjs";

const tree = JSON.parse(readFileSync(new URL("../layout/dactyl.json", import.meta.url), "utf8"));
tree.children[0].hidden = false;
const app = {};
const tab = (id, more = {}) => ({ id, name: id, named: true, ...more });
const reset = () => Object.assign(app, {
  spaces: [
    { id: "s", name: "shop", folder: "/w", active: true, tabs: [tab("a", { active: true }), tab("b"), tab("page")] },
    { id: "o", name: "docs", folder: "/w", tabs: [tab("x", { active: true })] },
    { id: "far", name: "far", folder: "/w", machine: "studio", tabs: [tab("f")] }, { id: "rx01234567-1", name: "rex", folder: "/w", tabs: [tab("r")] },
  ],
  panes: [["p1", "t1", "a"], ["p9", "t9", "a"], ["p2", "t2", "b"], ["p5", "t5", "x"], ["p4", "t4", "f"], ["p6", "t6", "r"], ["p7", null, "page"]]
    .map(([pane, terminal, at]) => ({ pane, terminal, tab: at, mod: terminal ? undefined : "welcome", title: pane, name: null, program: {} })),
  focused: { pane: "p1", tab: "a", space: "s" }, shared: {}, ran: [], open: [], closed: [], notes: [], calls: [], files: {}, answer: null,
});
reset();
globalThis.window = { viewport_size: () => ({ width: 1400, height: 900 }) };
globalThis.H = {
  spaces: () => structuredClone(app.spaces), panes: () => structuredClone(app.panes), terminals: () => [], focused: () => app.focused, layout: () => tree,
  settings: () => ({}), shared: (k) => app.shared[k], setShared: (k, v) => { app.shared[k] = v; }, checking: () => false, appHome: () => "/app", home: () => "/home/me",
  props: () => app.props, theme: () => ({ accent: "#3366ff", popover: "#111111", background: "#000000", border: "#222222", muted: "#999999", foreground: "#ffffff" }),
  run: (...a) => app.ran.push(a), openOverlay: (o) => { app.open.push(o); return "o1"; }, closeOverlay: (id) => app.closed.push(id), notify: (n) => app.notes.push(n),
  readTextFile: async (path) => app.files[path] ?? null, writeTextFile: async (path, text) => { app.files[path] = text; },
  exec: async (cmd, args) => { if (cmd === "sh" && args[1].includes("mktemp")) return { code: 0, stdout: "/run/x\n", stderr: "" }; if (cmd === "rm") return { code: 0, stdout: "" }; app.calls.push(args); return app.answer(args); },
  layoutOptions: () => ({ reduce_motion: "on", bar_tabs: "always" }), keys: () => [], layouts: () => [], commands: () => [], telemetry: () => null, themes: () => [], agents: () => [], machines: () => app.machines ?? [],
  window: () => ({ visible: true, active: true, platform: "linux" }), updates: () => null, nextCommand: () => new Promise(() => {}), fetch: async () => null, setWindowTitle() {},
};
const load = fakeHost({ "pull.js": "mods/dactyl-pull/main.js", "screen.js": "mods/dactyl-pull/screen.js", "sidebar.js": "mods/dactyl-studio-sidebar/main.js", "names.js": "mods/dactyl-topbar/names.js", "topbar.js": "mods/dactyl-topbar/main.js", "palette.js": "mods/dactyl-palette/main.js", "catalog.js": "mods/dactyl-palette/catalog.js" });
const { whyNotInto, takers, whyNowhere, heldInto, holdInto, startInto, dropInto, seenInto, staleInto, aimInto } = await load("dactyl-into.js");
const { pullPane } = await load("dactyl-pull.js");
const { Moves } = await load("dactyl-moves.js");
const ev = (x, y, button = "left") => ({ position: { x, y }, pressed_button: button });
const later = [];
const cx = { bind_keys() {}, new: (View, props) => ({ View, props }), focus_handle: () => ({ focus() { app.ran.push(["sidebar.keys"]); } }), notify() {}, spawn() {}, sleep: async () => {}, timer: { after: (_ms, f) => later.push(f), every() {} }, stop_propagation() {} };
const live = { ...cx, spawn: (f) => f(live), sleep: (ms) => new Promise((done) => setTimeout(done, ms >= 500 ? 20 : 0)) };
const jobs = () => app.ran.filter(([c]) => c.startsWith("dactyl-topbar.move_go:")).map(([c]) => JSON.parse(c.slice(22)));

eq("a tab can go into another session here", whyNotInto({ tab: "b" }, "o"), null);
eq("so can a pane of a split, and one alone in its tab", [whyNotInto({ pane: "p9" }, "o"), whyNotInto({ pane: "p2" }, "o")], [null, null]);
const MACHINES = "Programs cannot move between machines", REX = "Programs cannot move between Rex and Dactyl";
const mini = (more) => { app.shared["dactyl.rex.servers"] = [{ id: "01234567", name: "mini", state: "connected", moves: ["session", "split"], ...more }]; };
mini();
app.spaces.push({ id: "far2", name: "far too", machine: "studio", tabs: [tab("f2")] }, { id: "rx01234567-2", name: "rex too", tabs: [tab("r2")] }, { id: "rx89abcdef-1", name: "other rex", tabs: [tab("r3")] });
eq("programs stay on their machine and their server", [["b", "far"], ["f", "o"], ["f", "rx01234567-1"], ["r", "far"], ["b", "rx01234567-1"], ["r", "o"], ["r", "rx89abcdef-1"]].map(([t, to]) => whyNotInto({ tab: t }, to)), [MACHINES, MACHINES, MACHINES, MACHINES, REX, REX, "Programs cannot move between Rex servers"]);
eq("between two sessions of one other place they can", [whyNotInto({ tab: "f" }, "far2"), whyNotInto({ tab: "r" }, "rx01234567-2"), takers({ tab: "f" }).map((s) => s.id), takers({ tab: "r" }).map((s) => s.id)], [null, null, ["far2"], ["rx01234567-2"]]);
app.machines = [{ name: "studio", layout: "unavailable" }];
mini({ moves: ["split"] });
const LACKS = "This Rex server cannot move tabs between sessions";
eq("not without a connection or a fitting command", [whyNotInto({ tab: "f" }, "far2"), whyNotInto({ tab: "r" }, "rx01234567-2")], ["studio is not connected", LACKS]);
eq("and that is what the menu command says there", [whyNowhere({ tab: "f" }), whyNowhere({ tab: "r" })], ["studio is not connected", LACKS]);
mini({ state: "reconnecting" });
eq("a lost rex server is named", whyNotInto({ tab: "r" }, "rx01234567-2"), "mini is not connected");
check("every reason fits a notice", ["studio is not connected", LACKS, MACHINES, REX, "Programs cannot move between Rex servers"].every((x) => x.length < 60));
app.machines = [];
reset();
eq("what has closed is told", [whyNotInto({ tab: "gone" }, "o"), whyNotInto({ pane: "gone" }, "o"), whyNotInto({ tab: "b" }, "gone")], ["That tab is closed", "That pane is closed", "That session is closed"]);
check("a page of the window stays", /terminal/.test(whyNotInto({ tab: "page" }, "o")));
app.panes[0].zoomed = true;
check("a pane beside a zoomed one waits, its whole tab does not", /Unzoom/.test(whyNotInto({ pane: "p9" }, "o")) && whyNotInto({ tab: "a" }, "o") === null);
reset();
eq("the menus offer the sessions that can take it", [takers({ tab: "b" }).map((s) => s.id), takers({ tab: "f" }), takers({ pane: null })], [["o"], [], []]);
app.spaces.splice(1, 1);
eq("without one they say why", whyNowhere({ tab: "b" }), MACHINES);
app.spaces.splice(1);
eq("or that there is none", whyNowhere({ tab: "b" }), "There is no other session");

// which session the pointer is over
reset();
const box = { x: 0, y: 200, width: 250, height: 36 };
const aim = (id, y, view, button = "left") => aimInto(id, { ...ev(50, box.y + y, button), local_position: { x: 50, y }, bounds: box }, view);
aim("o", 10);
eq("nothing held, nothing aimed at", heldInto(), null);
holdInto({ tab: "b", home: "s", over: null });
aim("o", 10);
eq("a session under the pointer is the target", heldInto().over, "o");
eq("one that is not drawn yet does not take a tab that hardly moved", [dropInto(13), heldInto(), seenInto("o")], [null, null, null]);
holdInto({ tab: "b", home: "s", over: null });
aim("o", 10);
eq("one that came further waits for the draw", [dropInto(60), heldInto(), seenInto("s"), seenInto("o"), seenInto("o")], [null, null, null, { tab: "b", into: "o" }, null]);
const now = Date.now;
const after = (ms, look) => { Date.now = () => now() + ms; try { return look(); } finally { Date.now = now; } };
const wait = (it = { tab: "b" }) => { startInto(it, "s"); aim("o", 10); dropInto(60); };
wait();
eq("a drop that was not drawn within a second is thrown away", [after(900, staleInto), after(1100, staleInto), after(1100, () => seenInto("o"))], [false, true, null]);
app.shared["dactyl.into"].dropped = true;
eq("so is one without a time", [staleInto(), seenInto("o")], [true, null]);
wait();
eq("a second drag hands over the drop that waits", [startInto({ tab: "a" }, "s"), heldInto()], [{ tab: "b", into: "o" }, { tab: "a", home: "s", over: null }]);
eq("but not a hold that was not let go", startInto({ tab: "b" }, "s"), null);
wait();
eq("nor a drop that is too old", after(1100, () => startInto({ tab: "a" }, "s")), null);
holdInto(null);
holdInto({ tab: "b", home: "s", over: null });
aim("o", 10);
seenInto("o");
aim("o", 12);
eq("a drawn one takes it at once", dropInto(13), { tab: "b", into: "o" });
holdInto({ pane: "p9", home: "s", over: null });
aim("o", 10);
aim("far", 90);
eq("the others do not take it away", heldInto().over, "o");
aim("o", 40);
eq("leaving it does", heldInto().over, null);
aim("s", 10);
eq("its own session is none", heldInto().over, null);
aim("o", 10, { y: 300, height: 100 });
eq("nor is a row scrolled out of sight", heldInto().over, null);
aim("o", 10, undefined, null);
eq("a button found up ends it", heldInto(), null);

// the sidebar has drawn what it is told to
const seen = () => seenInto(heldInto().over);

// the sidebar's own drag
const all = (node) => [node, ...(node?.kids ?? []).flatMap((k) => (k?.calls ? all(k) : []))];
const calls = (node, name) => node.calls.filter(([n]) => n === name).map((c) => c.at(-1));
const by = (node, id) => all(node).find((n) => calls(n, "id")[0] === id);
const { default: Sidebar } = await load("sidebar.js");
H.checking = () => true;
const side = new Sidebar();
side.init(undefined, cx);
H.checking = () => false;
let body;
const paint = () => { body = side.render(cx); };
const draw = () => { paint(); later.splice(0).forEach((f) => f(cx)); };
const press = (id) => { draw(); calls(by(body, id), "on_mouse_down").forEach((f) => f(ev(100, 123), cx)); };
// rows are measured where they would be drawn
const at = { "session-s": [40, 126], "session-o": [166, 36], "session-far": [250, 36], "session-rx01234567-1": [290, 36] };
const go = (x, y, button, show = draw) => {
  where = [x, y];
  for (const n of all(body)) {
    const [top, height] = at[calls(n, "id")[0]] ?? [0, 900];
    for (const f of calls(n, "on_window_mouse_move")) f({ ...ev(x, y, button), local_position: { x, y: y - top }, bounds: { x: 0, y: top, width: 250, height } }, cx);
  }
  show();
};
let where;
const up = () => { for (const n of all(body)) for (const f of calls(n, "on_window_mouse_up")) f(ev(...where, null), cx); later.splice(0).forEach((f) => f(cx)); draw(); };
const marked = () => all(body).filter((n) => String(calls(n, "id")[0]).startsWith("space-")).filter((n) => by(n, "into-here")).map((n) => calls(n, "id")[0]);
press("tab-b");
go(102, 124);
eq("a click that shakes holds nothing", heldInto(), null);
app.ran = [];
go(100, 140);
go(100, 150);
eq("a dragged tab gives the sidebar the keyboard, for escape", app.ran, [["sidebar.keys"]]);
go(100, 180);
eq("the session under a held tab is marked", [marked(), app.ran.length], [["space-o"], 1]);
go(100, 150);
eq("the keyboard stays for as long as the tab is held", [marked(), app.ran.length], [[], 1]);
go(100, 180);
app.ran = [];
up();
eq("a release moves the tab there", [jobs(), heldInto(), marked(), side.pressed], [[{ tab: "b", into: "o" }], null, [], null]);
eq("and the keyboard is the terminal's again", app.ran[0], ["pane.focus", { pane: "p1" }]);
for (const [name, end] of [["escape", () => { calls(by(body, "studio-presses"), "on_key_down")[0]({ key: "escape" }, cx); up(); }], ["a release below the list", () => { go(100, 700); up(); }], ["a button found up", () => { go(100, 180, null); up(); }]]) {
  press("tab-b");
  go(100, 140);
  go(100, 180);
  app.ran = [];
  end();
  eq(`${name} moves nothing`, [jobs(), heldInto(), app.ran], [[], null, [["pane.focus", { pane: "p1" }]]]);
}
press("tab-b");
go(100, 140);
app.ran = [];
at["session-o"] = [136, 66];
go(100, 137, "left", () => {});
up();
eq("a release 13 px on, before the session was marked, moves nothing", [jobs(), heldInto()], [[], null]);
press("tab-b");
go(100, 140);
go(100, 180, "left", () => {});
for (const n of all(body)) for (const f of calls(n, "on_window_mouse_up")) f(ev(...where, null), cx);
eq("a quick drop further on waits", jobs(), []);
paint();
eq("until the session is marked", [marked(), jobs()], [["space-o"], []]);
later.splice(0).forEach((f) => f(cx));
draw();
eq("and is one move", [jobs(), marked()], [[{ tab: "b", into: "o" }], []]);
press("tab-a");
wait();
app.ran = [];
go(100, 105);
eq("a drag in the sidebar runs the drop that waits first", [jobs(), heldInto()?.tab], [[{ tab: "b", into: "o" }], "a"]);
up();
wait();
app.ran = [];
after(1100, () => { paint(); later.splice(0).forEach((f) => f(cx)); });
eq("a sidebar drawn late moves nothing and clears it", [marked(), jobs(), app.shared["dactyl.into"]], [[], [], null]);
at["session-o"] = [166, 36];
press("tab-b");
go(100, 140);
app.ran = [];
app.open = [];
go(600, 400);
eq("over the panes the drag is the overlay's, keyboard too", [app.open.length, side.carrying, app.ran], [1, false, []]);
up();

side.filter.focus = () => app.ran.push(["filter.keys"]);
side.filter.fire("focus", cx);
press("tab-b"); side.filter.fire("blur", cx); app.ran = []; go(100, 140); go(100, 150); up();
eq("a tab dragged while the filter had the keyboard gives it back there", app.ran.filter(([c]) => c !== "tab.move"), [["sidebar.keys"], ["filter.keys"]]);

// over the whole window
const { default: Pull } = await load("pull.js");
reset();
const view = (props) => {
  app.props = { overlay: "o1", back: "p1", shown: "a", ...props };
  const v = new Pull();
  v.init(undefined, cx);
  v.render(cx);
  return v;
};
app.answer = () => ({ code: 1, stdout: "", stderr: "no" });
for (const it of [{ tab: "b" }, { pane: "p9" }]) {
  app.ran = [];
  let v = view({ ...it, title: "it", at: { x: 100, y: 180 } });
  eq("what is held is told to the sidebar", heldInto(), { ...it, home: "s", over: null });
  aim("o", 10);
  v.drop(cx);
  eq("a release before the session was marked waits for it", [jobs(), heldInto(), seenInto("o")], [[], null, { ...it, into: "o" }]);
  v = view({ ...it, title: "it", at: { x: 100, y: 180 } });
  aim("o", 10);
  seen();
  check("the card names the session", JSON.stringify(v.render(cx), (k, x) => (typeof x === "function" ? undefined : x)).includes("Move to docs"));
  v.drop(cx);
  eq("a release there moves it", [jobs(), heldInto(), app.shared["dactyl.pull"]], [[{ ...it, into: "o" }], null, null]);
}
wait();
app.ran = [];
let v = view({ tab: "a", title: "it", at: { x: 100, y: 180 } });
eq("and so does one over the panes", [jobs(), heldInto()?.tab], [[{ tab: "b", into: "o" }], "a"]);
v.end(cx);
app.ran = [];
v = view({ tab: "b", title: "it", at: { x: 100, y: 180 } });
aim("o", 10);
seen();
v.key({ key: "escape" }, cx);
v.drop(cx);
eq("escape over a session moves nothing", [jobs(), heldInto()], [[], null]);
app.open = [];
const low = { x: 700, y: 67 };
eq("a pane alone in its tab is pulled out over the sidebar only", [pullPane("p2", low, ev(700, 400)), pullPane("p2", low, ev(700, 20)), pullPane("p2", low, ev(100, 300)), app.open.length], [false, false, true, 1]);

// the bar's own drag
const { default: Topbar } = await load("topbar.js");
reset();
H.checking = () => true;
const bar = new Topbar();
bar.init(undefined, cx);
H.checking = () => false;
bar.render(cx);
const overSide = { ...ev(100, 180), local_position: { x: -300, y: 180 }, bounds: { x: 400, y: 0, width: 900, height: 52 } };
const hold = (show = seen) => { bar.tabDrag.press("a", "s", { x: 500, y: 26 }); bar.dragTab(overSide, cx); aim("o", 10); show(); app.ran = []; };
wait();
bar.tabDrag.press("a", "s", { x: 500, y: 26 });
app.ran = [];
bar.dragTab(overSide, cx);
eq("a drag in the bar runs the drop that waits first", [jobs(), heldInto()?.tab], [[{ tab: "b", into: "o" }], "a"]);
bar.tabDrag.stop();
bar.endTabDrag();
wait();
const again = new Topbar();
again.init(undefined, cx);
eq("nothing waits over a start", app.shared["dactyl.into"], null);
hold(() => {});
bar.dropTab(cx);
eq("one from the bar waits for the mark too", [jobs(), heldInto(), seenInto("o")], [[], null, { tab: "a", into: "o" }]);
hold();
bar.dropTab(cx);
eq("a tab let go from the bar on a session goes there", [jobs(), heldInto()], [[{ tab: "a", into: "o" }], null]);
hold();
bar.tabDrag.stop();
bar.endTabDrag();
bar.dropTab(cx);
eq("not after escape", [jobs(), heldInto()], [[], null]);

// what the bar does with a job
const command = (args) => args.slice(args.findIndex((a) => a === "window" || a === "block"));
const moving = (args) => {
  const [noun, verb, what, ...rest] = command(args);
  if (verb === "restore") {
    const { sent } = JSON.parse(app.files["/run/x/text"]);
    if (sent) put(sent.tab, sent.space);
    return { code: 0, stdout: JSON.stringify({ closed_sessions: app.left ?? [] }), stderr: "" };
  }
  const into = rest.find((a) => a.startsWith("--to=")).slice(13);
  const id = noun === "window" ? what.slice(7) : "new";
  const from = app.spaces.find((s) => s.tabs.some((t) => t.id === id))?.id;
  if (noun === "block") {
    app.panes.find((p) => p.terminal === what.slice(6)).tab = id;
    app.spaces.find((s) => s.id === into).tabs.push(tab(id));
  } else put(id, into);
  return { code: 0, stdout: JSON.stringify({ window_id: `window:${id}`, undo: noun === "window" ? { sent: { tab: id, space: from, to: into } } : { before: [], after: {} } }), stderr: "" };
};
function put(id, into) {
  const from = app.spaces.find((s) => s.tabs.some((t) => t.id === id));
  const to = app.spaces.find((s) => s.id === into) ?? (app.spaces.push({ id: into, name: "docs", tabs: [] }), app.spaces.at(-1));
  from.tabs = from.tabs.filter((t) => t.id !== id);
  to.tabs.push(tab(id));
  app.spaces = app.spaces.filter((s) => s.tabs.length);
}
const fresh = () => { reset(); app.answer = moving; return new Moves({ list: [] }); };
const homes = () => app.spaces.slice(0, 2).map((s) => s.tabs.map((t) => t.id).join(" "));
const views = () => app.ran.filter(([c]) => c !== "pane.focus");
let moves = fresh();
await moves.add({ tab: "b", into: "o" }, live);
eq("the layout is told of a tab", command(app.calls[0]), ["window", "move", "window:b", "--to=session:o", "--json"]);
eq("the notice says where it went, and the view stays", [app.notes.map((n) => [n.title, n.body]), homes(), views()], [[["b moved to docs", undefined]], ["a page", "x b"], []]);
moves.run("undo_move", live);
await moves.line;
eq("undo brings it back, the view stays", [homes(), views(), app.notes.length], [["a page b", "x"], [], 1]);
moves = fresh();
await moves.add({ tab: "b", into: "o" }, live);
app.left = ["docs"];
moves.run("undo_move", live);
await moves.line;
app.left = null;
eq("an undo that closes the session it came back from says so", [app.notes.at(-1).title, app.notes.at(-1).body], ["Move undone", "docs had no other tab and closed"]);
moves = fresh();
await moves.add({ tab: "b", into: "o" }, live);
app.answer = () => ({ code: 1, stdout: "", stderr: "rex: the session is closed\n" });
moves.run("undo_move", live);
await moves.line;
eq("an undo with no session to go back to says so", [app.notes.at(-1).title, app.notes.at(-1).body], ["Not undone", "The session it came from is closed"]);
moves = fresh();
app.panes[1].name = "queue";
await moves.add({ pane: "p9", into: "o" }, live);
eq("a pane of a split gets a tab there, with its name", command(app.calls[0]), ["block", "part", "block:t9", "--label=queue", "--to=session:o", "--json"]);
moves = fresh();
await moves.add({ pane: "p2", into: "o" }, live);
eq("one alone in its tab takes the tab along", command(app.calls[0]).slice(0, 3), ["window", "move", "window:b"]);
moves = fresh();
app.spaces.forEach((s) => { s.active = s.id === "o"; });
await moves.add({ tab: "x", into: "s" }, live);
eq("the last tab of the session in view takes the view along", [views(), app.notes[0].body], [[["space.select", { id: "s" }], ["tab.select", { id: "x" }]], "docs had no other tab and closed"]);
app.ran = [];
moves.run("undo_move", live);
await moves.line;
eq("and back with undo", views(), [["space.select", { id: "o" }], ["tab.select", { id: "x" }]]);
moves = fresh();
for (const job of [{ tab: "b", into: "far" }, { tab: "r", into: "o" }, { pane: "p9", into: "gone" }]) await moves.add(job, live);
eq("what cannot work is told, and the layout is not asked", [app.calls.length, app.notes.map((n) => [n.title, n.body, n.level])], [0, [["Tab not moved", MACHINES, "warning"], ["Tab not moved", REX, "warning"], ["Pane not moved", "That session is closed", "warning"]]]);
moves = fresh();
moves.add({ tab: "b", into: "o" }, live);
await moves.add({ tab: "a", into: "o" }, live);
eq("two quick drops are two moves", homes(), ["page", "x b a"]);
moves = fresh();
app.answer = () => ({ code: 1, stdout: "", stderr: "rex: the session is closed\n" });
await moves.add({ tab: "b", into: "o" }, live);
eq("a layout that refuses changes nothing", [homes(), app.notes[0].title, moves.undos], [["a b page", "x"], "Not moved", []]);

moves = fresh();
moves.run("tab_to_session:b", live);
eq("the menu's entry opens the palette on the sessions", [app.shared["dactyl.palette.start"].into, app.ran], [{ tab: "b" }, [["mod.open", { name: "dactyl-palette" }]]]);
app.ran = [];
moves.run("pane_to_session", live);
eq("without an id it is the pane in view", app.shared["dactyl.palette.start"].into, { pane: "p1" });
app.ran = [];
moves.run("tab_to_session:f", live);
eq("where it cannot go it says so", [app.ran, app.notes.at(-1).body], [[], MACHINES]);
app.focused = null;
moves.run("tab_to_session", live);
eq("with no pane in view it is the tab in view", app.shared["dactyl.palette.start"].into, { tab: "a" });
app.spaces[0].tabs[0].active = false;
moves.run("tab_to_session", live);
moves.run("pane_to_session", live);
eq("and without one each has its own words", app.notes.slice(-2).map((n) => [n.title, n.body]), [["Tab not moved", "No tab is open"], ["Pane not moved", "No pane is in view"]]);
// the palette as a list of sessions
const { default: Palette } = await load("palette.js");
const open = (start) => { app.shared["dactyl.palette.start"] = start; app.props = { overlay: "o2" }; const p = new Palette(); p.init(undefined, cx); return p; };
reset();
let list = open({ into: { tab: "b" }, at: Date.now() });
const contexts = (view) => { const made = calls(view.render(cx), "key_context"); return made.at(-1); };
eq("escape closes the list of sessions", contexts(list), "DactylTabs");
list.pick = { ...list.pick, only: false };
eq("but goes back from a choice to the commands, and tab still works", contexts(list), "DactylStepBack DactylTabs");
list.pick = { ...list.pick, only: true };
eq("the palette lists the sessions that can take it", [list.pick.entry.title, list.pick.options.map((r) => r.title)], ["Move b to session", ["docs"]]);
app.ran = [];
list.pick.options[0].go();
eq("choosing one moves it", jobs(), [{ tab: "b", into: "o" }]);
app.shared["dactyl.palette.start"] = null;
open({ query: ">", at: Date.now(), where: { place: "session" } });
eq("a place to open blocks in is for one palette", [app.shared["dactyl.palette.start"], open(app.shared["dactyl.palette.start"]).where], [null, undefined]);
eq("the next palette is the usual one", [app.shared["dactyl.palette.start"], open(app.shared["dactyl.palette.start"]).pick], [null, null]);
finish();
