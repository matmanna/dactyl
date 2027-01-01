import { View, div } from "gpui-kit";
import { h_flex } from "gpui-base";
import { theme, run, focused, panes, terminals, terminalRows, closeOverlay, props, checking } from "herdr";
import { CopyMode, Grid, keyToken } from "./motions.js";
import { Appear, MENU } from "./dactyl-motion.js";
import { bindTabs, onTab } from "./dactyl-tabs.js";
import { copiedSelection } from "./dactyl-copied.js";

const WIDTH = 240;

// the window's own selection is a moment behind the key that copies
function between({ at, to, mode }) {
  if (mode !== "line") return { start: at, end: to };
  const [from, until] = at.row <= to.row ? [at, to] : [to, at];
  return { start: { row: from.row, col: 0 }, end: { row: until.row, col: Infinity } };
}

export default class DactylCopyMode extends View {
  init(_props, cx) {
    this.appear = new Appear(cx, MENU);
    this.handle = cx.focus_handle();
    this.handle.focus();
    bindTabs(cx);
    this.ready = false;
    const f = checking() ? null : focused();
    const terminal = f?.shown ?? f?.terminal ?? null;
    this.terminal = terminal;
    this.pane = f?.pane ?? null;
    this.fromBottom = this.scrollOf()?.from_bottom ?? 0;
    this.mode = new CopyMode({
      grid: () => new Grid((from, count) => terminalRows(terminal, from, count)),
      view: () => {
        const s = this.scrollOf();
        if (s) return { top: s.offset, len: s.len };
        const total = terminalRows(terminal, 0, 1)?.total ?? 1;
        return { top: 0, len: total };
      },
      select: (at, to, mode) => { this.chosen = { at, to, mode }; run("terminal.select", { terminal, at, to, mode }); },
      copy: () => { run("terminal.copy"); copiedSelection({ terminal, pane: this.pane, selection: between(this.chosen) }); },
      scroll: (lines) => run("terminal.scroll", { terminal, lines }),
    });
    if (checking()) return;
    if (!terminal) {
      cx.timer.after(0, () => this.close());
      return;
    }
    run("terminal.select", { terminal, at: "cursor" });
    cx.spawn(async (cx) => {
      let cursor = null;
      for (let i = 0; i < 10 && !cursor; i++) {
        cursor = this.selection()?.end ?? null;
        if (!cursor) await cx.sleep(30);
      }
      this.mode.start(cursor);
      this.ready = true;
      this.handle.focus();
      cx.notify();
    });
  }

  scrollOf() {
    return this.pane ? panes().find((p) => p.pane === this.pane)?.scroll ?? null : null;
  }

  selection() {
    return terminals().find((t) => t.address === this.terminal)?.selection ?? focused()?.selection ?? null;
  }

  close() {
    closeOverlay(props()?.overlay);
  }

  leave() {
    const terminal = this.terminal;
    run("terminal.clear_selection", { terminal });
    run("terminal.scroll", { terminal, to: "bottom" });
    if (this.fromBottom > 0) run("terminal.scroll", { terminal, lines: -this.fromBottom });
    this.close();
  }

  render() {
    const t = theme();
    const state = this.mode.label();
    return onTab(this.appear.on(h_flex().id("dactyl-copy-mode")), () => {}).w(WIDTH).h(34).px(12).gap(10).items_center().rounded(10)
      .bg(t.popover).border(1).border_color(t.border).text_size(13)
      .track_focus(this.handle)
      .on_key_down((e, cx) => {
        cx.stop_propagation();
        if (!this.ready) {
          if (e.key === "escape") this.close();
          return;
        }
        this.mode.key(keyToken(e));
        if (this.mode.done) this.leave();
        else cx.notify();
      })
      .child(div().flex_none().font_medium().text_color(t.foreground).child("Copy mode"))
      .child(div().flex_1().min_w(0).truncate().text_color(t.muted).child(state));
  }
}
