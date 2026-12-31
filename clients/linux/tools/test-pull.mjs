// tabs pulled into a split and panes pulled back to the tabs
import { readFileSync } from "node:fs";
import { eq, check, finish, fakeHost } from "./harness.mjs";

const file = JSON.parse(readFileSync(new URL("../layout/dactyl.json", import.meta.url), "utf8"));
const app = {};
const reset = () => Object.assign(app, {
  spaces: [
    { id: "s", active: true, tabs: [{ id: "a", active: true, name: "server", named: true }, { id: "b", name: "tests", named: true }, { id: "c", name: "notes", named: true }] },
    { id: "far", machine: "studio", tabs: [{ id: "f" }] }, { id: "o", tabs: [{ id: "x" }] }, { id: "rx01234567-1", tabs: [{ id: "r" }] },
  ],
  panes: [["p1", "t1", "a"], ["p2", "t2", "b"], ["p3", "t3", "c"], ["p4", "t4", "f"], ["p5", "t5", "x"], ["p6", "t6", "r"]].map(([pane, terminal, tab]) => ({ pane, terminal, tab, title: "", name: null, program: {} })),
  focused: { pane: "p1", tab: "a", space: "s" }, terminals: [], shared: {}, settings: {}, ran: [], open: [], closed: [], notes: [], calls: [], answer: null, files: {},
});
reset();
const tree = structuredClone(file);
tree.children[0].hidden = false;
globalThis.window = { viewport_size: () => ({ width: 1400, height: 900 }) };
globalThis.H = {
  spaces: () => structuredClone(app.spaces), panes: () => structuredClone(app.panes), terminals: () => app.terminals, focused: () => app.focused, layout: () => tree,
  settings: () => app.settings, shared: (k) => app.shared[k], setShared: (k, v) => { app.shared[k] = v; }, checking: () => false, appHome: () => "/app", home: () => "/home/me",
  props: () => app.props, theme: () => ({ accent: "#3366ff", popover: "#111111", background: "#000000", border: "#222222", muted: "#999999", foreground: "#ffffff" }),
  run: (...a) => app.ran.push(a), openOverlay: (o) => { app.open.push(o); return "o1"; }, closeOverlay: (id) => app.closed.push(id), notify: (n) => app.notes.push(n),
  readTextFile: async (path) => app.files[path] ?? null, writeTextFile: async (path, text) => { app.files[path] = text; },
  exec: async (cmd, args) => { if (cmd === "sh" && args[1].includes("mktemp")) return { code: 0, stdout: "/run/x\n", stderr: "" }; app.calls.push(args); return cmd === "rm" ? { code: 0, stdout: "" } : app.answer(args); },
  layoutOptions: () => ({}),
};
const load = fakeHost({ "pull.js": "mods/dactyl-pull/main.js" });
const { pullTab, pullPane, aimAt, halfOf, boxesOf, whyNotSplit, whyNotTab, room, floating } = await load("dactyl-pull.js");
const { Moves, move, UNDO_MOVE } = await load("dactyl-moves.js");
const { default: Pull } = await load("pull.js");
const { snapshot, diffClosed } = await load("dactyl-undo.js");
const { noticeOf } = await load("dactyl-notice.js");
const ev = (x, y, button = "left") => ({ position: { x, y }, pressed_button: button });
const cx = { focus_handle: () => ({ focus() {} }), notify() {}, spawn: (f) => f(cx), sleep: async () => {}, timer: { after: (_ms, f) => f(cx) }, stop_propagation() {} };
const tick = () => new Promise((done) => setTimeout(done, 5));

eq("the panes are beside the sidebar", room().area, { x: 273, y: 52, w: 1119, h: 848 });
eq("a tab in the list stays the list's", [pullTab({ id: "b" }, ev(120, 123)), pullTab({ id: "b" }, ev(600, 20)), app.open.length], [false, false, 0]);
eq("so does one that is let go", pullTab({ id: "b" }, ev(600, 400, null)), false);
eq("the tab in view has nowhere to go", pullTab({ id: "a" }, ev(600, 400)), false);
eq("over the panes the drag begins", [pullTab({ id: "b" }, ev(600, 400)), app.open[0].props], [true, { tab: "b", shown: "a", title: "tests", why: null, at: { x: 600, y: 400 }, back: "p1" }]);
app.settings = { zoom: 2 };
eq("zoom scales the panes' place", [pullTab({ id: "b" }, ev(540, 300)), pullTab({ id: "b" }, ev(600, 300)), app.open[1].width], [false, true, 700]);
reset();
app.panes.push({ ...app.panes[0], pane: "p9", terminal: "t9" });
eq("a header waits for 6 px", [pullPane("p9", { x: 700, y: 67 }, ev(703, 70)), pullPane("p9", { x: 700, y: 67 }, ev(700, 74)), app.open[0].props.pane], [false, true, "p9"]);
app.terminals = [{ address: "t9", labels: { "dactyl.was_tab": '{"name": "tests"}' } }];
pullPane("p9", { x: 700, y: 67 }, ev(700, 74));
eq("a pane goes by the name of the tab it had", app.open.at(-1).props.title, "tests");
eq("a lone pane is not pulled out", pullPane("p2", { x: 700, y: 67 }, ev(700, 90)), false);

