import { View, div, svg } from "gpui-kit";
import { h_flex } from "gpui-base";
import { props, run, theme, home, openOverlay } from "herdr";
import { below, reportOf, runsAgent } from "./dactyl-status.js";
import { headersHidden } from "./dactyl-reveal.js";
import { endedText, endedWith, paneLabel, tilde } from "./dactyl-bar.js";
import { asBlock } from "./dactyl-icons.js";
import { WELCOME } from "./dactyl-welcome.js";
import { askClose } from "./dactyl-close.js";
import { tip } from "./dactyl-shortcut.js";
import { whole } from "./dactyl-retry.js";
import { drawnPanes, drawnTerminals } from "./dactyl-once.js";
import { wasDismissed } from "./dactyl-popup.js";
import { headAt, headSized } from "./dactyl-heads.js";
import { transfers, headLine } from "./dactyl-transfers.js";
import { resting, during, STEPS } from "./dactyl-motion.js";
import { pullPane, pullGrip, onGrip } from "./dactyl-pull.js";

// Pane title icons are monochrome (tinted) unlike the colored tab icons.
function icon(p, size, color) {
  return svg(p?.icon || "mods/dactyl-pane-header/terminal.svg").size(size).flex_none().text_color(color);
}

// spinner-<n>.svg is spinner-0.svg turned by n sixths
function spinner(t) {
  const turn = (n) => svg(`mods/dactyl-pane-header/spinner-${n}.svg`).size(12).flex_none().text_color(t.working);
  if (resting()) return turn(0);
  return div().relative().size(12).flex_none().children(Array.from({ length: STEPS }, (_, n) =>
    div().absolute().left(0).top(0).h(12).overflow_hidden()
      .child(during(12, (step) => step === n))
      .child(turn(n).absolute().left(0).top(0))));
}

export default class DactylPaneHeader extends View {
  init() {
    this.hovered = false;
  }

  button(t, id, glyph, command, args, name) {
    return div().id(id).p(4).rounded(6).text_color(t.muted)
      .hover((s) => s.bg(t.hover).text_color(t.foreground))
      .tooltip(tip(name, command, args))
      .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
      .on_click((_e, cx) => { cx.stop_propagation(); if (command === "pane.close") askClose(command, args); else run(command, args); })
      .when(command === "pane.split", (e) => e.on_mouse_down("right", (_e, cx) => {
        cx.stop_propagation();
        openOverlay({ mod: "dactyl-menu", kind: "popup", frame: "none", width: 230, height: 1, props: { kind: "open", target: { place: args.direction, pane: args.pane } } });
      }))
      .child(svg(`mods/dactyl-pane-header/${glyph}.svg`).size(14));
  }

  // the window's grip lies over the header and takes its presses, but not from a box of no size
  grip(pane) {
    return div().id(`dh-g-${pane}`).absolute().left(0).top(0).right(0).h(0)
      .on_mouse_down_out((e) => {
        this.gripped = onGrip(pane, this.box, e.position) ? { x: e.position.x, y: e.position.y, since: Date.now() } : null;
        this.pulled = false;
      })
      .on_window_mouse_move((e) => {
        this.box = e.bounds;
        if (e.pressed_button !== "left" || this.held) this.gripped = null;
        if (this.gripped) this.pulled = pullGrip(pane, this.gripped, this.pulled, e);
      });
  }

  render(cx) {
    return whole(this, cx, () => this.draw());
  }

