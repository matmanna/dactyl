// tab, row and icon motion, and the reduce motion choice
import { div } from "gpui-kit";
import { layoutOptions, shared, setShared, exec, checking, layout, run } from "herdr";
import { onWindows } from "./dactyl-host.js";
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
        this.sizes.delete(entry.id);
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

// the layout changes once per toggle, so programs beside the sidebar are resized once:
// the content slides in after the column opens, and slides out before it closes
export const SIDE = "dactyl.sidebar.slide";
export const SIDE_IN = 160;
export const SIDE_OUT = 130;
// a record older than this was left by a reload that lost the timer
const STALE = 1000;

const leaving = (s) => Boolean(s?.out) && Date.now() - s.at < STALE;

export function toggleSide(shown, cx) {
  const node = { id: "sidebar" };
  const was = shared(SIDE);
  if (reduced() || hidden()) {
    setShared(SIDE, null);
    run(shown ? "layout.hide" : "layout.show", node);
    return;
  }
  if (!shown) {
    setShared(SIDE, { out: false, at: Date.now() });
    run("layout.show", node);
  } else if (leaving(was)) {
    setShared(SIDE, null);
  } else {
    const at = Date.now();
    setShared(SIDE, { out: true, at });
    cx.timer.after(SIDE_OUT, () => {
      if (shared(SIDE)?.at !== at) return;
      run("layout.hide", node);
      setShared(SIDE, null);
    });
  }
}

export class SideSlide {
  constructor() {
    this.seen = 0;
    this.arriving = false;
  }

  on(el, cx) {
    const s = shared(SIDE);
    if (reduced()) return el;
    if (s && !s.out && s.at !== this.seen && Date.now() - s.at < STALE) {
      this.seen = s.at;
      this.arriving = true;
      cx.timer.after(SET, (cx2) => { this.arriving = false; cx2.notify(); });
    }
    const nodes = layout()?.children ?? [];
    const at = nodes.findIndex((n) => n.id === "sidebar");
    const width = nodes[at]?.size?.px ?? 272;
    const away = this.arriving || leaving(s);
    const duration = this.arriving ? 1 : leaving(s) ? SIDE_OUT : SIDE_IN;
    return el.relative().left(away ? (at > 0 ? width : -width) : 0).transition("left", { duration, easing: "ease-out" });
  }
}
