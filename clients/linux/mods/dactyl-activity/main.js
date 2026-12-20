// Activity popup: the same cards as the sidebar's activity view, shown when the sidebar is closed.
import { View, div } from "gpui-kit";
import { v_flex } from "gpui-base";
import { agents, theme, setAgentOrder, closeOverlay } from "herdr";
import { watchUserPrograms } from "./dactyl-icons.js";
import { activityCards } from "./dactyl-activity-cards.js";

export default class DactylActivity extends View {
  init(_props, cx) {
    watchUserPrograms(cx);
  }

  render(cx) {
    const t = theme();
    const order = { blocked: 0, working: 1, done: 2, idle: 3 };
    setAgentOrder([...agents()].sort((a, b) => (order[a.status] ?? 9) - (order[b.status] ?? 9)).map((a) => a.address));
    return v_flex().id("dactyl-activity").size_full().bg(t.popover ?? t.chrome).p(8)
      .child(div().flex_1().min_h(0).relative()
        .child(v_flex().id("act-list").absolute().inset_0().overflow_y_scroll().children(activityCards(t, () => closeOverlay("dactyl-activity")))));
  }
}
