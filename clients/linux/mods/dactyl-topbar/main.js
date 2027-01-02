import { View, div, svg } from "gpui-kit";
import { h_flex, ScrollHandle } from "gpui-base";
import { spaces, panes, agents, machines, theme, run, openOverlay, window, setShared, shared, nextCommand, checking, focused, layoutOptions, settings, setWindowTitle } from "herdr";
import { mismatched } from "./dactyl-look.js";
import { settle, wanted } from "./dactyl-wear.js";
import { TerminalColors } from "./dactyl-colors.js";
import { deck, deckWidth, Recency, watchUserPrograms, tabLabel, tabTip, asBlock } from "./dactyl-icons.js";
import { thisComputer, agentStates, mostUrgent, indicator, deckMark, badged, below, placeAt, watchHeld } from "./dactyl-status.js";
import { closePopup, wasDismissed, forgetPopups } from "./dactyl-popup.js";
import { watchTelemetry } from "./dactyl-telemetry.js";
import { welcomeOnce, WelcomeWatch, covered } from "./dactyl-welcome.js";
import { followOptions } from "./dactyl-arrange.js";
import { barHidden, settleReveals } from "./dactyl-reveal.js";
import { watchUpdates } from "./dactyl-update.js";
import { watchMissed } from "./dactyl-missed.js";
import { NewsOffer } from "./dactyl-news.js";
import { watchStar, openStar } from "./dactyl-star.js";
import { Layers } from "./dactyl-layers.js";
import { watchBlocks, restartAndOpen } from "./dactyl-blockopen.js";
import { KeyCommands } from "./dactyl-keys.js";
import { openLink } from "./dactyl-web.js";
import { holdSizes, letSizes } from "./dactyl-command.js";
import { SelectionWatch } from "./dactyl-selection.js";
import { MouseCopies } from "./dactyl-copied.js";
import { ASKED } from "./dactyl-reply.js";
import { markState } from "./dactyl-unread.js";
import { askClose } from "./dactyl-close.js";
import { tip, loadPreset } from "./dactyl-shortcut.js";
import { middleCloses, clickedTwice } from "./dactyl-tabclick.js";
import { TabPlaces } from "./dactyl-tabwatch.js";
import { folderName, listComing, tabsInBar } from "./dactyl-bar.js";
import { serverIdOf, serverName, watchServers } from "./dactyl-rexhost.js";
import { DragHold, openHeld } from "./dactyl-hold.js";
import { Drops } from "./dactyl-drops.js";
import { transfer, watchTransfers } from "./dactyl-transfers.js";
import { TabDrag, hiddenAt } from "./dactyl-tabdrag.js";
import { pullTab, heldPane, holdPane, aimBar } from "./dactyl-pull.js";
import { heldInto, holdInto, startInto, dropInto, clearInto } from "./dactyl-into.js";
import { move } from "./dactyl-moves.js";
import { Slots, Hops, slot, gone, reduced, hidden, watchSystemMotion, toggleSide, sliding, endSlide, mendSide, sideNow, sideShown } from "./dactyl-motion.js";
import { repeat, wake } from "./dactyl-repeat.js";
import { whole } from "./dactyl-retry.js";
import { drawnSpaces, drawnPanes } from "./dactyl-once.js";
import { windowButtons, buttonsAt, watchButtons, glass, pill } from "./dactyl-winbuttons.js";
import { useOwnName } from "./names.js";
import { uncovered } from "./dactyl-tabs.js";
import { SideFold, barRoom, widthToOpen } from "./dactyl-fit.js";
import { listSwapped, viewChoice } from "./dactyl-agents-list.js";

const DECK_H = 20;

const TAB_H = 34;
const HELD_W = 144;

let barWidth = 0;

// the core here does not set the size of a terminal on another machine
function allHere() {
  const tab = spaces().find((s) => s.active)?.tabs?.find((t) => t.active)?.id;
  return !panes().some((p) => p.tab === tab && String(p.terminal ?? "").includes("/"));
}

function toggleSidebar(cx) {
  const side = sideNow();
  if (!side) return;
  if (!side.hidden && side.px < 160) return run("layout.resize", { id: "sidebar", px: 272 });
  cx.spawn(async (cx) => {
    const held = !reduced() && allHere() && await holdSizes();
    const side = sideNow();
    if (!side) return held && letSizes(held);
    const zoom = Number(settings()?.zoom) || 1;
    toggleSide(cx, barWidth / zoom, side.hidden ? widthToOpen(side.px) : side.px, zoom, held);
  });
}

