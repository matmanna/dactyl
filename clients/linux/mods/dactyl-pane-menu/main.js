// Dactyl pane menu — the "…" menu from the pane header (popup).
import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { theme, run, closeOverlay, openOverlay, props, setShared, panes, terminals } from "herdr";
import { popupOpened, popupClosed } from "./dactyl-popup.js";
import { shortcut } from "./dactyl-shortcut.js";
import { askClose } from "./dactyl-close.js";
import { Appear, MENU } from "./dactyl-motion.js";
import { FromPointer, menuMove } from "./dactyl-menus.js";
import { bindTabs, onTab } from "./dactyl-tabs.js";
import { blocks, problem, loadBlocks, openBlock, askOptions, openProblem } from "./dactyl-blockopen.js";
import { isBrowser } from "./dactyl-bar.js";
import { blockRows } from "./dactyl-blocks.js";
import { openSettings } from "./dactyl-open-settings.js";
import { whyNotTab } from "./dactyl-pull.js";
import { takers } from "./dactyl-into.js";
import { barHidden, showBar } from "./dactyl-reveal.js";
import { remotePane } from "./dactyl-transfers.js";
import { popupCard } from "./dactyl-look.js";

export default class DactylPaneMenu extends View {
  init(_props, cx) {
    this.appear = new Appear(cx, MENU);
    this.spot = new FromPointer(!props()?.pane);
    this.at = this.spot.first;
    this.handle = cx.focus_handle();
    this.handle.focus();
    bindTabs(cx);
    this.overlay = props()?.overlay;
    this.pane = props()?.pane;
    popupOpened("dactyl-pane-menu", this.overlay, this.pane);
    cx.spawn(async (cx) => {
      if (await loadBlocks()) cx.notify();
    });
  }

  close() {
    popupClosed("dactyl-pane-menu", this.overlay, this.pane);
  }

  items() {
    const pane = props()?.pane;
    const terminal = panes().find((p) => p.pane === pane)?.terminal;
    const page = isBrowser(terminals().find((t) => t.address === terminal));
    const item = (id, label, command, args) => ({ id, label, key: shortcut(command, args), go: () => run(command, args) });
    return [
      item("pm-split-r", "Split right", "pane.split", { direction: "right", pane }),
      item("pm-split-d", "Split down", "pane.split", { direction: "down", pane }),
      item("pm-zoom", "Zoom pane", "pane.zoom", { pane }),
      item("pm-rename", "Rename pane", "pane.rename", { pane, name: "" }),
      ...(whyNotTab(pane) ? [] : [{ id: "pm-tab", label: "Move pane to new tab", key: shortcut("dactyl-topbar.pane_to_tab"), go: () => run(`dactyl-topbar.pane_to_tab:${pane}`) }]),
      ...(takers({ pane }).length ? [{ id: "pm-into", label: "Move pane to session...", key: shortcut("dactyl-topbar.pane_to_session"), go: () => run(`dactyl-topbar.pane_to_session:${pane}`) }] : []),
      ...(page ? [{ id: "pm-devtools", label: "Toggle devtools", key: shortcut("dactyl-topbar.page_devtools"), go: () => run(`dactyl-topbar.page_devtools:${pane}`) }] : []),
      ...(remotePane(pane) ? [{ id: "pm-files", label: "Send or download files", go: () => openOverlay({ mod: "dactyl-files", kind: "popup", frame: "none", width: 380, at: "pointer", props: { pane } }) }] : []),
      ...blockRows(blocks(), problem()).map((r, i) => ({
        id: `pm-block-${i}`, label: r.label, head: r.head, note: r.note,
        go: r.block ? (cx) => this.finish(cx, () => openBlock(r.block, { pane })) : r.problem ? openProblem : () => {
          setShared("dactyl.palette.start", { query: ">", group: "Blocks", at: Date.now() });
          run("mod.open", { name: "dactyl-palette" });
        },
        keep: Boolean(r.block),
        options: r.block && !r.block.reason ? () => (r.block.settings?.length ? openSettings("blocks", r.block.flavor) : askOptions(r.block, { pane })) : null,
      })),
      ...(barHidden() ? [{ id: "pm-bar", label: "Show the tab bar", sep: true, keep: true, go: (cx) => this.finish(cx, showBar) }] : []),
      { id: "pm-close", label: "Close pane", sep: true, key: shortcut("pane.close"), go: () => askClose("pane.close", { pane }) },
    ];
  }

  // closing the popup drops whatever it was still waiting on, so close after the work
  finish(cx, work) {
    if (this.busy) return;
    this.busy = true;
    cx.spawn(async () => {
      await work();
      closeOverlay(props()?.overlay);
    });
  }

  options(it) {
    closeOverlay(props()?.overlay);
    it.options();
  }

  choose(it, cx) {
    if (!it.keep) closeOverlay(props()?.overlay);
    it.go(cx);
  }

  render() {
    const t = theme();
    const list = this.items();
    const on = t.accent_foreground ?? "#FFFFFF";
    const labels = list.map((it) => it.label);
    const menu = onTab(this.appear.on(popupCard(t, v_flex().id("dactyl-pane-menu"))), (by) => { this.at = menuMove({ key: by > 0 ? "down" : "up" }, labels, this.at) ?? this.at; }).track_focus(this.handle).w(220).p(8).gap(2)
      .on_key_down((e, cx) => {
        const to = menuMove(e, labels, this.at);
        if (to !== null) this.at = to;
        else if (e.key === "enter") { if (list[this.at]) this.choose(list[this.at], cx); }
        else if (e.key === "right" && list[this.at]?.options) this.options(list[this.at]);
        else if (e.key === "escape") closeOverlay(props()?.overlay);
        else return;
        cx.stop_propagation();
        cx.notify();
      })
      .children(list.map((it, i) => v_flex()
        .when(Boolean(it.sep), (e) => e.child(div().h(1).mb(4).mt(2).bg(t.border)))
        .when(Boolean(it.head), (e) => e.child(div().h(1).mb(4).mt(2).bg(t.border)).child(div().px(10).py(2).text_size(11).text_color(t.dim).child(it.head)))
        .child(h_flex().id(it.id).h(32).px(10).gap(8).items_center().rounded(8)
          .when(i === this.at, (e) => e.bg(t.select ?? t.accent))
          .on_mouse_move((_e, cx) => { if (this.at !== i && !this.spot.still()) { this.at = i; cx.notify(); } })
          .on_click((_e, cx) => { if (!this.spot.still()) this.choose(it, cx); })
          .child(div().flex_1().min_w(0).truncate().text_size(13).text_color(i === this.at ? on : t.foreground).child(it.label))
          .when(Boolean(it.note), (e) => e.child(div().flex_none().text_size(11).text_color(i === this.at ? on : t.dim).child(it.note)))
          .when(Boolean(it.key), (e) => e.child(div().text_size(12).text_color(i === this.at ? on : t.dim).child(it.key)))
          .when(i === this.at && Boolean(it.options), (e) => e.child(
            div().id(`${it.id}-options`).flex_none().px(8).py(2).rounded(6).text_size(12).text_color(on)
              .hover((h) => h.bg("#00000033")).on_click((ev, cx) => { cx.stop_propagation(); this.options(it); }).child("Options"))))));
    return this.spot.place(menu, () => closeOverlay(props()?.overlay));
  }
}
