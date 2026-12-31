import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { theme, run, closeOverlay, props, shared, checking } from "herdr";
import { Appear } from "./dactyl-motion.js";
import { onPopover } from "./dactyl-look.js";
import { dialogButton } from "./dactyl-button.js";
import { Stops } from "./dactyl-tabs.js";

const FRESH = 15000;

export default class DactylConfirm extends View {
  init(_props, cx) {
    this.appear = new Appear(cx);
    this.handle = cx.focus_handle();
    this.handle.focus();
    this.stops = new Stops(cx, this.handle);
    this.ask = shared("dactyl.confirm") ?? null;
    if (checking()) return;
    if (!this.ask || Date.now() - (this.ask.at ?? 0) > FRESH) cx.timer.after(0, () => this.close());
  }

  close() {
    closeOverlay(props()?.overlay);
  }

  accept() {
    const { command, args } = this.ask ?? {};
    this.close();
    if (command) run(command, args ?? {});
  }

  render() {
    const t = onPopover(theme());
    const a = this.ask ?? {};
    const { at } = this.stops;
    return this.stops.on(this.appear.on(v_flex().id("dactyl-confirm")), [() => this.close(), () => this.accept()]).w(320).p(12).gap(12).rounded(12).bg(t.popover).border(1).border_color(t.border)
      .track_focus(this.handle)
      .on_key_down((e, cx) => {
        cx.stop_propagation();
        if (this.stops.key(e, cx)) return;
        if (e.key === "escape" || e.key === "n") this.close();
        else if (e.key === "y" || e.key === "enter") this.accept();
      })
      .child(v_flex().px(2).pt(2).gap(4)
        .child(div().text_size(13).font_medium().text_color(t.foreground).child(a.title ?? ""))
        .child(div().text_size(12).line_height("17px").text_color(t.muted).child(a.body ?? "")))
      .child(h_flex().gap(4).justify_end()
        .child(dialogButton(t, "dc-cancel", "Cancel", { key: "Esc", ring: at === 0 }).on_click(() => this.close()))
        .child(dialogButton(t, "dc-ok", a.label ?? "Confirm", { key: "Enter", strong: true, ring: at === 1 }).on_click(() => this.accept())));
  }
}
