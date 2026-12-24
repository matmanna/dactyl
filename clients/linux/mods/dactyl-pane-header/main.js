// Dactyl pane header — phase 0 prototype.
// Program icon + name + dim path, status indicator, hover split/zoom/close,
// and a "…" menu; replaces the stock `sheet-pane` header in the dactyl layout.
import { View, div, svg } from "gpui-kit";
import { h_flex } from "gpui-base";
import { panes, props, run, theme, home, openOverlay, layoutOptions } from "herdr";
import { below } from "./dactyl-status.js";
import { paneLabel } from "./dactyl-bar.js";
import { asBlock } from "./dactyl-icons.js";
import { askClose } from "./dactyl-close.js";
import { wasDismissed } from "./dactyl-popup.js";
import { reduced } from "./dactyl-motion.js";

// Pane title icons are monochrome (tinted) unlike the colored tab icons.
function icon(p, size, color) {
  const path = p?.icon;
  if (!path) return svg("mods/dactyl-pane-header/terminal.svg").size(size).flex_none().text_color(color);
  return svg(path).size(size).flex_none().text_color(color);
}

function folder(cwd) {
  if (!cwd) return "";
  const h = home();
  return cwd === h ? "~" : cwd.startsWith(h + "/") ? "~" + cwd.slice(h.length) : cwd;
}

export default class DactylPaneHeader extends View {
  init() {
    this.hovered = false;
  }

  button(t, id, glyph, command, args, tip) {
    return div().id(id).p(4).rounded(6).text_color(t.muted)
      .hover((s) => s.bg(t.hover).text_color(t.foreground))
      .tooltip(tip)
      .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
      .on_click((_e, cx) => { cx.stop_propagation(); if (command === "pane.close") askClose(command, args); else run(command, args); })
      .child(svg(`mods/dactyl-pane-header/${glyph}.svg`).size(14));
  }

  render() {
    const pane = props()?.pane;
    const p = asBlock(panes().find((x) => x.pane === pane));
    // a header of no height still paints its content, so draw none
    if (!p || layoutOptions().pane_headers === "hidden") return div();
    const t = theme();
    const name = paneLabel(p);
    const pic = icon(p.program, 14, p.focused ? t.foreground : t.dim);
    const st = p.status;
    const loc = folder(p.cwd);
    const menu = () => {
      const b = this.menuAt;
      const at = below(b, 220, "right", 4);
      openOverlay({ mod: "dactyl-pane-menu", kind: "popup", frame: "none", width: 220, at, props: { pane, terminal: p.terminal } });
    };

    return h_flex()
      .id(`dh-${pane}`)
      .size_full()
      .pl(14)
      .pr(10)
      .gap(8)
      .items_center()
      .bg(t.background)
      .text_size(12.5)
      .on_hover((hovered, cx) => { this.hovered = hovered; cx.notify(); })
      .on_click(() => run("pane.focus", { pane }))
      .child(div().flex_none().opacity(p.focused ? 1 : 0.65).child(pic))
      .child(div().flex_none().truncate().max_w(260).font_medium().text_color(p.focused ? t.foreground : t.muted).child(name))
      .child(div().flex_1().truncate().text_color(t.dim).child(loc ? `${loc}${p.branch ? " · " + p.branch : ""}` : ""))
      .when(st === "working", (el) => el.child(svg("mods/dactyl-pane-header/spinner.svg").size(12).flex_none().text_color(t.working).when(!reduced(), (s) => s.spin(900))))
      .when(st === "blocked", (el) => el.child(div().flex_none().px(6).h(18).flex().items_center().rounded(5).bg(t.blocked + "26").text_size(10.5).font_semibold().text_color(t.blocked).child("Needs you")))
      .when(st === "done", (el) => el.child(div().size(7).flex_none().rounded(4).bg(t.done)))
      .when(st === "failed", (el) => el.child(div().size(7).flex_none().rounded(4).bg(t.failed)))
      .when(this.hovered, (el) => el
        .child(this.button(t, `dh-r-${pane}`, "split-right", "pane.split", { direction: "right", pane }, "Split right"))
        .child(this.button(t, `dh-d-${pane}`, "split-down", "pane.split", { direction: "down", pane }, "Split down"))
        .child(this.button(t, `dh-z-${pane}`, p.zoomed ? "unzoom" : "zoom", "pane.zoom", { pane }, p.zoomed ? "Unzoom" : "Zoom"))
        .child(this.button(t, `dh-x-${pane}`, "close", "pane.close", { pane }, "Close pane")))
      .child(
        div().id(`dh-m-${pane}`).size(28).flex_none().flex().items_center().justify_center().rounded(6).text_color(t.dim)
          .hover((s) => s.bg(t.hover).text_color(t.foreground))
          .on_mouse_down("left", (e, cx) => { this.menuAt = e.bounds; this.menuWasOpen = wasDismissed("dactyl-pane-menu", pane); cx.stop_propagation(); })
          .on_click((_e, cx) => { cx.stop_propagation(); if (!this.menuWasOpen) menu(); })
          .child(svg("mods/dactyl-pane-header/dots.svg").size(14))
      );
  }
}
