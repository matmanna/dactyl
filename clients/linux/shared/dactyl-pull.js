// a tab pulled from its list over the panes, and a pane pulled back to the tabs
import { spaces, panes, machines, focused, layout, settings, openOverlay, shared, setShared, terminals, theme } from "herdr";
import { areaOf, frameOf, layersOf } from "./dactyl-layers.js";
import { FLOATS, floatKey } from "./dactyl-float.js";
import { serverIdOf, serverOf } from "./dactyl-rexhost.js";
import { tabLabel } from "./dactyl-icons.js";
import { paneLabel } from "./dactyl-bar.js";
import { SLOP, gapAt } from "./dactyl-tabdrag.js";
import { barHidden, headersHidden } from "./dactyl-reveal.js";
import { reduced } from "./dactyl-motion.js";
import { seeThrough } from "./dactyl-look.js";
import { pictureOf, seenIn } from "./dactyl-picture.js";

const BAR = "dactyl-topbar";
const LISTS = ["dactyl-studio-sidebar", BAR];
// the window's own grip, measured: half its width, its height, and how far down a header it is. without headers it is at the edge
const GRIP = { w: 14, h: 18, down: 7 };
// a press that moves this far is on its way to be a drag
const STIR = 3;
const FLOAT = { w: 680, h: 440 };

export const inside = (r, x, y) => Boolean(r) && x >= r.x && y >= r.y && x < r.x + r.w && y < r.y + r.h;

const sized = (node, mod, px) => (node?.content?.mod === mod ? { ...node, size: { px } } : node?.children ? { ...node, children: node.children.map((c) => sized(c, mod, px)) } : node);

// the pointer is told in window pixels, and everything here is in px before zoom, as layouts and overlays are
export function room() {
  const size = globalThis.window?.viewport_size?.();
  if (!size) return null;
  const zoom = Number(settings()?.zoom) || 1;
  const whole = { x: 0, y: 0, w: size.width / zoom, h: size.height / zoom };
  // layout() does not have what an option changes
  const hidden = barHidden();
  const tree = hidden ? sized(layout(), BAR, 8) : layout();
  const area = areaOf(tree, whole);
  return area && { zoom, whole, area, side: areaOf(tree, whole, (n) => n.content?.mod === LISTS[0]), lists: LISTS.filter((mod) => mod !== BAR || !hidden).map((mod) => areaOf(tree, whole, (n) => n.content?.mod === mod)).filter(Boolean) };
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

const leavesOf = (node) => (node.split ? [...leavesOf(node.split.before), ...leavesOf(node.split.after)] : [node]);
const alongOf = (node, way) => (node.split?.direction === way ? [...alongOf(node.split.before, way), ...alongOf(node.split.after, way)] : [node]);

// the boxes once a pane has left. its room goes to the pane it was put beside or the one before it, as rexlayout.part() gives it
export function closedUp(tree, area, gone, beside) {
  const all = boxesOf(tree, area);
  const walk = (node) => {
    if (!node.split) return null;
    const kids = alongOf(node, node.split.direction);
    const at = kids.findIndex((k) => k.block_id === `block:${gone}`);
    if (at < 0) return kids.reduce((found, k) => found ?? walk(k), null);
    const near = [kids[at - 1], kids[at + 1]].filter(Boolean);
    return [near.find((k) => leavesOf(k).some((l) => l.block_id === `block:${beside}`)) ?? near[0], kids[at]];
  };
  const [heir, left] = walk(tree) ?? [];
  if (!heir) return all;
  const [a, b] = [heir, left].map((n) => boxesOf({ rect: n.rect, block_id: "it" }, area).it);
  const x = Math.min(a.x, b.x), y = Math.min(a.y, b.y);
  const w = Math.max(a.x + a.w, b.x + b.w) - x, h = Math.max(a.y + a.h, b.y + b.h) - y;
  for (const id of leavesOf(heir).map((l) => l.block_id.slice(6))) {
    const r = all[id];
    all[id] = { x: x + ((r.x - a.x) / a.w) * w, y: y + ((r.y - a.y) / a.h) * h, w: (r.w / a.w) * w, h: (r.h / a.h) * h };
  }
  delete all[gone];
  return all;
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
    const { address, labels } = terminals().find((x) => x.address === terminal);
    const was = JSON.parse(labels["dactyl.was_tab"]);
    // another machine writes its own addresses
    const on = address.slice(0, address.lastIndexOf("/") + 1);
    return on && was.beside ? { ...was, beside: on + was.beside } : was;
  } catch {
    return {};
  }
}

