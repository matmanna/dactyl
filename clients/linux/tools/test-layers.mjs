// run: node clients/linux/tools/test-layers.mjs
// floating layers: which are shown, where, and what is drawn again
import { readFileSync } from "node:fs";
import { eq, fakeHost, finish } from "./harness.mjs";

const load = fakeHost();
const shares = {}, opened = [], closed = [], ran = [];
let list = [], tab = "tb1", tabs = ["tb1", "tb2"], n = 0, zoom = 1;
const layoutFile = JSON.parse(readFileSync(new URL("../layout/dactyl.json", import.meta.url), "utf8"));
globalThis.H = {
  terminals: () => list, focused: () => ({ tab }), spaces: () => [{ id: "sp", tabs: tabs.map((id) => ({ id })) }], layout: () => layoutFile,
  shared: (k) => shares[k], setShared: (k, v) => { shares[k] = v; }, checking: () => false, settings: () => ({ zoom }), run: (...a) => ran.push(a),
  openOverlay: (o) => { opened.push(o); return `o${++n}`; }, closeOverlay: (id) => closed.push(id),
};
globalThis.window = { viewport_size: () => ({ width: 1280, height: 820 }) };
const { layerOf, layersOf, areaOf, frameOf, layoutOf, asFloats, Layers, CLOSED } = await load("dactyl-layers.js");

const term = (address, layer, more = {}) => ({ address, state: "live", labels: { "rex.detached": "sp", "rex.layer": JSON.stringify(layer), ...more } });
const base = { id: "layer:a", window: "tb1", bounds: [0.25, 0.25, 0.5, 0.5], order: 1 };
eq("a label that is not a layer is none", [layerOf(term("t1", { id: 1 })), layerOf({ state: "live", labels: { "rex.layer": "{" } }), layerOf({ state: "live" })], [null, null, null]);
eq("a terminal put in a tab has left its layer", layerOf(term("t1", base, { "herdr.space": "sp" })), null);
eq("terminals of a layer are one layer, back to front", layersOf([term("t3", { ...base, id: "layer:b", order: 0 }), term("t1", base), term("t2", base)]).map((l) => [l.id, l.terminals]),
  [["layer:b", ["t3"]], ["layer:a", ["t1", "t2"]]]);

const area = areaOf(layoutFile, { x: 0, y: 0, w: 1280, h: 820 });
eq("the tab's place in the shipped layout", area, { x: 0, y: 52, w: 1272, h: 768 });
const side = JSON.parse(JSON.stringify(layoutFile));
side.children.find((c) => c.id === "sidebar").hidden = false;
eq("beside the sidebar", areaOf(side, { x: 0, y: 0, w: 1280, h: 820 }), { x: 273, y: 52, w: 999, h: 768 });
eq("shares of it", frameOf([0.25, 0.5, 0.5, 0.5], { x: 0, y: 52, w: 1000, h: 800 }), { at: { x: 250, y: 452 }, width: 500, height: 400 });
const root = { type: "row", children: [{ content: { terminal: "t1" }, size: { weight: 0.3 } }, { content: { terminal: "t9" }, size: { weight: 0.7 } }] };
const drawn = layoutOf({ ...base, root, terminals: ["t1"] });
eq("a program that ended leaves the layer's layout", drawn.children[1].children.map((c) => c.content.terminal), ["t1"]);

const later = [];
const cx = { notify() {}, timer: { after: (_ms, f) => later.push(f) } };
const layers = new Layers();
const turn = () => { opened.length = closed.length = 0; layers.observe(cx); while (later.length) later.shift()(cx); layers.observe(cx); return [opened.map((o) => o.kind), [...closed]]; };
list = [term("t1", { ...base, focus: Date.now() })];
eq("one that asks for the keyboard opens as a popup", turn(), [["popup"], []]);
eq("and is left alone after", turn(), [[], []]);
eq("the shortcuts for floating panes see a tab's layers",
  asFloats([term("t1", base), term("t2", base), term("t3", { ...base, id: "layer:b", state: "minimized" }), term("t4", { ...base, id: "layer:c", window: "tb2" })], "tb1", "t2")
    .map((f) => [f.terminal, f.minimized, f.layer.id]), [["t2", false, "layer:a"], ["t3", true, "layer:b"]]);
shares[CLOSED] = "o1";
eq("a press beside it leaves it open, without the keyboard", turn(), [["window"], []]);
list = [term("t1", { ...base, focus: 1, bounds: [0, 0, 1, 1] })];
eq("new bounds draw it again", turn(), [["window"], ["o2"]]);
const places = () => opened.map((o) => [o.at.x, o.at.y, o.width, o.height]);
eq("over the whole tab", places(), [[0, 52, 1272, 768]]);
zoom = 2;
turn();
eq("a zoomed window draws it again: its place in window px, its size in px before zoom", places(), [[0, 104, 632, 358]]);
zoom = 1;
turn();
list = [term("t1", { ...base, order: 5 }), term("t2", { ...base, id: "layer:b", order: 2 })];
eq("raising one draws it above the other", turn(), [["window", "window"], ["o5"]]);
tab = "tb2";
eq("another tab hides them", turn()[1].length, 2);
tab = "tb1";
list = [term("t1", { ...base, state: "minimized" })];
eq("a minimized one is not shown", turn(), [[], []]);
list = [term("t1", { ...base, focus: 1 })];
eq("an old request does not take the keyboard", turn()[0], ["window"]);
tabs = ["tb2"];
tab = "tb2";
turn();
eq("closing its tab ends it", ran[0], ["terminal.kill", { terminal: "t1" }]);
const fresh = new Layers();
ran.length = 0;
fresh.observe(cx);
eq("a tab this window never saw ends nothing", ran, []);

finish();
