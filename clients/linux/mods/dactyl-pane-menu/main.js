// Dactyl pane menu — the "…" menu from the pane header (popup).
import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { theme, run, closeOverlay, props } from "herdr";
import { popupOpened, popupClosed } from "./dactyl-popup.js";

export default class DactylPaneMenu extends View {
  init() {
    this.overlay = props()?.overlay;
    this.pane = props()?.pane;
    popupOpened("dactyl-pane-menu", this.overlay, this.pane);
  }

  close() {
    popupClosed("dactyl-pane-menu", this.overlay, this.pane);
  }

  item(t, id, label, action, keys) {
    return h_flex().id(id).h(32).px(10).gap(8).items_center().rounded(8).cursor_pointer()
      .hover((s) => s.bg(t.hover))
      .on_click(() => { closeOverlay(props()?.overlay); action(); })
      .child(div().flex_1().text_size(13).text_color(t.foreground).child(label))
      .when(Boolean(keys), (e) => e.child(div().text_size(12).text_color(t.dim).child(keys)));
  }

  render() {
    const t = theme();
    const pane = props()?.pane;
    const terminal = props()?.terminal;
    return v_flex().id("dactyl-pane-menu").w(220).p(8).rounded(12).bg(t.popover).border(1).border_color(t.border).gap(2)
      .child(this.item(t, "pm-split-r", "Split right", () => run("pane.split", { direction: "right", pane })))
      .child(this.item(t, "pm-split-d", "Split down", () => run("pane.split", { direction: "down", pane })))
      .child(this.item(t, "pm-zoom", "Zoom pane", () => run("pane.zoom", { pane })))
      .child(this.item(t, "pm-rename", "Rename pane", () => run("pane.rename", { pane, name: "" })))
      .child(div().h(1).my(4).bg(t.border))
      .child(this.item(t, "pm-close", "Close pane", () => run("pane.close", { pane })));
  }
}
