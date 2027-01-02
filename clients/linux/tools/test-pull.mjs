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
  focused: { pane: "p1", tab: "a", space: "s" }, terminals: [], shared: {}, settings: {}, ran: [], open: [], closed: [], notes: [], calls: [], answer: null, files: {}, options: { reduce_motion: "on" },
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
  layoutOptions: () => app.options, machines: () => [{ name: "studio", layout: app.cut ? "unavailable" : "ready" }],
};
const load = fakeHost({ "pull.js": "mods/dactyl-pull/main.js", "screen.js": "mods/dactyl-pull/screen.js", "header.js": "mods/dactyl-pane-header/main.js", "sidebar.js": "mods/dactyl-studio-sidebar/main.js" });
const { pullTab, pullPane, aimAt, halfOf, boxesOf, closedUp, whyNotSplit, whyNotTab, room, floating, onGrip, pullGrip, heldPane, holdPane, placeBack, aimRows, aimBar } = await load("dactyl-pull.js");
const { Moves, move, UNDO_MOVE } = await load("dactyl-moves.js");
const { default: Pull } = await load("pull.js");
const { snapshot, diffClosed } = await load("dactyl-undo.js");
const { noticeOf } = await load("dactyl-notice.js");
const ev = (x, y, button = "left") => ({ position: { x, y }, pressed_button: button });
const cx = { new: (View, props) => ({ View, props }), focus_handle: () => ({ focus() {} }), notify() {}, spawn: (f) => f(cx), sleep: async () => {}, timer: { after: (_ms, f) => f(cx) }, stop_propagation() {} };
const tick = () => new Promise((done) => setTimeout(done, 5));

