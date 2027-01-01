// files dragged from another program over a pane of another machine. the app refuses folders and large files there,
// so for as long as the drag lasts a cover over the pane takes the drop
import { openOverlay, closeOverlay, shared, setShared, layout, settings, spaces, panes, terminals, checking } from "herdr";
import { areaOf, layersOf } from "./dactyl-layers.js";
import { FLOATS } from "./dactyl-float.js";
import { headersHidden } from "./dactyl-reveal.js";
import { popupIsOpen } from "./dactyl-popup.js";
import { remotePane } from "./dactyl-transfers.js";

const HEADS = "dactyl.heads";
// every pane header has said where it is by then
const WAIT = 80;

// a mod learns where it is drawn only from the pointer
export function headAt(pane, e) {
  if (e.pressed_button !== "left" || checking()) return;
  const { x, y, width, height } = e.bounds;
  const heads = shared(HEADS) ?? {};
  const now = [x, y, width, height].map(Math.round);
  if (String(heads[pane]) === String(now)) return;
  const live = new Set(panes().map((p) => p.pane));
  setShared(HEADS, { ...Object.fromEntries(Object.entries(heads).filter(([id]) => live.has(id))), [pane]: now });
}

function tabBlock(node) {
  if (node?.content?.tab) return node;
  for (const c of node?.children ?? []) {
    const hit = !c.hidden && tabBlock(c);
    if (hit) return hit;
  }
  return null;
}

// each pane below its header, in window pixels. a pane ends where the next header under it starts
export function boxesOf(heads, area, gap) {
  const bottom = area.y + area.h;
  return heads.map(([pane, [x, y, w, h]]) => {
    const under = heads.filter(([, [ox, oy, ow]]) => oy > y + h && ox < x + w && ox + ow > x).map(([, [, oy]]) => oy - gap);
    return { pane, x, y: y + h, w, h: Math.min(bottom, ...under) - y - h };
  }).filter((b) => b.h > 0);
}

export function boxAt(point) {
  const tab = spaces().find((s) => s.active)?.tabs?.find((t) => t.active);
  const size = globalThis.window?.viewport_size?.();
  if (!tab || !size || popupIsOpen()) return null;
  if ((shared(FLOATS) ?? []).some((f) => !f.minimized) || layersOf(terminals()).some((l) => l.window === tab.id && l.state !== "minimized")) return null;
  const zoom = Number(settings()?.zoom) || 1;
  const drawn = areaOf(layout(), { x: 0, y: 0, w: size.width / zoom, h: size.height / zoom });
  if (!drawn) return null;
  const area = Object.fromEntries(Object.entries(drawn).map(([k, v]) => [k, v * zoom]));
  const shown = panes().filter((p) => p.tab === tab.id && (!tab.zoomed || p.zoomed));
  let boxes;
  if (headersHidden()) boxes = shown.length === 1 ? [{ pane: shown[0].pane, ...area }] : [];
  else {
    const heads = shown.map((p) => [p.pane, (shared(HEADS) ?? {})[p.pane]]);
    boxes = heads.every(([, at]) => at) ? boxesOf(heads, area, (Number(tabBlock(layout())?.content.pane?.gap) || 0) * zoom) : [];
  }
  return boxes.find((b) => point.x >= b.x && point.y >= b.y && point.x < b.x + b.w && point.y < b.y + b.h) ?? null;
}

export class Drops {
  constructor() {
    this.at = null;
    this.ready = false;
    this.pane = null;
    this.overlay = null;
    this.turn = 0;
  }

  // every move in the window. ours: the drag began in it
  move(e, ours, cx) {
    if (e.pressed_button !== "left" || ours) return this.end();
    const first = !this.at;
    this.at = e.position;
    if (this.ready) return this.follow();
    if (!first) return;
    const turn = this.turn;
    cx.timer.after(WAIT, () => {
      if (turn !== this.turn) return;
      this.ready = true;
      this.follow();
    });
  }

  follow() {
    const box = boxAt(this.at);
    const pane = box ? remotePane(box.pane) : null;
    if ((pane?.pane ?? null) === this.pane) return;
    if (this.overlay) closeOverlay(this.overlay);
    this.pane = pane?.pane ?? null;
    const zoom = Number(settings()?.zoom) || 1;
    this.overlay = pane ? openOverlay({ mod: "dactyl-drop", kind: "window", frame: "none", at: { x: Math.round(box.x), y: Math.round(box.y) },
      width: Math.round(box.w / zoom), height: Math.round(box.h / zoom), props: { target: pane } }) : null;
  }

  end() {
    if (!this.at) return;
    if (this.overlay) closeOverlay(this.overlay);
    this.at = this.pane = this.overlay = null;
    this.ready = false;
    this.turn++;
  }
}
