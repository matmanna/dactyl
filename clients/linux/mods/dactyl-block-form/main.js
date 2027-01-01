import { View, div } from "gpui-kit";
import { v_flex, h_flex, ScrollHandle } from "gpui-base";
import { theme, closeOverlay, props, shared, panes, spaces, home, checking } from "herdr";
import { newField, fieldBox } from "./dactyl-field.js";
import { scrollbar } from "./dactyl-scrollbar.js";
import { switchControl } from "./dactyl-switch.js";
import { blocks, loadBlocks, startBlock, offerRestart, FORM } from "./dactyl-blockopen.js";
import { PLACES, targetFor } from "./dactyl-blocks.js";
import { initialValues, checkValues, choiceName } from "./dactyl-blockform.js";
import { Appear } from "./dactyl-motion.js";
import { onPopover, popupCard } from "./dactyl-look.js";
import { dialogButton, segment } from "./dactyl-button.js";
import { covers, keepBound } from "./dactyl-tabs.js";

const FRESH = 15000;
const TYPED = ["text", "path", "json", "integer", "number"];
// an input moves on tab by itself and says nothing, so tab is bound here
const CONTEXT = "DactylBlockForm";
const TABS = [["tab", "dactyl-block-next"], ["shift-tab", "dactyl-block-previous"]];

export default class DactylBlockForm extends View {
  init(_props, cx) {
    this.appear = new Appear(cx);
    this.handle = cx.focus_handle();
    this.handle.focus();
    this.scroller = ScrollHandle.new();
    const ask = shared(FORM);
    this.ask = ask && Date.now() - (ask.at ?? 0) <= FRESH ? ask : null;
    this.block = blocks().find((b) => b.flavor === this.ask?.flavor) ?? null;
    this.fields = this.block?.fields ?? [];
    this.values = initialValues(this.fields);
    this.offered = this.ask?.place === "session" ? [["session", "New session"], ...PLACES] : PLACES;
    this.places = Object.fromEntries(this.offered);
    this.place = this.places[this.ask?.place] ? this.ask.place : "right";
    this.at = 0;
    this.error = "";
    this.inputs = {};
    if (checking()) return;
    if (!this.block) {
      cx.timer.after(0, () => this.close());
      return;
    }
    keepBound(cx, TABS.flatMap(([keystroke, action]) => [{ keystroke, action, context: CONTEXT }, { keystroke, action, context: `${CONTEXT} > Input` }]));
    for (const [i, f] of this.fields.entries()) {
      if (!TYPED.includes(f.kind)) continue;
      const input = newField(cx, { value: this.values[f.name] });
      input.on("change", (_e, cx) => { this.values[f.name] = input.value(); this.error = ""; cx.notify(); });
      input.on("submit", (_e, cx) => this.open(cx));
      this.inputs[f.name] = input;
    }
    this.focus(0);
    cx.timer.after(300, () => this.focus(this.at));
  }

  close() {
    closeOverlay(props()?.overlay);
  }

  // the rows are the fields, then where the block goes
  focus(i) {
    this.at = i;
    const input = this.inputs[this.fields[i]?.name];
    if (input) input.focus();
    else this.handle.focus();
    this.scroller.scroll_to_item(i);
  }

  where() {
    // a new session starts where the focused pane is
    const to = targetFor(panes(), spaces(), { pane: this.ask?.pane, space: this.ask?.space });
    return { home: home(), cwd: to.space?.machine ? "" : to.pane?.cwd ?? to.space?.folder ?? "" };
  }

  check() {
    return checkValues(this.fields, this.values, this.where());
  }

  open(cx) {
    if (this.busy || !this.block) return;
    const { options, errors, empty, ready } = this.check();
    if (!ready) {
      this.tried = true;
      this.focus(this.fields.findIndex((f) => errors[f.name] || empty.includes(f.name)));
      return cx.notify();
    }
    this.busy = true;
    this.error = "";
    cx.notify();
    cx.spawn(async (cx) => {
      // the list may be older than init.lua
      await loadBlocks();
      const error = await startBlock(this.block, { pane: this.ask.pane, space: this.ask.space, place: this.place }, options);
      if (!error || (await offerRestart(this.block, { pane: this.ask.pane, space: this.ask.space, place: this.place }, options, error))) return this.close();
      this.busy = false;
      this.error = error;
      // a click on Open took the keyboard out of the field
      this.focus(this.at);
      cx.notify();
    });
  }

  step(by) {
    const f = this.fields[this.at];
    if (!f) {
      const names = this.offered.map((p) => p[0]);
      this.place = names[(names.indexOf(this.place) + by + names.length) % names.length];
    } else if (f.kind === "choice") {
      const n = f.choices.length;
      const now = this.values[f.name];
      this.values[f.name] = now < 0 ? (by > 0 ? 0 : n - 1) : (now + by + n) % n;
    } else if (f.kind === "boolean") {
      this.values[f.name] = by > 0;
    }
  }

