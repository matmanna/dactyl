import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { theme, closeOverlay, props, checking } from "herdr";
import { onPopover, popupCard } from "./dactyl-look.js";
import { dialogButton } from "./dactyl-button.js";
import { lastCopy, stopCopy, takeBack, CARD } from "./dactyl-bring.js";
import { tookBack } from "./dactyl-took-back.js";

const EVERY = 500;
// a record that has not moved for this long is of a copy that was ended from outside
const DEAD = 60000;

const sessions = (n) => `${n} session${n === 1 ? "" : "s"}`;

export default class DactylCopying extends View {
  init(_props, cx) {
    this.run = props()?.run;
    this.record = null;
    if (checking()) return;
    cx.spawn(async (cx) => {
      for (;;) {
        const record = await lastCopy();
        if (record?.run === this.run) this.record = record;
        cx.notify();
        await cx.sleep(EVERY);
      }
    });
  }

  close() {
    closeOverlay(props()?.overlay);
  }

  stop(cx) {
    this.stopping = true;
    cx.notify();
    cx.spawn(() => stopCopy(this.run));
  }

  take(verb, cx) {
    if (this.busy) return;
    this.busy = true;
    cx.spawn(async (cx) => {
      this.done = tookBack(verb, await takeBack(verb));
      if (verb === "restore" && !this.done.failed) this.restored = true;
      this.busy = false;
      cx.notify();
    });
  }

  render() {
    const t = onPopover(theme());
    const record = this.record;
    const made = record?.sessions?.length ?? 0;
    const total = Math.max(record?.total ?? 0, made);
    const running = !record || (record.running && Date.now() - record.at < DEAD);
    const title = this.done?.title ?? (running ? "Copying sessions" : made < total ? `Stopped after ${made} of ${sessions(total)}` : `Copied ${sessions(made)}`);
    const body = this.done ? this.done.body : !running ? "" : this.stopping ? "Stopping after this session" : record ? `${made} of ${total} made` : "";
    const buttons = [];
    if (running) buttons.push(dialogButton(t, "copying-stop", "Stop", { strong: true }).on_click((_e, cx) => this.stop(cx)));
    else {
      if (Object.keys(record.files ?? {}).length && !this.restored) buttons.push(dialogButton(t, "copying-restore", "Restore theme and settings").on_click((_e, cx) => this.take("restore", cx)));
      if (made && (!this.done || this.done.failed || this.restored)) buttons.push(dialogButton(t, "copying-remove", "Remove copied sessions").on_click((_e, cx) => this.take("remove", cx)));
    }
    if (!running) buttons.unshift(dialogButton(t, "copying-close", "Close").on_click(() => this.close()));
    return popupCard(t, v_flex().id("dactyl-copying")).w(CARD.width).h(CARD.height).p(12).gap(8).justify_between()
      .child(v_flex().px(2).pt(2).gap(4)
        .child(div().text_size(13).font_medium().text_color(t.foreground).child(title))
        .child(div().text_size(12).line_height("17px").text_color(t.muted).child(body)))
      .child(h_flex().gap(4).justify_end().children(buttons));
  }
}
