import { div, svg } from "gpui-kit";
import { h_flex, v_flex, Textarea } from "gpui-base";
import { agents, panes, run, spaces, shared, setShared } from "herdr";
import { silentAgents, goToSilent, mark } from "./dactyl-agents-list.js";
import { field } from "./dactyl-field.js";
import { deck, paneProgram, tabLabel } from "./dactyl-icons.js";
import { promptIn, forgetPrompt, wasRefused } from "./dactyl-prompt.js";
import { long, SHORT } from "./dactyl-reply.js";
import { agentStates, lineOf, deckMark, workingDots, asleep } from "./dactyl-status.js";

const GROUPS = [["blocked", "Needs you"], ["failed", "Failed"], ["working", "Working"], ["done", "Done"], ["idle", "Idle"], ["unknown", "No status"]];
// idle and unknown start folded beyond this many, so a long tail stays out of the way
const OPEN = 5;
const OPENED = "dactyl.activity.open";

function age(since) {
  if (!since) return "";
  const secs = Math.max(0, Math.round((Date.now() - since) / 1000));
  if (secs < 60) return "now";
  const m = Math.round(secs / 60);
  return m < 60 ? `${m}m` : `${Math.round(m / 60)}h`;
}

const quiet = (el) => el.on_mouse_down("left", (_e, cx) => cx.stop_propagation());

const link = (t, id, label, action) => quiet(div().id(id)).flex_none().text_size(12).text_color(t.muted).hover((s) => s.text_color(t.foreground))
  .on_click((_e, cx) => { cx.stop_propagation(); action(cx); }).child(label);

const wrong = (t, text) => div().w_full().text_size(12).text_color(t.needs ?? t.blocked).child(text);

// what the agent asks, and its options as it words them. options wait until all of the text was shown
function question(t, address, p, ground, replies) {
  const cut = long(p) && !replies.whole.has(p.key);
  const option = ({ label, more }, i) => quiet(h_flex().id(`ask-${i + 1}-${address}`)).w_full().px(8).py(4).gap(8).items_start().rounded(8)
    .hover((s) => s.bg(t.hover))
    .on_click((_e, cx) => { cx.stop_propagation(); replies.pick(address, p, String(i + 1), cx); })
    .child(div().w(10).flex_none().text_size(12).text_color(t.dim).child(String(i + 1)))
    .child(v_flex().flex_1().min_w(0)
      .child(div().w_full().text_size(12).text_color(t.foreground).child(label))
      .when(Boolean(more), (e) => e.child(div().w_full().text_size(12).text_color(t.muted).child(more))));
  return v_flex().mt(6).w_full().gap(6)
    .child(v_flex().w_full().px(10).py(8).gap(2).rounded(10).bg(ground)
      .children((cut ? p.lines.slice(0, SHORT) : p.lines).map((line) => div().w_full().when(cut, (e) => e.truncate()).text_size(12).text_color(t.foreground).child(line)))
      .when(cut, (e) => e.child(div().pt(4).child(link(t, `ask-all-${address}`, `Show all ${p.lines.length} lines`, (cx) => { replies.whole.add(p.key); cx.notify(); })))))
    .when(!cut, (e) => e.child(v_flex().w_full().children(p.options.map(option))))
    .when(wasRefused(address), (e) => e.child(wrong(t, "The question changed, so nothing was sent")));
}

function replyBox(t, address, ground, replies) {
  return quiet(v_flex().id(`reply-${address}`)).on_click((_e, cx) => cx.stop_propagation()).mt(6).w_full().gap(6)
    .child(div().w_full().px(10).py(6).rounded(10).border(1).border_color(t.select ?? t.accent).bg(ground).opacity(replies.busy ? 0.6 : 1)
      .child(field(t, replies.input, 12.5, { draw: (s) => Textarea.new(s) })))
    .when(Boolean(replies.refused), (e) => e.child(wrong(t, replies.refused)));
}

// the keys that do something on the selected card
function keysFor(p, takes, open, cut, anyway) {
  if (open) return [["enter", anyway ? "send anyway" : "send"], ["shift-enter", "new line"], ["esc", "cancel"]];
  const last = p ? p.options.length - (p.own ? 1 : 0) : 0;
  return [
    ...(cut ? [["space", "show all"]] : p?.yes ? [["a", "approve"], ["d", "deny"]] : []),
    ...(p && !cut && last ? [[last > 1 ? `1-${last}` : "1", "pick"]] : []),
    ...(takes ? [["r", "reply"]] : []),
    ["enter", "go to pane"],
  ];
}

const hints = (t, keys) => h_flex().mt(6).w_full().flex_wrap().gap_x(10).gap_y(2).text_size(11)
  .children(keys.map(([key, what]) => h_flex().flex_none().gap(4).child(div().text_color(t.muted).child(key)).child(div().text_color(t.dim).child(what))));

