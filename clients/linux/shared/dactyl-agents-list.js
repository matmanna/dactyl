import { div, svg } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { agents, run, settings, layoutOptions, shared, setShared } from "herdr";
import { agentStates, consoleOf, lineOf, rowMark, workingDots } from "./dactyl-status.js";
import { placedLabel as placed } from "./dactyl-icons.js";
import { drawnPanes, drawnSpaces } from "./dactyl-once.js";
import { scrollbar } from "./dactyl-scrollbar.js";
import { LAYOUTS, changeSettings } from "./dactyl-arrange.js";
import { putSide, sideNow } from "./dactyl-motion.js";

export const CLOSED = "dactyl.sidebar.agents.closed";
const MODE = "dactyl.sidebar.mode";
const ORDER = ["blocked", "failed", "done", "working", "idle", "unknown"];
const WANT = { permission: "needs permission", question: "has a question", auth: "needs sign-in" };
const ROW = 24;
export const HEIGHT = "dactyl.sidebar.agents.height";
// what the sessions keep, and what the padding, footer, handle and heading take of the window
const SESSIONS = 150;
const CHROME = 130;
// the window's program table does not mark all of these as agents
const AGENTS = new Set(["aider", "amp", "bob", "claude", "codex", "copilot", "crush", "droid", "gemini", "goose", "kimi", "omp", "opencode", "pi", "qwen"]);

const tabName = (tab, pane) => (tab && pane && placed(tab, pane)) || (tab?.named ? tab.name : null);

