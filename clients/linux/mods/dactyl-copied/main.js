import { View, div } from "gpui-kit";
import { h_flex } from "gpui-base";
import { closeOverlay, props, theme, checking } from "herdr";
import { onPopover } from "./dactyl-look.js";
import { SHOWN, WIDTH, HEIGHT } from "./dactyl-copied.js";

export default class DactylCopied extends View {
  init(_props, cx) {
    if (!checking()) cx.timer.after(SHOWN, () => this.close());
  }

  close() {
    closeOverlay(props()?.overlay);
  }

  render() {
    const t = onPopover(theme());
    const { amount } = props() ?? {};
    return h_flex().id("dactyl-copied").w(WIDTH).h(HEIGHT).gap(6).items_center().justify_center().rounded(9)
      .bg(t.popover).border(1).border_color(t.border).text_size(12.5)
      .on_hover((over) => { if (over) this.close(); })
      .on_mouse_down("left", (_e, cx) => { cx.stop_propagation(); this.close(); })
      .child(div().flex_none().font_medium().text_color(t.foreground).child("Copied"))
      .when(Boolean(amount), (e) => e.child(div().flex_none().text_color(t.muted).child(amount)));
  }
}
