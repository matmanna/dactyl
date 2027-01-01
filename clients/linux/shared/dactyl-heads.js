// where the panes are drawn. a mod learns where it is only from the pointer, so each pane's header says it on a press and a drag
import { shared, setShared, panes, spaces, layout, layoutOptions, settings, checking } from "herdr";
import { areaOf } from "./dactyl-layers.js";

const HEADS = "dactyl.heads";
// a header that changes size during a drag says where it is with the next move
const DRAGGED = 500;
let moved = 0;

export function headAt(pane, e) {
  if ((e.pressed_button ?? e.button) !== "left" || !e.bounds || checking()) return;
  moved = Date.now();
  const { x, y, width, height } = e.bounds;
  const heads = shared(HEADS) ?? {};
  const now = [x, y, width, height].map(Math.round);
  if (String(heads[pane]) === String(now)) return;
  const live = new Set(panes().map((p) => p.pane));
  setShared(HEADS, { ...Object.fromEntries(Object.entries(heads).filter(([id]) => live.has(id))), [pane]: now });
}

// a split, a sidebar or the window changed the pane without the pointer
export function headSized(pane, { width, height }) {
  const heads = shared(HEADS) ?? {};
  const { [pane]: was, ...rest } = heads;
  if (!was || Math.max(Math.abs(was[2] - width), Math.abs(was[3] - height)) <= 1 || Date.now() - moved < DRAGGED) return;
  setShared(HEADS, rest);
}

export const saidAt = (pane) => (shared(HEADS) ?? {})[pane];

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
  if (shown.length > 1 || options.pane_headers !== "split" || options.headers_revealed) return saidAt(pane) ?? null;
  const area = panesArea();
  return area && [area.x, area.y, area.w, 0];
}

// the pane with its terminal under a point, null on a header or the line between two panes
export function paneAt({ x, y }) {
  const area = panesArea();
  const heads = shownPanes().map((p) => [p.pane, headOf(p.pane)]).filter(([, at]) => at);
  const on = (b) => x >= b.x && y >= b.y && x < b.x + b.w && y < b.y + b.h;
  return (area && boxesOf(heads, area, paneGap()).find(on)?.pane) ?? null;
}
