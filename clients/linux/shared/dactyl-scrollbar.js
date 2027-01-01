// the scrollbar of our lists: there while the list moves or the pointer is on its edge
import { div } from "gpui-kit";
import { v_flex, Scrollbar } from "gpui-base";
import { settings } from "herdr";

// `area` is the scroll area whose id is `id`. fill: it takes the room left in a column.
// the window adds an area's own top and bottom padding to its content even when all of it fits, so pad inside it
// out: how far the bar moves into the padding beside the list, as it takes the presses of what it lies on
export function scrollbar(id, area, fill = false, out = 0) {
  return v_flex().relative().w_full().min_h(0).when(fill, (e) => e.flex_1())
    .child(area)
    .child(Scrollbar.vertical(id).mode("hover").absolute().inset_0().when(out > 0, (e) => e.viewport_from_layout().right(-out)));
}

export const STAY = 1500;
const EDGE = 4;
const SHORTEST = 48;

// where the thumb is, and how far the list moves for each pixel of it
export function thumb({ top, view, content }) {
  const room = view - EDGE * 2;
  const tall = Math.max(SHORTEST, Math.round((room * view) / content));
  const each = (content - view) / (room - tall);
  return { at: EDGE + Math.round(top / each), tall, each };
}

// the same bar for a list that places its own rows, which the window's bar can not follow
export class ListBar {
  constructor() {
    this.shown = false;
    this.over = false;
    this.held = null;
    this.run = 0;
  }

  // call when the list has moved
  wake(cx) {
    this.shown = true;
    const run = ++this.run;
    cx.timer.after(STAY, (cx2) => {
      if (run !== this.run) return;
      this.shown = false;
      cx2.notify();
    });
  }

  // go(top, cx) moves the list, which keeps to its own ends
  draw(id, t, where, go) {
    const { at, tall, each } = thumb(where);
    const y = (e) => e.position.y / (Number(settings()?.zoom) || 1);
    const strip = div().id(id).absolute().top(0).bottom(0).right(0).w(EDGE * 2 + 6)
      .on_hover((h, cx) => { this.over = h; cx.notify(); })
      .on_mouse_down("left", (e, cx) => {
        cx.stop_propagation();
        const local = e.local_position.y / (Number(settings()?.zoom) || 1);
        if (local < at || local > at + tall) go(where.top + (local < at ? -1 : 1) * where.view, cx);
        else this.held = { y: y(e), top: where.top };
        this.wake(cx);
        cx.notify();
      });
    if (this.held) {
      strip.on_window_mouse_move((e, cx) => {
        go(this.held.top + (y(e) - this.held.y) * each, cx);
        cx.notify();
      }).on_window_mouse_up("left", (_e, cx) => {
        this.held = null;
        this.wake(cx);
        cx.notify();
      });
    }
    if (!this.shown && !this.over && !this.held) return strip;
    return strip.child(div().absolute().top(at).right(EDGE).w(6).h(tall).bg(t.foreground).opacity(this.over || this.held ? 0.65 : 0.4));
  }
}