// agent programs whose terminal reports no state at all: not known, which is not the same as idle
export function silentAgents(agentList, paneList, spaceList) {
  const reporting = new Set(agentList.map((a) => a.address));
  const tabs = new Map(spaceList.flatMap((s) => (s.tabs ?? []).map((tab) => [tab.id, { tab, space: s }])));
  return paneList.filter((p) => p.terminal && !p.status && (p.program?.agent || AGENTS.has(p.program?.key)) && !reporting.has(p.terminal)).map((p) => {
    const at = tabs.get(p.tab);
    return { address: p.terminal, pane: p.pane, tab: p.tab, space: at?.space.id, space_name: at?.space.name ?? "",
      tab_name: at?.tab.name ?? "", pane_name: p.name ?? null, program: p.program, focused: p.focused, since: null,
      named: tabName(at?.tab, p) };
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
    const command = consoleOf(report);
    const want = command !== null ? lineOf(state, report) : state === "blocked" ? msg || WANT[report?.kind] || "needs input" : state === "failed" ? msg || "failed"
      : state === "done" || state === "idle" ? state : msg;
    const pane = paneList.find((p) => p.terminal === a.address);
    const name = a.pane_name || (tab && pane && placed(tab, pane)) || report?.title || (tab?.named ? tab.name : null) || a.space_name || "session";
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

// activity stands below the sessions, or takes their place
export const viewChoice = () => (layoutOptions().activity_view === "replace" ? "replace" : "below");
export const listSwapped = () => viewChoice() === "replace" && shared(MODE) === "activity";

// what the eye in the sidebar does. below, with no agent that reports there is nothing to open, and the popup says so
export function toggleInSidebar() {
  if (viewChoice() === "replace") return setShared(MODE, listSwapped() ? "studio" : "activity");
  if (!agents().length) return run("dactyl-topbar.activity");
  setShared(CLOSED, !shared(CLOSED));
}

const zoom = () => Number(settings()?.zoom) || 1;
const windowHeight = () => (globalThis.window?.viewport_size?.()?.height ?? 0) / zoom();

// the tallest the rows may be in a window of this height. a chosen height above it is kept for a taller window
export const mostHeight = (height) => (height ? Math.max(ROW, Math.floor(height - SESSIONS - CHROME)) : Infinity);

// the drag on the line above the agents
export class AgentsSize {
  constructor() {
    this.held = null;
    this.over = false;
  }

  press(e, height) {
    if (e.click_count === 2) {
      this.held = null;
      setShared(HEIGHT, null);
      return setShared(CLOSED, false);
    }
    this.held = { y: e.position.y / zoom(), height, chosen: shared(HEIGHT), moved: false };
  }

  move(e, cx) {
    const held = this.held;
    if (!held) return;
    if (e.pressed_button !== "left") return this.end(cx);
    const by = held.y - e.position.y / zoom();
    if (!held.moved && Math.abs(by) < 3) return;
    held.moved = true;
    const height = held.height + by;
    // dragged to less than half a row it closes, and keeps the height it had
    const close = height < ROW / 2;
    setShared(CLOSED, close);
    setShared(HEIGHT, close ? held.chosen : Math.round(Math.max(ROW, Math.min(height, mostHeight(windowHeight())))));
    cx.notify();
  }

  end(cx) {
    if (!this.held) return;
    this.held = null;
    cx.notify();
  }
}

const handle = (t, size, height) => div().id("agents-size").relative().w_full().h(9).flex_none().cursor_row_resize()
  .on_hover((h, cx) => { size.over = h; cx.notify(); })
  .on_mouse_down("left", (e, cx) => { cx.stop_propagation(); size.press(e, height); cx.notify(); })
  .on_window_mouse_move((e, cx) => size.move(e, cx))
  .on_window_mouse_up("left", (_e, cx) => size.end(cx))
  .child(div().absolute().left(0).right(0).top(4).h(1).bg(size.over || size.held ? t.accent : t.border));

// null while no agent reports. listed: the agents whose words are on screen here
export function agentsList(t, size) {
  if (viewChoice() !== "below") return null;
  const rows = agentRows(agents(), drawnPanes(), drawnSpaces());
  if (!rows.some((r) => r.state !== "unknown")) return null;
  const closed = Boolean(shared(CLOSED));
  const chosen = Number(shared(HEIGHT)) || 0;
  const height = chosen ? Math.min(chosen, mostHeight(windowHeight())) : 0;
  const limit = rowLimit(windowHeight());
  // the line that says how many more takes a row of its own
  const shown = closed ? [] : chosen ? rows : rows.slice(0, rows.length > limit ? limit - 1 : limit);
  const more = closed || chosen ? 0 : rows.length - shown.length;
  const drawn = closed ? 0 : height || (shown.length + (more ? 1 : 0)) * ROW;
  const head = h_flex().id("agents-head").w_full().h(26).px(8).items_center().flex_none().text_color(t.dim)
    .when(closed, (e) => e.hover((s) => s.text_color(t.foreground)).on_click((_e, cx) => { setShared(CLOSED, false); cx.notify(); }))
    .child(div().text_size(11.5).child("Agents"));
  const lines = shown.map((row) => line(t, row));
  const el = v_flex().id("studio-agents").w_full().flex_none().mt(2)
    .child(handle(t, size, drawn))
    .child(head)
    .when(!closed && Boolean(chosen), (e) => e.child(scrollbar("agents-list", v_flex().id("agents-list").w_full().h(height).overflow_y_scroll().children(lines))))
    .when(!closed && !chosen, (e) => e.children(lines))
    .when(more > 0, (e) => e.child(h_flex().id("agents-more").w_full().h(ROW).pl(34).flex_none().items_center().rounded(8).text_size(12).text_color(t.dim)
      .hover((s) => s.bg(t.hover).text_color(t.foreground))
      .on_click(() => run("dactyl-topbar.activity"))
      .child(`${more} more`)));
  const seen = chosen ? shown.slice(0, Math.floor(height / ROW)) : shown;
  return { el, open: !closed, listed: new Set(seen.map((r) => r.address)) };
}

// choosing a way shows activity that way, which takes a sidebar that is in sight
export function chooseView(value) {
  const now = shared("layout");
  const names = LAYOUTS.includes(now) ? LAYOUTS : [now];
  setShared(CLOSED, false);
  setShared(MODE, value === "replace" ? "activity" : "studio");
  const side = sideNow();
  if (side?.hidden) putSide(false);
  if (side && side.px < 160) run("layout.resize", { id: "sidebar", px: 272 });
  return changeSettings((s) => {
    const all = { ...(s.layouts ?? {}) };
    for (const name of names) all[name] = { ...(all[name] ?? {}), activity_view: value };
    return { ...s, layouts: all };
  });
}

// the rows of the menu on the eye
export function agentsMenu() {
  return [["below", "Below sessions"], ["replace", "In place of sessions"]]
    .map(([value, label]) => ({ label, current: value === viewChoice(), work: () => chooseView(value) }));
}
