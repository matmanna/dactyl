// a tab pulled from its list over the panes, and a pane pulled back to the tabs
import { spaces, panes, focused, layout, settings, openOverlay, shared, terminals } from "herdr";
import { areaOf, frameOf, layersOf } from "./dactyl-layers.js";
import { FLOATS, floatKey } from "./dactyl-float.js";
import { serverIdOf } from "./dactyl-rexhost.js";
import { tabLabel } from "./dactyl-icons.js";
import { paneLabel } from "./dactyl-bar.js";
import { SLOP } from "./dactyl-tabdrag.js";

const LISTS = ["dactyl-studio-sidebar", "dactyl-topbar"];
const FLOAT = { w: 680, h: 440 };

export const inside = (r, x, y) => Boolean(r) && x >= r.x && y >= r.y && x < r.x + r.w && y < r.y + r.h;

// the pointer is told in window pixels, and everything here is in px before zoom, as layouts and overlays are
export function room() {
  const size = globalThis.window?.viewport_size?.();
  if (!size) return null;
  const zoom = Number(settings()?.zoom) || 1;
  const whole = { x: 0, y: 0, w: size.width / zoom, h: size.height / zoom };
  const tree = layout();
  const area = areaOf(tree, whole);
  return area && { zoom, whole, area, lists: LISTS.map((mod) => areaOf(tree, whole, (n) => n.content?.mod === mod)).filter(Boolean) };
}

// the shares `window inspect` gives each block, as boxes of the area
export function boxesOf(node, area, out = {}) {
  if (node?.block_id) {
    const [x, y, w, h] = node.rect;
    out[node.block_id.replace(/^block:/, "")] = { x: area.x + x * area.w, y: area.y + y * area.h, w: w * area.w, h: h * area.h };
  } else if (node?.split) {
    boxesOf(node.split.before, area, out);
    boxesOf(node.split.after, area, out);
  }
  return out;
}

// the pane under the pointer and its nearest edge
export function aimAt(boxes, x, y) {
  for (const [over, r] of Object.entries(boxes)) {
    if (!inside(r, x, y)) continue;
    const near = { left: (x - r.x) / r.w, right: (r.x + r.w - x) / r.w, up: (y - r.y) / r.h, down: (r.y + r.h - y) / r.h };
    return { over, way: Object.keys(near).sort((a, b) => near[a] - near[b])[0] };
  }
  return null;
}

export function halfOf(r, way) {
  if (way === "left" || way === "right") return { ...r, x: way === "left" ? r.x : r.x + r.w / 2, w: r.w / 2 };
  return { ...r, y: way === "up" ? r.y : r.y + r.h / 2, h: r.h / 2 };
}

// windows that float over the panes. places is where herdr-app keeps the ones that were moved, in window pixels
export function floating(at, tab, places = {}) {
  const layers = layersOf(terminals()).filter((l) => l.window === tab && l.state !== "minimized").map((l) => {
    const f = frameOf(l.bounds, at.area);
    return { ...f.at, w: f.width, h: f.height };
  });
  return layers.concat((shared(FLOATS) ?? []).filter((f) => !f.minimized && f.overlay).map((f) => {
    const [x, y] = places[floatKey(f.terminal)] ?? [];
    return Number.isFinite(x) && Number.isFinite(y)
      ? { x: x / at.zoom, y: y / at.zoom, ...FLOAT }
      : { x: (at.whole.w - FLOAT.w) / 2, y: (at.whole.h - FLOAT.h) / 2, ...FLOAT };
  }));
}

// the tab a pane had before it was pulled into a split: { name, beside, ... }
export function wasTab(terminal) {
  try {
    return JSON.parse(terminals().find((x) => x.address === terminal).labels["dactyl.was_tab"]);
  } catch {
    return {};
  }
}

const homeOf = (tab) => spaces().find((s) => s.tabs.some((t) => t.id === tab));
export const away = (space) => Boolean(space?.machine || serverIdOf(space));
const zoomedIn = (tab) => panes().some((p) => p.tab === tab && p.zoomed);

// why a tab cannot go beside the panes of another one, or null
export function whyNotSplit(tab, beside) {
  const home = homeOf(tab);
  const there = homeOf(beside);
  if (!home || !there) return "That tab is closed";
  if (away(home) || away(there)) return "Splits like this work on this computer only";
  if (home.id !== there.id) return "A tab stays in its own session";
  if (zoomedIn(beside)) return "Unzoom the pane first";
  if (![tab, beside].every((id) => panes().some((p) => p.tab === id && p.terminal))) return "Only tabs with a terminal can share a split";
  return null;
}

// why a pane cannot have a tab of its own, or null
export function whyNotTab(pane) {
  const p = panes().find((x) => x.pane === pane);
  if (!p?.terminal) return "Focus a terminal pane first";
  if (away(homeOf(p.tab))) return "This works on this computer only";
  if (p.zoomed || zoomedIn(p.tab)) return "Unzoom the pane first";
  if (panes().filter((x) => x.tab === p.tab).length < 2) return "This pane already has its own tab";
  return null;
}

export const paneName = (p) => wasTab(p.terminal).name || paneLabel(p);

export const nameOf = (tab) => {
  const it = homeOf(tab)?.tabs.find((t) => t.id === tab);
  return it ? tabLabel(it, panes().find((p) => p.tab === tab)) : "";
};

function open(at, e, props) {
  openOverlay({
    mod: "dactyl-pull", kind: "window", frame: "none", at: { x: 0, y: 0 }, width: at.whole.w, height: at.whole.h,
    props: { ...props, at: e.position, back: focused()?.pane ?? null },
  });
}

// call it with each move of the pointer while a tab is held. true: the drag is the overlay's now, release and escape too
export function pullTab({ id }, e) {
  if (e.pressed_button !== "left") return false;
  const shown = spaces().find((s) => s.active)?.tabs.find((t) => t.active)?.id;
  if (!shown || shown === id || !homeOf(id)) return false;
  const at = room();
  if (!at || !inside(at.area, e.position.x / at.zoom, e.position.y / at.zoom)) return false;
  open(at, e, { tab: id, shown, title: nameOf(id), why: whyNotSplit(id, shown) });
  return true;
}

// a pane held by its header, from the place where it was pressed
export function pullPane(pane, from, e) {
  if (e.pressed_button !== "left" || Math.hypot(e.position.x - from.x, e.position.y - from.y) < SLOP) return false;
  const p = panes().find((x) => x.pane === pane);
  const at = p && panes().filter((x) => x.tab === p.tab).length > 1 && room();
  if (!at) return false;
  open(at, e, { pane, shown: p.tab, title: paneName(p), why: whyNotTab(pane) });
  return true;
}
