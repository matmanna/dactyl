import { div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { agents, panes, run } from "herdr";
import { tile, paneProgram } from "./dactyl-icons.js";
import { agentStates, lineOf, workingDots } from "./dactyl-status.js";

const GROUPS = [["blocked", "Needs you"], ["failed", "Failed"], ["working", "Working"], ["done", "Done"]];

function age(since) {
  if (!since) return "";
  const secs = Math.max(0, Math.round((Date.now() - since) / 1000));
  if (secs < 60) return "now";
  const m = Math.round(secs / 60);
  return m < 60 ? `${m}m` : `${Math.round(m / 60)}h`;
}

// one card per agent that reports something, grouped by state; picked(agent) runs after a card is chosen
export function activityCards(t, picked = () => {}) {
  const allPanes = panes();
  const items = agentStates(agents());
  const rows = [];
  for (const [key, title] of GROUPS) {
    const group = items.filter((x) => x.state === key).sort((a, b) => (b.agent.since ?? 0) - (a.agent.since ?? 0));
    if (!group.length) continue;
    rows.push(h_flex().id(`act-group-${key}`).w_full().h(32).px(8).items_center().flex_none()
      .child(div().text_size(12).font_medium().text_color(t.muted).child(title)));
    for (const { agent: a, report } of group) {
      const pane = allPanes.find((p) => p.pane === a.pane) ?? allPanes.find((p) => p.terminal === a.address);
      const said = lineOf(key, report);
      const urgent = key === "blocked" || key === "failed";
      const title2 = report?.title || a.tab_name || a.space_name || "session";
      const chip = urgent ? (t.needs ?? t.blocked) : t.muted;
      rows.push(
        h_flex().id(`agent-${a.address}`).w_full().flex_none().px(10).pt(9).pb(10).gap(10).items_start().rounded(16).cursor_pointer()
          .border(1).border_color(pane?.focused ? t.border : "#00000000")
          .when(Boolean(pane?.focused), (e) => e.bg(t.raised))
          .when(key === "done", (e) => e.opacity(0.7))
          .hover((s) => s.bg(t.hover))
          .on_click(() => { run("agent.focus", { terminal: a.address }); picked(a); })
          .child(div().pt(2).flex_none().child(tile(pane ? paneProgram(pane) : null, 24)))
          .child(v_flex().flex_1().min_w(0).gap(1)
            .child(h_flex().gap(8).items_center()
              .child(div().flex_1().min_w(0).truncate().text_size(14).text_color(t.foreground).child(title2))
              .when(key === "working", (x) => x.child(workingDots(t, 2)))
              .when(key === "blocked", (x) => x.child(div().size(7).rounded(4).flex_none().bg(t.needs ?? t.blocked)))
              .when(key === "failed", (x) => x.child(div().size(7).rounded(4).flex_none().bg(t.failed)))
              .when(key === "done", (x) => x.child(div().size(7).rounded(4).flex_none().bg(t.done))))
            .child(h_flex().gap(8).items_center()
              .child(div().flex_1().min_w(0).truncate().text_size(12.5).text_color(t.muted).child(a.space_name || "session"))
              .child(div().flex_none().text_size(12).text_color(t.dim).child(age(a.since))))
            .when(Boolean(said), (x) => x.child(
              h_flex().mt(5).self_start().max_w_full().px(10).py(3).rounded(10).bg(t.popover ?? t.raised)
                .child(div().truncate().text_size(12).text_color(chip).child(said)))))
      );
    }
  }
  if (!rows.length) rows.push(div().px(8).pt(10).text_size(12).text_color(t.dim).child("Nothing needs you. Idle agents are not listed."));
  return rows;
}