// one card per agent that reports something, grouped by state; picked(agent) runs after a card is chosen.
// view keeps the hovered card, so the ring around its dot can match it, and its replies
export function activityCards(t, view, picked = () => {}, ring = t.chrome, cx = null) {
  const allPanes = panes();
  const tabs = new Map(spaces().flatMap((s) => (s.tabs ?? []).map((x) => [x.id, x])));
  const replies = view.replies;
  const keyed = replies.has();
  const agentList = agents();
  // a reply being written keeps its card after the agent was looked at
  const items = agentStates(agentList).map((x) => (x.state === "idle" && x.agent.address === replies.open ? { ...x, state: "done" } : x));
  items.push(...silentAgents(agentList, allPanes, spaces()).map((agent) => ({ state: "unknown", report: null, agent })));
  const cards = [];
  const rows = [];
  for (const [key, title] of GROUPS) {
    const group = items.filter((x) => x.state === key).sort((a, b) => (b.agent.since ?? 0) - (a.agent.since ?? 0));
    if (!group.length) continue;
    const tail = key === "idle" || key === "unknown";
    const open = !tail || (shared(OPENED)?.[key] ?? group.length <= OPEN);
    const fold = () => setShared(OPENED, { ...(shared(OPENED) ?? {}), [key]: !open });
    // with the keyboard, a folded group is a stop of its own
    const stop = tail && group.length > OPEN;
    const picksHead = stop && keyed && replies.sel === `group:${key}`;
    if (stop) cards.push({ address: `group:${key}`, state: key, row: rows.length, fold });
    rows.push(h_flex().id(`act-group-${key}`).w_full().h(32).px(8).gap(6).items_center().flex_none().rounded(12)
      .border(1).border_color(picksHead ? t.select ?? t.accent : "#00000000")
      .when(tail, (e) => e.on_click((_e, cx) => { fold(); cx.notify(); })
        .child(div().text_size(12).font_medium().text_color(t.dim).child(title))
        .child(svg(`mods/dactyl-studio-sidebar/${open ? "chevron-down" : "chevron-right"}.svg`).size(10).flex_none().text_color(t.dim))
        .child(div().flex_1())
        .when(!open, (x) => x.child(div().text_size(11).text_color(t.dim).child(String(group.length)))))
      .when(!tail, (e) => e.child(div().text_size(12).font_medium().text_color(t.muted).child(title))));
    if (!open) continue;
    for (const { agent: a, report } of group) {
      const pane = allPanes.find((p) => p.pane === a.pane) ?? allPanes.find((p) => p.terminal === a.address);
      const said = lineOf(key, report);
      const ask = key === "blocked" && ["permission", "question"].includes(report?.kind) ? promptIn(a.address, cx) : null;
      if (key !== "blocked") forgetPrompt(a.address);
      const urgent = key === "blocked" || key === "failed";
      const tab = tabs.get(a.tab);
      // a tab nobody named has its number for a name
      const title2 = report?.title || (tab && pane && !tab.named ? tabLabel(tab, pane) : a.tab_name) || a.space_name || "session";
      const chip = urgent ? (t.needs ?? t.blocked) : t.muted;
      const silent = key === "unknown";
      const id = `agent-${a.address}`;
      const open = replies.open === a.address;
      const takes = key !== "working" && !silent && replies.takes(a.address);
      const chosen = keyed && replies.sel === a.address;
      const ground = ring === t.chrome ? t.popover ?? t.raised : t.chrome;
      const sent = replies.sentTo(a.address, key);
      cards.push({ address: a.address, state: key, row: rows.length, ...(silent ? { go: () => goToSilent(a) } : {}) });
      rows.push(
        h_flex().id(`agent-${a.address}`).w_full().flex_none().px(10).pt(9).pb(10).gap(10).items_start().rounded(16)
          .border(1).border_color(chosen ? t.select ?? t.accent : pane?.focused ? t.border : "#00000000")
          .when(Boolean(pane?.focused), (e) => e.bg(t.current ?? t.raised))
          .when(key === "done" && !chosen && !open, (e) => e.opacity(0.7))
          .hover((s) => s.bg(t.hover))
          .on_hover((h, cx) => { view.hover = h ? `agent-${a.address}` : view.hover === `agent-${a.address}` ? null : view.hover; cx.notify(); })
          .on_click(() => { if (silent) goToSilent(a); else run("agent.focus", { terminal: a.address }); picked(a); })
          .child(div().pt(2).flex_none().child(deck([pane ? paneProgram(pane) : null], 24, { id: `act-deck-${a.address}`, ring: view.hover === `agent-${a.address}` ? t.hover : pane?.focused ? t.current ?? t.raised : ring, ...deckMark(key, t) })))
          .child(v_flex().flex_1().min_w(0).gap(1)
            .child(h_flex().gap(8).items_center()
              .child(div().flex_1().min_w(0).truncate().text_size(14).text_color(tail ? t.muted : t.foreground).child(title2))
              .when(tail, (x) => x.child(mark(key, t)))
              .when(key === "working", (x) => x.child(workingDots(t, 2))))
            .child(h_flex().gap(8).items_center()
              .child(div().flex_1().min_w(0).truncate().text_size(12.5).text_color(t.muted).child(a.space_name || "session"))
              .child(takes && !open && (chosen || view.hover === id) ? link(t, `reply-to-${a.address}`, "Reply", (cx) => replies.start(a.address, cx))
                : div().flex_none().text_size(12).text_color(t.dim).child(age(a.since))))
            .when(Boolean(sent), (x) => x.child(div().mt(4).w_full().truncate().text_size(12).text_color(t.muted).child(`You: ${sent}`)))
            .when(Boolean(ask), (x) => x.child(question(t, a.address, ask, ground, replies)))
            .when(Boolean(said) && !ask, (x) => x.child(
              h_flex().mt(5).self_start().max_w_full().px(10).py(3).rounded(10).bg(ground)
                .child(div().truncate().text_size(12).text_color(chip).child(said))))
            .when(open, (x) => x.child(replyBox(t, a.address, ground, replies)))
            .when(chosen, (x) => x.child(hints(t, keysFor(ask, takes, open, Boolean(ask) && long(ask) && !replies.whole.has(ask.key), Boolean(replies.anyway))))))
      );
    }
  }
  replies.see(cards, cx);
  if (!rows.length) rows.push(asleep(t, "No agents"));
  return rows;
}
