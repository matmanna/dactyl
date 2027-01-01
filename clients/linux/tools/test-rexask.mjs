// run: node clients/linux/tools/test-rexask.mjs
// questions from rex.ui: the rows they show, and the one answer they give
import { eq, fakeHost, finish } from "./harness.mjs";

const load = fakeHost({ "ask.js": "mods/dactyl-rex-ask/ask.js", "main.js": "mods/dactyl-rex-ask/main.js" });
const disk = {}, shares = {}, ran = [], closed = [];
globalThis.H = {
  theme: () => ({ popover: "#222222", border: "#333333", foreground: "#EEEEEE", muted: "#999999", dim: "#777777", hover: "#2A2A2A", accent: "#3366FF" }),
  props: () => ({ overlay: "o1" }), checking: () => false, appHome: () => "/app", shared: (k) => shares[k], setShared: (k, v) => { shares[k] = v; },
  run: (...a) => ran.push(a), closeOverlay: (id) => closed.push(id), readTextFile: async (p) => disk[p] ?? null,
  writeTextFile: async (p, text, before) => { if ((disk[p] ?? null) !== before) throw new Error("stale"); disk[p] = text; },
  shaders: () => false, settings: () => ({}), window: () => ({}), layoutOptions: () => ({}),
};
const { Ask } = await load("ask.js");
const { ASKED, openAsk } = await load("dactyl-rexask.js");
const { default: Question } = await load("main.js");

const items = [{ id: "/w/one", title: "one", subtitle: "~/work" }, { id: "\0new", title: "New project" }, { id: "dev", title: "develop", detail: "ahead 2" }];
const titles = (a) => a.rows().map((r) => r.item?.title ?? r.title);
let a = new Ask({ kind: "pick", title: "Projects", items });
eq("a list shows its items in order", titles(a), ["one", "New project", "develop"]);
eq("choosing one gives its id", a.take(a.rows()[1]), { id: "\0new" });
a.query = "ahead";
eq("the end of a row is searched too", titles(a), ["develop"]);
a.query = "zzz";
eq("nothing matches", [a.rows(), a.take(undefined)], [[], null]);

a = new Ask({ kind: "pick", title: "Branch", items, allow_other: true });
eq("typed text is offered once there is some", titles(a).length, 3);
a.query = "fix/it ";
eq("and is given as it was typed", [titles(a), a.take(a.rows()[0])], [['Use "fix/it "'], { text: "fix/it " }]);

a = new Ask({ kind: "pick", title: "Stage", confirm: "Stage", multiple: true, items: [{ id: "a", title: "a", selected: true }, { id: "b", title: "b" }, { id: "c", title: "c" }] });
eq("several can be chosen", [a.take(a.rows()[2]), titles(a).at(-1)], [null, "Stage 2 selected"]);
eq("and come back in the order of the list", a.take(a.rows().at(-1)), { ids: ["a", "c"] });
a.take(a.rows()[0]);
a.take(a.rows()[2]);
eq("none is an empty list", a.confirm(), { ids: [] });

a = new Ask({ kind: "input", title: "Name", value: "old" });
eq("a line of text starts with its value", [titles(a), a.take(a.rows()[0])], [['Use "old"'], { text: "old" }]);
eq("its button can be named", titles(new Ask({ kind: "input", title: "Name", confirm: "Create" })), ["Create"]);

disk["/app/dactyl/asks/ab12.json"] = JSON.stringify({ kind: "pick", title: "Projects", items });
await openAsk("../ab12");
eq("a name that is no id opens nothing", ran.length, 0);
await openAsk("ab12");
eq("a question opens the popup", [ran, disk["/app/dactyl/asks/ab12.open.json"]], [[["mod.open", { name: "dactyl-rex-ask" }]], "{}"]);
const cx = { spawn() {}, notify() {}, bind_keys() {}, focus_handle: () => ({ focus() {} }), timer: { after() {}, every() {} }, sleep: async () => {} };
const open = () => { const v = new Question(); v.init({}, cx); v.render(cx); return v; };
let v = open();
v.take(0, cx);
v.close();
await null;
eq("one answer is written, and closing after it adds none", [disk["/app/dactyl/asks/ab12.answer.json"], closed], ['{"id":"/w/one"}', ["o1"]]);
delete disk["/app/dactyl/asks/ab12.answer.json"];
v = open();
v.close();
await null;
eq("closing without one is a cancel", disk["/app/dactyl/asks/ab12.answer.json"], '{"cancelled":true}');

{
  shares[ASKED] = { id: "long", spec: { kind: "pick", title: "Long", items: Array.from({ length: 60 }, (_, i) => ({ id: `i${i}`, title: `row ${i}` })) } };
  const was = H.settings;
  H.settings = () => ({ zoom: 0.5 });
  v = open();
  await null;
  const find = (node) => (node?.calls?.find((c) => c[0] === "on_scroll_wheel") ? node.calls.find((c) => c[0] === "on_scroll_wheel")[1] : (node?.kids ?? []).reduce((f, k) => f ?? find(k), null));
  const wheel = find(v.render(cx));
  wheel({ delta: { x: 0, y: -40 } }, { ...cx, stop_propagation() {} });
  eq("the wheel moves the list as far on screen at any zoom", v.scroll, 80);
  H.settings = was;
}

finish();