export const homeOf = (tab) => spaces().find((s) => s.tabs.some((t) => t.id === tab));

// what runs a session's programs: "" here, a machine's name, or rex: and a server's id
export const serverOn = (space) => (serverIdOf(space) ? `rex:${serverIdOf(space)}` : space?.machine || "");

const LACKS = { session: "This Rex server cannot move tabs between sessions", split: "This Rex server cannot move panes" };

// why nothing in a session can be moved now, or null. need is "split" or "session"
export function whyNotServer(space, need) {
  const rex = serverOf(space);
  if (rex && rex.state !== "connected") return `${rex.name} is not connected`;
  if (rex) return rex.moves && !rex.moves.includes(need) ? LACKS[need] : null;
  return space?.machine && machines().some((m) => m.name === space.machine && m.layout === "unavailable") ? `${space.machine} is not connected` : null;
}

const zoomedIn = (tab) => panes().some((p) => p.tab === tab && p.zoomed);

// why a tab cannot go beside the panes of another one, or null
export function whyNotSplit(tab, beside) {
  const home = homeOf(tab);
  const there = homeOf(beside);
  if (!home || !there) return "That tab is closed";
  if (home.id !== there.id) return "A tab stays in its own session";
  const why = whyNotServer(home, "split");
  if (why) return why;
  if (zoomedIn(beside)) return "Unzoom the pane first";
  if (![tab, beside].every((id) => panes().some((p) => p.tab === id && p.terminal))) return "Only tabs with a terminal can share a split";
  return null;
}

// the tab a pulled pane would stand after, or null for the first place
export function placeBack(pane) {
  const p = panes().find((x) => x.pane === pane);
  const tabs = homeOf(p?.tab)?.tabs ?? [];
  const was = wasTab(p?.terminal).index;
  const before = Number.isInteger(was) ? was : tabs.findIndex((t) => t.id === p?.tab) + 1;
  // the lists do not show the place of a tab put away
  return tabs.slice(0, before).filter((t) => !t.settled).at(-1)?.id ?? null;
}

// while a pane is over the lists of tabs they show its place: { space, name, icon, after, back }. they move it with the pointer
const HELD = "dactyl.pull";
export const heldPane = () => shared(HELD) ?? null;
export function holdPane(next) {
  if (JSON.stringify(heldPane()) !== JSON.stringify(next)) setShared(HELD, next);
}

// both lists can be open, and each answers for its own part of the window
function aimed(by, tabs, gap, e) {
  const held = heldPane();
  if (!held) return;
  if (e.pressed_button !== "left") holdPane(null);
  else if (gap !== null) holdPane({ ...held, by, after: gap ? tabs[gap - 1] : null });
  else if (held.by === by) holdPane({ ...held, by: null, after: held.back });
}

// tabs: the ids in the list without the pane's own place. row: the height of one in window pixels
export function aimRows(tabs, row, e) {
  const { x, y } = e.local_position;
  aimed("rows", tabs, x >= 0 && x < e.bounds.width && y >= 0 && y < row * (tabs.length + 1) ? Math.floor(y / row) : null, e);
}

export function aimBar(tabs, widths, offset, e) {
  const { x, y } = e.local_position;
  aimed("bar", tabs, x >= 0 && x < e.bounds.width && y >= 0 && y < e.bounds.height ? gapAt(widths, x + offset) : null, e);
}

// why a pane cannot have a tab of its own, or null
export function whyNotTab(pane) {
  const p = panes().find((x) => x.pane === pane);
  if (!p?.terminal) return "Only a terminal can have a tab of its own";
  const why = whyNotServer(homeOf(p.tab), "split");
  if (why) return why;
  if (p.zoomed || zoomedIn(p.tab)) return "Unzoom the pane first";
  if (panes().filter((x) => x.tab === p.tab).length < 2) return "This pane already has its own tab";
  return null;
}

export const paneName = (p) => wasTab(p.terminal).name || paneLabel(p);

export const nameOf = (tab) => {
  const it = homeOf(tab)?.tabs.find((t) => t.id === tab);
  return it ? tabLabel(it, panes().find((p) => p.tab === tab)) : "";
};

// pictures of the panes slide, but not where the real ones would show through them
export const still = () => reduced() || seeThrough(theme());

