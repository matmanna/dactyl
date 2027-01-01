// tab, row and icon motion, and the reduce motion choice
import { div } from "gpui-kit";
import { layoutOptions, shared, setShared, exec, checking, layout, run } from "herdr";
import { onWindows } from "./dactyl-host.js";
import { letSizes } from "./dactyl-command.js";
import { hidden, behind, repeat } from "./dactyl-repeat.js";

export { hidden };

export const MS = 160;
const SET = 20;
const DONE = MS + 40;
const BORN = 1500;
const HOPS = 3;
const HOP = 3;

export const reducedBy = (option, system) => option === "on" || (option !== "off" && system === true);
export const reduced = () => reducedBy(layoutOptions().reduce_motion, shared("dactyl.motion.system"));
// the app draws the mods again when the window gains or loses focus
export const resting = () => reduced() || behind();

// loop() and spin() redraw the window about 30 times a second. frames() redraws once a step, and all users of one STEP share the redraw
export const STEP = 180;
export const STEPS = 6;

// a box size px square in the steps where on(step) is true and nothing wide in the others: frames() swaps text, a space or none
export const during = (size, on) => div().h(size).max_w(size).overflow_hidden()
  .frames(Array.from({ length: STEPS }, (_, i) => (on(i) ? "\u2003" : "")), STEP);

// the same for a slow swing: a step of two STEPs falls on the redraws the others ask for
export const SLOW_STEP = STEP * 2;
export const SLOW_STEPS = 8;
export const duringSlow = (width, height, on) => div().h(height).max_w(width).overflow_hidden().whitespace_nowrap()
  .frames(Array.from({ length: SLOW_STEPS }, (_, i) => (on(i) ? "\u2003".repeat(Math.ceil(width / 8)) : "")), SLOW_STEP);

// the portal answers "(<uint32 1>,)"; gsettings answers "false" when the desktop has animations off
export function systemReduced(portal, gnome) {
  const said = /uint32 (\d+)/.exec(portal ?? "")?.[1];
  if (said !== undefined) return said === "1";
  return String(gnome ?? "").trim() === "false";
}

// "Animation effects" in windows' settings is the bit 0x02 of the fifth byte
export function windowsReduced(said) {
  const mask = /REG_BINARY\s+([0-9A-F]{10,})/i.exec(said ?? "")?.[1];
  return Boolean(mask) && (parseInt(mask.slice(8, 10), 16) & 2) === 0;
}

const PORTAL = ["call", "--session", "--timeout", "2", "--dest", "org.freedesktop.portal.Desktop", "--object-path", "/org/freedesktop/portal/desktop",
  "--method", "org.freedesktop.portal.Settings.ReadOne", "org.freedesktop.appearance", "reduced-motion"];

export function watchSystemMotion(cx) {
  if (checking()) return;
  const out = async (cmd, args) => { try { const r = await exec(cmd, args, { timeout: 5000 }); return r.code === 0 ? r.stdout : ""; } catch { return ""; } };
  repeat(cx, 15000, async () => {
    const option = layoutOptions().reduce_motion;
    if (option === "on" || option === "off") return;
    const portal = onWindows() ? "" : await out("gdbus", PORTAL);
    const next = onWindows() ? windowsReduced(await out("reg", ["query", "HKCU\\Control Panel\\Desktop", "/v", "UserPreferencesMask"])) : systemReduced(portal, portal ? "" : await out("gsettings", ["get", "org.gnome.desktop.interface", "enable-animations"]));
    if (next !== (shared("dactyl.motion.system") ?? false)) setShared("dactyl.motion.system", next);
  }, behind);
}

// the ids of a row or column of items, with the ones coming, going or moving.
// phases: enter (no size yet) grow, exit (still full size) shrink, shift (still in the old place) slide, live
export class Slots {
  constructor() {
    this.born = Date.now();
    this.scope = undefined;
    this.list = [];
    this.sizes = new Map();
  }