// beside the sidebar, for a popup with no control to go under
function besideSidebar() {
  const px = sideNow()?.px ?? 272;
  const wide = (globalThis.window?.viewport_size?.()?.width ?? 0) / (Number(settings()?.zoom) || 1);
  return placeAt(layoutOptions().sidebar === "right" ? Math.max(8, wide - px - 328) : px + 8, 60);
}

// from a key, activity takes the keyboard: the first press goes there, the next one leaves.
// the rows below the sessions take no answers, so there the key opens the popup that does
function toggleActivity(keyed) {
  if (keyed) setShared(ASKED, Date.now());
  if (sideShown() && viewChoice() === "replace") {
    const shown = listSwapped();
    if (!(shown && keyed)) setShared("dactyl.sidebar.mode", shown ? "studio" : "activity");
    return;
  }
  if (closePopup("dactyl-activity")) return;
  openOverlay({ mod: "dactyl-activity", kind: "popup", frame: "none", width: 320, at: sideShown() ? besideSidebar() : below(activityAt, 320, "right") });
}

function focusFilter(cx) {
  if (!sideShown()) toggleSidebar(cx);
  if ((shared("dactyl.sidebar.mode") ?? "studio") === "activity") setShared("dactyl.sidebar.mode", "studio");
  setShared("dactyl.sidebar.filter", Date.now());
}

let activityAt = null;

const switcherOpen = () => Date.now() - (Number(shared("dactyl.switcher.alive")) || 0) < 1000;

const soft = (el) => glass() ? el.rounded_full() : el.rounded(8);

export default class DactylTopbar extends View {
  init(_props, cx) {
    if (!checking()) setWindowTitle("Dactyl");
    forgetPopups();
    if (!checking()) { holdPane(null); clearInto(); }
    this.fold = new SideFold();
    this.places = new TabPlaces();
    repeat(cx, 450, (cx) => {
      if (!checking()) mendSide();
      this.fold.resized();
      const open = switcherOpen();
      if (open !== this.switcherWas) { this.switcherWas = open; cx.notify(); }
    });
    const want = shared("dactyl.sidebar.state");
    const have = sideNow();
    if (!checking() && endSlide()) this.adoptUntil = Date.now() + 1500;
    else if (want && have && !checking()) {
      if (Boolean(want.hidden) !== have.hidden) run(want.hidden ? "layout.hide" : "layout.show", { id: "sidebar" });
      if (Number(want.px) && want.px !== have.px) run("layout.resize", { id: "sidebar", px: want.px });
      this.adoptUntil = Date.now() + 1500;
    }
    this.keys = new KeyCommands();
    this.selections = new SelectionWatch();
    this.copies = new MouseCopies();
    this.layers = new Layers();
    this.colors = new TerminalColors();
    this.slots = new Slots();
    this.hops = new Hops();
    const first = welcomeOnce(cx);
    this.welcome = new WelcomeWatch();
    this.news = new NewsOffer();
    if (first) {
      watchSystemMotion(cx);
      watchButtons(cx);
      this.news.start(cx, true);
    }
    this.recency = new Recency();
    this.hoverTab = null;
    this.drag = new DragHold();
    this.drops = new Drops();
    this.tabDrag = new TabDrag();
    this.tabKeys = cx.focus_handle();
    this.tabScroll = ScrollHandle.new();
    watchUserPrograms(cx);
    watchServers(cx);
    cx.spawn(useOwnName);
    if (!checking()) cx.spawn(loadPreset);
    // each of these runs a command at once, which puts off the first drawing of the terminal
    cx.spawn(async (cx) => {
      await cx.sleep(1000);
      if (!first) {
        watchSystemMotion(cx);
        watchButtons(cx);
        this.news.start(cx, false);
      }
      watchTelemetry(cx, { ask: !first });
      watchUpdates(cx);
      watchMissed(cx);
      watchHeld(cx);
      watchStar(cx);
      watchBlocks(cx);
      watchTransfers(cx);
      this.keys.rex.watch(cx);
    });
    cx.spawn(async (cx) => {
      for (;;) {
        const c = await nextCommand();
        if (c === "restart_block") { cx.spawn(async () => restartAndOpen()); continue; }
        if (c?.startsWith("open_url:")) { cx.spawn(async (cx) => openLink(c.slice(9), cx)); continue; }
        if (c?.startsWith("watch_selection:")) { this.selections.watch(c.slice(16), cx); continue; }
        if (c?.startsWith("transfer:")) { cx.spawn(async () => transfer(JSON.parse(c.slice(9)))); continue; }
        if (c === "star") { openStar(cx); continue; }
        if (c === "activity") toggleActivity(true);
        if (c === "layout") toggleSidebar(cx);
        if (c === "filter") focusFilter(cx);
        this.keys.run(c, cx);
        cx.notify();
      }
    });
  }

