// Dactyl top bar — phase 0 prototype.
// Sidebar toggle, device switcher pill (machine + current space/tab), tabs,
// "+" new tab, and Linux window controls at the right. Matches the Paper
// "Desktop workspace" nav bar: 52px tall, 12px inline, 8px gap.
import { View, div, svg } from "gpui-kit";
import { h_flex } from "gpui-base";
import { spaces, panes, theme, run, openOverlay, closeOverlay, window, layout, setShared, shared, props, nextCommand } from "herdr";
import { deck, deckWidth, Recency, watchUserPrograms, tabLabel } from "./dactyl-icons.js";
import { thisComputer } from "./dactyl-status.js";

const DECK_H = 20;

const TAB_H = 34;

function find(node, id) {
  if (node?.id === id) return node;
  for (const c of node?.children ?? []) {
    const r = find(c, id);
    if (r) return r;
  }
  return null;
}

// the sidebar lists sessions with their tabs; when it is hidden the tabs move into this bar
function sidebarShown() {
  const side = find(layout(), "sidebar");
  return Boolean(side) && !side.hidden && (side.size?.px ?? 272) >= 160;
}

function toggleSidebar() {
  const side = find(layout(), "sidebar");
  if (side && !side.hidden && (side.size?.px ?? 272) < 160) run("layout.resize", { id: "sidebar", px: 272 });
  else run("layout.toggle", { id: "sidebar" });
}

function toggleActivity() {
  if (sidebarShown()) {
    setShared("dactyl.sidebar.mode", (shared("dactyl.sidebar.mode") ?? "studio") === "activity" ? "studio" : "activity");
    return;
  }
  closeOverlay("dactyl-palette");
  closeOverlay("dactyl-device-switcher");
  openOverlay({ mod: "dactyl-activity", kind: "popup", width: 320, height: 0.6, at: { x: 12, y: 58 } });
}

// raised pill like paper's glass controls
const pill = (el, t) => el.bg(t.raised).border(1).border_color(t.border).rounded_full();

function winButton(t, id, label, action, danger = false) {
  return pill(div()
    .id(id)
    .size(26)
    .flex_none()
    .flex()
    .items_center()
    .justify_center(), t)
    .text_color(t.muted)
    .hover((s) => s.bg(danger ? t.failed : t.hover).text_color(t.foreground))
    .active((s) => s.opacity(0.8))
    .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
    .on_click(action)
    .child(label);
}

export default class DactylTopbar extends View {
  init(_props, cx) {
    this.widths = new Map();
    this.recency = new Recency();
    this.hoverTab = null;
    watchUserPrograms(cx);
    cx.spawn(async (cx) => {
      for (;;) {
        const c = await nextCommand();
        if (c === "activity") toggleActivity();
        if (c === "layout") toggleSidebar();
        cx.notify();
      }
    });
  }

