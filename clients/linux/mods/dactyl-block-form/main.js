import { View, div } from "gpui-kit";
import { v_flex, h_flex, InputState, Input, ScrollHandle } from "gpui-base";
import { theme, closeOverlay, props, shared, panes, spaces, home, checking } from "herdr";
import { switchControl } from "./dactyl-switch.js";
import { blocks, loadBlocks, startBlock, offerRestart, FORM } from "./dactyl-blockopen.js";
import { PLACES, targetFor } from "./dactyl-blocks.js";
import { initialValues, checkValues } from "./dactyl-blockform.js";
import { Appear } from "./dactyl-motion.js";
import { onPopover } from "./dactyl-look.js";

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
    this.places = Object.fromEntries(PLACES);
    this.place = this.places[this.ask?.place] ? this.ask.place : "right";
    this.at = 0;
    this.error = "";
    this.inputs = {};
    if (checking()) return;
    if (!this.block) {
      cx.timer.after(0, () => this.close());
      return;
    }
    cx.bind_keys(TABS.flatMap(([keystroke, action]) => [{ keystroke, action, context: CONTEXT }, { keystroke, action, context: `${CONTEXT} > Input` }]));
    for (const [i, f] of this.fields.entries()) {
      if (!TYPED.includes(f.kind)) continue;
      const input = InputState.new({ value: this.values[f.name] });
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
    const to = targetFor(panes(), spaces(), this.ask ?? {});
    return { home: home(), cwd: to.pane?.cwd ?? to.space?.folder ?? "" };
  }

  check() {
    return checkValues(this.fields, this.values, this.where());
  }

  open(cx) {
    const { options, ready } = this.check();
    if (!ready || this.busy || !this.block) return;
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
      cx.notify();
    });
  }

  step(by) {
    const f = this.fields[this.at];
    if (!f) {
      const names = PLACES.map((p) => p[0]);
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
      div().id(`${id}-${n}`).h(28).px(10).flex().items_center().rounded(7).cursor_pointer().text_size(13)
        .text_color(on === value ? t.foreground : t.muted).when(on === value, (e) => e.bg(t.selected).font_medium())
        .hover((s) => s.bg(on === value ? t.selected : t.hover).text_color(t.foreground))
        .on_click((_e, cx) => { pick(value); this.error = ""; cx.notify(); })
        .child(String(label))));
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
    if (f.kind === "choice") {
      const options = f.choices.map((c, n) => [n, typeof c === "string" ? c : JSON.stringify(c)]);
      return box.child(head).child(this.segments(t, `bf-${f.name}`, options, this.values[f.name], (n) => {
        this.values[f.name] = this.values[f.name] === n && !f.required ? -1 : n;
      }));
    }
    return box.child(head)
      .child(div().w_full().h(30).px(8).flex().items_center().rounded(7).border(1).border_color(this.at === i ? t.accent : t.border)
        .child(Input.new(this.inputs[f.name]).flex_1().h_full().text_size(13).text_color(t.foreground)))
      .when(Boolean(errors[f.name]), (e) => e.child(div().text_size(12).text_color(t.needs ?? t.blocked).child(errors[f.name])));
  }

  render() {
    const t = onPopover(theme());
    const block = this.block;
    const shell = v_flex().id("dactyl-block-form").track_focus(this.handle).w(440).py(14).gap(8).rounded(12).bg(t.popover).border(1).border_color(t.border);
    if (!block) return this.appear.on(shell);
    const { errors, ready } = this.check();
    const last = this.fields.length;
    const button = (id, label, action, primary) => {
      const el = div().id(id).h(32).px(14).flex().items_center().justify_center().rounded(8).cursor_pointer().text_size(13).on_click(action);
      return primary
        ? el.bg(t.solid).text_color(t.solid_foreground).font_medium().opacity(ready && !this.busy ? 1 : 0.4).child(label)
        : el.text_color(t.muted).hover((s) => s.bg(t.hover).text_color(t.foreground)).child(label);
    };
    const turn = (by) => (_e, cx) => { this.focus((this.at + by) % (last + 1)); cx.notify(); };
    return this.appear.on(shell)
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
        .child(div().text_size(14).font_semibold().text_color(t.foreground).child(block.title))
        .when(Boolean(block.about), (e) => e.child(div().text_size(13).text_color(t.muted).child(block.about))))
      .child(v_flex().id("bf-rows").track_scroll(this.scroller).overflow_y_scroll().max_h(520).w_full().px(8)
        .children(this.fields.map((f, i) => this.row(t, f, i, errors)))
        .child(v_flex().id("bf-place").flex_none().w_full().px(10).py(8).gap(6).rounded(8)
          .when(this.at === last, (e) => e.bg(t.hover))
          .on_mouse_down("left", (_e, cx) => { if (this.at !== last) { this.focus(last); cx.notify(); } })
          .child(div().text_size(13).text_color(t.foreground).child("Open in"))
          .child(this.segments(t, "bf-place", PLACES, this.place, (v) => { this.place = v; }))))
      .when(Boolean(this.error), (e) => e.child(div().id("bf-error").px(18).text_size(12).text_color(t.needs ?? t.blocked).child(this.error)))
      .child(h_flex().px(18).pt(4).gap(8).justify_end()
        .child(button("bf-cancel", "Cancel", () => this.close(), false))
        .child(button("bf-open", "Open", (_e, cx) => this.open(cx), true)));
  }
}
