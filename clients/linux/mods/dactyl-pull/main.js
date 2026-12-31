// over the whole window while a tab or a pane is pulled out of its place
import { View, div } from "gpui-kit";
import { v_flex } from "gpui-base";
import { props, theme, run, spaces, panes, closeOverlay, checking, appHome, readTextFile } from "herdr";
import { dactyl } from "./dactyl-command.js";
import { room, boxesOf, aimAt, halfOf, inside, floating } from "./dactyl-pull.js";
import { move } from "./dactyl-moves.js";
import { onPopover } from "./dactyl-look.js";

const INSET = 4;
const CARD = 220;

export default class DactylPull extends View {
  init(_props, cx) {
    if (checking()) return;
    Object.assign(this, props());
    this.boxes = {};
    this.over = [];
    this.handle = cx.focus_handle();
    this.handle.focus();
    this.look(cx);
  }

  // the shown tab's panes. one alone fills the area, and the shares of more are the layout's to tell
  look(cx) {
    this.room = room();
    const list = panes().filter((p) => p.tab === this.shown);
    this.seen = list.map((p) => p.terminal).join();
    if (!this.room || this.pane) return;
    this.over = floating(this.room, this.shown);
    if (list.length === 1 && list[0].terminal) this.boxes = { [list[0].terminal]: this.room.area };
    else {
      const seen = this.seen;
      cx.spawn(async (cx) => {
        const r = await dactyl(["window", "inspect", `window:${this.shown}`, "--json"], { timeout: 5000 });
        if (r.code !== 0 || seen !== this.seen) return;
        this.boxes = boxesOf(JSON.parse(r.stdout).layers[0].layout, this.room.area);
        cx.notify();
      });
    }
    if (this.over.length) cx.spawn(async (cx) => {
      const { places } = JSON.parse((await readTextFile(`${appHome()}/windows.json`)) ?? "{}");
      this.over = floating(this.room, this.shown, places);
      cx.notify();
    });
  }

  // what a release here does, and why it does nothing
  target() {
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

  end() {
    if (this.done) return;
    this.done = true;
    closeOverlay(this.overlay);
    if (this.back && panes().some((p) => p.pane === this.back)) run("pane.focus", { pane: this.back });
  }

  drag(e, cx) {
    if (e.pressed_button !== "left") return this.end();
    this.at = e.position;
    cx.notify();
  }

  drop() {
    if (this.done || !this.room) return this.end();
    const to = this.lost() ? {} : this.target();
    this.end();
    if (to.why) return;
    if (to.box) move({ tab: this.tab, way: to.way, beside: to.over, shown: this.shown });
    if (to.list) move({ pane: this.pane, shown: this.shown, back: this.back });
  }

  render(cx) {
    if (checking() || this.done || !this.room) return div();
    if (this.lost()) {
      cx.timer.after(0, () => this.end());
      return div();
    }
    if (panes().filter((p) => p.tab === this.shown).map((p) => p.terminal).join() !== this.seen) this.look(cx);
    const t = theme();
    const pop = onPopover(t);
    const { box, list, why } = this.target();
    const mark = why ? null : box ?? list;
    const x = this.at.x / this.room.zoom, y = this.at.y / this.room.zoom;
    return div().id("dactyl-pull").size_full().relative().track_focus(this.handle).cursor_pointer()
      .on_window_mouse_move((e, cx) => this.drag(e, cx))
      .on_window_mouse_up("left", () => this.drop())
      .on_key_down((e, cx) => { if (e.key === "escape") { cx.stop_propagation(); this.end(); } })
      .when(Boolean(mark), (el) => el.child(div().absolute().left(mark.x + INSET).top(mark.y + INSET).w(mark.w - 2 * INSET).h(mark.h - 2 * INSET)
        .rounded(9).bg(t.accent + "2E").border(2).border_color(t.accent)))
      .child(v_flex().absolute().left(Math.min(x + 12, this.room.whole.w - CARD)).top(Math.min(y + 14, this.room.whole.h - 56)).max_w(CARD).px(12).py(7).gap(1)
        .rounded(9).bg(pop.popover).border(1).border_color(t.border).shadow_lg()
        .child(div().truncate().text_size(12.8).text_color(pop.foreground).child(this.title))
        .when(Boolean(why), (el) => el.child(div().text_size(11.5).text_color(pop.muted).child(why))));
  }
}
