// Single-line rows: 22px icon tile, title, right-aligned status or dim path.
// One header per machine (glyph, name, new session), then its groups from dactyl/groups.json, then ungrouped sessions.
// A session in a git worktree sits under the session of its repository.
import { View, div, svg } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { spaces, agents, panes, theme, run, openOverlay, shared, setShared, window, machines, home as userHome, appHome, readTextFile, writeTextFile, checking, layoutOptions, settings, focused, notify } from "herdr";
import { askRename } from "./dactyl-rename.js";
import { newField, field } from "./dactyl-field.js";
import { scrollbar } from "./dactyl-scrollbar.js";
import { stack, stackSize, Recency, watchUserPrograms, tabLabel, tabTip } from "./dactyl-icons.js";
import { activityCards } from "./dactyl-activity-cards.js";
import { Replies } from "./dactyl-reply.js";
import { Elastic } from "./dactyl-scroll.js";
import { markState } from "./dactyl-unread.js";
import { askClose } from "./dactyl-close.js";
import { tip } from "./dactyl-shortcut.js";
import { middleCloses, clickedTwice } from "./dactyl-tabclick.js";
import { eachOnce, listComing, tilde, unlistedSession, folderNow } from "./dactyl-bar.js";
import { rex, serverIdOf, serverName, serverOf, STATE_WORDS } from "./dactyl-rexhost.js";
import { pullTab, heldPane, aimRows } from "./dactyl-pull.js";
import { markedInto, heldInto, holdInto, startInto, dropInto, seenInto, staleInto, clearInto, aimInto, whyNotInto } from "./dactyl-into.js";
import { move } from "./dactyl-moves.js";
import { SLOP } from "./dactyl-tabdrag.js";
import { DragHold, openHeld } from "./dactyl-hold.js";
import { editGroups, regroup } from "./dactyl-groups.js";
import { Repos, dropPlan, editProjects, groupsOf, mark as setMark, nest, outMoves, projectsFile, readProjects, remembered } from "./dactyl-projects.js";
import { Slots, Hops, Folds, slot, gone, reduced, hidden, onSide } from "./dactyl-motion.js";
import { wake } from "./dactyl-repeat.js";
import { whole } from "./dactyl-retry.js";
import { drawnSpaces, drawnPanes } from "./dactyl-once.js";
import { windowButtons } from "./dactyl-winbuttons.js";
import { agentsList, AgentsSize, listSwapped, toggleInSidebar } from "./dactyl-agents-list.js";
import { agentStates, mostUrgent, lineOf, indicator, rowMark, deckMark, badged, thisComputer, asleep, reportOf, runsAgent } from "./dactyl-status.js";

const ROW_TILE = 24;
const ROW_H = 36;
const TAB_TILE = 18;
const TAB_H = 30;

const INDENT = 18;
const HEAD_H = 30;

const MOTION = 160;
// how long a first tab stands alone under its session before the new one joins it
const ALONE = MOTION + 80;

const pathLabel = (space, allPanes) => tilde(folderNow(space, panesByTab(allPanes)), userHome());

import { keyIsHere } from "./dactyl-blocks.js";
import { nextCommand } from "herdr";

function matchesFilter(space, needle, repo, folder) {
  if (!needle) return true;
  return [space.name, folder, repo?.name, ...(space.tabs ?? []).map((t) => t.name)].some((x) => String(x ?? "").toLowerCase().includes(needle));
}

// keyed by the list itself, as a closing row still draws from the list it was made with
const grouped = new WeakMap();
function panesByTab(allPanes) {
  if (!grouped.has(allPanes)) grouped.set(allPanes, Map.groupBy(allPanes, (p) => p.tab));
  return grouped.get(allPanes);
}

const groupOf = (section) => (section.startsWith("group-") ? section.slice(6) : null);

// what stands before the slash in a row's group. this computer's own sessions have nothing there, and only they have groups
const machineOf = (space) => (serverIdOf(space) ? `rex:${serverIdOf(space)}` : space.machine ?? "");

const takes = (from, kind, group) => from.kind === kind && (from.group === group || (kind === "space" && from.group.startsWith("/") && group.startsWith("/")));

export default class DactylStudioSidebar extends View {
  init(_props, cx) {
    this.elastic = new Elastic();
    this.agentsSize = new AgentsSize();
    this.replies = new Replies(cx, {
      leave: (_cx, gone) => gone || this.replies.back(),
      hide: () => { this.replies.back(); setShared("dactyl.sidebar.mode", "studio"); },
      scroll: (row) => this.elastic.handle.scroll_to_item(row),
    });
    cx.spawn(async (cx) => {
      for (;;) {
        const c = await nextCommand();
        if (c === "activity") toggleInSidebar();
        cx.notify();
      }
    });
    // Groups copied from Herdr's space folders (setup/import-herdr-folders.py), for this computer's spaces.
    this.groups = { list: [], of: {} };
    this.groupsRev = null;
    this.loadGroups(cx);
    this.repos = new Repos();
    this.folderOf = new Map();
    this.about = new Map();
    this.projects = { apart: {}, shut: {}, home: {} };
    this.loaded = {};
    this.ids = [];
    this.visible = [];
    this.drop = null;
    this.projectsRev = null;
    this.loadProjects(cx);
    this.recency = new Recency();
    this.hover = null;
    this.folded = new Map();
    this.hops = new Hops();
    this.folds = new Folds();
    this.lists = new Map();
    this.lone = new Map();
    this.alone = new Map();
    this.pressed = null;
    this.over = null;
    this.drag = new DragHold();
    this.carrying = false;
    this.keyed = false;
    this.carryKeys = cx.focus_handle();
    this.filterAt = shared("dactyl.sidebar.filter") ?? null;
    this.filtering = false;
    this.filter = newField(cx, { placeholder: "Filter sessions" });
    this.filter.on("change", (_e, cx) => cx.notify());
    this.filter.on("submit", (_e, cx) => {
      const [first] = this.visible;
      if (first) run("space.select", { id: first });
      this.endFilter(cx);
    });
    this.filter.on("blur", (_e, cx) => { if (!this.needle()) { this.filtering = false; cx.notify(); } });
    watchUserPrograms(cx);
  }