eq("the panes are beside the sidebar", room().area, { x: 273, y: 52, w: 1119, h: 848 });
eq("a tab in the list stays the list's", [pullTab({ id: "b" }, ev(120, 123)), pullTab({ id: "b" }, ev(600, 20)), app.open.length], [false, false, 0]);
eq("so does one that is let go", pullTab({ id: "b" }, ev(600, 400, null)), false);
eq("the tab in view has nowhere to go", pullTab({ id: "a" }, ev(600, 400)), false);
eq("over the panes the drag begins", [pullTab({ id: "b" }, ev(600, 400)), app.open[0].props], [true, { tab: "b", shown: "a", title: "tests", why: null, at: { x: 600, y: 400 }, back: "p1", picture: null }]);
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
const split = [whyNotSplit("f", "f"), whyNotSplit("r", "r")];
app.cut = true;
app.shared["dactyl.rex.servers"] = [{ id: "01234567", name: "mini", state: "reconnecting" }];
eq("on another machine and a rex server too, while they are connected", [split, whyNotSplit("f", "f"), whyNotSplit("r", "r")], [[null, "Rex server is not connected"], "studio is not connected", "mini is not connected"]);
app.shared["dactyl.rex.servers"] = [{ id: "01234567", name: "mini", state: "connected", moves: ["session"] }];
eq("a rex server without the command says so", whyNotSplit("r", "r"), "This Rex server cannot move panes");
app.cut = false;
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
let v;
const jobs = () => app.ran.filter(([c]) => c.startsWith("dactyl-topbar.move_go:")).map(([c]) => JSON.parse(c.slice(22)));
reset();
for (const [way, x, y] of [["left", 290, 480], ["right", 1380, 480], ["up", 830, 70], ["down", 830, 880]]) {
  reset();
  const v = view({ tab: "b", at: { x: 600, y: 400 } });
  await tick();
  v.drag(ev(x, y), cx);
  v.render(cx);
  v.drop(cx);
  eq(`a release ${way}`, [jobs(), app.closed], [[{ tab: "b", way, beside: "t1", shown: "a" }], ["o1"]]);
}
const calm = async (name, at, change = () => {}, props = { tab: "b" }) => {
  reset();
  const v = view({ at, ...props });
  await tick();
  change(v);
  v.render(cx);
  v.drop(cx);
  eq(name, [jobs(), app.closed, app.notes, app.ran], [[], ["o1"], [], [["pane.focus", { pane: "p1" }]]]);
};
await calm("a release over the list does nothing", { x: 100, y: 300 });
await calm("so does a refused one", { x: 600, y: 400 }, (v) => { v.why = "no"; });
await calm("so does one over a floating pane", { x: 700, y: 450 }, (v) => { v.over = [{ x: 600, y: 400, w: 300, h: 300 }]; });
await calm("a tab closed during the drag ends it", { x: 600, y: 400 }, () => { app.panes = app.panes.filter((p) => p.tab !== "b"); });
await calm("another tab shown during the drag ends it", { x: 600, y: 400 }, () => { app.spaces[0].tabs.forEach((t) => { t.active = t.id === "c"; }); });
await calm("escape ends it", { x: 600, y: 400 }, (v) => {
  const root = v.render(cx);
  root.calls.find(([n]) => n === "on_key_down")[1]({ key: "escape" }, cx);
});
await calm("a button found up ends it", { x: 600, y: 400 }, (v) => v.drag(ev(600, 400, null), cx));
reset();
v = view({ tab: "b", at: { x: 1380, y: 480 } });
v.drop(cx);
v.drag(ev(100, 100, null), cx);
await tick();
eq("a release before the layout is read counts where it was", jobs(), [{ tab: "b", way: "right", beside: "t1", shown: "a" }]);
reset();
app.answer = () => ({ code: 0, stdout: JSON.stringify({ layers: [{ layout: { rect: [0, 0, 1, 1], split: { before: { rect: [0, 0, 0.5, 1], block_id: "block:t1" }, after: { rect: [0.5, 0, 0.5, 1], block_id: "block:t9" } } } }] }) });
v = view({ tab: "b", at: { x: 1380, y: 480 } });
app.panes.push({ ...app.panes[0], pane: "p9", terminal: "t9" });
v.render(cx);
await tick();
v.drop(cx);
eq("a pane opened during the drag is a target too", jobs(), [{ tab: "b", way: "right", beside: "t9", shown: "a" }]);
reset();
app.panes.push({ ...app.panes[0], pane: "p9", terminal: "t9" });
v = view({ pane: "p9", at: { x: 700, y: 400 } });
v.drop(cx);
await tick();
eq("a pane let go where no pane is known stays", jobs(), []);
for (const [name, at] of [["the sidebar", { x: 100, y: 300 }], ["the bar", { x: 700, y: 20 }]]) {
  app.ran = [];
  v = view({ pane: "p9", at });
  v.drop(cx);
  eq(`a pane let go on ${name} becomes a tab`, jobs(), [{ pane: "p9", shown: "a", back: "p1", after: "a" }]);
}

reset();
v = view({ tab: "b", at: { x: 200, y: 480 } });
await tick();
eq("over the sidebar a tab has no target", v.target(), {});
tree.children[0].hidden = true;
v.render(cx);
eq("where the sidebar was there are panes once it is gone", [v.target().over, v.boxes.t1.x], ["t1", room().area.x]);
v.drop(cx);
eq("and a release there counts", jobs().length, 1);
tree.children[0].hidden = false;
app.panes.push({ ...app.panes[0], pane: "p9", terminal: "t9" });