eq("a tab can join its session's tab", whyNotSplit("b", "a"), null);
check("not on another machine", /this computer/.test(whyNotSplit("f", "f")) && /this computer/.test(whyNotSplit("b", "f")));
check("not in a rex server's session", /this computer/.test(whyNotSplit("r", "r")));
check("not in another session", /own session/.test(whyNotSplit("x", "a")));
app.panes[0].zoomed = true;
check("not beside a zoomed pane", /Unzoom/.test(whyNotSplit("b", "a")) && /Unzoom/.test(whyNotTab("p9")));
app.panes[0].zoomed = false;
app.panes[1].terminal = null;
check("not a tab without a terminal", /terminal/.test(whyNotSplit("b", "a")));
eq("a pane of a split can have a tab", [whyNotTab("p9"), Boolean(whyNotTab("p3")), Boolean(whyNotTab("p4"))], [null, true, true]);

const area = { x: 0, y: 0, w: 1000, h: 500 };
const boxes = boxesOf({ rect: [0, 0, 1, 1], split: { before: { rect: [0, 0, 0.5, 1], block_id: "block:t1" }, after: { rect: [0.5, 0, 0.5, 1], block_id: "block:t9" } } }, area);
eq("each pane has its box", boxes, { t1: { x: 0, y: 0, w: 500, h: 500 }, t9: { x: 500, y: 0, w: 500, h: 500 } });
eq("the nearest edge decides", [[20, 250], [480, 250], [250, 30], [750, 480], [2000, 1]].map(([x, y]) => { const a = aimAt(boxes, x, y); return a && `${a.over} ${a.way}`; }), ["t1 left", "t1 right", "t1 up", "t9 down", null]);
eq("the half that is taken", ["left", "right", "up", "down"].map((w) => Object.values(halfOf(boxes.t9, w))), [[500, 0, 250, 500], [750, 0, 250, 500], [500, 0, 500, 250], [500, 250, 500, 250]]);
app.shared["dactyl.floats"] = [{ terminal: "t7", overlay: "o7" }, { terminal: "t8", overlay: null, minimized: true }];
eq("a floating pane is where it was left", [floating(room(), "a"), floating(room(), "a", { "float-t7": [10, 20] })], [[{ x: 360, y: 230, w: 680, h: 440 }], [{ x: 10, y: 20, w: 680, h: 440 }]]);

const view = (props) => {
  app.props = { overlay: "o1", back: "p1", shown: "a", ...props };
  const v = new Pull();
  v.init(undefined, cx);
  return v;
};
const jobs = () => app.ran.filter(([c]) => c.startsWith("dactyl-topbar.move_go:")).map(([c]) => JSON.parse(c.slice(22)));
reset();
for (const [way, x, y] of [["left", 290, 480], ["right", 1380, 480], ["up", 830, 70], ["down", 830, 880]]) {
  reset();
  const v = view({ tab: "b", at: { x: 600, y: 400 } });
  v.drag(ev(x, y), cx);
  v.render(cx);
  v.drop();
  eq(`a release ${way}`, [jobs(), app.closed], [[{ tab: "b", way, beside: "t1", shown: "a" }], ["o1"]]);
}
const calm = (name, at, change = () => {}, props = { tab: "b" }) => {
  reset();
  const v = view({ at, ...props });
  change(v);
  v.render(cx);
  v.drop();
  eq(name, [jobs(), app.closed, app.notes, app.ran], [[], ["o1"], [], [["pane.focus", { pane: "p1" }]]]);
};
calm("a release over the list does nothing", { x: 100, y: 300 });
calm("so does a refused one", { x: 600, y: 400 }, (v) => { v.why = "no"; });
calm("so does one over a floating pane", { x: 700, y: 450 }, (v) => { v.over = [{ x: 600, y: 400, w: 300, h: 300 }]; });
calm("a tab closed during the drag ends it", { x: 600, y: 400 }, () => { app.panes = app.panes.filter((p) => p.tab !== "b"); });
calm("another tab shown during the drag ends it", { x: 600, y: 400 }, () => { app.spaces[0].tabs.forEach((t) => { t.active = t.id === "c"; }); });
calm("escape ends it", { x: 600, y: 400 }, (v) => {
  const root = v.render(cx);
  root.calls.find(([n]) => n === "on_key_down")[1]({ key: "escape" }, cx);
});
calm("a button found up ends it", { x: 600, y: 400 }, (v) => v.drag(ev(600, 400, null), cx));
reset();
app.answer = () => ({ code: 0, stdout: JSON.stringify({ layers: [{ layout: { rect: [0, 0, 1, 1], split: { before: { rect: [0, 0, 0.5, 1], block_id: "block:t1" }, after: { rect: [0.5, 0, 0.5, 1], block_id: "block:t9" } } } }] }) });
let v = view({ tab: "b", at: { x: 1380, y: 480 } });
app.panes.push({ ...app.panes[0], pane: "p9", terminal: "t9" });
v.render(cx);
await tick();
v.drop();
eq("a pane opened during the drag is a target too", jobs(), [{ tab: "b", way: "right", beside: "t9", shown: "a" }]);
reset();
app.panes.push({ ...app.panes[0], pane: "p9", terminal: "t9" });
v = view({ pane: "p9", at: { x: 700, y: 400 } });
v.drop();
eq("a pane let go over the panes stays", jobs(), []);
for (const [name, at] of [["the sidebar", { x: 100, y: 300 }], ["the bar", { x: 700, y: 20 }]]) {
  app.ran = [];
  v = view({ pane: "p9", at });
  v.drop();
  eq(`a pane let go on ${name} becomes a tab`, jobs(), [{ pane: "p9", shown: "a", back: "p1" }]);
}