  // items: [{ id, data, size }]; size is left out when it has to be measured
  update(scope, items, cx, still = false) {
    const now = Date.now();
    const snap = still || scope !== this.scope || now - this.born < BORN;
    this.scope = scope;
    for (const it of items) if (it.size) this.sizes.set(it.id, it.size);
    if (snap) {
      this.list = items.map((it) => ({ id: it.id, data: it.data, phase: "live" }));
      return this.list;
    }
    const old = new Map(this.list.map((e) => [e.id, e]));
    const ids = new Set(items.map((it) => it.id));
    const stayed = this.list.filter((e) => ids.has(e.id) && !gone(e));
    const sameSet = stayed.length === items.length && !this.list.some(gone);
    const from = sameSet ? this.offsets(stayed) : null;
    const next = items.map((it) => {
      const e = old.get(it.id);
      if (!e || gone(e)) return this.start({ id: it.id, data: it.data }, "enter", cx);
      e.data = it.data;
      return e;
    });
    if (from) {
      const to = this.offsets(next);
      for (const e of next) {
        const by = from.get(e.id) - to.get(e.id);
        if (by && e.phase === "live") { e.by = by; this.start(e, "shift", cx); }
      }
    }
    // the ones that left stay where they were until they have closed up
    this.list.forEach((e, i) => {
      if (ids.has(e.id)) return;
      if (!gone(e)) {
        if (!this.sizes.get(e.id)) return;
        this.start(e, "exit", cx);
      }
      const after = this.list.slice(0, i).reverse().find((p) => next.some((n) => n.id === p.id));
      next.splice(after ? next.findIndex((n) => n.id === after.id) + 1 : 0, 0, e);
    });
    this.list = next;
    return next;
  }

  offsets(list) {
    const out = new Map();
    let at = 0;
    for (const e of list) {
      out.set(e.id, at);
      at += this.sizes.get(e.id) ?? 0;
    }
    return out;
  }

  start(entry, phase, cx) {
    entry.phase = phase;
    const run = (entry.run = (entry.run ?? 0) + 1);
    const still = () => entry.run === run;
    // an item whose size is not known yet waits for measured()
    const second = { enter: this.sizes.has(entry.id) ? "grow" : null, exit: "shrink", shift: "slide" }[phase];
    if (second) cx.timer.after(SET, (cx2) => { if (still()) { entry.phase = second; cx2.notify(); } });
    cx.timer.after(phase === "enter" ? DONE * 2 : DONE + SET, (cx2) => {
      if (!still()) return;
      if (gone(entry)) {
        this.list = this.list.filter((e) => e !== entry);
        // it may have come back as a new entry meanwhile
        if (!this.list.some((e) => e.id === entry.id)) this.sizes.delete(entry.id);
      } else entry.phase = "live";
      cx2.notify();
    });
    return entry;
  }

  measured(id, size, cx) {
    const entry = this.list.find((e) => e.id === id);
    if (!entry || gone(entry) || !size || this.sizes.get(id) === size) return;
    this.sizes.set(id, size);
    if (entry.phase === "enter") entry.phase = "grow";
    cx.notify();
  }
}

export const gone = (entry) => entry.phase === "exit" || entry.phase === "shrink";

// styles the wrapper of one slot; axis is "w" or "h"
export function slot(el, slots, entry, axis) {
  const phase = entry.phase;
  if (phase === "live") return el;
  const prop = axis === "w" ? "width" : "height";
  const side = axis === "w" ? "left" : "top";
  if (phase === "shift" || phase === "slide") {
    return el.relative()[side](phase === "shift" ? entry.by : 0).transition(side, { duration: phase === "shift" ? 1 : MS, easing: "ease-out" });
  }
  const closed = phase === "enter" || phase === "shrink";
  const duration = phase === "enter" || phase === "exit" ? 1 : MS;
  return el.overflow_hidden()[axis](closed ? 0 : slots.sizes.get(entry.id))
    .transition(prop, { duration, easing: "ease-out" })
    .opacity(closed ? 0 : 1).transition("opacity", { duration, easing: "ease-out" });
}

const CALLS = { blocked: true, failed: true, done: true };

// a few short hops when something starts to need you, then the icon rests
export class Hops {
  constructor() {
    this.born = Date.now();
    this.was = new Map();
    this.up = new Set();
  }

  see(id, state, cx, still = false) {
    const known = this.was.has(id);
    const before = this.was.get(id);
    this.was.set(id, state);
    if (!known || before === state || still || !CALLS[state] || Date.now() - this.born < BORN) return;
    for (let i = 0; i < HOPS; i++) {
      cx.timer.after(i * 2 * MS + 1, (cx2) => { this.up.add(id); cx2.notify(); });
      cx.timer.after(i * 2 * MS + MS, (cx2) => { this.up.delete(id); cx2.notify(); });
    }
  }

  // the icon at its resting top, lifted while it hops
  place(el, id, top, still = false) {
    const at = el.top(top - (!still && this.up.has(id) ? HOP : 0));
    return still ? at : at.transition("top", { duration: MS, easing: "ease-out" });
  }
}

// a fold clips only while closed or closing, so icons near the edge are whole the rest of the time
export class Folds {
  constructor() {
    this.was = new Map();
    this.until = new Map();
  }

