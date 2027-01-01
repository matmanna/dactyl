import { View, div } from "gpui-kit";
import { theme, props, run, closeOverlay, checking } from "herdr";
import { ask } from "./dactyl-transfers.js";

// a drag that leaves the window says nothing, and one held still says nothing either
const QUIET = 2500;

export default class DactylDrop extends View {
  init(_props, cx) {
    this.moved = Date.now();
    if (checking()) return;
    cx.spawn(async (cx) => {
      for (;;) {
        await cx.sleep(500);
        const quiet = Date.now() - this.moved > QUIET;
        if (quiet === this.quiet) continue;
        this.quiet = quiet;
        cx.notify();
      }
    });
  }

  render() {
    const t = theme();
    const { target, overlay } = props() ?? {};
    if (!target) return div();
    return div().id("dactyl-drop").size_full()
      .on_window_mouse_move((_e, cx) => { this.moved = Date.now(); if (this.quiet) { this.quiet = false; cx.notify(); } })
      .on_drop((e) => {
        if (e.paths.length) ask({ kind: "drop", machine: target.machine, terminal: target.terminal, to: target.folder, paths: e.paths });
        closeOverlay(overlay);
        run("pane.focus", { pane: target.pane });
      })
      .when(!this.quiet, (el) => el.border(2).border_color(t.accent).rounded_b(10).flex().items_end().justify_center().pb(20)
        .child(div().px(12).h(30).flex().items_center().rounded(8).bg(t.popover ?? t.chrome).border(1).border_color(t.border)
          .text_size(13).text_color(t.foreground).child(`Send to ${target.machine}`)));
  }
}