// what the bar does with it
const joined = (tab, to) => (args) => {
  if (args.includes("restore")) return { code: 0, stdout: "", stderr: "" };
  app.panes.forEach((p) => { if (p.tab === tab) p.tab = to; });
  return { code: 0, stdout: JSON.stringify({ window_id: `window:${to}`, undo: { before: [], after: {}, of: tab } }), stderr: "" };
};
const nav = { list: [] };
const last = () => app.calls.filter((a) => a[0] !== "-rf").at(-1);
reset();
let moves = new Moves(nav);
app.answer = joined("b", "a");
await moves.add({ tab: "b", way: "up", beside: "t1", shown: "a" }, cx);
eq("the layout is told", last().slice(-6), ["window", "join", "window:b", "above", "block:t1", "--json"]);
eq("the moved pane is focused", app.ran, [["pane.focus", { pane: "p2" }]]);
const note = app.notes[0];
const n1 = Number(note.action.name.split(":")[1]);
eq("the notice can take it back", [note.title, note.action.name, noticeOf(note, null).act], ["tests moved into the split", `${UNDO_MOVE}:${n1}`, "Undo"]);
moves.run(`undo_move:${n1}`, cx);
await moves.line;
eq("its notice hears of it", app.shared["dactyl.move.undone"], n1);
eq("undo hands the layout its old tabs", [last().slice(-2), JSON.parse(app.files["/run/x/text"]).of, app.notes.length], [["window", "restore"], "b", 1]);
moves.run(`undo_move:${n1}`, cx);
await moves.line;
eq("only once", app.notes.at(-1).body, "That move is too long ago");

reset();
moves = new Moves(nav);
const order = [];
app.answer = async (args) => {
  order.push(`start ${args.at(-4)}`);
  await tick();
  order.push(`end ${args.at(-4)}`);
  return joined(args.at(-4).slice(7), "a")(args);
};
moves.add({ tab: "b", way: "right", beside: "t1", shown: "a" }, cx);
await moves.add({ tab: "c", way: "down", beside: "t2", shown: "a" }, cx);
eq("two quick moves wait for each other", order, ["start window:b", "end window:b", "start window:c", "end window:c"]);
eq("and both are done", app.panes.slice(0, 3).map((p) => p.tab), ["a", "a", "a"]);

reset();
moves = new Moves(nav);
app.answer = () => ({ code: 1, stdout: "", stderr: "rex: no\n" });
await moves.add({ tab: "b", way: "right", beside: "t1", shown: "a" }, cx);
eq("a layout that refuses is told", [app.notes.map((n) => [n.title, n.body]), app.panes[1].tab], [[["Not moved", "no"]], "b"]);
app.calls = [];
app.panes = app.panes.filter((p) => p.terminal !== "t1");
await moves.add({ tab: "b", way: "right", beside: "t1", shown: "a" }, cx);
eq("a pane that closed is not asked for", app.calls, []);

const pick = (command) => { app.ran = []; moves.run(command, cx); return jobs()[0]; };
reset();
eq("another tab goes beside the pane in view", pick("tab_split_down:b"), { tab: "b", way: "down", beside: "t1", shown: "a" });
eq("the tab in view goes beside its neighbour", pick("tab_split_right"), { tab: "a", way: "right", beside: "t2", shown: "b" });
nav.list = [{ space: "s", tab: "c", pane: "p3" }, { space: "s", tab: "a", pane: "p1" }];
eq("or beside the pane used before", pick("tab_split_left"), { tab: "a", way: "left", beside: "t3", shown: "c" });
eq("the pane in view gets a tab", pick("pane_to_tab"), { pane: "p1", follow: true });
eq("other commands are left alone", moves.run("split_left", cx), false);

const snap = () => snapshot(app.spaces, app.panes, [], []);
reset();
const was = snap();
app.panes[1].tab = "a";
app.spaces[0].tabs.splice(1, 1);
eq("a tab in a split is not a closed one", diffClosed(was, snap()), []);
app.panes.splice(1, 1);
eq("a closed one is", diffClosed(was, snap()).map((e) => [e.kind, e.name]), [["tab", "tests"]]);
finish();