// where a pane lands
const held = () => heldPane()?.after;
const row = (x, y, button = "left") => ({ pressed_button: button, local_position: { x, y }, bounds: { width: 250, height: 90 } });
app.terminals = [{ address: "t9", labels: { "dactyl.was_tab": '{"index": 2}' } }];
eq("a pane goes back to the place it had", placeBack("p9"), "b");
app.terminals = [{ address: "t9", labels: { "dactyl.was_tab": '{"index": 0}' } }];
eq("which can be the first", placeBack("p9"), null);
app.terminals = [];
eq("or after the tab it leaves", placeBack("p9"), "a");
app.terminals = [{ address: "t9", labels: { "dactyl.was_tab": '{"index": 2}' } }];
app.spaces[0].tabs[1].settled = true;
eq("a tab put away has no place to stand after", placeBack("p9"), "a");
app.spaces[0].tabs[0].settled = true;
eq("and with no tab before it the pane is first", placeBack("p9"), null);
app.spaces[0].tabs.forEach((t) => { delete t.settled; });
app.terminals = [];
aimRows(["a"], 30, row(10, 10));
eq("no place shows without a pane", heldPane(), null);
v = view({ pane: "p9", at: { x: 100, y: 300 } });
v.render(cx);
eq("the lists hear of the pane", [heldPane().space, heldPane().after, heldPane().back], ["s", "a", "a"]);
const rows = [[10, 0], [10, 35], [10, 100], [10, 119], [10, 125], [300, 35]].map(([x, y]) => { aimRows(["a", "b", "c"], 30, row(x, y)); return held(); });
eq("the row under the pointer is its place", rows, [null, "a", "c", "c", "a", "a"]);
aimRows(["a", "b", "c"], 30, row(10, 70));
aimBar(["a", "b", "c"], [100, 100, 100], 0, row(10, -50));
eq("the bar leaves the sidebar's place alone", held(), "b");
aimBar(["a", "b", "c"], [100, 100, 100], 0, row(160, 20));
eq("and has its own", held(), "b");
aimBar(["a", "b", "c"], [100, 100, 100], 0, row(20, 20));
app.ran = [];
v.drop(cx);
eq("a release takes the place that shows", [jobs()[0].after, heldPane()], [null, null]);
holdPane({ space: "s", after: "a", back: "a" });
aimRows(["a"], 30, row(10, 10, null));
eq("a button found up takes the place away", heldPane(), null);

// over another pane, and by the window's own grip
app.answer = () => ({ code: 0, stdout: JSON.stringify({ layers: [{ layout: { rect: [0, 0, 1, 1], split: { before: { rect: [0, 0, 0.5, 1], block_id: "block:t1" }, after: { rect: [0.5, 0, 0.5, 1], block_id: "block:t9" } } } }] }) });
app.ran = [];
v = view({ pane: "p9", at: { x: 400, y: 400 } });
await tick();
v.drop(cx);
eq("a pane let go on another one swaps with it", jobs(), [{ pane: "p9", target: "p1" }]);
app.ran = [];
v = view({ pane: "p9", at: { x: 1300, y: 400 } });
await tick();
v.drop(cx);
eq("and on itself stays", jobs(), []);
app.ran = [];
v = view({ pane: "p9", at: { x: 400, y: 400 } });
await tick();
const left = app.panes.splice(0, 1);
v.drop(cx);
eq("a pane let go on one that just closed stays", jobs(), []);
app.panes.unshift(...left);
app.panes.at(-1).movable = true;
const head = { x: 840, y: 60, width: 552, height: 0 };
const grips = (at, zoom, pane_headers = "hidden") => { app.settings = { zoom }; app.options = { pane_headers }; return at.map(([x, y]) => onGrip("p9", head, { x: 1116 + x, y: 60 + y })); };
eq("the grip is as large as the window's", grips([[-14, 0], [13, 17], [-15, 4], [14, 4], [0, 18], [0, 30]], 1), [true, true, false, false, false, false]);
eq("also where the zoom is less", grips([[-11, 1], [11, 14], [-12, 4], [12, 4], [0, 15]], 0.8), [true, true, false, false, false]);
eq("and in the middle of a header", grips([[0, 6], [0, 7], [0, 24], [0, 25]], 1, "on"), [false, true, true, false]);
app.settings = {};
app.options = { reduce_motion: "on" };
eq("a lone pane has none", onGrip("p2", head, { x: 1116, y: 70 }), false);
app.open = [];
eq("among the panes the window moves it", [pullGrip("p9", { x: 600, y: 60, since: 1 }, false, ev(600, 400)), app.open.length], [false, 0]);
eq("over the tabs it is ours", [pullGrip("p9", { x: 600, y: 60, since: 1 }, false, ev(100, 300)), app.open.length, app.open[0].props.grip], [true, 1, true]);
eq("once", [pullGrip("p9", { x: 600, y: 60, since: 1 }, true, ev(100, 320)), app.open.length], [true, 1]);
app.closed = [];
v = view({ pane: "p9", grip: true, at: { x: 100, y: 300 } });
v.drag(ev(600, 400), cx);
eq("back among the panes it is the window's again", app.closed, ["o1"]);
v = view({ pane: "p9", grip: true, at: { x: 100, y: 300 } });
v.key({ key: "escape" }, cx);
app.open = [];
pullGrip("p9", { x: 600, y: 60, since: Date.now() - 1000 }, false, ev(100, 300));
eq("escape ends it until the next press", app.open.length, 0);
app.options = { bar_hidden: true };
eq("a hidden bar takes nothing", [room().lists.length, room().area.y], [1, 8]);
app.options = { reduce_motion: "on" };

