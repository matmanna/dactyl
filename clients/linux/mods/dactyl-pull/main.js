// over the whole window while a tab or a pane is pulled out of its place
import { View, div, svg } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { props, theme, run, spaces, panes, closeOverlay, checking, appHome, readTextFile, layoutOptions, shared, home } from "herdr";
import { room, boxesOf, aimAt, halfOf, closedUp, wasTab, inside, floating } from "./dactyl-pull.js";
import { pictureOf, treeOf, seenIn } from "./dactyl-picture.js";
import { move } from "./dactyl-moves.js";
import { onPopover } from "./dactyl-look.js";
import { reduced } from "./dactyl-motion.js";
import { paneLabel, tilde } from "./dactyl-bar.js";
import { asBlock } from "./dactyl-icons.js";
import Screen from "./screen.js";

const INSET = 4;
const CARD = 220;
const HAND = { w: 250, h: 170, head: 28, dx: 60, dy: 14 };
const ROUND = 11;
const MS = 180;
// the terminals draw themselves in their new size before the picture goes
const SETTLE = 140;
const LONGEST = 4000;
const OTHER = { left: "right", right: "left", up: "down", down: "up" };

const glide = (el) => ["left", "top", "width", "height"].reduce((e, side) => e.transition(side, { duration: MS, easing: "ease-out" }), el);
const at = (el, r) => el.absolute().left(r.x).top(r.y).w(r.w).h(r.h);
const idsIn = (tree) => Object.keys(boxesOf(tree, { x: 0, y: 0, w: 1, h: 1 }));

export default class DactylPull extends View {
  init(_props, cx) {
    if (checking()) return;
    const { picture, ...rest } = props();
    Object.assign(this, rest);
    this.phase = "drag";
    this.boxes = {};
    this.over = [];
    this.looks = 0;
    this.plain = reduced() || Boolean(this.why);
    this.handle = cx.focus_handle();
    this.handle.focus();
    this.look(cx, picture);
  }

  // the shown tab's panes and what they show
  look(cx, picture) {
    this.room = room();
    this.seen = seenIn(this.shown);
    const turn = ++this.looks;
    if (!this.room || this.why) return;
    this.floats(cx);
    if (picture && !this.plain) return this.show(cx, picture);
    if (this.pane && this.plain) return;
    this.loading = true;
    cx.spawn(async (cx) => {
      let got = null;
      try {
        got = (!this.plain && await pictureOf(this.shown, this.tab).catch(() => null)) || { under: await treeOf(this.shown) };
      } catch {
        // the layout can be out of reach for a moment, and then a release does nothing
      }
      if (turn !== this.looks || this.phase !== "drag") return;
      this.loading = false;
      if (got) this.show(cx, got);
      if (this.late) this.drop(cx);
      cx.notify();
    });
  }

  floats(cx) {
    this.over = floating(this.room, this.shown);
    if (!this.over.length) return;
    // the picture would hide them
    this.plain = true;
    cx.spawn(async (cx) => {
      const { places } = JSON.parse((await readTextFile(`${appHome()}/windows.json`)) ?? "{}");
      this.over = floating(this.room, this.shown, places);
      cx.notify();
    });
  }

  show(cx, { under, hand, text }) {
    this.tree = under;
    this.boxes = boxesOf(under, this.room.area);
    if (!text) {
      this.plain = true;
      return;
    }
    const term = this.pane && panes().find((p) => p.pane === this.pane)?.terminal;
    this.term = term;
    this.hand = hand ?? { rect: [0, 0, 1, 1], block_id: `block:${term}` };
    const screens = (ids, small) => Object.fromEntries(ids.map((id) => [id, cx.new(Screen, { rows: text[id] ?? [], small })]));
    this.full = screens(Object.keys(text), false);
    this.small = screens(idsIn(this.hand), true);
  }

  // what a release here does, and why it does nothing
  target() {
    if (this.phase !== "drag") return this.fixed;
    const x = this.at.x / this.room.zoom, y = this.at.y / this.room.zoom;
    const list = this.room.lists.find((r) => inside(r, x, y));
    if (this.pane) return list ? { list, why: this.why } : {};
    if (!inside(this.room.area, x, y)) return {};
    if (this.why) return { why: this.why };
    if (this.over.some((r) => inside(r, x, y))) return { why: "A floating pane is in the way" };
    const hit = aimAt(this.boxes, x, y);
    return hit ? { ...hit, box: halfOf(this.boxes[hit.over], hit.way) } : {};
  }

