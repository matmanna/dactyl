// where the panes are drawn. a mod learns where it is only from the pointer, so each pane's header says it on a press and a drag
import { shared, setShared, panes, spaces, layout, layoutOptions, settings, checking } from "herdr";
import { areaOf } from "./dactyl-layers.js";

const HEADS = "dactyl.heads";
// a header that changes size during a drag says where it is with the next move
const DRAGGED = 500;
// a collected place is written by then, or the view that was to write it is gone
const LATE = 200;
let moved = 0;
let due = 0;
const waiting = new Map();

// what puts a pane somewhere else without a new size for its header
function arrangement() {
  const { sidebar, bar, bar_hidden, bar_revealed } = layoutOptions();
  return [sidebar, bar, bar_hidden, bar_revealed, ...shownPanes().map((p) => p.pane)].join();
}

function write() {
  due = 0;
  const heads = shared(HEADS) ?? {};
  const live = new Set(panes().map((p) => p.pane));
  const now = arrangement();
  const next = Object.fromEntries(Object.entries(heads).filter(([id]) => live.has(id)));
  for (const [pane, at] of waiting) {
    if (at && live.has(pane)) next[pane] = [...at, now];
    else delete next[pane];
  }
  const changed = [...waiting.keys()].some((id) => String(heads[id]) !== String(next[id]));
  waiting.clear();
  if (changed) setShared(HEADS, next);
}

// a write draws every mod again, so what all headers say at once is one write
function later(cx) {
  if (!cx) return write();
  if (Date.now() - due < LATE) return;
  due = Date.now();
  cx.timer.after(0, write);
}

export function headAt(pane, e, cx) {
  if ((e.pressed_button ?? e.button) !== "left" || !e.bounds || checking()) return;
  moved = Date.now();
  const { x, y, width, height } = e.bounds;
  waiting.set(pane, [x, y, width, height].map(Math.round));
  later(cx);
}

// a split, a sidebar or the window changed the pane without the pointer
export function headSized(pane, { width, height }, cx) {
  const was = waiting.has(pane) ? waiting.get(pane) : (shared(HEADS) ?? {})[pane];
  if (!was || Math.max(Math.abs(was[2] - width), Math.abs(was[3] - height)) <= 1 || Date.now() - moved < DRAGGED) return;
  waiting.set(pane, null);
  later(cx);
}

// [pane, [x, y, width, height]] for each shown pane, without the second while its header has not said it
export function saidPlaces(shown) {
  const heads = shared(HEADS) ?? {};
  const now = arrangement();
  return shown.map(({ pane }) => [pane, heads[pane]?.[4] === now ? heads[pane].slice(0, 4) : undefined]);
}

function tabBlock(node) {
  if (node?.content?.tab) return node;
  for (const c of node?.children ?? []) {
    const hit = !c.hidden && tabBlock(c);
    if (hit) return hit;
  }
  return null;
}

const zoomNow = () => Number(settings()?.zoom) || 1;
export const paneGap = () => (Number(tabBlock(layout())?.content.pane?.gap) || 0) * zoomNow();

// the place of all panes together, in window pixels
export function panesArea() {
  const size = globalThis.window?.viewport_size?.();
  const zoom = zoomNow();
  const drawn = size && areaOf(layout(), { x: 0, y: 0, w: size.width / zoom, h: size.height / zoom });
  return drawn ? Object.fromEntries(Object.entries(drawn).map(([k, v]) => [k, v * zoom])) : null;
}

export function shownPanes() {
  const tab = spaces().find((s) => s.active)?.tabs?.find((t) => t.active);
  return tab ? panes().filter((p) => p.tab === tab.id && (!tab.zoomed || p.zoomed)) : [];
}

// each pane below its header, in window pixels. a pane ends where the next header under it starts
export function boxesOf(heads, area, gap) {
  const bottom = area.y + area.h;
  return heads.map(([pane, [x, y, w, h]]) => {
    const under = heads.filter(([, [ox, oy, ow]]) => oy > y + h && ox < x + w && ox + ow > x).map(([, [, oy]]) => oy - gap);
    return { pane, x, y: y + h, w, h: Math.min(bottom, ...under) - y - h };
  }).filter((b) => b.h > 0);
}

// [x, y, width, height] of a shown pane's header, or null while nothing has said it. one that is not drawn has no height
export function headOf(pane) {
  const shown = shownPanes();
  if (!shown.some((p) => p.pane === pane)) return null;
  const options = layoutOptions();
  if (shown.length > 1 || options.pane_headers !== "split" || options.headers_revealed) return saidPlaces([{ pane }])[0][1] ?? null;
  const area = panesArea();
  return area && [area.x, area.y, area.w, 0];
}

// the pane with its terminal under a point, null on a header or the line between two panes, undefined while a pane's place is not known
export function paneAt({ x, y }) {
  const area = panesArea();
  const heads = shownPanes().map((p) => [p.pane, headOf(p.pane)]);
  if (heads.some(([, at]) => !at)) return undefined;
  const on = (b) => x >= b.x && y >= b.y && x < b.x + b.w && y < b.y + b.h;
  return (area && boxesOf(heads, area, paneGap()).find(on)?.pane) ?? null;
}