// the sliding panes
const { runsOf } = await load("dactyl-picture.js");
eq("colors are runs", runsOf("a \x1b[31mred\x1b[0m\x1b[1;38;5;214mx\x1b[0m\r\n\x1b[38;2;1;2;3mr\x1b[48:2::255:0:9mg\x1b[39;49mb \x1b]0;t\x07\x1b[7mz"),
  [[["a ", null, null, false], ["red", 1, null, false], ["x", "#ffaf00", null, true]], [["r", "#010203", null, false], ["g", "#010203", "#ff0009", false], ["b ", null, null, false], ["z", "bg", "fg", false]]]);
eq("a color stays over the end of a line", runsOf("\x1b[92ma\nb\x1b[Kc"), [[["a", 10, null, false]], [["bc", 10, null, false]]]);
const leaf = (id, rect) => ({ rect, block_id: `block:${id}` });
const row3 = { rect: [0, 0, 1, 1], split: { direction: "horizontal", before: leaf("t1", [0, 0, 0.25, 1]), after: { rect: [0.25, 0, 0.75, 1], split: { direction: "horizontal", before: leaf("t2", [0.25, 0, 0.25, 1]), after: leaf("t3", [0.5, 0, 0.5, 1]) } } } };
const wide = (gone, beside) => Object.entries(closedUp(row3, area, gone, beside)).map(([id, r]) => [id, r.x, r.w]);
eq("the pane before one that leaves gets its room", wide("t2"), [["t1", 0, 500], ["t3", 500, 500]]);
eq("or the one it was put beside", wide("t2", "t3"), [["t1", 0, 250], ["t3", 250, 750]]);
eq("the first one's room goes to the next", wide("t1"), [["t2", 0, 500], ["t3", 500, 500]]);
const nested = { rect: [0, 0, 1, 1], split: { direction: "horizontal", before: leaf("t1", [0, 0, 0.5, 1]), after: { rect: [0.5, 0, 0.5, 1], split: { direction: "vertical", before: leaf("t2", [0.5, 0, 0.5, 0.5]), after: leaf("t3", [0.5, 0.5, 0.5, 0.5]) } } } };
eq("a column beside it grows as one", closedUp(nested, area, "t1"), { t2: { x: 0, y: 0, w: 1000, h: 250 }, t3: { x: 0, y: 250, w: 1000, h: 250 } });
eq("only its neighbour in a column grows", closedUp(nested, area, "t3").t2, { x: 500, y: 0, w: 500, h: 500 });