  // window pixels, as sizes and pointer positions are
  tabsAt() {
    const list = this.slots.list.filter((e) => !gone(e) && e.id !== "held");
    return {
      ids: list.map((e) => e.id),
      widths: list.map((e) => (this.slots.sizes.get(e.id) ?? 0) * (Number(settings()?.zoom) || 1)),
      offset: this.tabScroll.offset().x * (Number(settings()?.zoom) || 1),
    };
  }

  showTab(id) {
    const index = this.slots.list.findIndex((e) => e.id === id);
    if (index >= 0) this.tabScroll.scroll_to_item(index);
  }

  dragTab(e, cx) {
    const was = this.tabDrag.on;
    if (this.tabDrag.move(e)) {
      // escape only reaches the bar while it has the keyboard
      this.tabKeys.focus();
      const waited = startInto({ tab: this.tabDrag.id }, this.tabDrag.space);
      if (waited) move(waited);
      this.scrollTabs(cx);
    }
    if (this.tabDrag.on && pullTab({ id: this.tabDrag.id }, e)) this.tabDrag.stop();
    else if (was && !this.tabDrag.on) this.endTabDrag();
    if (was || this.tabDrag.on) cx.notify();
  }

  // for as long as the drag lasts, an end of the bar with more tabs behind it moves them into view
  scrollTabs(cx) {
    const turn = (this.scrollTurn = (this.scrollTurn ?? 0) + 1);
    cx.spawn(async (cx) => {
      for (;;) {
        await cx.sleep(200);
        const { on, at } = this.tabDrag;
        if (!on || turn !== this.scrollTurn) return;
        const { widths, offset } = this.tabsAt();
        const next = at?.inside ? hiddenAt(widths, offset, at.view, at.x) : null;
        if (next === null) continue;
        this.tabScroll.scroll_to_item(next);
        cx.notify();
        await cx.sleep(30);
        cx.notify();
      }
    });
  }

  dropTab(cx) {
    if (this.tabDrag.id === null) return;
    const was = this.tabDrag.on;
    const space = spaces().find((s) => s.active);
    const into = was ? dropInto() : null;
    const to = this.tabDrag.drop(space?.id, space?.tabs ?? []);
    if (was) this.endTabDrag();
    if (into) move(into);
    if (to) run("tab.move", to);
    cx.notify();
  }

  endTabDrag() {
    holdInto(null);
    const pane = focused()?.pane;
    if (pane) run("pane.focus", { pane });
  }

  showZoom(cx) {
    const zoom = Math.round((Number(settings()?.zoom) || 1) * 100);
    if (this.zoom !== undefined && zoom !== this.zoom) {
      const turn = (this.zoomTurn = (this.zoomTurn ?? 0) + 1);
      this.zoomNote = `${zoom}%`;
      cx.spawn(async (cx) => {
        await cx.sleep(1500);
        if (turn !== this.zoomTurn) return;
        this.zoomNote = null;
        cx.notify();
      });
    }
    this.zoom = zoom;
  }

  keepLook(cx) {
    const layout = shared("layout");
    const t = theme();
    const seen = `${layout} ${t.background} ${t.chrome}`;
    const broken = mismatched(layout, t) && this.mended !== seen;
    if (this.settling || checking() || !(wanted() || broken)) return;
    this.settling = true;
    // a mismatch that could not be mended is not tried again and again
    if (broken && !wanted()) this.mended = seen;
    cx.spawn(async (cx) => {
      try { await settle(cx); } finally {
        this.settling = false;
        if (!mismatched(shared("layout"), theme())) this.mended = null;
        cx.notify();
      }
    });
  }

