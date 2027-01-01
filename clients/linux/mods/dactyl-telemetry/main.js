import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { props, closeOverlay, theme, checking } from "herdr";
import { DETAILS_URL, readChoice, markAsked, choose, endpoint } from "./dactyl-telemetry.js";
import { Appear } from "./dactyl-motion.js";
import { onPopover } from "./dactyl-look.js";
import { dialogButton } from "./dactyl-button.js";
import { Stops, ringed } from "./dactyl-tabs.js";

const BUTTONS = [
  { id: "share", label: "Share anonymous telemetry", share: true },
  { id: "keep", label: "No thanks", share: false },
];

export default class DactylTelemetry extends View {
  init(_props, cx) {
    this.appear = new Appear(cx);
    this.state = null;
    this.url = "";
    this.error = null;
    this.handle = cx.focus_handle();
    this.handle.focus();
    this.stops = new Stops(cx, this.handle);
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
    const notes = [];
    if (this.state?.chosen) notes.push(this.state.share ? "Sharing is on." : "Sharing is off.");
    if (this.state && !this.url) notes.push("This build has no server to send to, so nothing is sent yet.");
    if (this.error) notes.push(this.error);
    const button = (b, i) => dialogButton(t, `tel-${b.id}`, b.label, { strong: b.share, ring: this.stops.at === i })
      .on_click((_e, cx) => this.pick(b.share, cx));
    const presses = [(cx) => cx.open_url(DETAILS_URL), ...[BUTTONS[1], BUTTONS[0]].map((b) => (cx) => this.pick(b.share, cx))];
    return this.stops.on(this.appear.on(v_flex().id("dactyl-telemetry")), presses).track_focus(this.handle).w_full().p(16).gap(12).rounded(12).bg(t.popover).border(1).border_color(t.border).text_size(13)
      .on_key_down((e, cx) => {
        if (this.stops.key(e, cx)) return;
        if (e.key === "left" || e.key === "right") this.stops.step(e.key === "left" ? -1 : 1);
        else if (e.key === "escape") this.close();
        else return;
        cx.stop_propagation();
        cx.notify();
      })
      .child(div().text_size(15).font_medium().text_color(t.foreground).child("Help improve Dactyl?"))
      .child(div().text_color(t.muted).child("Share anonymous usage stats and telemetry to improve the project."))
      .child(h_flex().child(ringed(div().id("tel-details"), this.stops.at === 0, t).rounded(4).text_size(12).text_color(t.muted).underline().cursor_pointer()
        .hover((s) => s.text_color(t.foreground)).on_click((_e, cx) => cx.open_url(DETAILS_URL)).child("What is shared")))
      .children(notes.map((n) => div().text_size(12).text_color(t.muted).child(n)))
      .child(h_flex().pt(4).gap(4).justify_end().children([button(BUTTONS[1], 1), button(BUTTONS[0], 2)]));
  }
}