const captured = (args) => ({ code: 0, stderr: "", stdout: args.includes("inspect") ? JSON.stringify({ layers: [{ layout: nested }] }) : "\x1b[32mok\x1b[0m\n" });
const row2 = () => ({ rect: [0, 0, 1, 1], split: { direction: "horizontal", before: leaf("t1", [0, 0, 0.5, 1]), after: leaf("t9", [0.5, 0, 0.5, 1]) } });
const lively = () => { reset(); app.options = {}; app.answer = captured; };
const drawn = (node, id) => node.kids?.flatMap((k) => (k?.calls?.some(([n, v]) => n === "id" && v === id) ? [k] : k?.calls ? drawn(k, id) : [])) ?? [];
const place = (node, id) => { const el = drawn(node, id)[0]; return el && ["left", "top", "w", "h"].map((side) => el.calls.find(([n]) => n === side)?.[1]); };
lively();
for (const x of [100, 104, 120]) pullTab({ id: "b" }, ev(x, 123));
pullTab({ id: "b" }, ev(140, 123));
await tick();
pullTab({ id: "b" }, ev(600, 400));
eq("the text is read once, on the way", [app.calls.length, Object.keys(app.open[0].props.picture.text)], [2, ["t1", "t2"]]);
v = view({ tab: "b", at: { x: 1380, y: 480 }, picture: app.open[0].props.picture });
let root = v.render(cx);
eq("the pane makes room", [place(root, "copy-t1"), place(root, "slot")], [[273, 52, 555.5, 848], [836.5, 52, 555.5, 848]]);
eq("the card is by the pointer", place(root, "card"), [1150, 466, 250, 170]);
const timers = [];
const slow = { ...cx, timer: { after: (ms, f) => timers.push([ms, f]) } };
v.drop(slow);
root = v.render(slow);
eq("the keyboard is the terminal's from then on", app.ran[0], ["pane.focus", { pane: "p1" }]);
const taken = [];
try { v.key({ key: "escape" }, { stop_propagation: () => taken.push("escape") }); } catch { taken.push("an error"); }
eq("and the picture takes no key", taken, []);
eq("a release sends the card into its place", [jobs().length, app.closed, place(root, "card")], [1, [], [836.5, 52, 555.5, 848]]);
app.shared["dactyl.move.done"] = jobs()[0].key;
v.render(slow);
timers.at(-1)[1](slow);
eq("and the picture goes once the move is done", app.closed, ["o1"]);
lively();
v = view({ tab: "b", at: { x: 1380, y: 480 }, picture: { seen: "t1", under: leaf("t1", [0, 0, 1, 1]), hand: leaf("t2", [0, 0, 1, 1]), text: { t1: [], t2: [] } } });
v.end(slow);
root = v.render(slow);
eq("escape lets the panes slide back first", [place(root, "copy-t1"), app.ran, app.closed], [[273, 52, 1119, 848], [["pane.focus", { pane: "p1" }]], []]);
v.drop(slow);
eq("a release after it does nothing", jobs(), []);
lively();
app.panes.push({ ...app.panes[0], pane: "p9", terminal: "t9" });
v = view({ pane: "p9", at: { x: 400, y: 400 }, picture: { seen: "t1,t9", under: row2(), text: { t1: [], t9: [] } } });
v.drop(slow);
eq("a swapped pane has the keyboard at once", app.ran[0], ["pane.focus", { pane: "p9" }]);
lively();
app.answer = () => ({ code: 1, stdout: "", stderr: "no" });
v = view({ tab: "b", at: { x: 600, y: 400 } });
await tick();
eq("without the text the plain zones stay", [Boolean(v.full), v.plain, Object.keys(v.boxes)], [false, true, ["t1"]]);

