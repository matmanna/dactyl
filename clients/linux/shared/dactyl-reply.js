// the keyboard in the activity list, and text typed in a card and sent to its agent
import { TextareaState } from "gpui-base";
import { run, panes, shared, checking } from "herdr";
import { dactylWith, onCore, lastLine } from "./dactyl-command.js";
import { newField } from "./dactyl-field.js";
import { answer, promptOf, replyTo } from "./dactyl-prompt.js";
import { bindTabs, keepBound, onTab } from "./dactyl-tabs.js";

export const ASKED = "dactyl.activity.keys";
const CONTEXT = "DactylReply";
const FIELD = `${CONTEXT} > Input`;
const SEND = "dactyl-reply-send";
const CANCEL = "dactyl-reply-cancel";
const FRESH = 3000;
const WAITS = ["blocked", "failed", "done"];
const SAID = 6000;
// a key that meant something else, such as words meant for a terminal, holds answers back this long
const STRAY = 1000;
// as dactyl prompts reply says it
const UNREAD = "its input could not be read, so nothing was sent";

const sentence = (text) => text.charAt(0).toUpperCase() + text.slice(1);

export class Replies {
  constructor(cx, { leave, scroll, hide = leave }) {
    this.leave = leave;
    this.hide = hide;
    this.scroll = scroll;
    this.handle = cx.focus_handle();
    this.order = [];
    this.sel = null;
    this.open = null;
    this.busy = false;
    this.refused = null;
    // the turn a second enter sends to anyway
    this.anyway = null;
    this.whole = new Set();
    this.sent = new Map();
    this.strayAt = 0;
    this.asked = null;
    // goes to the next card once this one is at work
    this.after = null;
    this.can = false;
    if (checking()) return;
    bindTabs(cx);
    // without a binding of its own, escape in the field closes the popup it is in
    keepBound(cx, [{ keystroke: "enter", action: SEND, context: FIELD }, { keystroke: "escape", action: CANCEL, context: FIELD }]);
    cx.spawn(async (cx) => {
      this.can = await onCore().catch(() => false);
      cx.notify();
    });
  }

  // call from render: a key asked for the list, or to leave it
  wake(cx) {
    const at = Number(shared(ASKED)) || 0;
    if (at === this.asked) return;
    this.asked = at;
    if (Date.now() - at < FRESH) cx.timer.after(30, (cx) => (this.has() ? this.hide(cx) : this.focus(cx)));
  }

  focus(cx) {
    this.strayAt = Date.now();
    this.handle.focus();
    this.sel = this.order[0]?.address ?? null;
    this.scroll(0);
    // is_focused is true from the next frame on
    cx.timer.after(50, (cx) => cx.notify());
  }

  has() {
    return Boolean(this.open) || this.handle.is_focused();
  }

  // cards: [{ address, state, row }] as they are drawn now
  see(cards, cx) {
    const old = this.order;
    this.order = cards;
    const now = (address) => cards.find((c) => c.address === address);
    const at = old.findIndex((c) => c.address === this.sel);
    const went = this.after && now(this.after)?.state === "working" ? this.after : null;
    if (went) this.after = null;
    if (now(this.sel) && went !== this.sel) return;
    // the next one down that waits for the person, else the first that does
    const next = [...old.slice(at + 1), ...old.slice(0, Math.max(at, 0))].map((c) => now(c.address)).find((c) => c && WAITS.includes(c.state))
      ?? now(this.sel) ?? cards[Math.max(at, 0)] ?? cards.at(-1);
    if (next?.address === this.sel) return;
    this.sel = next?.address ?? null;
    // a second press of the same key is not an answer to this one
    this.strayAt = Date.now();
    if (next && at >= 0) cx?.timer.after(0, (cx) => { this.scroll(next.row); cx.notify(); });
  }

  card() {
    return this.order.find((c) => c.address === this.sel);
  }

  move(by) {
    const at = this.order.findIndex((c) => c.address === this.sel);
    const to = this.order[Math.min(Math.max(at + by, 0), this.order.length - 1)];
    if (!to) return;
    this.sel = to.address;
    this.after = null;
    this.scroll(to.row);
  }

  // a card that grew keeps its end in view
  follow(cx) {
    cx.notify();
    cx.timer.after(50, () => {
      const row = this.order.find((c) => c.address === this.sel)?.row;
      if (row !== undefined) this.scroll(row);
    });
  }

  takes(address) {
    return this.can && replyTo(address) !== null;
  }

  start(address, cx) {
    if (this.busy || this.open === address || !this.takes(address)) return;
    this.sel = address;
    this.open = address;
    this.refused = null;
    this.anyway = null;
    this.read = replyTo(address);
    this.input?.release();
    this.input = newField(cx, { placeholder: "Reply" }, TextareaState);
    this.input.set_auto_grow(1, 6);
    this.input.on("change", (_e, cx) => { this.refused = null; this.anyway = null; cx.notify(); });
    this.input.focus();
    cx.timer.after(30, () => this.input?.focus());
    this.follow(cx);
  }