  segments(t, id, options, on, pick) {
    return h_flex().flex_wrap().gap(2).children(options.map(([value, label], n) =>
      segment(t, `${id}-${n}`, String(label), on === value)
        .on_click((_e, cx) => { pick(value); this.error = ""; cx.notify(); })));
  }

  row(t, f, i, errors) {
    const head = v_flex().flex_1().min_w(0).gap(2)
      .child(div().text_size(13).text_color(t.foreground).child(f.label))
      .when(Boolean(f.about), (e) => e.child(div().text_size(12).text_color(t.muted).child(f.about)));
    const box = v_flex().id(`bf-row-${i}`).flex_none().w_full().px(10).py(8).gap(6).rounded(8)
      .when(this.at === i, (e) => e.bg(t.hover))
      .on_mouse_down("left", (_e, cx) => { if (this.at !== i) { this.focus(i); cx.notify(); } });
    if (f.kind === "boolean") {
      return box.child(h_flex().gap(12).items_center().child(head).child(switchControl({
        id: `bf-${f.name}`, on: this.values[f.name], label: f.label,
        onChange: (next, cx) => { this.values[f.name] = next; cx.notify(); },
      })));
    }
    const wrong = errors[f.name] ? [div().text_size(12).text_color(t.failed ?? t.blocked).child(errors[f.name])] : [];
    if (f.kind === "choice") {
      const options = f.choices.map((_c, n) => [n, choiceName(f, n)]);
      return box.child(head).child(this.segments(t, `bf-${f.name}`, options, this.values[f.name], (n) => {
        this.values[f.name] = this.values[f.name] === n && !f.required ? -1 : n;
      })).children(wrong);
    }
    return box.child(head)
      .child(fieldBox(t, this.inputs[f.name], { wrong: Boolean(errors[f.name]) }).w_full())
      .children(wrong);
  }

  render() {
    const t = onPopover(theme());
    const block = this.block;
    const shell = popupCard(t, v_flex().id("dactyl-block-form")).track_focus(this.handle).w(440).py(14).gap(8);
    if (!block) return this.appear.on(shell);
    const { errors, empty } = this.check();
    if (this.tried) for (const name of empty) errors[name] = "Needs a value";
    const last = this.fields.length;
    const turn = (by) => (_e, cx) => { this.focus((this.at + by) % (last + 1)); cx.notify(); };
    return covers(this.appear.on(shell))
      .key_context(CONTEXT)
      .on_action(TABS[0][1], turn(1))
      .on_action(TABS[1][1], turn(last))
      .on_key_down((e, cx) => {
        const k = e.key;
        const typing = Boolean(this.inputs[this.fields[this.at]?.name]);
        if (k === "escape") this.close();
        else if (k === "enter") { if (!typing) this.open(cx); }
        else if (k === "down") this.focus(Math.min(this.at + 1, last));
        else if (k === "up") this.focus(Math.max(this.at - 1, 0));
        else if (!typing && (k === "left" || k === "right")) this.step(k === "right" ? 1 : -1);
        else if (!typing && k === "space") {
          const f = this.fields[this.at];
          if (f?.kind === "boolean") this.values[f.name] = !this.values[f.name];
          else this.step(1);
        } else return;
        cx.stop_propagation();
        cx.notify();
      })
      .child(v_flex().px(18).gap(4)
        .child(div().text_size(15).font_medium().text_color(t.foreground).child(block.title))
        .when(Boolean(block.about), (e) => e.child(div().text_size(13).text_color(t.muted).child(block.about))))
      .child(scrollbar("bf-rows", v_flex().id("bf-rows").track_scroll(this.scroller).overflow_y_scroll().max_h(520).w_full().px(8)
        .children(this.fields.map((f, i) => this.row(t, f, i, errors)))
        .child(v_flex().id("bf-place").flex_none().w_full().px(10).py(8).gap(6).rounded(8)
          .when(this.at === last, (e) => e.bg(t.hover))
          .on_mouse_down("left", (_e, cx) => { if (this.at !== last) { this.focus(last); cx.notify(); } })
          .child(div().text_size(13).text_color(t.foreground).child("Open in"))
          .child(this.segments(t, "bf-place", this.offered, this.place, (v) => { this.place = v; })))))
      .when(Boolean(this.error), (e) => e.child(div().id("bf-error").px(18).text_size(12).text_color(t.failed ?? t.blocked).child(this.error)))
      .child(h_flex().px(18).pt(4).gap(4).justify_end()
        .child(dialogButton(t, "bf-cancel", "Cancel", { key: "Esc" }).on_click(() => this.close()))
        .child(dialogButton(t, "bf-open", "Open", { key: "Enter", strong: true }).opacity(this.busy ? 0.4 : 1).on_click((_e, cx) => this.open(cx))));
  }
}