// what the bar does with it
reset();
app.panes.push({ ...app.panes[0], pane: "p9", terminal: "t9" });
{
  const moves = new Moves({ list: [] });
  await moves.add({ pane: "p9", target: "p1" }, cx);
  eq("a swap is the window's", app.ran[0], ["pane.swap", { pane: "p9", target: "p1" }]);
  app.ran = [];
  moves.run(app.notes[0].action.name.slice("dactyl-topbar.".length), cx);
  await moves.line;
  eq("and its undo swaps back", app.ran, [["pane.swap", { pane: "p9", target: "p1" }]]);
  app.answer = () => ({ code: 1, stdout: "", stderr: "no" });
  for (const after of [undefined, null, "b"]) await moves.add({ pane: "p9", after }, cx);
  eq("the layout is told the place", app.calls.map((a) => a.slice(a.indexOf("block:t9") + 1)), [["--json"], ["--index=1", "--json"], ["--after=window:b", "--json"]]);
  app.panes.at(-1).name = "queue";
  await moves.add({ pane: "p9" }, cx);
  eq("a pane with a name gives it to the tab", app.calls.at(-1).slice(-2), ["--label=queue", "--json"]);
}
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
eq("undo hands the layout its old tabs", [last().slice(-3), JSON.parse(app.files["/run/x/text"]).of, app.notes.length], [["window", "restore", "--json"], "b", 1]);
const notes = app.notes.length;
moves.run(`undo_move:${n1}`, cx);
await moves.line;
eq("only once, and pressed again it says nothing", app.notes.length, notes);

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

const column = (id, x, y, h) => ({ rect: [x, y, 0.5, h], block_id: `block:${id}` });
const onto = async (active = "a", list = null) => {
  reset();
  app.spaces[0].tabs.forEach((t) => { t.active = t.id === active; });
  app.panes.splice(1, 0, { ...app.panes[0], pane: "p7", terminal: "t7" });
  if (list) app.panes[0].tab = app.panes[1].tab = list;
  moves = new Moves(nav);
  app.answer = (args) => (args.includes("inspect") ? { code: 0, stdout: JSON.stringify({ layers: [{ layout: { rect: [0, 0, 1, 1], split: { direction: "horizontal", before: column("t7", 0, 0, 1), after: column("t1", 0.5, 0, 1) } } }] }) } : joined(String(args.at(-4)).slice(7), "a")(args));
  await moves.add({ tab: "b", way: "right", shown: "a", onto: true }, cx);
  return last().slice(-6);
};
eq("a tab let go on another goes right of its right-most pane", await onto(), ["window", "join", "window:b", "right", "block:t1", "--json"]);
eq("the joined tab in view stays in view", [app.ran, app.notes[0].title], [[["pane.focus", { pane: "p2" }]], "tests moved into the split"]);
await onto("b");
eq("a dragged tab that was in view is followed", app.ran, [["pane.focus", { pane: "p2" }]]);
app.ran = [];
app.answer = () => { app.panes.find((p) => p.pane === "p2").tab = "b"; return { code: 0, stdout: "", stderr: "" }; };
moves.run("undo_move", cx);
await moves.line;
eq("and undo shows it again", app.ran, [["space.select", { id: "s" }], ["tab.select", { id: "b" }]]);
await onto("c");
eq("with neither in view the view stays", app.ran, [["pane.focus", { pane: "p1" }]]);
reset();
moves = new Moves(nav);
app.panes[0].title = "";
app.answer = joined("b", "a");
app.spaces[0].tabs[0].settled = false;
await moves.add({ tab: "x", way: "right", shown: "a", onto: true }, cx);
eq("a tab of another session is refused", [app.notes.map((n) => [n.title, n.body]), app.calls], [[["Tab not moved", "A tab stays in its own session"]], []]);
for (const [which, gone] of [["dragged", "b"], ["target", "a"]]) {
  reset();
  app.panes.splice(1, 0, { ...app.panes[0], pane: "p7", terminal: "t7" });
  moves = new Moves(nav);
  app.calls = [];
  app.answer = async (args) => {
    await tick();
    app.spaces[0].tabs = app.spaces[0].tabs.filter((t) => t.id !== gone);
    app.panes = app.panes.filter((p) => p.tab !== gone);
    return { code: 1, stdout: "", stderr: "gone" };
  };
  await moves.add({ tab: "b", way: "right", shown: "a", onto: true }, cx);
  eq(`the ${which} tab closing while the layout is read is told`, [app.notes.map((n) => [n.title, n.body]), app.calls.filter((c) => c.includes("join"))], [[["Tab not moved", "That tab is closed"]], []]);
}

