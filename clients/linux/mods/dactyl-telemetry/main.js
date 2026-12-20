import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { props, closeOverlay, theme, checking } from "herdr";
import { WHAT_IS_SHARED, readChoice, markAsked, choose, endpoint } from "./dactyl-telemetry.js";

const BUTTONS = [
  { id: "share", label: "Share", share: true },
  { id: "keep", label: "Do not share", share: false },
];

export default class DactylTelemetry extends View {
  init(_props, cx) {
    this.at = null;
    this.state = null;
    this.url = "";
    this.error = null;
    this.handle = cx.focus_handle();
    this.handle.focus();
    cx.spawn(async (cx) => {
      try {
        this.state = await readChoice();
        this.url = await endpoint();
        // shown once counts as asked, so closing it without an answer stays "do not share"
        if (!this.state.asked && !checking()) await markAsked();
      } catch {}
      cx.notify();
    });
  }

  close() {
    closeOverlay(props()?.overlay);
  }

  pick(share, cx) {
    cx.spawn(async (cx) => {
      if (await choose(share)) return this.close();
      this.error = "The choice could not be saved. Nothing changed.";
      cx.notify();
    });
  }

  render(cx) {
    const t = theme();
    const ring = t.select ?? t.accent;
    const notes = [];
    if (this.state?.chosen) notes.push(this.state.share ? "Current choice: share." : "Current choice: do not share.");
    if (this.state && !this.url) notes.push("This build has no server to send to, so nothing is sent yet.");
    if (this.error) notes.push(this.error);
    const button = (b, i) => h_flex().id(`tel-${b.id}`).flex_1().h(32).items_center().justify_center().rounded(8)
      .border_1().border_color(i === this.at ? ring : t.border).text_color(t.foreground).cursor_pointer()
      .hover((s) => s.border_color(ring))
      .on_click((_e, cx) => this.pick(b.share, cx))
      .child(b.label);
    return v_flex().id("dactyl-telemetry").track_focus(this.handle).w_full().p(18).gap(12).rounded(8).bg(t.popover).text_size(13)
      .on_key_down((e, cx) => {
        if (e.key === "left" || e.key === "right" || e.key === "tab") this.at = this.at === null ? (e.key === "left" ? 1 : 0) : 1 - this.at;
        else if (e.key === "enter" && this.at !== null) this.pick(BUTTONS[this.at].share, cx);
        else if (e.key === "escape") this.close();
        else return;
        cx.stop_propagation();
        cx.notify();
      })
      .child(div().text_size(15).font_semibold().text_color(t.foreground).child("Share usage data with the Dactyl project?"))
      .child(div().text_color(t.muted).child(WHAT_IS_SHARED))
      .children(notes.map((n) => div().text_size(12).text_color(t.muted).child(n)))
      .child(h_flex().pt(4).gap(8).children(BUTTONS.map(button)));
  }
}