  stop(cx) {
    this.open = null;
    this.refused = null;
    this.anyway = null;
    this.handle.focus();
    cx.notify();
  }

  send(cx) {
    const address = this.open;
    const text = this.input?.value() ?? "";
    if (!address || this.busy || !text.trim()) return;
    const anyway = this.anyway;
    if (anyway && Date.now() - this.strayAt < STRAY) {
      // the same enter held down is no second one
      this.strayAt = Date.now();
      return;
    }
    this.busy = true;
    this.refused = null;
    this.anyway = null;
    const read = anyway ?? this.read ?? replyTo(address);
    cx.notify();
    cx.spawn(async (cx) => {
      let wrong = null;
      try {
        const r = await dactylWith(text, ["prompts", "reply", ...(read ? [`--id=${read}`] : []), ...(anyway ? ["--unread-input"] : []), address, "-"], { timeout: 45000 });
        if (r.code !== 0) wrong = lastLine(r) || "nothing was sent";
      } catch (e) {
        wrong = String(e?.message ?? e);
      }
      this.busy = false;
      if (wrong) {
        this.anyway = read && !anyway && wrong === UNREAD ? read : null;
        if (this.anyway) this.strayAt = Date.now();
        this.refused = this.anyway ? "Its input can't be read. Unsent text there would be sent too." : sentence(wrong);
        // a second enter answers what the card shows by then
        this.read = null;
        this.input.focus();
        this.follow(cx);
      } else {
        this.note(address, text, cx);
        this.open = null;
        this.after = address;
        this.handle.focus();
      }
      cx.notify();
    });
  }

  note(address, text, cx) {
    this.sent.set(address, { text: text.trim().replace(/\s+/g, " "), at: Date.now() });
    cx.timer?.after(SAID + 50, (cx) => cx.notify());
  }

  // the line sent last, until the agent's next state has been up for a moment
  sentTo(address, state) {
    const it = this.sent.get(address);
    if (it && state !== "working" && Date.now() - it.at > SAID) this.sent.delete(address);
    return this.sent.get(address)?.text ?? null;
  }

  pick(address, read, key, cx) {
    if (key === read.own) return this.start(address, cx);
    const option = read.options[Number(key) - 1];
    if (option && answer(address, read, key, cx)) {
      this.note(address, option.label, cx);
      this.after = address;
    }
    // output does not redraw the list, and a second question can follow the first without a new report
    for (const ms of [200, 600, 1500]) cx.timer?.after(ms, (cx) => cx.notify());
    cx.notify();
  }

  jump(address) {
    run("agent.focus", { terminal: address });
  }

  back() {
    const pane = panes().find((p) => p.focused)?.pane;
    if (pane) run("pane.focus", { pane });
  }

  key(e, cx) {
    const k = e.key;
    const plain = !e.modifiers?.control && !e.modifiers?.alt && !e.modifiers?.platform;
    if (this.open) {
      if (k !== "escape") return;
      this.stop(cx);
      return cx.stop_propagation();
    }
    if (!plain) return;
    const address = this.sel;
    if (e.is_held && !["down", "up", "j", "k"].includes(k)) return cx.stop_propagation();
    if (k === "escape") this.leave(cx);
    else if (k === "down" || k === "j") this.move(1);
    else if (k === "up" || k === "k") this.move(-1);
    else if (!address) return;
    else if (address.startsWith("group:")) { if (k === "enter" || k === "space") this.card()?.fold(); }
    else if (k === "enter" && this.card()?.go) { this.card().go(); this.leave(cx, true); }
    else if (k === "enter" && !e.modifiers?.shift) { this.jump(address); this.leave(cx, true); }
    else {
      const read = /^([adr1-9]|space)$/.test(k) ? promptOf(address) : null;
      const key = k === "a" ? read?.yes : k === "d" ? read?.no : /^[1-9]$/.test(k) && read?.options[k - 1] ? k : null;
      const calm = Date.now() - this.strayAt >= STRAY;
      if (read && (key || k === "space") && long(read) && !this.whole.has(read.key)) { if (calm) { this.whole.add(read.key); this.follow(cx); } }
      else if (key) { if (calm) this.pick(address, read, key, cx); }
      else if (k === "r" && this.takes(address)) { if (calm) this.start(address, cx); }
      else this.strayAt = Date.now();
    }
    cx.stop_propagation();
    cx.notify();
  }

  // the list, with its keys
  attach(el) {
    return onTab(el, (by) => { if (!this.open) this.move(by); }, CONTEXT).track_focus(this.handle)
      .on_action(SEND, (_e, cx) => { cx.stop_propagation(); this.send(cx); })
      .on_action(CANCEL, (_e, cx) => { cx.stop_propagation(); this.stop(cx); })
      .on_key_down((e, cx) => this.key(e, cx));
  }
}

// a card shows this much at first. nothing can be picked until all of it was shown
export const SHORT = 8;
const LONGEST = 600;
export const long = (read) => read.lines.length > SHORT + 4 || read.lines.join("").length > LONGEST;