  needle() {
    return this.filtering ? this.filter.value().toLowerCase().trim() : "";
  }

  endFilter(cx) {
    this.filter.set_value("");
    this.filtering = false;
    this.filter.blur();
    cx.notify();
  }

  sessionPanes(space, allPanes) {
    const tabs = space.tabs ?? [];
    const activeTab = tabs.find((tb) => tb.active)?.id;
    return tabs.flatMap((tb) => panesByTab(allPanes).get(tb.id) ?? [])
      .sort((a, b) => (a.tab === activeTab ? 0 : 1) - (b.tab === activeTab ? 0 : 1));
  }

  repoOf(space) {
    return this.repos.of(this.folderOf.get(space.id));
  }

  // the session's own folder: a terminal that goes elsewhere does not move the row. only this computer's are read
  lookUp(list, cx) {
    this.folderOf = new Map(list.filter((s) => !machineOf(s)).map((s) => [s.id, s.folder]));
    if (!checking()) this.repos.look(new Set(this.folderOf.values()), cx);
  }

  loadProjects(cx) {
    cx.spawn(async (cx) => {
      try {
        this.projects = readProjects(await readTextFile(projectsFile()));
        this.loaded.projects = true;
      } catch {}
      cx.notify();
    });
  }

  // shown at once, and read again if it could not be saved
  saveProjects(change, cx) {
    change(this.projects);
    cx.notify();
    cx.spawn(async (cx) => {
      try {
        await editProjects(change);
      } catch (e) {
        notify({ title: "Not saved", body: String(e?.message ?? e), level: "error" });
        this.loadProjects(cx);
      }
    });
  }

  shutProject(key, cx) {
    const shut = !this.projects.shut[key];
    this.saveProjects((p) => setMark(p.shut, key, shut), cx);
  }

  // what letting the session go on that row would do. a row of another machine just takes its place
  plan(from, to) {
    if (this.about.get(from)?.unit) return dropPlan(from, to, this.ids, this.about);
    const all = eachOnce(spaces());
    const [a, b] = [from, to].map((id) => all.find((s) => s.id === id));
    return a && b && a !== b ? { moves: [{ id: from, index: b.index }], line: { id: to, edge: a.index < b.index ? "bottom" : "top" } } : null;
  }

  // a session let go on another row. a worktree let go outside its project stays out of it
  onto(from, space, section, cx) {
    const plan = this.plan(from.id, space.id);
    if (!plan) return;
    const move = () => { for (const m of plan.moves) run("space.move", m); };
    const dragged = this.about.get(from.id);
    const target = this.about.get(space.id);
    if (!dragged) return move();
    if (plan.leave || plan.join) this.saveProjects((p) => setMark(p.apart, from.id, Boolean(plan.leave)), cx);
    const desired = target.section;
    let group;
    // back in its project it follows its repository's group again, where that is where it was let go
    if (plan.join) group = desired === target.follows ? null : desired ?? "none";
    else if (plan.leave || dragged.section !== desired) group = desired;
    if (group === undefined || (this.groups.of[from.id] ?? null) === group) return move();
    this.toGroup(from.id, group, cx, move);
  }

  // what the session menu needs to know of a row
  menuFacts(id, project) {
    const about = this.about.get(id);
    if (!about) return {};
    const out = project === "in" ? { moves: outMoves(id, this.ids, this.about), group: about.section } : null;
    return { group: about.section, unfollow: about.follows ? "none" : null, ...(project ? { project } : {}), ...(out ? { out } : {}) };
  }

  // the group of each repository's session, for when it is closed
  remember(local, cx) {
    if (!this.loaded.groups || !this.loaded.projects || checking()) return;
    const home = remembered(local, (s) => this.repoOf(s), this.groups, this.projects.home);
    if (!home) return;
    this.projects.home = home;
    cx.spawn(async () => {
      try { await editProjects((p) => { p.home = home; }); } catch {}
    });
  }

  rowStack(space, allPanes, t, tucked) {
    const { programs } = this.recency.order(space.id, this.sessionPanes(space, allPanes));
    const ring = this.hover === space.id ? t.hover : space.active && (((space.tabs ?? []).length < 2 && !this.heldIn(space)) || this.isFolded(space)) ? t.raised : t.chrome;
    const dim = Boolean(space.machine) && machines().find((m) => m.name === space.machine)?.layout === "unavailable";
    const el = stack(programs.length ? programs : [null], ROW_TILE, { id: `stack-${space.id}`, ring, ...deckMark(this.hops.was.get(space.id), t), dim });
    const size = stackSize(ROW_TILE);
    return div().relative().w(size.w).h(ROW_H).flex_none()
      .child(this.hops.place(div().absolute().left(0), space.id, Math.round(ROW_H / 2 - size.frontCenter), tucked || reduced()).child(el));
  }

