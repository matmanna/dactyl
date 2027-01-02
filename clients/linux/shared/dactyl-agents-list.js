import { div, svg } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { agents, run, settings, layoutOptions, shared, setShared } from "herdr";
import { agentStates, lineOf, rowMark, workingDots } from "./dactyl-status.js";
import { drawnPanes, drawnSpaces } from "./dactyl-once.js";

export const FOLDED = "dactyl.sidebar.agents.folded";
const ORDER = ["blocked", "failed", "done", "working", "idle", "unknown"];
const WANT = { permission: "needs permission", question: "has a question", auth: "needs sign-in" };
const ROW = 24;
// the window's program table does not mark all of these as agents
const AGENTS = new Set(["aider", "amp", "bob", "claude", "codex", "copilot", "crush", "droid", "gemini", "goose", "kimi", "omp", "opencode", "pi", "qwen"]);

// agent programs whose terminal reports no state at all: not known, which is not the same as idle
export function silentAgents(agentList, paneList, spaceList) {
  const reporting = new Set(agentList.map((a) => a.address));
  const tabs = new Map(spaceList.flatMap((s) => (s.tabs ?? []).map((tab) => [tab.id, { tab, space: s }])));
  return paneList.filter((p) => p.terminal && !p.status && (p.program?.agent || AGENTS.has(p.program?.key)) && !reporting.has(p.terminal)).map((p) => {
    const at = tabs.get(p.tab);
    return { address: p.terminal, pane: p.pane, tab: p.tab, space: at?.space.id, space_name: at?.space.name ?? "",
      tab_name: at?.tab.name ?? "", pane_name: p.name ?? null, program: p.program, focused: p.focused, since: null,
      named: at?.tab.named ? at.tab.name : null };
  });
}

// show and select a terminal that agent.focus does not know, as it reports nothing
export function goToSilent(agent) {
  if (agent.space) run("space.select", { id: agent.space });
  if (agent.tab) run("tab.select", { id: agent.tab });
  run("pane.focus", { pane: agent.pane });
}

// one row per agent: the ones that need the person first, then working, idle, and those that say nothing
export function agentRows(agentList, paneList, spaceList) {
  const tabs = new Map(spaceList.flatMap((s) => (s.tabs ?? []).map((tab) => [tab.id, tab])));
  const rows = agentStates(agentList).filter((x) => ORDER.includes(x.state)).map(({ state, report, agent: a }) => {
    const tab = tabs.get(a.tab);
    const msg = (report?.msg ?? "").split("\n", 1)[0].trim();
    const want = state === "blocked" ? msg || WANT[report?.kind] || "needs input" : state === "failed" ? msg || "failed"
      : state === "done" || state === "idle" ? state : msg;
    const name = a.pane_name || report?.title || (tab?.named ? tab.name : null) || a.space_name || "session";
    const tip = [a.program?.name, a.space_name, lineOf(state, report) || state].filter(Boolean).join(", ");
    return { id: a.address, address: a.address, state, name, want, tip, since: a.since ?? 0, focused: a.focused };
  });
  for (const a of silentAgents(agentList, paneList, spaceList)) {
    rows.push({ id: a.address, address: a.address, state: "unknown", name: a.pane_name || a.named || a.space_name || a.program.name,
      want: "no status", tip: `${a.program.name} has not reported its state`, since: 0, focused: a.focused, silent: a });
  }
  return rows.sort((a, b) => ORDER.indexOf(a.state) - ORDER.indexOf(b.state) || b.since - a.since);
}

// how many rows fit while the sessions above keep most of the height
export function rowLimit(height) {
  return height ? Math.max(3, Math.min(8, Math.floor((height * 0.3) / ROW))) : 6;
}

const go = (row) => (row.silent ? goToSilent(row.silent) : run("agent.focus", { terminal: row.address }));

const quiet = (state) => state === "idle" || state === "unknown";

// idle is a small dim dot, not known a hollow one
export const mark = (state, t) => (state === "working" ? workingDots(t, 2)
  : state === "idle" ? div().size(5).rounded(3).flex_none().bg(t.dim)
  : state === "unknown" ? div().size(7).rounded(4).flex_none().border(1).border_color(t.dim) : rowMark(state, t, 7));

const line = (t, row) => h_flex().id(`agents-${row.id}`).w_full().h(ROW).px(8).gap(8).items_center().flex_none().rounded(8)
  .when(Boolean(row.focused), (e) => e.bg(t.raised))
  .hover((s) => s.bg(t.hover))
  .tooltip(row.tip)
  .on_click(() => go(row))
  .child(div().w(18).flex_none().flex().justify_center().child(mark(row.state, t)))
  .child(div().flex_shrink(1).min_w(40).truncate().text_size(12.5).text_color(quiet(row.state) ? t.dim : row.state === "working" ? t.muted : t.foreground).child(row.name))
  .child(div().flex_1().min_w(0).truncate().text_size(12)
    .text_color(row.state === "blocked" ? (t.needs ?? t.blocked) : row.state === "failed" ? t.failed : t.dim)
    .child(row.want));

// null while no agent reports. listed: the agents whose words are on screen here
export function agentsList(t) {
  if (layoutOptions().agents_list === false) return null;
  const rows = agentRows(agents(), drawnPanes(), drawnSpaces());
  if (!rows.some((r) => r.state !== "unknown")) return null;
  const folded = Boolean(shared(FOLDED));
  const height = globalThis.window?.viewport_size?.()?.height;
  const limit = rowLimit(height ? height / (Number(settings()?.zoom) || 1) : 0);
  // the line that says how many more takes a row of its own
  const shown = folded ? [] : rows.slice(0, rows.length > limit ? limit - 1 : limit);
  const more = folded ? 0 : rows.length - shown.length;
  const el = v_flex().id("studio-agents").w_full().flex_none().mt(6).pt(4).border_t(1).border_color(t.border)
    .child(h_flex().id("agents-head").w_full().h(26).px(8).gap(6).items_center().flex_none().text_color(t.dim)
      .hover((s) => s.text_color(t.foreground))
      .on_click((_e, cx) => { setShared(FOLDED, !folded); cx.notify(); })
      .child(div().text_size(11.5).child("Agents"))
      .child(svg(`mods/dactyl-studio-sidebar/${folded ? "chevron-right" : "chevron-down"}.svg`).size(10).flex_none())
      .child(div().flex_1())
      .when(folded && !quiet(rows[0].state), (e) => e.child(mark(rows[0].state, t))))
    .children(shown.map((row) => line(t, row)))
    .when(more > 0, (e) => e.child(h_flex().id("agents-more").w_full().h(ROW).pl(34).flex_none().items_center().rounded(8).text_size(12).text_color(t.dim)
      .hover((s) => s.bg(t.hover).text_color(t.foreground))
      .on_click((_e, cx) => { setShared("dactyl.sidebar.mode", "activity"); cx.notify(); })
      .child(`${more} more`)));
  return { el, listed: new Set(shown.map((r) => r.address)) };
}
