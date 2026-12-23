// Activity popup: the same cards as the sidebar's activity view, shown when the sidebar is closed.
import { View } from "gpui-kit";
import { v_flex } from "gpui-base";
import { agents, theme, setAgentOrder, closeOverlay } from "herdr";
import { aboveBar } from "./dactyl-status.js";
import { watchUserPrograms } from "./dactyl-icons.js";
import { activityCards } from "./dactyl-activity-cards.js";

export default class DactylActivity extends View {
  init(_props, cx) {
    watchUserPrograms(cx);
  }

  render(cx) {
    return aboveBar(this.panel(cx));
  }

  panel(cx) {
    const t = theme();
    const order = { blocked: 0, working: 1, done: 2, idle: 3 };
    setAgentOrder([...agents()].sort((a, b) => (order[a.status] ?? 9) - (order[b.status] ?? 9)).map((a) => a.address));
    return v_flex().id("dactyl-activity").w(320).max_h(560).p(8).rounded(14).bg(t.popover ?? t.chrome)
      .border(1).border_color(t.border).overflow_hidden()
      .child(v_flex().id("act-list").w_full().max_h(542).overflow_y_scroll().children(activityCards(t, () => closeOverlay("dactyl-activity"), t.popover ?? t.chrome)));
  }
}
