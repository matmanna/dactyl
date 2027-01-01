// floating layers plugins open with session.new_layer. compat/rex-lua/rexlayers.py writes them on their terminals' labels
import { openOverlay, closeOverlay, terminals, spaces, focused, layout, shared, setShared, run, checking, settings } from "herdr";
import { drawnSpaces, drawnTerminals } from "./dactyl-once.js";

export const CLOSED = "dactyl.layers.closed";
const LABEL = "rex.layer";
const BAR = 28;
// a request for the keyboard older than this is from before the window was here
const FRESH = 15000;
const SETTLE = 150;

export function layerOf(t) {
  if (t?.state !== "live" || t.labels?.["herdr.space"] || !t.labels?.[LABEL]) return null;
  try {
    const l = JSON.parse(t.labels[LABEL]);
    const ok = typeof l?.id === "string" && typeof l.window === "string" && Array.isArray(l.bounds) && l.bounds.length === 4 && l.bounds.every(Number.isFinite);
    return ok ? l : null;
  } catch {
    return null;
  }
}

// every layer with its terminals, the one at the back first
export function layersOf(list) {
  const found = new Map();
  for (const t of list) {
    const l = layerOf(t);
    if (!l) continue;
    if (!found.has(l.id)) found.set(l.id, { ...l, session: t.labels["rex.detached"] ?? null, terminals: [] });
    found.get(l.id).terminals.push(t.address);
  }
  return [...found.values()].sort((a, b) => (a.order ?? 0) - (b.order ?? 0) || (a.id < b.id ? -1 : 1));
}

// a tab's layers in the shape of the window's own floating panes, each under the terminal that has the keyboard
export const asFloats = (list, tab, focus) => layersOf(list).filter((l) => l.window === tab)
  .map((l) => ({ terminal: l.terminals.includes(focus) ? focus : l.terminals[0], minimized: l.state === "minimized", layer: l }));

const sides = (p) => (Array.isArray(p) ? [p[0] ?? 0, p[1] ?? p[0] ?? 0] : [p ?? 0, p ?? 0]);

// where the layout draws the tab's panes, or the block that hit picks, in window pixels
export function areaOf(node, rect, hit = (block) => block.content?.tab) {
  if (!node || node.hidden) return null;
  if (hit(node)) return rect;
  const [padY, padX] = sides(node.padding);
  const inner = { x: rect.x + padX, y: rect.y + padY, w: rect.w - 2 * padX, h: rect.h - 2 * padY };
  const kids = (node.children ?? []).filter((c) => !c.hidden);
  if (node.type === "stack") return kids.map((c) => areaOf(c, inner, hit)).find(Boolean) ?? null;
  const along = node.type === "column" ? "h" : "w";
  const start = node.type === "column" ? "y" : "x";
  const between = (node.gap ?? 0) + (node.divider?.width ?? 0);
  const left = inner[along] - between * Math.max(0, kids.length - 1) - kids.reduce((n, c) => n + (c.size?.px ?? 0), 0);
  const weight = kids.reduce((n, c) => n + (c.size?.px === undefined ? c.size?.weight ?? 1 : 0), 0) || 1;
  let at = inner[start];
  for (const c of kids) {
    const size = c.size?.px ?? (left * (c.size?.weight ?? 1)) / weight;
    const found = areaOf(c, { ...inner, [start]: at, [along]: size }, hit);
    if (found) return found;
    at += size + between;
  }
  return null;
}

// area is in px before zoom, as the layout's sizes and an overlay's own are. an overlay's place is in window px
export function frameOf(bounds, area, zoom = 1) {
  const [x, y, w, h] = bounds;
  return {
    at: { x: Math.round((area.x + x * area.w) * zoom), y: Math.round((area.y + y * area.h) * zoom) },
    width: Math.max(120, Math.round(w * area.w)), height: Math.max(80, Math.round(h * area.h)),
  };
}

function panesOf(node) {
  if (node.content?.terminal) return { type: "block", size: node.size, content: { terminal: node.content.terminal } };
  return { type: node.type, size: node.size, divider: { width: 1, color: "border" }, children: (node.children ?? []).map(panesOf) };
}

