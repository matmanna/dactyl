import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { props, closeOverlay, theme, checking } from "herdr";
import { DETAILS_URL, readChoice, markAsked, choose, endpoint } from "./dactyl-telemetry.js";
import { Appear } from "./dactyl-motion.js";
import { onPopover } from "./dactyl-look.js";
import { dialogButton } from "./dactyl-button.js";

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
    const button = (b, i) => dialogButton(t, `tel-${b.id}`, b.label, { strong: b.share })
      .border_1().border_color(i === this.at ? ring : "#00000000")
      .on_click((_e, cx) => this.pick(b.share, cx));
    return this.appear.on(v_flex().id("dactyl-telemetry")).track_focus(this.handle).w_full().p(16).gap(12).rounded(12).bg(t.popover).border(1).border_color(t.border).text_size(13)
      .on_key_down((e, cx) => {
        if (e.key === "left" || e.key === "right" || e.key === "tab") this.at = this.at === null ? (e.key === "left" ? 1 : 0) : 1 - this.at;
        else if (e.key === "enter" && this.at !== null) this.pick(BUTTONS[this.at].share, cx);
        else if (e.key === "escape") this.close();
        else return;
        cx.stop_propagation();
        cx.notify();
      })
      .child(div().text_size(15).font_medium().text_color(t.foreground).child("Help improve Dactyl?"))
      .child(div().text_color(t.muted).child("Share anonymous usage stats and telemetry to improve the project."))
      .child(h_flex().child(div().id("tel-details").text_size(12).text_color(t.muted).underline().cursor_pointer()
        .hover((s) => s.text_color(t.foreground)).on_click((_e, cx) => cx.open_url(DETAILS_URL)).child("What is shared")))
      .children(notes.map((n) => div().text_size(12).text_color(t.muted).child(n)))
      .child(h_flex().pt(4).gap(4).justify_end().children([button(BUTTONS[1], 1), button(BUTTONS[0], 0)]));
  }
}