const pick = (command) => { app.ran = []; moves.run(command, cx); return jobs()[0]; };
reset();
eq("another tab goes beside the pane in view", pick("tab_split_down:b"), { tab: "b", way: "down", beside: "t1", shown: "a" });
eq("the tab in view goes beside its neighbour", pick("tab_split_right"), { tab: "a", way: "right", beside: "t2", shown: "b" });
nav.list = [{ space: "s", tab: "c", pane: "p3" }, { space: "s", tab: "a", pane: "p1" }];
eq("or beside the pane used before", pick("tab_split_left"), { tab: "a", way: "left", beside: "t3", shown: "c" });
eq("the pane in view gets a tab", pick("pane_to_tab"), { pane: "p1", follow: true });
eq("other commands are left alone", moves.run("split_left", cx), false);

// a refused undo waits for the move after it
reset();
moves = new Moves(nav);
let refuse = true;
const layout = (args) => (args.includes("restore") && refuse ? { code: 1, stdout: "", stderr: "rex: the panes have changed since\n" } : joined(String(args.at(-4)).slice(7), "a")(args));
app.answer = layout;
await moves.add({ tab: "b", way: "right", beside: "t1", shown: "a" }, cx);
await moves.add({ tab: "c", way: "down", beside: "t2", shown: "a" }, cx);
const [one, two] = app.notes.map((n) => Number(n.action.name.split(":")[1]));
const undo = async (n) => { app.notes = []; moves.run(`undo_move${n ? `:${n}` : ""}`, cx); await moves.line; return app.notes.map((x) => x.body); };
eq("an undo is refused under a later move", [await undo(one), app.shared["dactyl.move.undone"]], [["Its panes have changed since"], undefined]);
refuse = false;
eq("and works once that one is undone", [await undo(two), await undo(one), app.shared["dactyl.move.undone"]], [[], [], one]);
refuse = true;
app.panes[1].tab = "b";
await moves.add({ tab: "b", way: "right", beside: "t1", shown: "a" }, cx);
app.panes[1].tab = "b";
await moves.add({ tab: "b", way: "right", beside: "t1", shown: "a" }, cx);
await undo();
refuse = false;
eq("one that nothing later can free is not in the way", [await undo(), await undo()], [[], ["That move is too long ago"]]);

reset();
moves = new Moves(nav);
app.answer = (args) => (args.includes("restore") ? { code: 0, stdout: "", stderr: "" } : joined(String(args.at(-4)).slice(7), "a")(args));
await moves.add({ tab: "b", way: "right", beside: "t1", shown: "a" }, cx);
await moves.add({ tab: "c", way: "down", beside: "t2", shown: "a" }, cx);
app.notes = [];
app.calls = [];
moves.run("undo_move", cx);
moves.run("undo_move", cx);
await moves.line;
eq("two quick presses of undo take back two moves", [app.calls.filter((a) => a.includes("restore")).length, app.notes, moves.undos], [2, [], []]);

