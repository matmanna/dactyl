// elastic ends for our vertical lists: a little give past the top or bottom, then back
import { ScrollHandle } from "gpui-base";
import { reduced, hidden } from "./dactyl-motion.js";

export const CAP = 48;
export const WHEEL_CAP = 16;
export const QUIET = 110;
export const HOLD = 400;
export const BACK = 180;
const STIFF = 0.55;

// how far the content gives for a push of this many pixels: less the further it goes, never past the cap
export const give = (push, cap) => (push > 0 ? cap * (1 - 1 / ((push * STIFF) / cap + 1)) : 0);

// a mouse wheel reports whole lines, a trackpad pixels or parts of a line
export const notched = (e) => Boolean(e.delta_lines) && Number.isInteger(e.delta_lines.y);

// +1 when a push goes past the top, -1 past the bottom, 0 while there is still room or nothing to scroll
export function pushed({ top, view, content }, dy) {
  if (!dy || content <= view + 1) return 0;
  if (dy > 0) return top <= 0.5 ? 1 : 0;
  return top + view >= content - 1 ? -1 : 0;
}

export class Elastic {
  // pass null for a list that keeps its own position and calls push() itself
  constructor(handle = ScrollHandle.new()) {
    this.handle = handle;
    this.phase = "rest";
    this.pull = 0;
    this.total = 0;
    this.way = 0;
    this.last = 0;
    this.since = 0;
    this.spent = false;
    this.run = 0;
  }

  // call on the scroll area itself
  attach(area) {
    return area.track_scroll(this.handle).on_scroll_wheel((e, cx) => this.wheel(e, cx));
  }

  wheel(e, cx) {
    this.push(e, { top: this.handle.offset().y, view: this.handle.viewport_size().height, content: this.handle.content_size().height }, cx);
  }

  // `where` is the list's position after this event
  push(e, where, cx) {
    const dy = Math.abs(e.delta.y) >= Math.abs(e.delta.x) ? e.delta.y : 0;
    const lifted = e.touch_phase === "ended" || e.touch_phase === "cancelled";
    if (reduced() || hidden()) return this.stop(cx);
    const now = Date.now();
    const way = pushed(where, dy);
    if (now - this.last >= QUIET) this.spent = false;
    if (dy) this.last = now;
    if (!way) {
      if (dy) this.spent = false;
      if (this.phase === "out" && (dy || lifted)) this.release(cx);
      return;
    }
    // momentum can go on for seconds: once let go, it stays put until the events pause
    if (this.spent) return;
    const fresh = this.phase !== "out" || way !== this.way;
    if (fresh) {
      this.total = 0;
      this.since = now;
    }
    this.way = way;
    this.total += Math.abs(dy);
    this.pull = way * Math.round(give(this.total, notched(e) ? WHEEL_CAP : CAP));
    const starting = this.phase !== "out";
    this.phase = "out";
    if (lifted) return this.release(cx);
    if (starting) this.watch(cx, QUIET);
    cx.notify();
  }

  watch(cx, ms) {
    const run = ++this.run;
    cx.timer.after(ms, (cx2) => {
      if (run !== this.run) return;
      const now = Date.now();
      const left = Math.min(this.last + QUIET, this.since + HOLD) - now;
      if (left > 0) return this.watch(cx2, left);
      this.spent = now - this.last < QUIET;
      this.release(cx2);
    });
  }

  release(cx) {
    if (reduced() || hidden()) return this.stop(cx);
    this.phase = "back";
    this.pull = 0;
    const run = ++this.run;
    cx.timer.after(BACK + 20, (cx2) => {
      if (run !== this.run) return;
      this.phase = "rest";
      cx2.notify();
    });
    cx.notify();
  }

  stop(cx) {
    if (this.phase === "rest") return;
    this.run++;
    this.phase = "rest";
    this.pull = 0;
    cx.notify();
  }

  // the list's direct children, offset only while a bounce is under way, so indices and layout stay
  rows(list) {
    if (this.phase === "rest" || reduced()) return list;
    const duration = this.phase === "out" ? 1 : BACK;
    return list.map((el) => el.relative().top(this.pull).transition("top", { duration, easing: "ease-out" }));
  }
}
