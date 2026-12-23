// Dactyl device switcher — phase 0 prototype.
// 300px popover from the top bar pill: filter/create field, machine headers,
// session rows with shortcuts, divider, New session, Add remote host.
import { View, div, svg } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { spaces, panes, theme, run, closeOverlay, props, setShared, agents } from "herdr";
import { tile, paneProgram, watchUserPrograms } from "./dactyl-icons.js";
import { popupOpened, popupClosed } from "./dactyl-popup.js";
import { agentStates, mostUrgent, lineOf, rowMark, aboveBar } from "./dactyl-status.js";
import { serverIdOf, serverName, loadServers } from "./dactyl-rexhost.js";

function leadOf(space, allPanes) {
  const activeTab = (space.tabs ?? []).find((tb) => tb.active)?.id;
  const tabIds = new Set((space.tabs ?? []).map((tb) => tb.id));
  const mine = allPanes.filter((p) => tabIds.has(p.tab) && !p.mod);
  const lead = mine.find((p) => p.focused) ?? mine.find((p) => p.tab === activeTab) ?? mine[0];
  return lead ? paneProgram(lead) : null;
}

export default class DactylDeviceSwitcher extends View {
  init(_props, cx) {
    this.query = "";
    this.overlay = props()?.overlay;
    popupOpened("dactyl-device-switcher", this.overlay);
    watchUserPrograms(cx);
    cx.spawn(async (cx) => { if (await loadServers()) cx.notify(); });
    // the top bar keeps its pill raised while this stamp is fresh
    cx.spawn(async (cx) => {
      for (;;) {
        setShared("dactyl.switcher.alive", Date.now());
        await cx.sleep(400);
      }
    });
  }

  close() {
    popupClosed("dactyl-device-switcher", this.overlay);
  }

  render(cx) {
    return aboveBar(this.panel(cx));
  }

  panel(cx) {
    const t = theme();
    const list = spaces();
    const allPanes = panes();
    const bySpace = new Map();
    for (const a of agents()) if (a.space) bySpace.set(a.space, [...(bySpace.get(a.space) ?? []), a]);
    const q = (this.query ?? "").toLowerCase().trim();
    const match = (s) => !q || (s.name ?? "").toLowerCase().includes(q) || (s.folder ?? "").toLowerCase().includes(q);

    const listRows = [];
    // Group by machine: null first (This laptop), then remotename.
    const byMachine = new Map();
    for (const s of list) {
      const k = serverIdOf(s) ? `rex:${serverIdOf(s)}` : s.machine ?? "";
      byMachine.set(k, [...(byMachine.get(k) ?? []), s]);
    }
    // Shortcut numbers: flat order across machines, Alt+1..9.
    let n = 0;
    const rows = [];
    rows.push(
      h_flex().id("ds-filter").h(34).px(10).gap(8).items_center().rounded(8).bg(t.background).flex_none()
        .child(svg("mods/dactyl-device-switcher/search.svg").size(14).text_color(t.dim))
        .child(div().text_size(13).text_color(t.dim).child("Filter or create"))
    );

    for (const [mkey, arr] of byMachine) {
      listRows.push(
        h_flex().id(`ds-machine-${mkey || "here"}`).w_full().pt(12).pb(4).px(10).gap(8).items_center().flex_none()
          .child(svg(mkey ? "mods/dactyl-device-switcher/server.svg" : "mods/dactyl-device-switcher/laptop.svg").size(14).text_color(t.muted))
          .child(div().text_size(13).font_semibold().text_color(t.foreground).child(mkey.startsWith("rex:") ? serverName(mkey.slice(4)) : mkey || "This laptop"))
      );
      for (const s of arr) {
        if (!match(s)) continue;
        const active = s.active;
        n += 1;
        const shortcut = n <= 9 ? `Alt+${n}` : "";
        const lead = leadOf(s, allPanes);
        const sum = mostUrgent(agentStates(bySpace.get(s.id) ?? []));
        const line = sum ? lineOf(sum.state, sum.report) : "";
        const mark = sum ? rowMark(sum.state, t) : null;
        listRows.push(
          h_flex().id(`ds-row-${s.id}`).w_full().h(32).px(10).gap(8).items_center().flex_none().rounded(8)
            .when(active, (e) => e.bg((t.select ?? t.accent)))
            .hover((h) => h.bg(active ? (t.select ?? t.accent) : t.hover)).cursor_pointer()
            .on_click(() => {
              closeOverlay(props()?.overlay);
              run("space.select", { id: s.id });
            })
            .child(div().size(14).flex_none().flex().items_center().justify_center()
              .when(active, (e) => e.child(svg("mods/dactyl-device-switcher/check.svg").size(12).text_color((t.accent_foreground ?? "#FFFFFF")))))
            .child(tile(lead, 20))
            .child(div().flex_1().truncate().text_size(13).text_color(active ? (t.accent_foreground ?? "#FFFFFF") : t.foreground).child(String(s.name ?? "session")))
            .when(Boolean(line) && (sum.state === "blocked" || sum.state === "failed"), (e) => e.tooltip(line))
            .when(Boolean(mark), (e) => e.child(mark))
            .when(shortcut, (e) => e.child(div().text_size(12).text_color(active ? (t.accent_foreground ?? "#FFFFFF") : t.dim).child(String(shortcut))))
        );
      }
    }
    if (!list.length) listRows.push(div().p(10).text_size(12).text_color(t.dim).child("No sessions"));
    rows.push(v_flex().id("ds-list").w_full().max_h(440).overflow_y_scrollbar().pt(2).children(listRows));

    rows.push(div().id("ds-div").h(1).my(8).mx(2).bg(t.border).flex_none());
    rows.push(
      h_flex().id("ds-new").w_full().h(32).px(10).gap(8).items_center().flex_none().rounded(8).cursor_pointer()
        .hover((h) => h.bg(t.hover))
        .on_click(() => { closeOverlay(props()?.overlay); run("tab.new"); })
        .child(div().size(14).flex().items_center().justify_center().child(svg("mods/dactyl-device-switcher/plus.svg").size(14).text_color(t.muted)))
        .child(div().flex_1().text_size(13).text_color(t.foreground).child("New session"))
        .child(div().text_size(12).text_color(t.dim).child("Ctrl+Shift+N"))
    );
    rows.push(
      h_flex().id("ds-add").w_full().h(32).px(10).gap(8).items_center().flex_none().rounded(8).cursor_pointer()
        .hover((h) => h.bg(t.hover))
        .on_click(() => { closeOverlay(props()?.overlay); run("mod.open", { name: "machine-add" }); })
        .child(div().size(14).flex().items_center().justify_center().child(svg("mods/dactyl-device-switcher/server.svg").size(14).text_color(t.muted)))
        .child(div().flex_1().text_size(13).text_color(t.foreground).child("Add remote host"))
    );
    rows.push(
      h_flex().id("ds-rex").w_full().h(32).px(10).gap(8).items_center().flex_none().rounded(8).cursor_pointer()
        .hover((h) => h.bg(t.hover))
        .on_click(() => { closeOverlay(props()?.overlay); run("mod.open", { name: "dactyl-rex" }); })
        .child(div().size(14).flex().items_center().justify_center().child(svg("mods/dactyl-device-switcher/server.svg").size(14).text_color(t.muted)))
        .child(div().flex_1().text_size(13).text_color(t.foreground).child("Connect to a Rex server"))
    );

    return v_flex().id("dactyl-device-switcher").w(300).p(8).rounded(12).bg(t.popover)
      .border(1).border_color(t.border).children(rows);
  }
}
