import { div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { agents, panes, run } from "herdr";
import { deck, paneProgram } from "./dactyl-icons.js";
import { promptIn, forgetPrompt, wasRefused, answer } from "./dactyl-prompt.js";
import { agentStates, lineOf, deckMark, workingDots, asleep } from "./dactyl-status.js";

const GROUPS = [["blocked", "Needs you"], ["failed", "Failed"], ["working", "Working"], ["done", "Done"]];

function age(since) {
  if (!since) return "";
  const secs = Math.max(0, Math.round((Date.now() - since) / 1000));
  if (secs < 60) return "now";
  const m = Math.round(secs / 60);
  return m < 60 ? `${m}m` : `${Math.round(m / 60)}h`;
}

const press = (t, id, label, action, primary) => {
  const el = div().id(id).h(26).px(12).flex().flex_none().items_center().rounded(8).cursor_pointer().text_size(12)
    .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
    .on_click((_e, cx) => { cx.stop_propagation(); action(cx); })
    .child(label);
  return primary ? el.bg(t.solid).text_color(t.solid_foreground).font_medium().hover((s) => s.opacity(0.9))
    : el.text_color(t.muted).hover((s) => s.bg(t.hover).text_color(t.foreground));
};

// all of what the agent asks, and the two answers
function question(t, address, p, ground) {
  const say = (yes) => (cx) => { answer(address, p, yes, cx); cx.notify(); };
  return v_flex().mt(6).w_full().gap(8)
    .child(v_flex().w_full().px(10).py(8).gap(2).rounded(10).bg(ground)
      .children(p.lines.map((line) => div().w_full().text_size(12).text_color(t.foreground).child(line))))
    .child(h_flex().gap(6)
      .child(press(t, `ask-yes-${address}`, "Approve", say(true), true))
      .child(press(t, `ask-no-${address}`, "Deny", say(false), false)))
    .when(wasRefused(address), (e) => e.child(div().w_full().text_size(12).text_color(t.needs ?? t.blocked).child("The question changed, so nothing was sent")));
}

// one card per agent that reports something, grouped by state; picked(agent) runs after a card is chosen.
// view keeps the hovered card, so the ring around its dot can match it
export function activityCards(t, view, picked = () => {}, ring = t.chrome, cx = null) {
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
      const ask = key === "blocked" && report?.kind === "permission" ? promptIn(a.address, cx) : null;
      if (key !== "blocked") forgetPrompt(a.address);
      const urgent = key === "blocked" || key === "failed";
      const title2 = report?.title || a.tab_name || a.space_name || "session";
      const chip = urgent ? (t.needs ?? t.blocked) : t.muted;
      rows.push(
        h_flex().id(`agent-${a.address}`).w_full().flex_none().px(10).pt(9).pb(10).gap(10).items_start().rounded(16).cursor_pointer()
          .border(1).border_color(pane?.focused ? t.border : "#00000000")
          .when(Boolean(pane?.focused), (e) => e.bg(t.current ?? t.raised))
          .when(key === "done", (e) => e.opacity(0.7))
          .hover((s) => s.bg(t.hover))
          .on_hover((h, cx) => { view.hover = h ? `agent-${a.address}` : view.hover === `agent-${a.address}` ? null : view.hover; cx.notify(); })
          .on_click(() => { run("agent.focus", { terminal: a.address }); picked(a); })
          .child(div().pt(2).flex_none().child(deck([pane ? paneProgram(pane) : null], 24, { id: `act-deck-${a.address}`, ring: view.hover === `agent-${a.address}` ? t.hover : pane?.focused ? t.current ?? t.raised : ring, ...deckMark(key, t) })))
          .child(v_flex().flex_1().min_w(0).gap(1)
            .child(h_flex().gap(8).items_center()
              .child(div().flex_1().min_w(0).truncate().text_size(14).text_color(t.foreground).child(title2))
              .when(key === "working", (x) => x.child(workingDots(t, 2))))
            .child(h_flex().gap(8).items_center()
              .child(div().flex_1().min_w(0).truncate().text_size(12.5).text_color(t.muted).child(a.space_name || "session"))
              .child(div().flex_none().text_size(12).text_color(t.dim).child(age(a.since))))
            .when(Boolean(ask), (x) => x.child(question(t, a.address, ask, ring === t.chrome ? t.popover ?? t.raised : t.chrome)))
            .when(Boolean(said) && !ask, (x) => x.child(
              h_flex().mt(5).self_start().max_w_full().px(10).py(3).rounded(10).bg(ring === t.chrome ? t.popover ?? t.raised : t.chrome)
                .child(div().truncate().text_size(12).text_color(chip).child(said)))))
      );
    }
  }
  if (!rows.length) rows.push(asleep(t, "Nothing needs you. Idle agents are not listed."));
  return rows;
}