  render(cx) {
    const t = theme();
    const list = spaces();
    const active = list.find((s) => s.active);
    const allPanes = panes();
    const tabs = active?.tabs ?? [];
    const activeTab = tabs.find((tb) => tb.active) ?? tabs[0];
    const lead = activeTab ? allPanes.find((p) => p.tab === activeTab.id) : null;
    const here = thisComputer(cx);
    const machineName = (m) => (m ? m : here.laptop ? "This laptop" : "This computer");
    const project = active?.name ?? (active?.folder ? active.folder.split("/").pop() : "session");
    const inBar = !sidebarShown();

    const parts = [];
    // Sidebar toggle
    parts.push(
      pill(div().id("tb-sidebar").size(32).flex_none().flex().items_center().justify_center(), t).text_color(t.muted)
        .hover((s) => s.bg(t.hover).text_color(t.foreground))
        .active((s) => s.opacity(0.8))
        .on_click(toggleSidebar)
        .child(svg("mods/dactyl-topbar/sidebar.svg").size(16))
    );
    // Device switcher pill
    parts.push(
      pill(h_flex().id("tb-device").h(36).px(10).gap(10).items_center(), t)
        .hover((s) => s.bg(t.hover)).active((s) => s.opacity(0.8)).cursor_pointer()
        .on_mouse_down("left", (e) => { this.deviceAt = e.bounds; })
        .on_click(() => {
          const side = find(layout(), "sidebar");
          const sw = side && !side.hidden ? (side.size?.px ?? 272) : 0;
          closeOverlay("dactyl-palette");
          closeOverlay("dactyl-pane-menu");
          openOverlay({ mod: "dactyl-device-switcher", kind: "popup", frame: "none", width: 300, at: this.deviceAt ? { x: this.deviceAt.x, y: this.deviceAt.y + this.deviceAt.height + 6 } : { x: sw + 60, y: 58 } });
        })
        .child(svg(`mods/dactyl-topbar/${active?.machine ? "server" : here.laptop ? "laptop" : "desktop"}.svg`).size(16).text_color(t.muted))
        .child(
          div().child(div().text_size(13).font_semibold().text_color(t.foreground).truncate().max_w(96).child(project))
            .child(div().text_size(11).text_color(t.muted).child(machineName(active?.machine)))
        )
        .child(svg("mods/dactyl-topbar/chevron-down.svg").size(12).text_color(t.dim))
    );
    // Tabs
    const tabEls = [];
    for (const tab of inBar ? tabs : []) {
      const tabPanes = allPanes.filter((x) => x.tab === tab.id);
      const p = tabPanes[0];
      const label = tabLabel(tab, p);
      const order = this.recency.order(tab.id, tabPanes);
      const ring = this.hoverTab === tab.id ? t.hover : tab.active ? t.raised : t.chrome;
      const progs = order.programs.length ? order.programs : [null];
      const icon = div().w(deckWidth(progs.length, DECK_H)).flex_none().flex().items_center()
        .child(deck(progs, DECK_H, { id: `tb-deck-${tab.id}`, ring, attention: order.attention, attentionColor: t.select ?? t.accent }));
      const showX = tab.active || this.hoverTab === tab.id;
      const el = h_flex().id(`tb-tab-${tab.id}`).h(TAB_H).pl(10).pr(8).gap(8).items_center().flex_none().rounded_full()
        .border(1).border_color(tab.active ? t.border : "#00000000")
        .when(tab.active, (e) => e.bg(t.raised))
        .hover((s) => s.bg(tab.active ? t.raised : t.hover)).active((s) => s.opacity(0.85)).cursor_pointer()
        .on_hover((h, cx) => { this.hoverTab = h ? tab.id : this.hoverTab === tab.id ? null : this.hoverTab; cx.notify(); })
        .on_click(() => run("tab.select", { id: tab.id }))
        .child(icon)
        .child(div().text_size(13).when(tab.active, (e) => e.font_medium()).text_color(tab.active ? t.foreground : t.muted).truncate().max_w(160).child(label))
        .child(
          div().id(`tb-tab-x-${tab.id}`).size(20).flex_none().flex().items_center().justify_center().rounded_full().text_color(t.dim)
            .when(!showX, (e) => e.invisible())
            .hover((h) => h.bg(t.hover).text_color(t.foreground))
            .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
            .on_click((_e, cx) => { cx.stop_propagation(); run("tab.close", { id: tab.id }); })
            .child(svg("mods/dactyl-topbar/x.svg").size(12))
        );
      tabEls.push(el);
    }
    tabEls.push(
      pill(div().id("tb-new").size(32).flex_none().flex().items_center().justify_center(), t).text_color(t.muted)
        .hover((s) => s.bg(t.hover).text_color(t.foreground))
        .active((s) => s.opacity(0.8))
        .on_click(() => run("tab.new"))
        .child(svg("mods/dactyl-topbar/plus.svg").size(16))
    );
    parts.push(h_flex().id("tb-tabs").flex_1().min_w(0).ml(4).gap(4).items_center().overflow_x_scroll().children(tabEls));
    // Window controls (Linux draws none; draw our own)
    if (window()?.buttons && window()?.platform !== "macos") {
      parts.push(h_flex().id("tb-win").gap(4).items_center().ml(4).children([
        winButton(t, "tb-min", svg("mods/dactyl-topbar/minus.svg").size(14), () => run("window.minimize")),
        winButton(t, "tb-max", svg("mods/dactyl-topbar/square.svg").size(14), () => run("window.maximize")),
        winButton(t, "tb-close", svg("mods/dactyl-topbar/x.svg").size(14), () => run("window.close"), true),
      ]));
    }

    this.recency.schedule(cx);
    return h_flex().id("dactyl-topbar").size_full().h(52).px(12).gap(8).items_center().bg(t.chrome)
      .children(parts);
  }
}