// reading the terminals takes a tenth of a second, so it starts while the pointer is still on its way
let ahead = null;
const AGAIN = 1500;

function readAhead(key, shown, tab) {
  const now = Date.now();
  if (still() || (ahead?.key === key && now - ahead.used < AGAIN)) return;
  const it = ahead = { key, used: now, picture: null };
  pictureOf(shown, tab).then((picture) => { it.picture = picture; }, () => {});
}

function open(at, e, key, props) {
  const ready = ahead?.key === key ? ahead.picture : null;
  ahead = null;
  openOverlay({
    mod: "dactyl-pull", kind: "window", frame: "none", at: { x: 0, y: 0 }, width: at.whole.w, height: at.whole.h,
    props: { ...props, at: e.position, back: focused()?.pane ?? null, picture: ready?.seen === seenIn(props.shown) ? ready : null },
  });
}

const far = (from, { x, y }) => Math.hypot(x - from.x, y - from.y);

// reading starts a program for each pane, so a click must not
function stirred(pane, from, e) {
  if (from.read || far(from, e.position) < STIR) return;
  from.read = true;
  const p = panes().find((x) => x.pane === pane);
  if (p && !whyNotTab(pane)) readAhead(pane, p.tab);
}

// a click that shakes a little is no drag
let first = null;
function moved(id, { x, y }) {
  const now = Date.now();
  if (first?.id !== id || now - first.last > AGAIN) first = { id, x, y };
  first.last = now;
  if (ahead?.key === id) ahead.used = now;
  return far(first, { x, y }) >= SLOP;
}

// call it with each move of the pointer while a tab is held. true: the drag is the overlay's now, release and escape too
export function pullTab({ id }, e) {
  if (e.pressed_button !== "left") return false;
  const shown = spaces().find((s) => s.active)?.tabs.find((t) => t.active)?.id;
  if (!shown || shown === id || !homeOf(id)) return false;
  const why = whyNotSplit(id, shown);
  if (!why && moved(id, e.position)) readAhead(id, shown, id);
  const at = room();
  if (!at || !inside(at.area, e.position.x / at.zoom, e.position.y / at.zoom)) return false;
  open(at, e, id, { tab: id, shown, title: nameOf(id), why });
  return true;
}

// whether a press was on the window's grip, in the middle of a pane's header or upper edge. box is the header's
export function onGrip(pane, box, { x, y }) {
  const zoom = Number(settings()?.zoom) || 1;
  const dx = box ? (x - box.x - box.width / 2) / zoom : NaN;
  const dy = box ? (y - box.y) / zoom - (headersHidden() ? 0 : GRIP.down) : NaN;
  return dx >= -GRIP.w && dx < GRIP.w && dy >= 0 && dy < GRIP.h && panes().some((p) => p.pane === pane && p.movable);
}

const ESCAPED = "dactyl.pull.escaped";
export const escaped = () => setShared(ESCAPED, Date.now());

// a pane held by the grip, from { x, y, since }. the window moves it among the panes, and over the tabs it is ours.
// true while it is there, and pulled is what the last call gave
export function pullGrip(pane, from, pulled, e) {
  if (e.pressed_button === "left") stirred(pane, from, e);
  const at = e.pressed_button === "left" ? room() : null;
  const p = at && panes().find((x) => x.pane === pane);
  if (!p || !at.lists.some((r) => inside(r, e.position.x / at.zoom, e.position.y / at.zoom))) return false;
  if (!pulled && panes().filter((x) => x.tab === p.tab).length > 1 && !(shared(ESCAPED) > from.since)) open(at, e, pane, { pane, grip: true, shown: p.tab, title: paneName(p), why: whyNotTab(pane) });
  return true;
}

// a pane held by its header, from the place where it was pressed. one that is alone in its tab only has other sessions to go to
export function pullPane(pane, from, e) {
  if (e.pressed_button !== "left") return false;
  stirred(pane, from, e);
  if (far(from, e.position) < SLOP) return false;
  const p = panes().find((x) => x.pane === pane);
  const at = p?.terminal && room();
  if (!at || (panes().filter((x) => x.tab === p.tab).length < 2 && !inside(at.side, e.position.x / at.zoom, e.position.y / at.zoom))) return false;
  open(at, e, pane, { pane, shown: p.tab, title: paneName(p), why: whyNotTab(pane) });
  return true;
}
