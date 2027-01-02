import { View, div, svg } from "gpui-kit";
import { h_flex, v_flex, ScrollHandle } from "gpui-base";
import { spaces, panes, machines, theme, run, closeOverlay, props, setShared, agents } from "herdr";
import { newField, field } from "./dactyl-field.js";
import { scrollbar } from "./dactyl-scrollbar.js";
import { tile, paneProgram, watchUserPrograms } from "./dactyl-icons.js";
import { popupOpened, popupClosed } from "./dactyl-popup.js";
import { shortcut } from "./dactyl-shortcut.js";
import { agentStates, mostUrgent, lineOf, rowMark, aboveBar, thisComputer } from "./dactyl-status.js";
import { serverIdOf, serverName, loadServers } from "./dactyl-rexhost.js";
import { Appear, MENU } from "./dactyl-motion.js";
import { bindTabs, onTab } from "./dactyl-tabs.js";
import { Elastic } from "./dactyl-scroll.js";
import { eachOnce, listComing, folderNow } from "./dactyl-bar.js";
import { fitWidth, fitHeight } from "./dactyl-fit.js";
import { popupCard } from "./dactyl-look.js";

function leadOf(space, allPanes) {
  const activeTab = (space.tabs ?? []).find((tb) => tb.active)?.id;
  const tabIds = new Set((space.tabs ?? []).map((tb) => tb.id));
  const mine = allPanes.filter((p) => tabIds.has(p.tab) && !p.mod);
  const lead = mine.find((p) => p.focused) ?? mine.find((p) => p.tab === activeTab) ?? mine[0];
  return lead ? paneProgram(lead) : null;
}