  clips(id, folded, cx) {
    if (this.was.has(id) && this.was.get(id) !== folded) {
      this.until.set(id, Date.now() + DONE);
      cx.timer.after(DONE + SET, (cx2) => cx2.notify());
    }
    this.was.set(id, folded);
    return folded || Date.now() < (this.until.get(id) ?? 0);
  }

  // folded, and done closing
  shut(id) {
    return this.was.get(id) === true && Date.now() >= (this.until.get(id) ?? 0);
  }
}

// elements cannot be scaled, so an overlay rises a few px as it fades in
export const CARD = { by: 6, ms: 150 };
export const MENU = { by: 3, ms: 120 };

export class Appear {
  constructor(cx, kind = CARD) {
    this.kind = kind;
    this.away = !reduced() && !hidden();
    if (this.away) cx.timer.after(SET, (cx2) => { this.away = false; cx2.notify(); });
  }

  on(el) {
    if (reduced()) return el;
    const to = { duration: this.kind.ms, easing: "ease-out" };
    return el.relative().top(this.away ? this.kind.by : 0).transition("top", to)
      .opacity(this.away ? 0 : 1).transition("opacity", to);
  }
}

// a slide keeps the terminal as wide as without the sidebar: programs are resized once, and it never ends short of the window's edge
export const SIDE = "dactyl.sidebar.sheet";
export const SIDE_MS = 220;
const SIDE_FADE = 100;
const SIDE_FRAME = 8;
const SIDE_LEAST = 44;
// the weight that each layout's sheet had before a slide gave it a width, until it is seen to have it back
export const LOOSE = "dactyl.sidebar.loose";
// layout() shows what a command did a moment after it
const BEHIND = 100;
// a record older than this was left by a reload that lost the timer
const STALE = 1000;

function find(node, id) {
  if (node?.id === id) return node;
  for (const c of node?.children ?? []) {
    const found = find(c, id);
    if (found) return found;
  }
  return null;
}

const widthOf = (node) => node.size?.px ?? 272;
const settled = (t) => 1 - (1 - Math.min(1, t)) ** 4;

export function sliding() {
  const s = shared(SIDE);
  return s && s.layout === shared("layout") && Date.now() - s.at < STALE ? s : null;
}

let ended = null;

const justEnded = (side) => (ended && ended.layout === shared("layout") && Date.now() - ended.at < BEHIND && widthOf(side) !== ended.px ? ended : null);

// the sidebar as it is, or as it will be when a slide ends
export function sideNow() {
  const side = find(layout(), "sidebar");
  if (!side) return null;
  const s = sliding() ?? justEnded(side);
  return s ? { hidden: s.out, px: s.px } : { hidden: Boolean(side.hidden), px: widthOf(side) };
}

export const sideShown = () => {
  const side = sideNow();
  return Boolean(side) && !side.hidden && side.px >= 160;
};

const weightBefore = () => (shared(LOOSE) ?? {})[shared("layout")];

function setLoose(weight) {
  const { [shared("layout")]: _, ...rest } = shared(LOOSE) ?? {};
  setShared(LOOSE, weight === undefined ? rest : { ...rest, [shared("layout")]: weight });
}

// asked: it was shown when the slide began, so if it is hidden now someone else did that, and it stays
function endSide({ out, px, total, held }, asked = false) {
  const whole = () => run("layout.resize", { id: "sidebar", px });
  if (!out) whole();
  if (!asked) run(out ? "layout.hide" : "layout.show", { id: "sidebar" });
  const weight = weightBefore();
  if (weight !== undefined) run("layout.resize", { id: "sheet", weight });
  if (out) whole();
  ended = { out, px, total, layout: shared("layout"), at: Date.now() };
  setShared(SIDE, null);
  if (held) letSizes(held);
}

// for a mod that starts while a slide runs: true when there was one to end
export function endSlide() {
  const s = shared(SIDE);
  if (s) endSide(s);
  return Boolean(s);
}

// shows or hides it at once, also in the middle of a slide
export function putSide(out) {
  const s = sliding();
  if (s) endSide({ ...s, out });
  else run(out ? "layout.hide" : "layout.show", { id: "sidebar" });
}

let thin = null;

// a slide that lost its timer leaves widths behind, and the layout has no least width for the sidebar so that it can slide
export function mendSide() {
  const s = shared(SIDE);
  if (s && !sliding()) endSide(s);
  if (s) return;
  const tree = layout();
  const side = find(tree, "sidebar");
  const weight = weightBefore();
  if (weight !== undefined) {
    if (find(tree, "sheet")?.size?.px) run("layout.resize", { id: "sheet", weight });
    else setLoose(undefined);
  }
  // layout() is a moment behind, and a drag may still go on
  const was = thin;
  thin = side && !side.hidden && widthOf(side) < SIDE_LEAST ? widthOf(side) : null;
  if (thin !== null && thin === was) run("layout.resize", { id: "sidebar", px: SIDE_LEAST });
}