  render(cx) {
    return whole(this, cx, () => this.draw(cx));
  }

  draw(cx) {
    const t = theme();
    wake(cx);
    this.showZoom(cx);
    this.keepLook(cx);
    this.colors.observe(cx);
    this.keys.observe();
    this.layers.observe(cx);
    this.welcome.see(cx);
    const options = JSON.stringify([shared("layout"), layoutOptions()]);
    if (options !== this.options && !checking()) {
      this.options = options;
      cx.spawn(async () => { settleReveals(); followOptions(); });
    }
    const list = drawnSpaces();
    const active = list.find((s) => s.active);
    const allPanes = drawnPanes();
    if (!checking()) this.places.follow(drawnSpaces(), allPanes, cx);
    const sideOpen = sideShown();
    const tabs = active?.tabs ?? [];
    const activeTab = tabs.find((tb) => tb.active) ?? tabs[0];
    const lead = activeTab ? allPanes.find((p) => p.tab === activeTab.id) : null;
    const here = thisComputer(cx);
    const rexId = serverIdOf(active);
    const machineName = (m) => (rexId ? serverName(rexId) : m ? m : here.pending ? "" : here.laptop ? "This laptop" : "This computer");
    const project = active?.name ?? (active?.folder ? folderName(active.folder) : listComing(machines()) ? "" : "session");
    const inBar = tabsInBar({
      always: layoutOptions().bar_tabs === "always",
      shown: sideOpen,
      activity: listSwapped(),
      session: active?.id,
      unlisted: shared("dactyl.sidebar.unlisted"),
    });
    // popups hang from controls that move when the sidebar does
    const right = layoutOptions().sidebar === "right";
    const stance = `${sideOpen} ${right}`;
    if (this.stance !== undefined && stance !== this.stance) {
      for (const name of ["dactyl-activity", "dactyl-device-switcher", "dactyl-ports"]) closePopup(name);
    }
    this.stance = stance;
    this.fold.drawn(sideOpen, cx);

    if (Date.now() > (this.adoptUntil ?? 0)) {
      const now = sideNow();
      const key = JSON.stringify(now);
      if (now && key !== this.sideKey) { this.sideKey = key; setShared("dactyl.sidebar.state", now); }
    }

    // remembered so turning glass back on returns to the same blur
    const shown = shared("layout");
    if ((shown === "dactyl-glass" || shown === "dactyl-frost") && shared("dactyl.glass.blur") !== (shown === "dactyl-glass")) setShared("dactyl.glass.blur", shown === "dactyl-glass");

    // a session other than the one shown needs you: the dot on the pill's icon says so
    const elsewhere = deckMark(mostUrgent(agentStates(agents().filter((a) => a.space && a.space !== active?.id)))?.state, t);

    // the percentage takes the machine name's line, and the whole bar when that line has no room
    // sizes come in window pixels, which zoom scales
    // with the sidebar at the left, its top corner has the ones at that end
    const atLeft = right || !sideOpen;
    const room = barRoom((this.barWidth ?? Infinity) * 100 / (this.zoom || 100), buttonsAt("right").length + (atLeft ? buttonsAt("left").length : 0));
    const solo = Boolean(this.zoomNote) && !room.names;
    const swapped = Boolean(this.zoomNote) && !solo;

    const parts = [];
    // Sidebar toggle, at the end of the bar the sidebar is on, or first where that end is cut off
    const first = !right || !room.tabs;
    const toggle = pill(div().id("tb-sidebar").size(32).flex_none().flex().items_center().justify_center(), t).text_color(t.muted)
      .hover((s) => s.bg(t.hover).text_color(t.foreground))
      .active((s) => s.opacity(0.8))
      .tooltip(tip(sideOpen ? "Hide sidebar" : "Show sidebar", "dactyl-topbar.layout"))
      .on_click((_e, cx) => toggleSidebar(cx))
      .child(svg(`mods/dactyl-topbar/${right ? "sidebar-right" : "sidebar"}.svg`).size(16));
    const corner = atLeft ? windowButtons(t, "left") : null;
    if (corner && room.tabs) parts.push(corner);
    if (first) parts.push(toggle);
    if (corner && !room.tabs) parts.push(corner);
    parts.push(
      soft(h_flex().id("tb-device").h(36).px(10).gap(9).items_center()).border(1).border_color("#00000000")
        .when(switcherOpen(), (e) => glass() ? e.bg(t.raised).border_color(t.border) : e.bg(t.hover))
        .hover((s) => glass() ? s.bg(t.raised).border_color(t.border) : s.bg(t.hover)).active((s) => s.opacity(0.8))
        .on_mouse_down("left", (e) => { this.deviceAt = e.bounds; this.deviceWasOpen = wasDismissed("dactyl-device-switcher"); })
        .on_click(() => {
          if (this.deviceWasOpen) return;
          const side = sideNow();
          const sw = side && !side.hidden ? side.px : 0;
          openOverlay({ mod: "dactyl-device-switcher", kind: "popup", frame: "none", width: 300, at: this.deviceAt ? below(this.deviceAt, 300) : placeAt(sw + 60, 58) });
        })
        .child(div().relative().size(16).flex_none()
          .child(svg(`mods/dactyl-topbar/${active?.machine || rexId ? "server" : here.laptop ? "laptop" : "desktop"}.svg`).size(16).text_color(t.muted))
          .when(Boolean(elsewhere.attentionColor), (e) => e.child(
            div().absolute().left(8).top(-5).size(12).rounded(6).bg(t.chrome).flex().items_center().justify_center()
              .child(div().size(8).rounded(4).flex_none().bg(elsewhere.attentionColor)))))
        .when(room.names, (e) => e.child(
          div().child(div().text_size(13).line_height("15px").font_semibold().text_color(t.foreground).truncate().max_w(96).child(project))
            .child(div().relative().min_w(62).text_size(11).line_height("13px").text_color(t.muted)
              .child(div().when(swapped, (e) => e.opacity(0)).child(machineName(active?.machine)))
              .when(swapped, (e) => e.child(div().id("tb-zoom").absolute().left(0).top(0).whitespace_nowrap().font_semibold().text_color(t.foreground).child(`Zoom ${this.zoomNote}`))))
        ))
        .when(!room.names, (e) => e.tooltip(project || machineName(active?.machine)))
        .child(svg("mods/dactyl-topbar/chevron-down.svg").size(12).text_color(t.dim))
    );
    const tabEls = [];
    const agentList = inBar ? agents() : [];
    const still = reduced() || hidden();
    const away = tabs.filter((tb) => tb.settled);
    const { tab_numbers: numbered, tab_icons: icons = true, tabs_fill: fill } = layoutOptions();
    const shownTabs = (inBar ? tabs.filter((tb) => !tb.settled) : []).map((tab, at) => {
      const tabPanes = allPanes.filter((x) => x.tab === tab.id);
      const p = tabPanes[0];
      const label = tabLabel(tab, p);
      const tip = tabTip(tab, p);
      const order = this.recency.order(tab.id, tabPanes);
      const ring = tab.active ? t.raised : this.hoverTab === tab.id ? t.hover : t.chrome;
      const progs = order.programs.length ? order.programs : [null];
      const state = markState(mostUrgent(agentStates(agentList.filter((a) => a.tab === tab.id)))?.state ?? tab.status ?? null, Boolean(shared("dactyl.unread")?.[tab.id]));
      this.hops.see(tab.id, state, cx, still);
      return { id: tab.id, data: { tab, label, tip, progs, ring, state, loading: tabPanes.some((x) => asBlock(x)?.page === "loading"), at } };
    });
    const held = inBar && heldPane()?.space === active?.id ? heldPane() : null;
    const open = shownTabs.map((x) => x.id);
    if (held) shownTabs.splice(open.indexOf(held.after) + 1, 0, { id: "held", size: HELD_W, data: { held } });
    const entries = this.slots.update(active?.id, shownTabs, cx, still);
    const { ids, widths, offset } = this.tabsAt();
    const dragging = this.tabDrag.on;
    this.tabDrag.aim(active?.id, ids, widths, offset);
    if (dragging && !this.tabDrag.on) cx.timer.after(0, () => this.endTabDrag());
    const moving = this.tabDrag.on ? this.tabDrag.id : null;
    const gap = this.tabDrag.gap;
    // a tab shown or moved from the keyboard comes into view
    const place = `${active?.id} ${activeTab?.id} ${ids.indexOf(activeTab?.id)}`;
    if (place !== this.tabPlace && !moving) {
      this.tabPlace = place;
      this.showTab(activeTab?.id);
      // a tab that is opening or sliding has its place once that is over
      cx.timer.after(300, (cx) => { if (place === this.tabPlace && !this.tabDrag.on) { this.showTab(activeTab?.id); cx.notify(); } });
    }
    for (const entry of entries) {
      if (entry.data.held) {
        const { name, icon } = entry.data.held;
        tabEls.push(slot(h_flex().id("tb-slot-held").flex_none(), this.slots, entry, "w").child(soft(h_flex().id("tb-held").w(HELD_W - 4).mr(4).h(TAB_H).px(10).gap(8).items_center().flex_none()).opacity(heldInto()?.over ? 0 : 1)
          .border(1).border_color(t.accent).bg(t.accent + "1F")
          .child(svg(icon ?? "mods/dactyl-pane-header/terminal.svg").size(14).flex_none().text_color(t.muted))
          .child(div().truncate().text_size(13).text_color(t.foreground).child(name))));
        continue;
      }
      const { tab, label, tip: own, progs, ring, state, loading, at } = entry.data;
      const leaving = gone(entry);
      const mark = state && state !== "idle" ? indicator(state, t, 6) : loading ? indicator("working", t, 6) : null;
      const icon = div().relative().w(deckWidth(progs.length, DECK_H)).h(DECK_H).flex_none()
        .child(this.hops.place(div().absolute().left(0), tab.id, 0, still)
          .child(deck(progs, DECK_H, { id: `tb-deck-${tab.id}`, ring, ...deckMark(state, t) })));
      const showX = tab.active || (!moving && this.hoverTab === tab.id);
      let el = soft(h_flex().id(`tb-tab-${tab.id}`).h(TAB_H).pl(10).pr(8).gap(8).items_center().flex_none())
        .border(1).border_color(tab.active && glass() ? t.border : "#00000000")
        .when(Boolean(fill), (e) => e.flex_1().min_w(0).justify_center())
        .when(tab.active, (e) => e.bg(t.raised))
        .when(this.drag.lit === tab.id, (e) => e.bg(t.selected))
        .when(moving === tab.id, (e) => e.opacity(0.5))
        .when(Boolean(numbered), (e) => e.child(div().flex_none().text_size(12).text_color(t.dim).child(String(at + 1))))
        .when(icons, (e) => e.child(icon))
        .child(div().text_size(13).when(tab.active, (e) => e.font_medium()).text_color(tab.active ? t.foreground : t.muted).truncate()
          .when(!fill, (e) => e.max_w(160)).child(label))
        .when(Boolean(mark), (e) => e.child(mark))
        // no width of the text is known, so this goes by its length
        .when(!leaving && (Boolean(own) || label.length > (fill ? 10 : 20)), (e) => e.tooltip(own ? `${label}\n${own}` : label));
      // a closing tab is only a picture of itself, so it takes no hover or clicks
      const close = soft(div().id(`tb-tab-x-${tab.id}`).size(20).flex_none().flex().items_center().justify_center()).text_color(t.dim)
        .when(!showX, (e) => e.invisible())
        .child(svg("mods/dactyl-topbar/x.svg").size(12));
      if (!leaving) {
        close.hover((h) => h.bg(t.hover).text_color(t.foreground)).tooltip(tip("Close tab", "tab.close"))
          .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
          .on_click((_e, cx) => { cx.stop_propagation(); askClose("tab.close", { id: tab.id }); });
        const open = () => openHeld(spaces(), run, active.id, tab.id);
        if (this.drag.id === tab.id) el.on_window_mouse_move((e, cx) => this.drag.track(tab.id, e, cx));
        el = el.when(!moving, (e) => e.hover((s) => s.bg(this.drag.lit === tab.id ? t.selected : tab.active ? t.raised : t.hover)).active((s) => s.opacity(0.85)))
          // unstopped, the press would move the window
          .on_mouse_down("left", (e, cx) => { cx.stop_propagation(); this.tabDrag.press(tab.id, active.id, e.position); cx.notify(); })
          .on_mouse_move((e, cx) => this.drag.move(tab.id, e.pressed_button, tab.active ? null : open, cx))
          .on_drop((_e, cx) => { this.drag.stop(cx); open(); })
          .on_hover((h, cx) => { if (h) this.drag.leave(tab.id, cx); this.hoverTab = h ? tab.id : this.hoverTab === tab.id ? null : this.hoverTab; cx.notify(); })
          .on_mouse_down("right", (_e, cx) => {
            cx.stop_propagation();
            openOverlay({ mod: "dactyl-menu", kind: "popup", frame: "none", width: 230, height: 1, props: { kind: "tab", target: { id: tab.id, space: active.id } } });
          })
          .on_click((e) => { if (!this.tabDrag.moved) run(clickedTwice(tab.id, e) ? "tab.rename" : "tab.select", { id: tab.id }); });
        middleCloses(el, tab.id, () => this.tabDrag.id !== null);
      }
      // the space between tabs belongs to the slot, so a closed one leaves nothing behind
      const stretch = (e) => (fill ? e.flex_1().min_w(96) : e.flex_none());
      tabEls.push(slot(stretch(h_flex().id(`tb-slot-${tab.id}`)), this.slots, entry, "w")
        .child(stretch(div().id(`tb-size-${tab.id}`).flex()).relative().pr(4)
          .on_size_change((size, cx) => this.slots.measured(tab.id, size.width / (Number(settings()?.zoom) || 1), cx))
          .child(el.child(close))
          .when(gap !== null && !leaving && (gap === at + 1 || (gap === 0 && at === 0)), (e) => {
            const line = div().absolute().top(5).bottom(5).w(2).rounded(1).bg(t.select ?? t.accent);
            return e.child(gap ? line.right(1) : line.left(0));
          })));
    }
    tabEls.push(
      pill(div().id("tb-new").size(32).flex_none().flex().items_center().justify_center(), t).text_color(t.muted)
        .hover((s) => s.bg(t.hover).text_color(t.foreground))
        .active((s) => s.opacity(0.8))
        .tooltip(tip("New tab", "tab.new"))
        .on_click(() => run("tab.new"))
        .on_mouse_down("right", (_e, cx) => {
          cx.stop_propagation();
          openOverlay({ mod: "dactyl-menu", kind: "popup", frame: "none", width: 230, height: 1, props: { kind: "open", target: { place: "tab", space: active?.id } } });
        })
        .child(svg("mods/dactyl-topbar/plus.svg").size(16))
    );
    if (inBar && away.length) {
      tabEls.push(
        soft(div().id("tb-away").h(32).px(10).flex().flex_none().items_center()).text_size(12).text_color(t.dim)
          .hover((s) => s.bg(t.hover).text_color(t.foreground))
          .on_mouse_down("left", (e) => { this.awayAt = e.bounds; })
          .on_click(() => openOverlay({ mod: "dactyl-menu", kind: "popup", frame: "none", width: 230, height: 1, at: below(this.awayAt, 230), props: { kind: "away", target: { id: active.id } } }))
          .child(`${away.length} put away`)
      );
    }
    parts.push(h_flex().id("tb-tabs").flex_1().min_w(0).ml(4).items_center().overflow_x_scroll().track_scroll(this.tabScroll)
      .track_focus(this.tabKeys)
      .when(Boolean(moving), (e) => e.cursor_grabbing())
      .when(this.tabDrag.id !== null, (e) => e.on_window_mouse_move((ev, cx) => this.dragTab(ev, cx)))
      .when(Boolean(held), (e) => e.on_window_mouse_move((ev) => aimBar(open, widths, offset, ev)))
      .on_key_down((e, cx) => {
        if (e.key !== "escape" || !this.tabDrag.on) return;
        cx.stop_propagation();
        this.tabDrag.stop();
        this.endTabDrag();
        cx.notify();
      })
      .children(tabEls));
    // Activity and the palette sit at the right end while the sidebar is closed
    if (!sideOpen && room.tabs) {
      const states = agentStates(agents()).map((x) => x.state);
      const needs = states.filter((s) => s === "blocked" || s === "failed").length;
      const working = states.includes("working");
      const unseen = states.includes("done");
      if (room.more) parts.push(
        pill(h_flex().id("tb-activity").h(32).px(8).gap(6).flex_none().items_center().justify_center(), t).text_color(t.muted)
          .hover((s) => s.bg(t.hover).text_color(t.foreground)).active((s) => s.opacity(0.8))
          .tooltip(tip(needs ? `${needs} waiting on you` : working ? "Agents working" : "Activity", "dactyl-topbar.activity"))
          .on_mouse_down("left", (e) => { activityAt = e.bounds; this.activityWasOpen = wasDismissed("dactyl-activity"); })
          .on_click(() => { if (!this.activityWasOpen) toggleActivity(); })
          .on_mouse_down("right", (_e, cx) => {
            cx.stop_propagation();
            openOverlay({ mod: "dactyl-menu", kind: "popup", frame: "none", width: 230, height: 1, props: { kind: "agents" } });
          })
          .child(badged(svg("mods/dactyl-topbar/eye.svg").size(16), needs ? (t.needs ?? t.blocked) : !working && unseen ? t.done : null, t.chrome))
          .when(!needs && working, (e) => e.child(indicator("working", t)))
      );
      parts.push(
        pill(div().id("tb-palette").size(32).flex_none().flex().items_center().justify_center(), t).text_color(t.muted)
          .hover((s) => s.bg(t.hover).text_color(t.foreground)).active((s) => s.opacity(0.8))
          .tooltip(tip("Command palette", "mod.open", { name: "dactyl-palette" }))
          .on_mouse_down("left", () => { this.paletteWasOpen = wasDismissed("dactyl-palette"); })
          .on_click(() => { if (!this.paletteWasOpen) run("mod.open", { name: "dactyl-palette" }); })
          .child(svg(`mods/dactyl-topbar/${window()?.platform === "macos" ? "command" : "search"}.svg`).size(16))
      );
    }
    if (room.more) parts.push(
      pill(div().id("tb-ports").size(32).flex_none().flex().items_center().justify_center(), t).text_color(t.muted)
        .hover((s) => s.bg(t.hover).text_color(t.foreground))
        .active((s) => s.opacity(0.8))
        .tooltip(tip("Ports", "mod.open", { name: "dactyl-ports" }))
        .on_mouse_down("left", (e) => { this.portsAt = e.bounds; this.portsWereOpen = wasDismissed("dactyl-ports"); })
        .on_click(() => {
          if (this.portsWereOpen) return;
          const b = this.portsAt;
          openOverlay({ mod: "dactyl-ports", kind: "popup", frame: "none", width: 380, at: below(b, 380, "right") });
        })
        .child(svg("mods/dactyl-ports/plug.svg").size(16))
    );
    if (!first) parts.push(toggle);
    const controls = windowButtons(t, "right");
    if (controls) parts.push(controls.ml(4));

    this.recency.schedule(cx);
    // nothing is inside a zero sized box, so every press in the window reaches it
    parts.push(div().id("tb-presses").absolute().size(0)
      .on_mouse_down_out((_e, cx) => this.drag.press(cx))
      .on_window_mouse_move((e, cx) => this.drops.move(e, this.drag.ours, cx))
      .on_window_mouse_up("left", (_e, cx) => { this.drag.release(cx); this.dropTab(cx); }));
    if (solo) {
      for (const part of parts) part.opacity(0);
      parts.push(div().absolute().left(0).right(0).top(0).bottom(0).flex().items_center().justify_center()
        .child(div().id("tb-zoom").text_size(12).font_semibold().text_color(t.foreground).child(this.zoomNote)));
    }
    // macos draws its window buttons over the window's top left corner
    const lights = window()?.platform === "macos" && (right || !sideOpen);
    return h_flex().id("dactyl-topbar")
      .on_window_mouse_up("back", (_e, cx) => uncovered(cx, (cx) => this.keys.run("back", cx)))
      .on_window_mouse_up("forward", (_e, cx) => uncovered(cx, (cx) => this.keys.run("forward", cx)))
      .size_full().h(52).pl(lights ? 76 : 12).pr(12).gap(8).items_center().bg(t.chrome)
      .on_size_change((size, cx) => {
        if (size.width === this.barWidth) return;
        this.barWidth = barWidth = size.width;
        this.tabPlace = null;
        this.fold.resized();
        this.news.resized(size.width, cx);
        if (!sliding()) cx.notify();
      })
      .children(barHidden() || covered() ? [] : parts)
      // also while the bar is hidden
      .child(div().id("tb-copies").absolute().size(0)
        .on_mouse_down_out((e, cx) => this.copies.press(e, cx))
        .on_window_mouse_up("left", (e) => this.copies.release(e)));
  }
}
