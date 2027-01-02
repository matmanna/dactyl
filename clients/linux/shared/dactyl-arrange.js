import { layout, layoutOptions, shared, setShared, run, appHome, notify } from "herdr";
import { editJson } from "./dactyl-save.js";
import { putSide, sideNow } from "./dactyl-motion.js";

export const LAYOUTS = ["dactyl", "dactyl-glass", "dactyl-frost"];

function move(list, id, last) {
  const node = list.find((n) => n.id === id);
  if (!node) return list;
  const rest = list.filter((n) => n !== node);
  return last ? [...rest, node] : [node, ...rest];
}

const hide = (list, id, hidden) => list.map((n) => (n.id === id ? { ...n, hidden } : n));

// the layout tree with the sidebar and the bar on the sides asked for, or null when they already are
export function arranged(tree, { side, bar }) {
  const right = side === "right";
  const bottom = bar === "bottom";
  const work = tree?.children?.find((n) => n.id === "work");
  if (!work || !tree.children.some((n) => n.id === "sidebar")) return null;
  let inner = move(work.children, "tabs", bottom);
  inner = hide(move(inner, "work-bottom", !bottom), "work-bottom", !bottom);
  inner = inner.map((n) => (n.id !== "work-body" ? n : {
    ...n, children: hide(hide(n.children, "sheet-left-margin", !right), "sheet-right-margin", right),
  }));
  const children = move(tree.children.map((n) => (n === work ? { ...work, children: inner } : n)), "sidebar", right);
  const next = { ...tree, children };
  const order = (n) => JSON.stringify(n, (k, v) => (k === "options" || (k === "hidden" && !v) ? undefined : v));
  return order(next) === order(tree) ? null : next;
}

// the tree of a moment in which the sidebar slides, as it will be after that
function settledSide(list, { hidden, px }) {
  return list.map((n) => {
    if (n.id === "sidebar") return { ...n, hidden: Boolean(hidden), ...(Number(px) ? { size: { px } } : {}) };
    const { size, ...rest } = n;
    const same = n.id === "sheet" && size?.px ? rest : n;
    return same.children ? { ...same, children: settledSide(same.children, { hidden, px }) } : same;
  });
}

let motion = null;

// Settings and the palette write one layout; reduce motion is meant for all of them
export function motionChange(before, name, value) {
  return LAYOUTS.includes(name) && Boolean(value) && before?.name === name && before.value !== value;
}

// follows the sidebar and bar options; a sidebar opened or closed by hand stays as it is until the option changes
export function followOptions() {
  const chosen = { name: shared("layout"), value: layoutOptions().reduce_motion };
  if (motionChange(motion, chosen.name, chosen.value)) setOption("reduce_motion", chosen.value);
  motion = chosen;
  const shown = layout();
  if (!LAYOUTS.includes(shared("layout") ?? "") || !shown?.options?.sidebar) return;
  const { sidebar, bar } = layoutOptions();
  const next = arranged(shown, { side: sidebar === "right" ? "right" : "left", bar });
  if (next) {
    // after an update the layout file is the shipped one, sidebar shut, and setting it would keep it shut
    const kept = shared("dactyl.sidebar.state");
    const children = kept ? settledSide(next.children, kept) : next.children;
    run("layout.set", { layout: { ...next, children } });
  }
  const was = shared("dactyl.sidebar.option") ?? "hidden";
  if (was === sidebar) return;
  setShared("dactyl.sidebar.option", sidebar);
  setShared("dactyl.sidebar.folded", null);
  if (sidebar === "hidden") putSide(true);
  else if (was === "hidden") putSide(false);
}

// where the sidebar is now. its shortcut leaves the option as it is
export function sidebarChoice({ sidebar = "hidden" } = layoutOptions()) {
  const side = sideNow();
  if (!side) return sidebar;
  return side.hidden ? "hidden" : sidebar === "right" ? "right" : "left";
}

// the option may already be what is chosen, and then nothing else follows it
export function matchSidebar(value) {
  const side = sideNow();
  if (side && side.hidden !== (value === "hidden")) putSide(value === "hidden");
}

export const changeSettings = (change) => editJson(`${appHome()}/settings.json`, (s) => change(s ?? {}))
  .catch((e) => { notify({ title: "Not saved", body: String(e?.message ?? e), level: "error" }); });

// every Dactyl layout gets the choice, so turning glass on or off keeps it
export const setOption = (key, value) => changeSettings((s) => {
  const all = { ...(s.layouts ?? {}) };
  for (const name of LAYOUTS) all[name] = { ...(all[name] ?? {}), [key]: value };
  return { ...s, layouts: all };
});