const holds = (node, live) => (node.content?.terminal ? live.has(node.content.terminal) : (node.children ?? []).some((c) => holds(c, live)));
const prune = (node, live) => (node.children ? { ...node, children: node.children.filter((c) => holds(c, live)).map((c) => prune(c, live)) } : node);

export function layoutOf(layer) {
  const live = new Set(layer.terminals);
  const kept = layer.root && holds(layer.root, live) ? prune(layer.root, live) : { content: { terminal: layer.terminals[0] } };
  return { type: "column", children: [
    { type: "block", size: { px: BAR }, content: { mod: "dactyl-layer", props: { layer: layer.id } } },
    { ...panesOf(kept), size: undefined },
  ] };
}

// what to close and what to open for the layers a tab shows. open: id -> { overlay, sig, focus }
export function plan(layers, tab, open, area, now, zoom = 1) {
  const wanted = layers.filter((l) => l.window === tab && l.state !== "minimized");
  const close = [];
  const start = [];
  for (const [id, o] of open) if (!wanted.some((l) => l.id === id)) close.push([id, o.overlay]);
  let above = false;
  for (const l of wanted) {
    const frame = frameOf(l.bounds, area, zoom);
    const sig = JSON.stringify([frame, l.terminals, l.root ?? null, l.order ?? 0]);
    const was = open.get(l.id);
    const asks = (l.focus ?? 0) > (was?.focus ?? 0) && now - l.focus < FRESH;
    // one drawn again goes on top, so those above it are drawn again too
    if (was && was.sig === sig && !asks && !above) continue;
    if (was) close.push([l.id, was.overlay]);
    above = true;
    start.push({ layer: l, frame, sig, keyboard: asks || Boolean(was?.keyboard) });
  }
  return { close, start };
}

export class Layers {
  constructor() {
    this.open = new Map();
    this.seen = new Set();
    this.handled = null;
    this.waiting = false;
  }

  observe(cx) {
    if (checking()) return;
    const layers = layersOf(drawnTerminals());
    const tab = focused()?.tab;
    const closed = shared(CLOSED);
    if (!layers.length && !this.open.size) return;
    const tabs = new Set(drawnSpaces().flatMap((s) => (s.tabs ?? []).map((x) => x.id)));
    // a layer goes with its tab, once this window has seen the tab
    for (const l of layers) {
      if (tabs.has(l.window)) this.seen.add(l.window);
      else if (this.seen.has(l.window) && tabs.size) for (const terminal of l.terminals) run("terminal.kill", { terminal });
    }
    if (closed && closed !== this.handled) {
      this.handled = closed;
      for (const [id, o] of this.open) if (o.overlay === closed) this.open.set(id, { ...o, overlay: null, sig: null, keyboard: false });
    }
    const size = globalThis.window?.viewport_size?.();
    const zoom = Number(settings()?.zoom) || 1;
    const area = size && areaOf(layout(), { x: 0, y: 0, w: size.width / zoom, h: size.height / zoom });
    if (!area) return;
    const { close, start } = plan(layers, tab, this.open, area, Date.now(), zoom);
    if ((!close.length && !start.length) || this.waiting) return;
    this.waiting = true;
    // a program that ended closes its overlay before its terminal leaves the list
    cx.timer.after(this.open.size && start.some((s) => this.open.get(s.layer.id)?.sig === null) ? SETTLE : 0, (cx) => {
      this.waiting = false;
      this.apply(area, zoom);
      cx.notify();
    });
  }

  apply(area, zoom) {
    const { close, start } = plan(layersOf(terminals()), focused()?.tab, this.open, area, Date.now(), zoom);
    for (const [id, overlay] of close) {
      this.open.delete(id);
      if (overlay) closeOverlay(overlay);
    }
    for (const { layer, frame, sig, keyboard } of start) {
      // only a popup takes the keyboard for its terminal. a press beside it closes it, and it is drawn again as a window
      const overlay = openOverlay({ kind: keyboard ? "popup" : "window", ...frame, layout: layoutOf(layer) });
      this.open.set(layer.id, { overlay, sig, focus: layer.focus ?? 0, keyboard });
    }
  }
}

export const layerOverlayClosed = (overlay) => { if (overlay) setShared(CLOSED, overlay); };
