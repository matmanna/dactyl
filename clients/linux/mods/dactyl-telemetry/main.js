import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { props, closeOverlay, theme, checking } from "herdr";
import { DETAILS_URL, readChoice, markAsked, choose, endpoint } from "./dactyl-telemetry.js";
import { Appear } from "./dactyl-motion.js";
import { onPopover } from "./dactyl-look.js";

const BUTTONS = [
  { id: "share", label: "Share anonymous telemetry", share: true },
  { id: "keep", label: "No thanks", share: false },
];

export default class DactylTelemetry extends View {
  init(_props, cx) {
    this.appear = new Appear(cx);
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
    const t = onPopover(theme());
    const ring = t.select ?? t.accent;
    const notes = [];
    if (this.state?.chosen) notes.push(this.state.share ? "Sharing is on." : "Sharing is off.");
    if (this.state && !this.url) notes.push("This build has no server to send to, so nothing is sent yet.");
    if (this.error) notes.push(this.error);
    const look = (el, b) => b.share
      ? el.px(14).bg(t.solid).text_color(t.solid_foreground).font_medium().hover((s) => s.opacity(0.9))
      : el.px(14).text_color(t.muted).hover((s) => s.bg(t.hover).text_color(t.foreground));
    const button = (b, i) => look(h_flex().id(`tel-${b.id}`).flex_none().h(32).items_center().justify_center().rounded(8), b)
      .border_1().border_color(i !== this.at ? "#00000000" : b.share ? t.foreground : ring).cursor_pointer()
      .on_click((_e, cx) => this.pick(b.share, cx))
      .child(b.label);
    return this.appear.on(v_flex().id("dactyl-telemetry")).track_focus(this.handle).w_full().p(18).gap(12).rounded(12).bg(t.popover).border(1).border_color(t.border).text_size(13)
      .on_key_down((e, cx) => {
        if (e.key === "left" || e.key === "right" || e.key === "tab") this.at = this.at === null ? (e.key === "left" ? 1 : 0) : 1 - this.at;
        else if (e.key === "enter" && this.at !== null) this.pick(BUTTONS[this.at].share, cx);
        else if (e.key === "escape") this.close();
        else return;
        cx.stop_propagation();
        cx.notify();
      })
      .child(div().text_size(15).font_semibold().text_color(t.foreground).child("Help improve Dactyl?"))
      .child(div().text_color(t.muted).child("Share anonymous usage stats and telemetry to improve the project."))
      .child(h_flex().child(div().id("tel-details").text_size(12).text_color(t.muted).underline().cursor_pointer()
        .hover((s) => s.text_color(t.foreground)).on_click((_e, cx) => cx.open_url(DETAILS_URL)).child("What is shared")))
      .children(notes.map((n) => div().text_size(12).text_color(t.muted).child(n)))
      .child(h_flex().pt(4).gap(8).justify_end().children([button(BUTTONS[1], 1), button(BUTTONS[0], 0)]));
  }
}