  // the tab, the pane or the view can go while it is held
  lost() {
    const shown = spaces().find((s) => s.active)?.tabs.find((t) => t.active)?.id;
    return shown !== this.shown || !panes().some((p) => (this.pane ? p.pane === this.pane : p.tab === this.tab));
  }

  close() {
    if (this.closed) return;
    this.closed = true;
    closeOverlay(this.overlay);
  }

  // the panes slide back first when they had moved
  end(cx) {
    if (this.phase !== "drag") return;
    const { box, list } = this.room ? this.target() : {};
    this.phase = "back";
    this.fixed = {};
    if (this.back && panes().some((p) => p.pane === this.back)) run("pane.focus", { pane: this.back });
    if (!cx || !this.full || !(box || list)) return this.close();
    cx.timer.after(MS, () => this.close());
    cx.notify();
  }

  drag(e, cx) {
    if (this.phase !== "drag" || this.late) return;
    if (e.pressed_button !== "left") return this.end(cx);
    this.at = e.position;
    cx.notify();
  }

  drop(cx) {
    if (this.phase !== "drag") return;
    if (!this.room || this.lost()) return this.end();
    if (this.loading) {
      this.late = true;
      return;
    }
    const to = this.target();
    if (to.why || !(to.box || to.list)) return this.end(cx);
    const job = to.box ? { tab: this.tab, way: to.way, beside: to.over, shown: this.shown } : { pane: this.pane, shown: this.shown, back: this.back };
    if (this.full) {
      this.phase = "drop";
      this.key = job.key = Date.now();
      this.fixed = to;
      this.since = Date.now();
      cx.timer.after(LONGEST, () => this.close());
      cx.notify();
    } else this.end();
    move(job);
  }

  settle(cx) {
    if (this.settled || this.phase !== "drop" || shared("dactyl.move.done") !== this.key) return;
    this.settled = true;
    cx.timer.after(Math.max(SETTLE, MS - (Date.now() - this.since)), () => this.close());
  }

  render(cx) {
    if (checking() || this.closed || !this.room) return div();
    if (this.phase === "drag" && this.lost()) {
      cx.timer.after(0, () => this.end());
      return div();
    }
    if (this.phase === "drag" && seenIn(this.shown) !== this.seen) this.look(cx);
    this.settle(cx);
    const root = div().id("dactyl-pull").size_full().relative().track_focus(this.handle).cursor_pointer()
      .on_window_mouse_move((e, cx) => this.drag(e, cx))
      .on_window_mouse_up("left", (_e, cx) => this.drop(cx))
      .on_key_down((e, cx) => { if (e.key === "escape") { cx.stop_propagation(); this.end(cx); } });
    return this.full ? this.moving(root, theme()) : this.zones(root, theme());
  }

  zones(root, t) {
    const pop = onPopover(t);
    const { box, list, why } = this.target();
    const mark = why ? null : box ?? list;
    const { x, y } = this.pointer();
    return root
      .when(Boolean(mark), (el) => el.child(div().absolute().left(mark.x + INSET).top(mark.y + INSET).w(mark.w - 2 * INSET).h(mark.h - 2 * INSET)
        .rounded(9).bg(t.accent + "2E").border(2).border_color(t.accent)))
      .child(v_flex().absolute().left(Math.min(x + 12, this.room.whole.w - CARD)).top(Math.min(y + 14, this.room.whole.h - 56)).max_w(CARD).px(12).py(7).gap(1)
        .rounded(9).bg(pop.popover).border(1).border_color(t.border).shadow_lg()
        .child(div().truncate().text_size(12.8).text_color(pop.foreground).child(this.title))
        .when(Boolean(why), (el) => el.child(div().text_size(11.5).text_color(pop.muted).child(why))));
  }

  pointer() {
    return { x: this.at.x / this.room.zoom, y: this.at.y / this.room.zoom };
  }

  // a pane's box without its half of the gaps beside it
  framed(r) {
    const { area } = this.room;
    const set = layoutOptions().pane_gaps;
    const gap = set === "off" ? 0 : (Number(set) || 8) / 2;
    const [left, top] = [r.x - area.x > 1 ? gap : 0, r.y - area.y > 1 ? gap : 0];
    const [right, bottom] = [area.x + area.w - r.x - r.w > 1 ? gap : 0, area.y + area.h - r.y - r.h > 1 ? gap : 0];
    return { x: r.x + left, y: r.y + top, w: r.w - left - right, h: r.h - top - bottom };
  }

