import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { theme, run, closeOverlay, props, shared, checking } from "herdr";
import { Appear } from "./dactyl-motion.js";
import { onPopover, popupCard } from "./dactyl-look.js";
import { dialogButton } from "./dactyl-button.js";
import { Stops } from "./dactyl-tabs.js";
import { newField, fieldBox } from "./dactyl-field.js";
import { fitWidth } from "./dactyl-fit.js";

const FRESH = 15000;

export default class DactylConfirm extends View {
  init(_props, cx) {
    this.appear = new Appear(cx);
    this.handle = cx.focus_handle();
    this.handle.focus();
    this.ask = shared("dactyl.confirm") ?? null;
    // a value makes it a question with a text field
    const value = this.ask?.value;
    if (typeof value === "string") {
      this.input = newField(cx, { value });
      this.input.set_selected_range({ start: 0, end: value.length });
      this.input.on("submit", () => this.accept());
      this.input.focus();
    }
    this.stops = new Stops(cx, this.handle, this.input);
    if (checking()) return;
    if (!this.ask || Date.now() - (this.ask.at ?? 0) > FRESH) cx.timer.after(0, () => this.close());
  }

  close() {
    closeOverlay(props()?.overlay);
  }

  accept() {
    const { command, args, value } = this.ask ?? {};
    const name = this.input?.value().trim();
    this.close();
    // an unchanged name is not sent, so a session named after its folder stays so
    if (command && (!this.input || name !== value)) run(command, this.input ? { ...args, name } : args ?? {});
  }

  render() {
    const t = onPopover(theme());
    const a = this.ask ?? {};
    const { at } = this.stops;
    return this.stops.on(this.appear.on(popupCard(t, v_flex().id("dactyl-confirm"))), [() => this.close(), () => this.accept()]).w(fitWidth(320)).p(12).gap(12)
      .track_focus(this.handle)
      .on_key_down((e, cx) => {
        // a key that is stopped here is not typed into the field
        if (!this.input) cx.stop_propagation();
        if (this.stops.key(e, cx)) return;
        if (e.key === "escape" || (!this.input && e.key === "n")) this.close();
        else if (!this.input && (e.key === "y" || e.key === "enter")) this.accept();
      })
      .child(v_flex().px(2).pt(2).gap(4)
        .child(div().text_size(13).font_medium().text_color(t.foreground).child(a.title ?? ""))
        .when(!this.input, (el) => el.child(div().text_size(12).line_height("17px").text_color(t.muted).child(a.body ?? ""))))
      .when(Boolean(this.input), (el) => el.child(v_flex().px(2).gap(6)
        .child(fieldBox(t, this.input))
        .child(div().text_size(11).text_color(t.dim).child(a.hint ?? ""))))
      .child(h_flex().gap(4).justify_end()
        .child(dialogButton(t, "dc-cancel", "Cancel", { key: "Esc", ring: at === 0 }).on_click(() => this.close()))
        .child(dialogButton(t, "dc-ok", a.label ?? "Confirm", { key: "Enter", strong: true, ring: at === 1 }).on_click(() => this.accept())));
  }
}