// presses on a header and in the sidebar
Object.assign(H, { keys: () => [], layouts: () => [], themes: () => [], agents: () => [], machines: () => [], window: () => ({ visible: true, active: true, platform: "linux" }), updates: () => null, nextCommand: () => new Promise(() => {}), fetch: async () => null });
const all = (node) => [node, ...(node?.kids ?? []).flatMap((k) => (k?.calls ? all(k) : []))];
const calls = (node, name) => node.calls.filter(([n]) => n === name).map((c) => c.at(-1));
const by = (node, id) => all(node).find((n) => calls(n, "id")[0] === id);
const { default: Header } = await load("header.js");
for (const [name, options, pane] of [["a header", {}, "p8"], ["the grip", { pane_headers: "hidden" }, "p9"]]) {
  lively();
  app.options = options;
  app.panes.push({ ...app.panes[0], pane, terminal: "t9", movable: true });
  app.props = { pane };
  const h = new Header();
  h.init();
  const top = h.render(cx), dots = by(top, `dh-g-${pane}`);
  const box = { x: 840, y: 60, width: 552, height: 0 };
  const go = (x, y) => all(top).flatMap((n) => calls(n, "on_window_mouse_move")).forEach((f) => f({ ...ev(x, y), bounds: box }, cx));
  go(1116, 70);
  if (options.pane_headers) calls(dots, "on_mouse_down_out")[0](ev(1116, 70), cx);
  else calls(top, "on_mouse_down")[0](ev(1116, 90), cx);
  await tick();
  const y = options.pane_headers ? 70 : 90;
  go(1117, y + 1);
  await tick();
  eq(`a click on ${name} starts no program`, app.calls.length, 0);
  go(1119, y + 2);
  go(1120, y + 2);
  await tick();
  const read = app.calls.length;
  check(`a drag by ${name} reads the panes`, read > 1, read);
  go(1120, y + 3);
  await tick();
  eq(`and not again with ${name} on its way`, app.calls.length, read);
}
{
  lively();
  app.panes.push({ ...app.panes[0], pane: "p9", terminal: "t9", movable: true });
  app.props = { pane: "p9" };
  const h = new Header();
  h.init();
  const top = h.render(cx);
  const go = (x, y) => all(top).flatMap((n) => calls(n, "on_window_mouse_move")).forEach((f) => f({ ...ev(x, y), bounds: { x: 840, y: 60, width: 552, height: 0 } }, cx));
  for (const y of [64, 75]) {
    app.open = [];
    go(1116, y);
    calls(by(top, "dh-g-p9"), "on_mouse_down_out")[0](ev(1116, y), cx);
    calls(top, "on_mouse_down")[0](ev(1116, y), cx);
    for (const x of [1100, 600, 120, 110]) go(x, 300);
    eq(`a header pressed ${y - 60} px down is pulled once`, app.open.length, 1);
  }
}
const { default: Sidebar } = await load("sidebar.js");
lively();
const later = [];
const side = { ...cx, spawn() {}, timer: { after: (_ms, f) => later.push(f), every() {} } };
H.checking = () => true;
const s = new Sidebar();
s.init(undefined, side);
H.checking = () => false;
let body = s.render(side);
const press = (id) => { body = s.render(side); calls(all(body).find((n) => String(calls(n, "id")[0]).includes(id) && calls(n, "on_mouse_down").length), "on_mouse_down").forEach((f) => f(ev(100, 123), side)); return s.pressed?.id; };
const across = (e) => all(body).flatMap((n) => calls(n, "on_window_mouse_move")).forEach((f) => f({ ...e, local_position: e.position, bounds: { x: 0, y: 0, width: 250, height: 30 } }, side));
const letGo = () => { all(body).flatMap((n) => calls(n, "on_window_mouse_up")).forEach((f) => f(ev(620, 20, null), side)); later.splice(0).forEach((f) => f(side)); };
press("tab-b");
across(ev(620, 20));
eq("a tab held over the bar is still held", s.pressed?.id, "b");
across(ev(620, 250, null));
eq("a move without the button lets it go", s.pressed, null);
press("tab-b");
app.open = [];
letGo();
across(ev(620, 250));
eq("so does a release anywhere, and the next drag in a terminal is its own", [s.pressed, app.open.length], [null, 0]);
press("tab-b");
app.ran = [];
by(body, "tab-b").calls.find(([n, b]) => n === "on_mouse_up" && b === "left")[2]({ ...ev(100, 123, null), click_count: 1 }, side);
letGo();
eq("a click still shows the tab", app.ran.map(([c]) => c), ["tab.select"]);

const snap = () => snapshot(app.spaces, app.panes, [], []);
reset();
const was = snap();
app.panes[1].tab = "a";
app.spaces[0].tabs.splice(1, 1);
eq("a tab in a split is not a closed one", diffClosed(was, snap()), []);
app.panes.splice(1, 1);
eq("a closed one is", diffClosed(was, snap()).map((e) => [e.kind, e.name]), [["tab", "tests"]]);
finish();