  moving(root, t) {
    const { box, over, way, list, why } = this.target();
    const { area, whole } = this.room;
    const boxes = this.pane && list && !why ? closedUp(this.tree, area, this.term, wasTab(this.term).beside) : { ...this.boxes };
    if (box) boxes[over] = halfOf(this.boxes[over], OTHER[way]);
    // a pane in hand leaves its place empty until it is let go elsewhere
    const slot = box ?? (this.pane && this.phase === "drag" ? boxes[this.term] : null);
    root.child(at(div(), area).bg(t.chrome));
    if (slot) root.child(glide(at(div().id("slot"), this.framed(slot))).rounded(ROUND).bg(t.raised).border(1).border_color(t.border));
    for (const id of Object.keys(boxes)) if (slot !== boxes[id]) root.child(this.copy(t, id, this.framed(boxes[id])));
    const { x, y } = this.pointer();
    const landed = this.phase === "drop" && box ? this.framed(box) : null;
    const away = this.phase === "back" || (this.phase === "drop" && !box);
    const small = !landed && (away || !inside(area, x, y) || Boolean(why));
    const [w, h] = small ? [CARD, why ? 48 : 30] : [HAND.w, HAND.h];
    const r = landed ?? { x: Math.max(0, Math.min(x - (small ? 24 : HAND.dx), whole.w - w)), y: Math.max(0, Math.min(y - HAND.dy, whole.h - h)), w, h };
    const card = at(v_flex().id("card"), r).overflow_hidden().rounded(ROUND).bg(t.background).border(1).border_color(t.border).shadow_lg().opacity(away ? 0 : 1);
    ["width", "height", "opacity", ...(landed ? ["left", "top"] : [])].forEach((side) => card.transition(side, { duration: MS, easing: "ease-out" }));
    if (landed) return root.child(card.child(this.inner(t, { x: 0, y: 0, w: r.w, h: r.h }, true)));
    return root.child(card
      .child(h_flex().h(HAND.head).flex_none().px(12).gap(8).items_center().text_size(12).text_color(t.foreground)
        .child(svg(this.icon()).size(12).flex_none().text_color(t.muted)).child(div().truncate().child(this.title)))
      .when(Boolean(why), (el) => el.child(div().px(12).text_size(11.5).text_color(t.muted).truncate().child(why)))
      .when(!small, (el) => el.child(this.inner(t, { x: 0, y: HAND.head, w: r.w, h: r.h - HAND.head }, false))));
  }

  icon(id = idsIn(this.hand)[0]) {
    return panes().find((p) => p.terminal === id)?.program?.icon || "mods/dactyl-pane-header/terminal.svg";
  }

  // the panes in hand, one or the whole arrangement of a tab
  inner(t, r, full) {
    const boxes = boxesOf(this.hand, r);
    const lone = Object.keys(boxes).length === 1;
    return div().absolute().left(0).top(0).size_full().children(Object.entries(boxes).map(([id, b]) => {
      const part = at(div().id(`hand-${id}`), b).overflow_hidden();
      return full ? part.child(this.whole(t, id)) : part.when(!lone, (el) => el.border(1).border_color(t.border)).child(this.small[id]);
    }));
  }

  copy(t, id, r) {
    return glide(at(div().id(`copy-${id}`), r)).overflow_hidden().rounded(ROUND).bg(t.background).border(1).border_color(t.border).child(this.whole(t, id));
  }

  whole(t, id) {
    const p = asBlock(panes().find((x) => x.terminal === id));
    const lit = p?.focused;
    const headers = layoutOptions().pane_headers;
    return v_flex().size_full()
      .when(headers !== "hidden" && (headers !== "split" || this.phase === "drop" || this.seen.includes(",")), (el) => el.child(h_flex().h(32).flex_none().pl(14).pr(10).gap(8).items_center().text_size(12.5)
        .child(svg(this.icon(id)).size(14).flex_none().text_color(lit ? t.foreground : t.dim).opacity(lit ? 1 : 0.65))
        .child(div().flex_none().truncate().max_w(260).font_medium().text_color(lit ? t.foreground : t.muted).child(p ? paneLabel(p) : ""))
        .child(div().flex_1().truncate().text_color(t.dim).child(p?.cwd ? tilde(p.cwd, home()) : ""))))
      .child(div().flex_1().min_h(0).opacity(lit ? 1 : 0.85).child(this.full[id]));
  }
}
