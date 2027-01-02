import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { theme, closeOverlay, props, checking } from "herdr";
import { onPopover, popupCard } from "./dactyl-look.js";
import { dialogButton } from "./dactyl-button.js";
import { copyState, stopCopy, takeBack, settled, CARD } from "./dactyl-bring.js";
import { tookBack, sessions, stayed } from "./dactyl-took-back.js";

const EVERY = 700;
// a copy of several sources lets go of its lock between them
const ENDED = 2;
const NEVER = 6;

export default class DactylCopying extends View {
  init(_props, cx) {
    this.run = props()?.run;
    this.state = null;
    this.quiet = 0;
    if (checking()) return;
    cx.spawn(async (cx) => {
      for (;;) {
        this.see(await copyState());
        cx.notify();
        await cx.sleep(EVERY);
      }
    });
  }

  see(state) {
    if (!state) return;
    this.state = state;
    this.quiet = state.running ? 0 : this.quiet + 1;
    // the one card is used again by a later copy
    if (state.running && (this.done || this.asking || state.run !== this.run)) {
      Object.assign(this, { run: state.run, done: null, asking: null, stopping: false });
    }
    this.seen ||= state.running || state.run === this.run;
    const ended = this.quiet >= ENDED && state.run === this.run;
    if ((!this.seen && this.quiet >= NEVER) || (ended && state.brief && !state.stopped && state.made >= state.total)) this.close();
  }

  close() {
    closeOverlay(props()?.overlay);
  }

  stop(cx) {
    this.stopping = true;
    cx.notify();
    cx.spawn(() => stopCopy(this.state?.run ?? this.run));
  }

  take(cx, work) {
    if (this.busy) return;
    this.busy = true;
    cx.spawn(async (cx) => {
      await work();
      this.busy = false;
      cx.notify();
    });
  }

  ask(cx) {
    this.take(cx, async () => {
      const said = await takeBack("remove", "--dry-run");
      if (said.state === "failed" || !said.removed) this.done = tookBack("remove", said);
      else this.asking = { said, sure: settled() };
    });
  }

  remove(cx) {
    if (!this.asking.sure()) return;
    this.asking = null;
    this.take(cx, async () => { this.done = tookBack("remove", await takeBack("remove")); });
  }

  restore(cx) {
    this.take(cx, async () => { this.done = tookBack("restore", await takeBack("restore")); });
  }

  render() {
    const t = onPopover(theme());
    const s = this.state;
    const running = !s || s.running || this.quiet < ENDED;
    let title, body;
    // taking back is on the left and asks; what ends the card is where Stop was
    const left = [];
    let right;
    if (this.asking && !running) {
      const n = this.asking.said.removed;
      [title, body] = [`Remove ${sessions(n)}?`, ["Their history goes", stayed(this.asking.said)].filter(Boolean).join(". ")];
      left.push(dialogButton(t, "copying-sure", `Remove ${sessions(n)}`).on_click((_e, cx) => this.remove(cx)));
      right = dialogButton(t, "copying-cancel", "Cancel", { strong: true }).on_click((_e, cx) => { this.asking = null; cx.notify(); });
    } else if (running) {
      title = "Copying sessions";
      body = this.stopping ? "Stopping after this session" : s && s.run === this.run && s.total ? `${s.made} of ${s.total} made` : "";
      right = dialogButton(t, "copying-stop", "Stop", { strong: true }).on_click((_e, cx) => this.stop(cx));
    } else {
      title = this.done?.title ?? (s.made < s.total ? `Stopped after ${s.made} of ${sessions(s.total)}` : `Copied ${sessions(s.made)}`);
      body = this.done?.body ?? "";
      if (s.copied) left.push(dialogButton(t, "copying-remove", "Remove copied sessions").on_click((_e, cx) => this.ask(cx)));
      if (s.changed) left.push(dialogButton(t, "copying-restore", "Restore theme and settings").on_click((_e, cx) => this.restore(cx)));
      right = dialogButton(t, "copying-close", "Close", { strong: true }).on_click(() => this.close());
    }
    return popupCard(t, v_flex().id("dactyl-copying")).w(CARD.width).h(CARD.height).p(12).gap(8).justify_between()
      .child(v_flex().px(2).pt(2).gap(4)
        .child(div().text_size(13).font_medium().text_color(t.foreground).child(title))
        .child(div().text_size(12).line_height("17px").text_color(t.muted).child(body)))
      .child(h_flex().gap(4).justify_between()
        .child(h_flex().gap(4).children(left))
        .child(right));
  }
}