const inset = (node) => Boolean(node.gap || node.border || [node.padding].flat().some(Boolean));

// the width of what stands beside the sheet under the bar, or null in a layout of another shape, where no width for the sheet is known
function besideSheet(tree) {
  const shown = tree?.type === "row" ? tree.children.filter((n) => n.id !== "sidebar" && !n.hidden) : [];
  const work = shown[0];
  const body = work?.children?.find((n) => n.id === "work-body");
  const sheet = body?.children?.find((n) => n.id === "sheet");
  if (shown.length !== 1 || work.id !== "work" || work.size?.px || !tree.children.some((n) => n.id === "sidebar")) return null;
  if (work.type !== "column" || body?.type !== "row" || !sheet || !work.children.some((n) => n.id === "tabs")) return null;
  if (body.divider || sheet.hidden || [tree, work, body].some(inset)) return null;
  if (sheet.size?.px && weightBefore() === undefined) return null;
  const others = body.children.filter((n) => n !== sheet && !n.hidden);
  return others.every((n) => n.size?.px) ? others.reduce((sum, n) => sum + n.size.px, 0) : null;
}

// what the bar and the sidebar add up to is up to a pixel off, as both come rounded. the window's own width is not
function across(sum, zoom) {
  const width = globalThis.window?.viewport_size?.().width / zoom;
  return Math.abs(width - sum) * zoom < 2 ? width : sum;
}

// bar is the width of the top bar, which is as wide as what is beside the sidebar. open is the width to open at
// held: programs keep their size for now, so the terminal can follow the sidebar's edge
export function toggleSide(cx, bar, open, zoom = 1, held = 0) {
  const now = sideNow();
  if (!now) return;
  const was = sliding();
  const out = !now.hidden;
  const px = out ? now.px : open ?? now.px;
  const tree = layout();
  const side = find(tree, "sidebar");
  const beside = besideSheet(tree);
  const divider = tree.divider?.width ?? 0;
  const total = (was ?? justEnded(side))?.total ?? across(bar + (now.hidden ? 0 : now.px + divider), zoom);
  const sheet = total - beside;
  if (reduced() || hidden() || beside === null || !(sheet > 0)) {
    if (was) return endSide({ ...was, out, px, held: held || was.held });
    if (!out && px !== now.px) run("layout.resize", { id: "sidebar", px });
    run(out ? "layout.hide" : "layout.show", { id: "sidebar" });
    if (held) letSizes(held);
    return;
  }
  // two presses that waited for the same answer come in one ms
  const at = Math.max(Date.now(), (was?.at ?? 0) + 1);
  const from = was ? widthOf(side) : out ? px : 0;
  const to = out ? -divider : px;
  const next = { out, at, px, total, layout: shared("layout"), held: was && !was.held ? 0 : held || was?.held };
  if (held && !next.held) letSizes(held);
  ended = null;
  setShared(SIDE, next);
  if (!next.held && weightBefore() === undefined) setLoose(find(tree, "sheet").size?.weight ?? 1);
  if (!was && !out) run("layout.resize", { id: "sidebar", px: 0 });
  if (!next.held) run("layout.resize", { id: "sheet", px: sheet });
  if (!out) run("layout.show", { id: "sidebar" });
  cx.spawn(async (cx) => {
    await cx.sleep(SIDE_FRAME);
    const began = Date.now();
    for (;;) {
      await cx.sleep(SIDE_FRAME);
      if (shared(SIDE)?.at !== at) return;
      if (shared("layout") !== next.layout) return endSide(next);
      const t = (Date.now() - began) / SIDE_MS;
      // whole window pixels from the end: at other fractions the panes are rounded apart and shake
      const left = Math.round((to - from) * (1 - settled(t)) * zoom);
      if (!left) return endSide(next, !out);
      run("layout.resize", { id: "sidebar", px: Math.max(0, to - left / zoom) });
    }
  });
}

// while it slides the sidebar's content keeps its width and hangs from the moving edge
export function onSide(el) {
  if (reduced()) return el;
  const s = sliding();
  if (s) {
    const first = layout()?.children?.[0]?.id === "sidebar";
    el.absolute().top(0)[first ? "right" : "left"](0).w(s.px);
  }
  return el.opacity(s?.out ? 0 : 1).transition("opacity", { duration: s?.out ? SIDE_FADE : 1, easing: "ease-out" });
}
