import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { theme, run, closeOverlay, props, shared, checking } from "herdr";
import { Appear } from "./dactyl-motion.js";
import { onPopover } from "./dactyl-look.js";

const FRESH = 15000;

export default class DactylConfirm extends View {
  init(_props, cx) {
    this.appear = new Appear(cx);
    this.handle = cx.focus_handle();
    this.handle.focus();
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

  button(t, id, label, action, primary) {
    const el = div().id(id).h(32).px(14).flex().items_center().justify_center().rounded(8).cursor_pointer().text_size(13).on_click(action);
    return primary
      ? el.bg(t.solid).text_color(t.solid_foreground).font_medium().hover((s) => s.opacity(0.9)).child(label)
      : el.text_color(t.muted).hover((s) => s.bg(t.hover).text_color(t.foreground)).child(label);
  }

  render() {
    const t = onPopover(theme());
    const a = this.ask ?? {};
    return this.appear.on(v_flex().id("dactyl-confirm")).w(360).p(18).gap(16).rounded(12).bg(t.popover).border(1).border_color(t.border)
      .track_focus(this.handle)
      .on_key_down((e, cx) => {
        cx.stop_propagation();
        if (e.key === "escape" || e.key === "n") this.close();
        else if (e.key === "y" || e.key === "enter") this.accept();
      })
      .child(v_flex().gap(6)
        .child(div().text_size(14).font_semibold().text_color(t.foreground).child(a.title ?? ""))
        .child(div().text_size(13).text_color(t.muted).child(a.body ?? "")))
      .child(h_flex().gap(8).justify_end()
        .child(this.button(t, "dc-cancel", "Cancel", () => this.close(), false))
        .child(this.button(t, "dc-ok", a.label ?? "Confirm", () => this.accept(), true)));
  }
}
