// the card after an update: it never takes the keyboard, and stays until it is answered
import { div, image } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { props, closeOverlay, run, theme } from "herdr";
import { Appear } from "./dactyl-motion.js";
import { onPopover } from "./dactyl-look.js";
import { dialogButton } from "./dactyl-button.js";
import { markSeen, wasSeen, CARD } from "./dactyl-news.js";

export class Offer {
  constructor(cx) {
    this.appear = new Appear(cx);
  }

  close() {
    closeOverlay(props()?.overlay);
  }

  answer(open) {
    markSeen(props().offer.version);
    this.close();
    if (open) run("mod.open", { name: "dactyl-whats-new" });
  }

  render(cx) {
    const { version, installed, summary, picture } = props().offer;
    // opened from the palette meanwhile
    if (wasSeen(version)) {
      cx.timer.after(0, () => this.close());
      return div();
    }
    const t = onPopover(theme());
    return this.appear.on(v_flex().id("whats-new-offer")).w(CARD.width).rounded(12).bg(t.popover).border(1).border_color(t.border).overflow_hidden()
      // a press that gets through would drag the card
      .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
      .when(Boolean(picture), (e) => e.child(div().id("whats-new-picture").w_full().h(Math.round((CARD.width - 2) * 9 / 16)).flex_none().cursor_pointer()
        .border_b(1).border_color(t.border).on_click(() => this.answer(true)).child(image(picture).size_full().rounded_t(11))))
      .child(v_flex().p(12).gap(12)
        .child(v_flex().px(2).gap(4)
          .child(div().text_size(13).font_medium().text_color(t.foreground).child(`Dactyl is now ${installed}`))
          .when(Boolean(summary), (e) => e.child(div().text_size(12).line_height("17px").text_color(t.muted).child(summary))))
        .child(h_flex().gap(4).justify_end()
          .child(dialogButton(t, "whats-new-dismiss", "Dismiss").on_click(() => this.answer(false)))
          .child(dialogButton(t, "whats-new-open", "See what's new", { strong: true }).on_click(() => this.answer(true)))));
  }
}
