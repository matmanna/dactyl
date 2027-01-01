// Activity popup: the same cards as the sidebar's activity view, shown when the sidebar is closed.
import { View } from "gpui-kit";
import { v_flex } from "gpui-base";
import { agents, theme, setAgentOrder, closeOverlay, props } from "herdr";
import { aboveBar } from "./dactyl-status.js";
import { scrollbar } from "./dactyl-scrollbar.js";
import { watchUserPrograms } from "./dactyl-icons.js";
import { activityCards } from "./dactyl-activity-cards.js";
import { Replies } from "./dactyl-reply.js";
import { popupOpened, popupClosed } from "./dactyl-popup.js";
import { Appear, MENU } from "./dactyl-motion.js";
import { onPopover } from "./dactyl-look.js";
import { Elastic } from "./dactyl-scroll.js";
import { fitWidth, fitHeight } from "./dactyl-fit.js";

export default class DactylActivity extends View {
  init(_props, cx) {
    this.appear = new Appear(cx, MENU);

    this.elastic = new Elastic();
    this.replies = new Replies(cx, { leave: () => closeOverlay(this.overlay), scroll: (row) => this.elastic.handle.scroll_to_item(row) });
    this.overlay = props()?.overlay;
    popupOpened("dactyl-activity", this.overlay);
    watchUserPrograms(cx);
  }

  close() {
    popupClosed("dactyl-activity", this.overlay);
  }

  render(cx) {
    return aboveBar(this.panel(cx));
  }

  panel(cx) {
    const t = onPopover(theme());
    const order = { blocked: 0, working: 1, done: 2, idle: 3 };
    setAgentOrder([...agents()].sort((a, b) => (order[a.status] ?? 9) - (order[b.status] ?? 9)).map((a) => a.address));
    this.replies.wake(cx);
    return this.replies.attach(this.appear.on(v_flex().id("dactyl-activity"))).w(fitWidth(320)).max_h(fitHeight(560)).p(8).rounded(14).bg(t.popover ?? t.chrome)
      .border(1).border_color(t.border).overflow_hidden()
      .child(scrollbar("act-list", this.elastic.attach(v_flex().id("act-list").w_full().max_h(fitHeight(542, 18)).overflow_y_scroll()).children(this.elastic.rows(activityCards(t, this, () => closeOverlay(this.overlay), t.popover ?? t.chrome, cx))), false, 8));
  }
}