  draw() {
    const pane = props()?.pane;
    const p = asBlock(drawnPanes().find((x) => x.pane === pane));
    if (!p) return div();
    // a header of no height still paints its content, so draw none
    const placed = (el) => el.size_full().on_window_mouse_move((e, cx) => headAt(pane, e, cx))
      .on_mouse_down_out((e, cx) => headAt(pane, e, cx)).on_size_change((size, cx) => headSized(pane, size, cx));
    if (headersHidden()) return placed(div().id(`dh-none-${pane}`)).child(this.grip(pane));
    const t = theme();
    if (p.mod === WELCOME && drawnPanes().filter((x) => x.tab === p.tab).length === 1) return div().id("dactyl-page-header").size_full().bg(t.background).on_mouse_down("left", (_e, cx) => cx.stop_propagation());
    const name = paneLabel(p);
    const pic = icon(p.program, 14, p.focused ? t.foreground : t.dim);
    const ended = endedWith(drawnTerminals().find((x) => x.address === p.terminal));
    const st = ended !== null ? null : p.status === "blocked" && runsAgent(reportOf(p.terminal)) ? "working" : p.status;
    const moving = transfers().filter((x) => x.state === "running" && x.terminal && x.terminal === p.terminal).pop();
    const loc = p.page ? "" : tilde(p.cwd, home());
    const menu = () => {
      const b = this.menuAt;
      const at = below(b, 220, "right", 4);
      openOverlay({ mod: "dactyl-pane-menu", kind: "popup", frame: "none", width: 220, at, props: { pane, terminal: p.terminal } });
    };

    return h_flex()
      .id(`dh-${pane}`)
      .relative()
      .size_full()
      .pl(14)
      .pr(10)
      .gap(8)
      .items_center()
      .bg(t.background)
      .text_size(12.5)
      .on_hover((hovered, cx) => { this.hovered = hovered; cx.notify(); })
      .on_click(() => run("pane.focus", { pane }))
      .on_mouse_down("left", (e) => { this.held = { x: e.position.x, y: e.position.y }; })
      .on_window_mouse_up("left", () => { this.held = null; })
      // an element keeps one listener of a kind
      .on_window_mouse_move((e, cx) => {
        headAt(pane, e, cx);
        if (this.held && (e.pressed_button !== "left" || pullPane(pane, this.held, e))) this.held = this.gripped = null;
      })
      .on_mouse_down_out((e, cx) => headAt(pane, e, cx))
      .on_size_change((size, cx) => headSized(pane, size, cx))
      .child(this.grip(pane))
      .child(div().flex_none().opacity(p.focused ? 1 : 0.65).child(pic))
      .child(div().flex_none().truncate().max_w(260).font_medium().text_color(p.focused ? t.foreground : t.muted).child(name))
      .child(div().flex_1().truncate().text_color(t.dim).child(loc ? `${loc}${p.branch ? " · " + p.branch : ""}` : ""))
      .when(Boolean(moving), (el) => el.child(div().id(`dh-f-${pane}`).flex_none().truncate().max_w(320).px(6).py(2).rounded(5).text_size(11.5).text_color(t.muted)
        .hover((s) => s.bg(t.hover).text_color(t.foreground))
        .on_mouse_down("left", (e, cx) => { this.filesAt = e.bounds; this.filesWereOpen = wasDismissed("dactyl-files"); cx.stop_propagation(); })
        .on_click((_e, cx) => { cx.stop_propagation(); if (!this.filesWereOpen) openOverlay({ mod: "dactyl-files", kind: "popup", frame: "none", width: 380, at: below(this.filesAt, 380, "right"), props: { pane } }); })
        .child(headLine(moving))))
      .when(st === "working" || p.page === "loading", (el) => el.child(spinner(t)))
      .when(st === "blocked", (el) => el.child(div().flex_none().px(6).h(18).flex().items_center().rounded(5).bg(t.blocked + "26").text_size(10.5).font_semibold().text_color(t.blocked).child("Needs you")))
      .when(st === "done", (el) => el.child(div().size(7).flex_none().rounded(4).bg(t.done)))
      .when(st === "failed", (el) => el.child(div().size(7).flex_none().rounded(4).bg(t.failed)))
      .when(ended !== null, (el) => el.child(div().flex_none().text_size(11.5).text_color(ended ? t.failed : t.muted).child(endedText(ended))))
      .when(this.hovered, (el) => el
        .child(this.button(t, `dh-r-${pane}`, "split-right", "pane.split", { direction: "right", pane }, "Split right"))
        .child(this.button(t, `dh-d-${pane}`, "split-down", "pane.split", { direction: "down", pane }, "Split down"))
        .child(this.button(t, `dh-z-${pane}`, p.zoomed ? "unzoom" : "zoom", "pane.zoom", { pane }, p.zoomed ? "Unzoom" : "Zoom"))
        .child(this.button(t, `dh-x-${pane}`, "close", "pane.close", { pane }, "Close pane")))
      .child(
        div().id(`dh-m-${pane}`).size(28).flex_none().flex().items_center().justify_center().rounded(6).text_color(t.dim)
          .hover((s) => s.bg(t.hover).text_color(t.foreground))
          .tooltip(tip("Pane menu", "mod.open", { name: "dactyl-pane-menu" }))
          .on_mouse_down("left", (e, cx) => { this.menuAt = e.bounds; this.menuWasOpen = wasDismissed("dactyl-pane-menu", pane); cx.stop_propagation(); })
          .on_click((_e, cx) => { cx.stop_propagation(); if (!this.menuWasOpen) menu(); })
          .child(svg("mods/dactyl-pane-header/dots.svg").size(14))
      );
  }
}