export default class DactylDeviceSwitcher extends View {
  init(_props, cx) {
    this.appear = new Appear(cx, MENU);
    this.query = "";
    this.sel = null;
    this.picks = [];
    this.scroll = ScrollHandle.new();
    this.elastic = new Elastic(this.scroll);
    this.input = newField(cx, { placeholder: "Filter or create" });
    this.input.on("change", (_e, cx) => { this.query = this.input.value(); this.sel = this.query.trim() ? 0 : null; cx.notify(); });
    this.input.on("submit", () => this.picks[this.sel]?.go());
    this.input.focus();
    bindTabs(cx);
    cx.timer.after(60, () => this.input.focus());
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

  leave(action) {
    closeOverlay(props()?.overlay);
    action();
  }

  move(step, cx) {
    const n = this.picks.length;
    if (!n) return;
    this.sel = ((this.sel ?? 0) + step + n) % n;
    const at = this.picks[this.sel].at;
    if (at !== undefined) this.scroll.scroll_to_item(at);
    cx.notify();
  }

  render(cx) {
    return onTab(aboveBar(this.panel(cx)), (by, cx) => this.move(by, cx))
      .on_key_down((e, cx) => {
        if (e.key === "down") this.move(1, cx);
        else if (e.key === "up") this.move(-1, cx);
        else if (e.key === "escape") closeOverlay(props()?.overlay);
        else return;
        cx.stop_propagation();
      });
  }

  panel(cx) {
    const t = theme();
    const list = eachOnce(spaces());
    const allPanes = panes();
    const bySpace = new Map();
    for (const a of agents()) if (a.space) bySpace.set(a.space, [...(bySpace.get(a.space) ?? []), a]);
    const name = (this.query ?? "").trim();
    const q = name.toLowerCase();
    const here = thisComputer(cx);
    const picks = [];
    // opens on the shown session, and on the first match once something is typed
    const picked = (current) => {
      if (this.sel === null && current) this.sel = picks.length;
      return picks.length === this.sel;
    };
    const on = t.accent_foreground ?? "#FFFFFF";
    const byTab = Map.groupBy(allPanes, (p) => p.tab);
    const match = (s) => !q || (s.name ?? "").toLowerCase().includes(q) || (folderNow(s, byTab) ?? "").toLowerCase().includes(q);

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
        .child(field(t, this.input))
    );

    for (const [mkey, arr] of byMachine) {
      if (!arr.some(match)) { n += arr.length; continue; }
      listRows.push(
        h_flex().id(`ds-machine-${mkey || "here"}`).w_full().pt(12).pb(4).px(10).gap(8).items_center().flex_none()
          .child(svg(`mods/dactyl-device-switcher/${mkey ? "server" : here.laptop ? "laptop" : "desktop"}.svg`).size(14).text_color(t.muted))
          .child(div().text_size(13).font_semibold().text_color(t.foreground).child(mkey.startsWith("rex:") ? serverName(mkey.slice(4)) : mkey || (here.pending ? "" : here.name || "This computer")))
      );
      for (const s of arr) {
        n += 1;
        if (!match(s)) continue;
        const active = s.active;
        const number = n <= 9 ? `Alt+${n}` : "";
        const lead = leadOf(s, allPanes);
        const sum = mostUrgent(agentStates(bySpace.get(s.id) ?? []));
        const line = sum ? lineOf(sum.state, sum.report) : "";
        const mark = sum ? rowMark(sum.state, t) : null;
        const chosen = picked(active);
        const go = () => this.leave(() => run("space.select", { id: s.id }));
        const at = picks.length;
        picks.push({ go, at: listRows.length });
        listRows.push(
          h_flex().id(`ds-row-${s.id}`).w_full().h(32).px(10).gap(8).items_center().flex_none().rounded(8)
            .when(chosen, (e) => e.bg(t.select ?? t.accent))
            .on_hover((h, cx) => { if (h && this.sel !== at) { this.sel = at; cx.notify(); } })
            .on_click(go)
            .child(div().size(14).flex_none().flex().items_center().justify_center()
              .when(active, (e) => e.child(svg("mods/dactyl-device-switcher/check.svg").size(12).text_color(chosen ? on : t.accent))))
            .child(tile(lead, 20))
            .child(div().flex_1().truncate().text_size(13).text_color(chosen ? on : t.foreground).child(String(s.name ?? "session")))
            .when(Boolean(line) && (sum.state === "blocked" || sum.state === "failed"), (e) => e.tooltip(line))
            .when(Boolean(mark), (e) => e.child(mark))
            .when(number, (e) => e.child(div().text_size(12).text_color(chosen ? on : t.dim).child(String(number))))
        );
      }
    }
    if (!list.length && !listComing(machines())) listRows.push(div().p(10).text_size(12).text_color(t.dim).child("No sessions"));
    // with no height for both, the actions scroll with the list
    const under = fitHeight(440, 200) < 96 ? listRows : [];
    under.push(div().id("ds-div").h(1).my(8).mx(2).bg(t.border).flex_none());
    const action = (id, icon, label, keys, go) => {
      const chosen = picked();
      const at = picks.length;
      picks.push({ go, at: under === listRows ? listRows.length : undefined });
      under.push(
        h_flex().id(id).w_full().h(32).px(10).gap(8).items_center().flex_none().rounded(8)
          .when(chosen, (e) => e.bg(t.select ?? t.accent))
          .on_hover((h, cx) => { if (h && this.sel !== at) { this.sel = at; cx.notify(); } })
          .on_click(go)
          .child(div().size(14).flex().items_center().justify_center().child(svg(`mods/dactyl-device-switcher/${icon}.svg`).size(14).text_color(chosen ? on : t.muted)))
          .child(div().flex_1().min_w(0).truncate().text_size(13).text_color(chosen ? on : t.foreground).child(label))
          .when(Boolean(keys), (e) => e.child(div().flex_none().text_size(12).text_color(chosen ? on : t.dim).child(keys)))
      );
    };
    // an exact name means that session, so only a new name offers to create one
    const exists = list.some((s) => (s.name ?? "").toLowerCase() === q);
    action("ds-new", "plus", name && !exists ? `New session "${name}"` : "New session", name ? "" : shortcut("space.new"),
      () => this.leave(() => run("space.new", name && !exists ? { name } : {})));
    action("ds-add", "server", "Add a machine", "", () => this.leave(() => run("mod.open", { name: "machine-add" })));
    action("ds-rex", "server", "Connect to a Rex server", "", () => this.leave(() => run("mod.open", { name: "dactyl-rex" })));
    action("ds-settings", "settings", "Settings", shortcut("mod.open", { name: "dactyl-settings" }), () => this.leave(() => run("mod.open", { name: "dactyl-settings" })));
    rows.push(scrollbar("ds-list", this.elastic.attach(v_flex().id("ds-list").w_full().max_h(fitHeight(440, under === listRows ? 60 : 200)).overflow_y_scroll()).children(this.elastic.rows(listRows)), false, 8).mt(2));
    if (under !== listRows) rows.push(...under);
    this.picks = picks;
    this.sel = Math.min(this.sel ?? 0, picks.length - 1);

    return this.appear.on(popupCard(t, v_flex().id("dactyl-device-switcher"))).w(fitWidth(300)).p(8).children(rows);
  }
}