  renderRow(space, status, allPanes, t, section = "", leaving = false, tucked = false, at = {}) {
    // the row of a lone tab stands for that tab
    const lone = !leaving && !this.listsTabs(space) ? space.tabs?.[0]?.id : null;
    // with its tabs listed below, the shown tab carries the selection
    const active = Boolean(at.holds) || (space.active && (((space.tabs ?? []).length < 2 && !this.heldIn(space)) || this.isFolded(space)));
    const p = pathLabel(space, allPanes);
    const name = space.name ?? p ?? "session";
    const state = status?.state ?? null;
    // the agents list below says it already
    const line = this.listed?.has(status?.agent.address) ? "" : lineOf(state, status?.report);
    const hovered = !leaving && !this.pressed && this.hover === space.id;
    const urgent = state === "blocked" || state === "failed";
    // a loop in a zero-height row still repaints the window every frame
    const mark = tucked ? null : indicator(state, t);
    return this.reorderable(leaving, h_flex()
      .id(`space-${space.id}`)
      .w_full()
      .h(ROW_H)
      .px(8)
      .when(Boolean(at.nested), (el) => el.pl(8 + INDENT))
      .gap(10)
      .items_center()
      .rounded(14)
      .when(active, (el) => el.bg(t.raised))
      .hover((s) => s.bg(t.hover))
      .active((s) => s.bg(t.selected).opacity(0.9))
      .on_hover((h, cx) => { if (h) this.drag.leave(space.id, cx); this.hover = h ? space.id : this.hover === space.id ? null : this.hover; cx.notify(); })
      .when(!leaving && this.into?.over === space.id, (el) => el.child(this.target(space, t)))
      .child(this.rowStack(space, allPanes, t, tucked))
      .when(this.listsTabs(space), (el) => el.child(
        div().id(`fold-${space.id}`).size(18).flex_none().flex().items_center().justify_center().rounded(6).text_color(t.dim)
          .hover((s) => s.bg(t.hover).text_color(t.foreground))
          .tooltip(this.isFolded(space) ? "Show tabs" : "Hide tabs")
          .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
          .on_click((_e, cx) => { cx.stop_propagation(); if (!leaving) this.folded.set(space.id, !this.isFolded(space)); cx.notify(); })
          .child(svg(`mods/dactyl-studio-sidebar/${this.isFolded(space) ? "chevron-right" : "chevron-down"}.svg`).size(11))
      ))
      .child(div().flex_shrink(1).min_w(40).text_size(13).when(space.active, (e) => e.font_medium()).text_color(t.foreground).truncate().child(name))
      .child(div().flex_1().min_w(0).truncate().text_size(12)
        .text_color(state === "blocked" ? (t.needs ?? t.blocked) : state === "failed" ? t.failed : t.dim)
        .child(urgent || line ? line : at.nested && space.branch ? (name.includes(space.branch.replace(/\//g, "-")) ? "" : space.branch) : p))
      .when(Boolean(at.kids?.length), (el) => el.child(this.hideButton(space, at, t, leaving)))
      .when(Boolean(mark) && !hovered, (el) => el.child(mark))
      .when(hovered, (el) => el.child(
        div().id(`space-x-${space.id}`).size(18).flex_none().flex().items_center().justify_center().rounded(6).text_color(t.dim)
          .hover((h) => h.bg(t.hover).text_color(t.foreground))
          .tooltip(tip("Close session", space.active ? "space.close" : null))
          .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
          .on_click((_e, cx) => { cx.stop_propagation(); askClose("space.close", { id: space.id }); })
          .child(svg("mods/dactyl-studio-sidebar/x.svg").size(11))
      ))
      .when(Boolean(lone), (el) => middleCloses(el, lone, () => Boolean(this.pressed))), "space", space.id, `${machineOf(space)}/${section}`, space.index, t,
      (e) => (clickedTwice(space.id, e) ? askRename(space.id) : run("space.select", { id: space.id })),
      (from, cx) => this.onto(from, space, section, cx),
      () => this.menu("space", { id: space.id, ...this.menuFacts(space.id, at.project) }),
      { open: () => openHeld(spaces(), run, space.id), current: space.active });
  }

  // on the row of a repository's session: hides its worktrees, and says what they are doing while hidden
  hideButton(space, at, t, leaving) {
    const roll = at.shut ? rowMark(at.roll, t) : null;
    return h_flex().id(`worktrees-${space.id}`).h(18).px(3).gap(4).flex_none().items_center().rounded(6).text_size(11).text_color(t.dim)
      .hover((s) => s.bg(t.hover).text_color(t.foreground))
      .tooltip(at.shut ? "Show worktrees" : "Hide worktrees")
      .when(!at.shut && this.hover !== space.id, (e) => e.invisible())
      .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
      .on_click((_e, cx) => { cx.stop_propagation(); if (!leaving) this.shutProject(at.key, cx); })
      .when(Boolean(roll), (e) => e.child(roll))
      .when(at.shut, (e) => e.child(String(at.kids.length)))
      .child(svg(`mods/dactyl-studio-sidebar/${at.shut ? "chevron-right" : "chevron-down"}.svg`).size(10));
  }

  // worktrees of a repository with no session of its own here
  headRow(block, shut, roll, holds, t, leaving) {
    const mark = shut ? rowMark(roll, t) : null;
    return h_flex().id(`repo-${block.head}`).w_full().h(HEAD_H).px(8).gap(6).items_center().flex_none().text_color(t.dim)
      .when(holds, (e) => e.rounded(14).bg(t.raised).text_color(t.foreground))
      .hover((s) => s.text_color(t.foreground))
      // nothing is let go on a heading, so no line is left pointing elsewhere
      .on_mouse_move((_e, cx) => { if (this.pressed && this.over !== null) { this.over = null; cx.notify(); } })
      .on_click((_e, cx) => { if (!leaving) this.shutProject(block.key, cx); })
      .child(div().min_w(0).truncate().text_size(12).child(block.name))
      .child(svg(`mods/dactyl-studio-sidebar/${shut ? "chevron-right" : "chevron-down"}.svg`).size(10).flex_none())
      .child(div().flex_1())
      .when(shut, (e) => e.child(div().text_size(11).flex_none().child(String(block.kids.length))))
      .when(Boolean(mark), (e) => e.child(mark));
  }

  // one section as the list draws it, top to bottom, and what a drag needs to know of each row
  entries(sp, summaries, needle, section) {
    const out = [];
    const { apart, shut } = this.projects;
    const repoOf = (s) => (machineOf(s) ? null : this.repoOf(s));
    for (const block of nest(sp, repoOf, apart)) {
      // a filter looks inside hidden projects too
      const hidden = Boolean(block.kids.length && shut[block.key] && !needle);
      const roll = block.kids.length ? mostUrgent(block.kids.map((s) => summaries.get(s.id)).filter(Boolean))?.state : null;
      const holds = hidden && block.kids.some((s) => s.active);
      const heading = block.head ? `repo-${block.head}@${section}` : null;
      const first = heading ?? block.space.id;
      const last = hidden || !block.kids.length ? first : block.kids.at(-1).id;
      const unit = { head: block.space?.id ?? null, kids: block.kids.map((s) => s.id), key: block.key, first, last };
      const note = (s) => {
        if (machineOf(s)) return;
        const r = repoOf(s);
        this.about.set(s.id, { ...this.about.get(s.id), repo: r?.key ?? null, linked: Boolean(r?.linked), apart: Boolean(apart[s.id]), section, unit, hidden: false });
      };
      if (heading) out.push({ head: block, id: heading, shut: hidden, roll, holds });
      else {
        const project = repoOf(block.space)?.linked && apart[block.space.id] ? "out" : null;
        note(block.space);
        out.push({ space: block.space, at: { key: block.key, kids: block.kids, shut: hidden, roll, holds, project } });
      }
      for (const s of block.kids) {
        note(s);
        if (hidden) this.about.get(s.id).hidden = true;
        else out.push({ space: s, at: { nested: true, project: "in" } });
      }
    }
    return out;
  }

  // the line that says where a dragged session lands
  dropLine(el, id, t) {
    const line = this.pressed?.kind === "space" && this.over && this.over !== this.pressed.id ? this.drop?.line : null;
    if (line?.id !== id) return el;
    const bar = div().id("drop-line").absolute().left(8).right(8).h(2).rounded(1).bg(t.select ?? t.accent);
    return el.child(line.edge === "bottom" ? bar.bottom(0) : bar.top(0));
  }

  loadGroups(cx) {
    cx.spawn(async (cx) => {
      try {
        const g = JSON.parse((await readTextFile(`${appHome()}/dactyl/groups.json`)) ?? "null");
        this.groups = g && Array.isArray(g.list) ? { list: g.list, of: g.of ?? {} } : { list: [], of: {} };
        this.loaded.groups = true;
      } catch {}
      cx.notify();
    });
  }

  foldGroup(id, cx) {
    const g = this.groups.list.find((x) => x.id === id);
    if (!g) return;
    g.folded = !g.folded;
    cx.notify();
    const path = `${appHome()}/dactyl/groups.json`;
    cx.spawn(async () => {
      try {
        const before = await readTextFile(path);
        const data = JSON.parse(before ?? "null");
        const it = data?.list?.find((x) => x.id === id);
        if (!it) return;
        it.folded = g.folded;
        await writeTextFile(path, JSON.stringify(data, null, 2) + "\n", before);
      } catch {}
    });
  }

  toGroup(id, group, cx, then) {
    if (!spaces().some((s) => s.id === id)) return;
    const was = this.groups.of[id] ?? null;
    regroup(this.groups, id, group);
    cx.notify();
    cx.spawn(async (cx) => {
      try {
        await editGroups((g) => {
          if (group && group !== "none" && !g.list.some((x) => x.id === group)) throw new Error("The group is no longer there");
          regroup(g, id, group);
        });
        then?.();
      } catch (e) {
        regroup(this.groups, id, was);
        notify({ title: "Not saved", body: String(e?.message ?? e), level: "error" });
        this.loadGroups(cx);
      }
    });
  }

  blockHeight(space, cx) {
    const all = space.tabs ?? [];
    const first = this.firstAlone(space, cx);
    if (!this.listsTabs(space) || this.isFolded(space)) return ROW_H;
    return ROW_H + (first ? 1 : all.length + (this.heldIn(space) ? 1 : 0)) * TAB_H;
  }

  // two rows that appear at once read as two new tabs, so the one that was there comes out of the session's row first
  firstAlone(space, cx) {
    const tabs = space.tabs ?? [];
    if (!this.listsTabs(space)) {
      this.alone.delete(space.id);
      this.lone.set(space.id, tabs[0]?.id);
      return null;
    }
    const was = this.lone.get(space.id);
    this.lone.delete(space.id);
    if (tabs.length > 1 && tabs.some((t) => t.id === was) && !this.isFolded(space) && !reduced() && !hidden()) {
      const step = { id: was };
      this.alone.set(space.id, step);
      cx.timer.after(ALONE, (cx2) => {
        if (this.alone.get(space.id) === step) this.alone.delete(space.id);
        cx2.notify();
      });
    }
    return this.alone.get(space.id)?.id ?? null;
  }

  // a lone tab is its session's row, unless it was put away
  listsTabs(space) {
    const tabs = space.tabs ?? [];
    return tabs.length > 1 || tabs.some((t) => t.settled) || Boolean(this.heldIn(space));
  }

  // a pane pulled over the tabs of this session
  heldIn(space) {
    const held = heldPane();
    return held?.space === space.id ? held : null;
  }

  heldRow(held, t, indent = 0) {
    return h_flex().id("tab-held").opacity(this.into?.over ? 0 : 1).w_full().h(TAB_H).pl(26 + indent).pr(8).gap(8).items_center().flex_none().rounded(12).border(1).border_color(t.accent).bg(t.accent + "1F")
      .child(div().w(stackSize(TAB_TILE).w).flex_none().flex().justify_center().child(svg(held.icon ?? "mods/dactyl-pane-header/terminal.svg").size(13).text_color(t.muted)))
      .child(div().flex_1().min_w(0).truncate().text_size(12.5).text_color(t.foreground).child(held.name));
  }

  // the session a held tab or pane goes into
  target(space, t) {
    const box = div().id("into-here").absolute().left(0).top(0).right(0).bottom(0).rounded(14).border(1);
    return whyNotInto(this.into, space.id) ? box.border_color(t.border) : box.border_color(t.accent).bg(t.accent + "1F");
  }

  // a tab pressed here is on its way to another session, or to another place in its own
  carry(e, cx) {
    const p = this.pressed;
    if (this.carrying || p?.kind !== "tab" || Math.hypot(e.position.x - p.at.x, e.position.y - p.at.y) < SLOP) return;
    this.carrying = true;
    const waited = startInto({ tab: p.id }, p.group);
    if (waited) move(waited);
    cx.notify();
  }

  // after a draw: a marked session has been seen, and only over one does the sidebar need the keyboard, for escape
  drawn() {
    const late = this.into?.over && seenInto(this.into.over);
    if (late) move(late);
    const keys = this.carrying && Boolean(heldInto()?.over);
    if (keys === this.keyed) return;
    this.keyed = keys;
    if (keys) this.carryKeys.focus();
    else this.giveBack();
  }

  giveBack() {
    const pane = focused()?.pane;
    if (pane) run("pane.focus", { pane });
  }

  putDown(at, keys = true) {
    if (!this.carrying) return;
    this.carrying = false;
    const from = this.pressed?.at;
    const into = at && from ? dropInto(Math.hypot(at.x - from.x, at.y - from.y)) : holdInto(null);
    if (keys && this.keyed) this.giveBack();
    this.keyed = false;
    if (into) move(into);
  }

  menu(kind, target) {
    openOverlay({ mod: "dactyl-menu", kind: "popup", frame: "none", width: 230, height: 1, props: { kind, target } });
  }

  letGo(cx) {
    if (!this.pressed) return;
    this.pressed = null;
    this.over = null;
    cx.notify();
  }

  // press, move over another row that takes it, release: reorder. release in place: select
  // held: what a drag from another program opens here
  reorder(el, kind, id, group, index, t, select, move, menu, held) {
    const p = this.pressed;
    el = el.on_mouse_down("right", () => menu());
    // a session's line is drawn around the project it lands beside
    const target = kind !== "space" && p && takes(p, kind, group) && p.id !== id && this.over === id;
    return el.relative()
      .when(Boolean(p) && p.id === id && this.over !== id, (e) => e.opacity(0.5))
      .when(Boolean(target), (e) => e.child(
        div().absolute().left(8).right(8).h(2).rounded(1).bg(t.select ?? t.accent)
          .when(p.index < index, (line) => line.bottom(0))
          .when(p.index > index, (line) => line.top(0))
      ))
      .when(this.drag.lit === id, (e) => e.bg(t.selected).hover((s) => s.bg(t.selected)))
      .when(this.drag.id === id, (e) => e.on_window_mouse_move((ev, cx) => this.drag.track(id, ev, cx)))
      .when(Boolean(held), (e) => e.on_drop((_e, cx) => { this.drag.stop(cx); held.open(); }))
      .on_mouse_down("left", (e) => { this.pressed = { kind, id, group, index, at: e.position }; this.over = id; })
      .on_mouse_move((ev, cx) => {
        if (held) this.drag.move(id, ev.pressed_button, held.current ? null : held.open, cx);
        // let go outside the sidebar
        if (!ev.pressed_button) this.pressed = null;
        const cur = this.pressed;
        if (!cur) return;
        let over = takes(cur, kind, group) ? id : null;
        if (over && kind === "space" && cur.id !== id) {
          this.drop = this.plan(cur.id, id);
          if (!this.drop) over = null;
        }
        if (this.over !== over) { this.over = over; cx.notify(); }
      })
      .on_mouse_up("left", (e, cx) => {
        const from = this.pressed, over = this.over;
        this.pressed = null;
        this.over = null;
        if (from && from.id === id) select(e);
        else if (from && over === id && takes(from, kind, group)) move(from, cx);
        cx.notify();
      });
  }

  // a session let go on a group's name goes into that group
  intoGroup(el, section, t) {
    const key = `into-${section}`;
    const from = this.pressed;
    return el
      .when(Boolean(from) && this.over === key, (e) => e.rounded(8).bg(t.selected).text_color(t.foreground))
      .on_hover((h, cx) => { if (!h && this.over === key) { this.over = null; cx.notify(); } })
      .on_mouse_move((ev, cx) => {
        if (!ev.pressed_button) this.pressed = null;
        const cur = this.pressed;
        if (!cur) return;
        const over = takes(cur, "space", `/${section}`) && cur.group !== `/${section}` ? key : null;
        if (this.over !== over) { this.over = over; cx.notify(); }
      })
      .on_mouse_up("left", (_e, cx) => {
        const cur = this.pressed, over = this.over;
        if (!cur) return;
        this.pressed = this.over = null;
        if (over === key) this.toGroup(cur.id, groupOf(section), cx);
        cx.notify();
      });
  }

  isFolded(space) {
    return this.folded.get(space.id) ?? !space.active;
  }

  // a session's tabs, nested under its row, as rex's vertical tabs do
  tabRows(space, allPanes, t, cx, closing = false, tucked = false, unseen = false, indent = 0) {
    const tabs = space.tabs ?? [];
    const mine = this.byTab ?? new Map();
    const first = this.firstAlone(space, cx);
    const listed = this.listsTabs(space) ? [...tabs.filter((x) => !x.settled), ...tabs.filter((x) => x.settled)] : [];
    const shownTabs = first ? listed.filter((x) => x.id === first) : listed;
    const { tab_numbers: numbered, tab_icons: icons = true } = layoutOptions();
    const folded = this.isFolded(space);
    const clipped = this.folds.clips(space.id, folded, cx);
    const skip = unseen || this.folds.shut(space.id);
    const items = shownTabs.map((tab, at) => {
      const tabPanes = panesByTab(allPanes).get(tab.id) ?? [];
      if (skip) {
        // the focused program still moves to the front of its tab's icon
        if (tabPanes.some((p) => p.focused)) this.recency.order(tab.id, tabPanes);
        return { id: tab.id, size: TAB_H };
      }
      const summary = mostUrgent(agentStates(mine.get(tab.id) ?? []));
      const state = markState(summary?.state ?? (tab.status ?? null), Boolean(shared("dactyl.unread")?.[tab.id]));
      const line = lineOf(state, summary?.report);
      const telling = ["blocked", "failed", "working"].includes(state) ? line : null;
      const hint = [tabTip(tab, tabPanes[0]), telling].filter(Boolean).join("\n");
      const order = this.recency.order(tab.id, tabPanes);
      const away = tab.settled;
      // alone, it still wears the selection it had as the session's row
      const shown = space.active && (tab.active || Boolean(first)) && !away;
      const hovered = this.hover === tab.id;
      const ring = hovered ? t.hover : shown ? t.raised : t.chrome;
      // built per draw: a closing row is drawn again, and an element is taken only once
      const row = (leaving) => {
        const size = stackSize(TAB_TILE);
        const mark = tucked || folded ? null : indicator(state, t, 6);
        const icon = div().relative().w(size.w).h(TAB_H).flex_none().child(div().absolute().left(0).top(Math.round(TAB_H / 2 - size.frontCenter))
          .child(stack(order.programs.length ? order.programs : [null], TAB_TILE, { id: `tabstack-${tab.id}`, ring, ...deckMark(state, t) })));
        return this.reorderable(leaving, h_flex().id(`tab-${tab.id}`).w_full().h(TAB_H).pl(26 + indent).pr(8).gap(8).items_center().flex_none().rounded(12)
        .when(shown, (el) => el.bg(t.raised))
        .hover((s) => s.bg(t.hover))
        .on_hover((h, cx) => { if (h) this.drag.leave(tab.id, cx); this.hover = h ? tab.id : this.hover === tab.id ? null : this.hover; cx.notify(); })
        .when(Boolean(numbered), (el) => el.child(div().w(14).flex_none().text_size(11).text_color(t.dim).child(away ? "" : String(at + 1))))
        .when(icons, (el) => el.child(away ? icon.opacity(0.45) : icon))
        .child(div().flex_1().min_w(0).truncate().text_size(12.5).text_color(shown ? t.foreground : away ? t.dim : t.muted).child(tabLabel(tab, tabPanes[0])))
        .when(away, (el) => el.child(div().flex_none().text_size(11).text_color(t.dim).child("put away")))
        .when(Boolean(hint), (el) => el.tooltip(hint))
        .when(Boolean(mark), (el) => el.child(mark))
        .when(away, (el) => el.child(
          div().id(`tab-back-${tab.id}`).size(18).flex_none().flex().items_center().justify_center().rounded(6).text_color(t.muted)
            .hover((h) => h.bg(t.hover).text_color(t.foreground))
            .tooltip("Bring back")
            .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
            .on_click((_e, cx) => { cx.stop_propagation(); run("tab.unsettle", { id: tab.id }); })
            .child(svg("mods/dactyl-studio-sidebar/undo.svg").size(12))))
        .child(
          div().id(`tab-x-${tab.id}`).size(18).flex_none().flex().items_center().justify_center().rounded(6).text_color(t.dim)
            .when(!hovered, (e) => e.invisible())
            .hover((h) => h.bg(t.hover).text_color(t.foreground))
            .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
            .tooltip(tip("Close tab", "tab.close"))
            .on_click((_e, cx) => { cx.stop_propagation(); if (!closing) askClose("tab.close", { id: tab.id }); })
            .child(svg("mods/dactyl-studio-sidebar/x.svg").size(11))
        ).when(!leaving, (el) => middleCloses(el, tab.id, () => Boolean(this.pressed))), "tab", tab.id, space.id, tab.index, t,
        (e) => {
          if (clickedTwice(tab.id, e)) return run("tab.rename", { id: tab.id });
          if (!space.active) run("space.select", { id: space.id });
          run("tab.select", { id: tab.id });
        },
        (from) => run("tab.move", { id: from.id, index: tab.index }),
        () => this.menu("tab", { id: tab.id, space: space.id }),
        away ? null : { open: () => openHeld(spaces(), run, space.id, tab.id), current: space.active && tab.active });
      };
      return { id: tab.id, data: (leaving) => row(leaving || closing), size: TAB_H };
    });
    const held = this.heldIn(space);
    const open = shownTabs.filter((x) => !x.settled).map((x) => x.id);
    if (held) items.splice(open.indexOf(held.after) + 1, 0, { id: "held", data: () => this.heldRow(held, t, indent), size: TAB_H });
    // the first row is not faded in: the opening height uncovers it from under the session's row
    const rows = this.slotted(`tabs-${space.id}`, "", items, cx, folded || closing || unseen || Boolean(first), skip);
    return [div().id(`tabs-${space.id}`).w_full().flex_none().when(clipped || Boolean(first), (e) => e.overflow_hidden())
      .h(folded ? 0 : items.length * TAB_H)
      .when(Boolean(held) && !folded, (e) => e.on_window_mouse_move((ev) => aimRows(open, TAB_H * (Number(settings()?.zoom) || 1), ev))).when(!reduced(), (e) => e.transition("height", { duration: MOTION, easing: "ease-out" })).children(rows)];
  }

  // rows that open, close and slide; each item's data draws it
  slotted(key, scope, items, cx, still = false, skip = false) {
    if (!this.lists.has(key)) this.lists.set(key, new Slots());
    const slots = this.lists.get(key);
    // a skipped item has nothing to draw it, so the next draw takes the list as it is
    const list = slots.update(scope, items, cx, still || slots.skipped || reduced() || hidden());
    slots.skipped = skip;
    if (skip) return [];
    return list.map((entry) =>
      slot(div().id(`slot-${entry.id}`).w_full().flex_none(), slots, entry, "h").child(entry.data(gone(entry))));
  }

  reorderable(leaving, el, ...rest) {
    return leaving ? el : this.reorder(el, ...rest);
  }

  // the bar takes the shown session's tabs back while they are folded away here
  tellBar() {
    const active = drawnSpaces().find((s) => s.active);
    const about = active ? this.about.get(active.id) : null;
    const group = active && !active.machine ? this.groups.list.find((g) => g.id === (about?.group ?? this.groups.of[active.id])) : null;
    const id = unlistedSession(active, Boolean(active) && this.isFolded(active), Boolean(group?.folded || about?.hidden));
    if (!checking() && (shared("dactyl.sidebar.unlisted") ?? null) !== id) setShared("dactyl.sidebar.unlisted", id);
  }

  render(cx) {
    return whole(this, cx, () => this.draw(cx));
  }

  draw(cx) {
    const t = theme();
    wake(cx);
    const activity = listSwapped();
    const rev = shared("dactyl.groups.rev") ?? null;
    if (rev !== this.groupsRev) { this.groupsRev = rev; this.loadGroups(cx); }
    const projectsRev = shared("dactyl.projects.rev") ?? null;
    if (projectsRev !== this.projectsRev) { this.projectsRev = projectsRev; this.loadProjects(cx); }
    const asked = shared("dactyl.sidebar.filter") ?? null;
    if (asked !== this.filterAt) {
      this.filterAt = asked;
      this.filtering = true;
      cx.timer.after(30, () => this.filter.focus());
    }
    this.into = markedInto();
    if (staleInto()) cx.timer.after(0, () => { if (staleInto()) clearInto(); });
    const over = this.into?.over;
    if ((over && this.into.seen !== over) || this.keyed !== (this.carrying && Boolean(over))) cx.timer.after(0, () => this.drawn());
    const needle = this.needle();
    const everywhere = eachOnce(drawnSpaces());
    const allPanes = drawnPanes();
    this.lookUp(everywhere, cx);
    const local = everywhere.filter((s) => !machineOf(s));
    this.ids = local.map((s) => s.id);
    this.remember(local, cx);
    const { shown: shownIn, follows } = groupsOf(local, (s) => this.repoOf(s), this.groups, this.projects.apart, this.projects.home);
    this.about = new Map(local.map((s) => [s.id, { group: shownIn.get(s.id), follows: follows.get(s.id) ?? null }]));
    this.visible = [];
    const list = everywhere.filter((s) => matchesFilter(s, needle, this.repoOf(s), folderNow(s, panesByTab(allPanes))));
    const agentList = agents();
    const agentsBySpace = new Map();
    this.byTab = new Map();
    for (const a of agentList) {
      if (a.tab) this.byTab.set(a.tab, [...(this.byTab.get(a.tab) ?? []), a]);
      if (!a.space) continue;
      const arr = agentsBySpace.get(a.space) ?? [];
      arr.push(a);
      agentsBySpace.set(a.space, arr);
    }
    const summaries = new Map();
    for (const s of list) {
      const sum = mostUrgent(agentStates(agentsBySpace.get(s.id) ?? []));
      summaries.set(s.id, sum);
      const now = sum?.state ?? null;
      this.hops.see(s.id, now, cx, reduced() || hidden());
    }
    const section = activity ? null : agentsList(t, this.agentsSize);
    this.listed = section?.listed;
    const byMachine = new Map();
    for (const s of list) {
      const key = machineOf(s);
      const arr = byMachine.get(key) ?? [];
      arr.push(s);
      byMachine.set(key, arr);
    }
    const rows = [];
    let first = true;
    const here = thisComputer(cx);
    for (const [mkey, arr] of byMachine) {
      // every machine gets the same header: its glyph, its name, new session on it
      const rexId = serverIdOf(arr[0]);
      const rexState = rexId ? serverOf(arr[0]).state : null;
      rows.push(
        h_flex().id(`machine-${mkey || "local"}`).w_full().h(32).px(4).gap(4).items_center().flex_none().when(!first, (e) => e.mt(14))
          .child(div().size(32).flex_none().flex().items_center().justify_center()
            .child(svg(`mods/dactyl-studio-sidebar/${mkey ? "server" : here.laptop ? "laptop" : "studio"}.svg`).size(16).text_color(t.muted)))
          .child(div().flex_1().min_w(0).truncate().text_size(13).font_semibold().text_color(t.foreground).child(rexId ? serverName(rexId) : mkey || (here.pending ? "" : here.name || "This computer")))
          .when(Boolean(rexState) && rexState !== "connected", (e) => e.child(div().flex_none().text_size(12).text_color(t.dim).child(STATE_WORDS[rexState] ?? rexState)))
          .child(
            h_flex().id(`new-${mkey || "local"}`).size(32).flex_none().items_center().justify_center().rounded(8).text_color(t.muted)
              .hover((s2) => s2.bg(t.hover).text_color(t.foreground))
              .tooltip(tip("New session", rexId || mkey || !keyIsHere(everywhere) ? null : "space.new"))
              .on_click(() => (rexId ? rex("new-session", rexId).catch(() => {}) : run("space.new", { machine: mkey || "" })))
              .on_mouse_down("right", (_e, cx) => {
                cx.stop_propagation();
                openOverlay({ mod: "dactyl-menu", kind: "popup", frame: "none", width: 230, height: 1, props: { kind: "open", target: { place: "session", ...(rexId ? { rex: rexId } : mkey ? { machine: mkey } : {}) } } });
              })
              .child(svg("mods/dactyl-studio-sidebar/plus.svg").size(17))
          )
      );
      first = false;
      const sections = new Map();
      if (!mkey) {
        for (const g of this.groups.list) sections.set(`group-${g.id}`, { name: g.name, color: g.color, spaces: [] });
      }
      for (const s of arr) {
        const g = mkey ? undefined : shownIn.get(s.id);
        const k = g && sections.has(`group-${g}`) ? `group-${g}` : "ungrouped";
        if (!sections.has(k)) sections.set(k, { name: null, color: null, spaces: [] });
        sections.get(k).spaces.push(s);
      }
      for (const [k, { name, spaces: sp }] of sections) {
        const body = `${mkey}-${k}-body`;
        // a session that just left is still closing here
        if (!sp.length && !this.lists.get(body)?.list.length) continue;
        const gid = name ? k.slice(6) : null;
        const folded = Boolean(gid) && Boolean(this.groups.list.find((x) => x.id === gid)?.folded);
        if (name) {
          const roll = folded ? mostUrgent(sp.map((s) => summaries.get(s.id)).filter(Boolean)) : null;
          const mark = roll ? rowMark(roll.state, t) : null;
          rows.push(
            this.intoGroup(h_flex().id(`${mkey}-${k}`), k, t).w_full().h(34).px(8).pt(8).pb(4).gap(6).items_center().flex_none()
              .text_color(t.dim).hover((s) => s.text_color(t.foreground))
              .on_mouse_down("right", () => this.menu("group", { id: gid }))
              .on_click((_e, cx) => this.foldGroup(gid, cx))
              .child(div().text_size(11.5).child(name))
              .child(svg(`mods/dactyl-studio-sidebar/${folded ? "chevron-right" : "chevron-down"}.svg`).size(10).flex_none())
              .child(div().flex_1())
              .when(folded, (e) => e.child(div().text_size(11).flex_none().child(String(sp.length))))
              .when(Boolean(mark), (e) => e.child(mark))
          );
        } else {
          rows.push(div().id(`${mkey}-${k}`).w_full().h(sections.size > 1 ? 12 : 0).flex_none());
        }
        const clipped = this.folds.clips(body, folded, cx);
        const unseen = activity || this.folds.shut(body);
        const drawn = this.entries(sp, summaries, needle, gid);
        if (!folded) this.visible.push(...drawn.filter((entry) => entry.space).map((entry) => entry.space.id));
        const items = drawn.map((entry) => {
          if (entry.head) {
            return { id: `repo-${entry.head.head}`, size: HEAD_H, data: (leaving) => this.dropLine(div().relative().w_full(), entry.id, t)
              .child(this.headRow(entry.head, entry.shut, entry.roll, entry.holds, t, leaving)) };
          }
          const { space, at } = entry;
          return {
            id: space.id,
            size: this.blockHeight(space, cx),
            data: (leaving) => {
              const el = div().id(`session-${space.id}`).relative().w_full()
                .when(Boolean(this.into) && !leaving && !folded, (e) => e.on_window_mouse_move((ev) => aimInto(space.id, ev, this.listAt)))
                .children([
                  this.renderRow(space, summaries.get(space.id), allPanes, t, k, leaving, folded, at),
                  ...this.tabRows(space, allPanes, t, cx, leaving, folded, unseen, at.nested ? INDENT : 0),
                ]);
              return leaving ? el : this.dropLine(el, space.id, t);
            },
          };
        });
        const inner = this.slotted(body, needle, items, cx, folded || activity);
        const full = items.reduce((n, item) => n + item.size, 0);
        rows.push(div().id(body).w_full().flex_none().when(clipped, (e) => e.overflow_hidden())
          .h(folded ? 0 : full).when(!reduced(), (e) => e.transition("height", { duration: MOTION, easing: "ease-out" })).children(inner));
      }
    }
    this.tellBar();
    if (!list.length && (needle || !listComing(machines()))) rows.push(asleep(t, needle ? "No matches" : "No sessions yet"));
    // activity replaces the list with one card per reporting agent, grouped by state
    if (activity) this.replies.wake(cx);
    if (activity) rows.splice(0, rows.length, ...activityCards(t, this, undefined, undefined, cx));
    // Footer: theme, spacer, search, activity
    const blocked = agentList.filter((a) => a.status === "blocked" && !runsAgent(reportOf(a.address))).length;
    const footBtn = (id, icon, name, action, badge, on) =>
      h_flex().id(id).size(32).items_center().justify_center().rounded(8).text_color(on ? t.foreground : t.muted).when(Boolean(on), (e) => e.bg(t.raised))
        .hover((s) => s.bg(t.hover).text_color(t.foreground))
        .tooltip(name).on_click(action).child(badged(svg(`mods/dactyl-studio-sidebar/${icon}.svg`).size(16), badge ? (t.needs ?? t.blocked) : null, on ? t.raised : t.chrome));
    const footer = (
      h_flex().id("studio-footer").w_full().h(32).px(4).gap(4).items_center().flex_none().mt(6)
        .child(footBtn("f-theme", "theme", "Theme", () => this.menu("theme", {}), false))
        .child(footBtn("f-settings", "settings", tip("Settings", "mod.open", { name: "dactyl-settings" }), () => run("mod.open", { name: "dactyl-settings" }), false))
        .child(div().flex_1())
        .child(footBtn("f-search", window()?.platform === "macos" ? "command" : "search", tip("Command palette", "mod.open", { name: "dactyl-palette" }), () => run("mod.open", { name: "dactyl-palette" }), false))
        .child(footBtn("f-activity", "eye", tip("Activity", "dactyl-topbar.activity"), toggleInSidebar, blocked > 0 && !section?.open, activity || section?.open).on_mouse_down("right", () => this.menu("agents", {})))
    );
    this.recency.schedule(cx);
    // the layout pads the sidebar by 10, so a 32 px header centres on the 52 px top bar
    // macos draws its window buttons over the window's top left corner
    const corner = layoutOptions().sidebar !== "right";
    const lights = window()?.platform === "macos" && corner;
    const controls = corner ? windowButtons(t, "left") : null;
    const panel = v_flex().id("dactyl-studio").relative().size_full().pt(lights || controls ? 44 : 10).px(12).pb(12).gap(0)
      .on_window_mouse_move((e, cx) => {
        const taken = e.pressed_button === "left" && this.pressed?.kind === "tab" && pullTab(this.pressed, e);
        if (taken || e.pressed_button !== "left") { this.putDown(null, !taken); this.letGo(cx); } else this.carry(e, cx);
      })
      // nothing is inside a zero sized box, so every press in the window reaches it
      .child(div().id("studio-presses").absolute().size(0).track_focus(this.carryKeys)
        .on_key_down((e, cx) => {
          if (e.key !== "escape" || !this.carrying) return;
          cx.stop_propagation();
          this.putDown(null);
          this.letGo(cx);
        })
        .on_mouse_down_out((_e, cx) => this.drag.press(cx))
        .on_window_mouse_up("left", (e, cx) => {
          this.drag.release(cx);
          this.putDown(e.position);
          // the row under the pointer has its turn first
          const was = this.pressed;
          if (was) cx.timer.after(0, (cx) => { if (this.pressed === was) this.letGo(cx); });
        }))
      .when(Boolean(controls), (e) => e.child(controls.absolute().top(13).left(12)))
      .when(this.filtering && !activity, (e) => e.child(
        h_flex().id("studio-filter").w_full().h(32).px(10).mb(6).gap(8).items_center().flex_none().rounded(8).bg(t.background)
          .on_key_down((ev, cx) => {
            if (ev.key !== "escape") return;
            cx.stop_propagation();
            this.endFilter(cx);
          })
          .child(svg("mods/dactyl-studio-sidebar/search.svg").size(14).flex_none().text_color(t.dim))
          .child(field(t, this.filter))))
      .child(div().id("studio-view").flex_1().min_h(0).relative()
        .on_window_mouse_move((e) => { this.listAt = e.bounds; })
        .when(activity, (e) => this.replies.attach(e))
        .child(scrollbar("studio-list", this.elastic.attach(v_flex().id("studio-list").flex_1().min_h(0).overflow_y_scroll()).children(this.elastic.rows(rows)), true, 8).size_full()))
      .when(Boolean(section), (e) => e.child(section.el))
      .child(footer);
    return div().relative().size_full().overflow_hidden().bg(t.chrome).child(onSide(panel));
  }
}
