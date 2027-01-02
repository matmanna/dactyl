// run: node clients/linux/tools/test-arrange.mjs
import { readFileSync } from "node:fs";
import { fakeHost } from "./harness.mjs";

const here = new URL("..", import.meta.url).pathname;
const { arranged, followOptions, matchSidebar, sidebarChoice, LAYOUTS } = await fakeHost({})("dactyl-arrange.js");

let bad = 0;
const check = (name, ok) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) bad++; };
const ids = (t) => t.children.map((n) => n.id).join(" ");
const node = (t, id) => (t.id === id ? t : (t.children ?? []).map((c) => node(c, id)).find(Boolean));

for (const name of LAYOUTS) {
  const tree = JSON.parse(readFileSync(`${here}layout/${name}.json`, "utf8"));
  check(`${name}: shipped as left and top`, arranged(tree, { side: "left", bar: "top" }) === null);
  check(`${name}: sidebar starts hidden, and is the first choice`, tree.options.sidebar.default === "hidden" && tree.options.sidebar.choices[0].value === "hidden" && node(tree, "sidebar").hidden === true);
  const gaps = tree.options.pane_gaps;
  const shipped = node(tree, "main").content.pane.gap;
  check(`${name}: every gap choice sets its own gap`, gaps.choices.every(({ value }) => {
    const gap = gaps.set[value]?.main?.content?.pane?.gap;
    return value === "off" ? gap <= 1 : gap === Number(value);
  }) && gaps.default === String(shipped));
  const moved = arranged(tree, { side: "right", bar: "bottom" });
  check(`${name}: sidebar goes last`, ids(moved) === "work sidebar");
  check(`${name}: bar goes last`, ids(node(moved, "work")) === "work-bottom work-body tabs");
  check(`${name}: margins swap`, node(moved, "sheet-right-margin").hidden && !node(moved, "sheet-left-margin").hidden);
  check(`${name}: applying twice changes nothing`, arranged(moved, { side: "right", bar: "bottom" }) === null);
  const back = arranged(moved, { side: "left", bar: "top" });
  check(`${name}: and back`, ids(back) === ids(tree) && ids(node(back, "work")) === ids(node(tree, "work")));
}
check("another layout is left alone", arranged({ children: [{ id: "main" }] }, { side: "right", bar: "top" }) === null);
// an update puts the shipped tree back while the sidebar option stays where the person left it
const updated = (state) => {
  const tree = JSON.parse(readFileSync(`${here}layout/dactyl.json`, "utf8"));
  const store = { layout: "dactyl", "dactyl.sidebar.option": "left", "dactyl.sidebar.state": state };
  const set = [];
  globalThis.H = {
    layout: () => tree, layoutOptions: () => ({ sidebar: "left", bar: "bottom" }), shared: (k) => store[k], setShared: (k, v) => { store[k] = v; },
    run: (name, args) => { if (name === "layout.set") set.push(args.layout); },
  };
  followOptions();
  return node(set[0], "sidebar").hidden;
};
check("an open sidebar stays open after an update", updated({ hidden: false, px: 272 }) === false);
check("a sidebar shut by hand stays shut", updated({ hidden: true, px: 272 }) === true);
check("with nothing remembered the shipped state stands", updated(undefined) === true);
{
  const tree = arranged(JSON.parse(readFileSync(`${here}layout/dactyl.json`, "utf8")), { side: "right", bar: "top" });
  node(tree, "sidebar").size = { px: 31 };
  node(tree, "sheet").size = { px: 900 };
  const set = [];
  Object.assign(globalThis.H, {
    layout: () => tree, layoutOptions: () => ({ sidebar: "left", bar: "top" }),
    shared: (k) => ({ layout: "dactyl", "dactyl.sidebar.option": "left", "dactyl.sidebar.state": { hidden: false, px: 310 } })[k],
    run: (name, args) => { if (name === "layout.set") set.push(args.layout); },
  });
  followOptions();
  check("a move while the sidebar slides keeps the widths it will have", node(set[0], "sidebar").size.px === 310 && !node(set[0], "sheet").size);
  node(tree, "sheet-left-margin").hidden = undefined;
  check("a part that is not hidden needs no word for it", arranged(tree, { side: "right", bar: "top" }) === null);
}
// the shortcut moves the sidebar and leaves the option alone, so the choice shown comes from the window
{
  const tree = JSON.parse(readFileSync(`${here}layout/dactyl.json`, "utf8"));
  const ran = [];
  Object.assign(globalThis.H, { layout: () => tree, shared: () => undefined, run: (name) => ran.push(name) });
  const side = node(tree, "sidebar");
  side.hidden = false;
  check("opened by its shortcut, the sidebar counts as left", sidebarChoice({ sidebar: "hidden" }) === "left");
  check("or right, where it was put", sidebarChoice({ sidebar: "right" }) === "right");
  matchSidebar("left");
  check("a choice that is already so runs nothing", ran.length === 0);
  matchSidebar("hidden");
  check("Hidden hides it although the option says so already", ran.join() === "layout.hide");
  side.hidden = true;
  check("closed by its shortcut, it counts as hidden", sidebarChoice({ sidebar: "right" }) === "hidden");
  matchSidebar("right");
  check("and Right shows it again", ran.join() === "layout.hide,layout.show");
}
process.exit(bad ? 1 : 0);
