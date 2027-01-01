import { View, div, svg } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { theme, props, closeOverlay, shared, checking, settings } from "herdr";
import { newField, field } from "./dactyl-field.js";
import { ListBar } from "./dactyl-scrollbar.js";
import { popupOpened, popupClosed } from "./dactyl-popup.js";
import { titleWithHits } from "./dactyl-hits.js";
import { Elastic } from "./dactyl-scroll.js";
import { Appear } from "./dactyl-motion.js";
import { bindTabs, onTab } from "./dactyl-tabs.js";
import { onPopover, popupCard } from "./dactyl-look.js";
import { escButton } from "./dactyl-button.js";
import { ASKED, answerAsk, stillAsked } from "./dactyl-rexask.js";
import { Ask } from "./ask.js";
import { fitWidth, fitHeight } from "./dactyl-fit.js";

const WIDTH = 620;
const LIST_H = 320;
const ROW_H = 32;
const TALL_H = 46;
const LOOK_MS = 500;

export default class DactylRexAsk extends View {
  init(_props, cx) {
    this.appear = new Appear(cx);
    this.elastic = new Elastic(null);
    this.bar = new ListBar();
    this.overlay = props()?.overlay;
    popupOpened("dactyl-rex-ask", this.overlay);
    const asked = shared(ASKED);
    this.id = asked?.id ?? null;
    this.ask = new Ask(asked?.spec ?? { kind: "input", title: "Question" });
    this.sel = 0;
    this.scroll = 0;
    this.maxScroll = 0;
    const { placeholder, value } = this.ask.spec;
    this.input = newField(cx, { placeholder: placeholder ?? (this.ask.spec.kind === "pick" ? "Filter" : ""), value: value ?? "" });
    if (value) this.input.set_selected_range({ start: 0, end: value.length });
    this.input.on("change", (_e, cx) => { this.ask.query = this.input.value(); this.sel = 0; this.scroll = 0; cx.notify(); });
    this.input.on("submit", (e, cx) => {
      if (e?.secondary && this.ask.spec.multiple) this.answer(this.ask.confirm());
      else this.take(this.sel, cx);
    });
    this.input.focus();
    bindTabs(cx);
    this.handle = cx.focus_handle();
    cx.timer.after(300, () => this.input.focus());
    if (checking() || !this.id) return;
    cx.spawn(async (cx) => {
      for (;;) {
        await cx.sleep(LOOK_MS);
        if (await stillAsked(this.id)) continue;
        this.id = null;
        closeOverlay(this.overlay);
        return;
      }
    });
  }

  close() {
    popupClosed("dactyl-rex-ask", this.overlay);
    this.answer(null);
  }

  // the first answer counts, and closing without one is a cancel
  answer(value) {
    const id = this.id;
    this.id = null;
    if (id) answerAsk(id, value ?? { cancelled: true });
    if (value) closeOverlay(this.overlay);
  }

  take(i, cx) {
    const value = this.ask.take(this.ask.rows()[i]);
    if (value) this.answer(value);
    else cx.notify();
  }

  row(t, r, i, h) {
    const selected = i === this.sel;
    const fill = t.select ?? t.accent;
    const on = t.accent_foreground ?? "#FFFFFF";
    const quiet = selected ? on : t.dim;
    const el = h_flex().id(`ra-row-${i}`).h(h).mx(8).px(10).gap(10).items_center().rounded(8)
      .when(selected, (x) => x.bg(fill)).hover((s) => s.bg(selected ? fill : t.hover))
      .on_click((_e, cx) => { this.sel = i; this.take(i, cx); });
    if (r.kind !== "item") return el.child(div().flex_1().min_w(0).truncate().text_size(13).text_color(selected ? on : t.foreground).child(r.title));
    const { item } = r;
    const picked = this.ask.chosen.has(item.id);
    return el
      .when(this.ask.spec.multiple, (x) => x.child(
        svg(`mods/dactyl-rex-ask/${picked ? "check" : "square"}.svg`).size(14).flex_none().text_color(selected ? on : picked ? t.accent : t.dim)))
      .when(Boolean(item.icon), (x) => x.child(svg(`mods/dactyl-rex-ask/${item.icon}.svg`).size(15).flex_none().text_color(quiet)))
      .child(v_flex().flex_1().min_w(0).overflow_hidden().whitespace_nowrap().text_size(13)
        .child(titleWithHits(t, item.title, r.hits, selected))
        .when(Boolean(item.subtitle), (x) => x.child(div().truncate().text_size(12).text_color(quiet).child(item.subtitle))))
      .when(Boolean(item.detail), (x) => x.child(div().flex_none().max_w(220).truncate().text_size(12).text_color(quiet).child(item.detail)));
  }

  render() {
    const t = onPopover(theme());
    const { spec } = this.ask;
    const rows = this.ask.rows();
    const n = rows.length;
    const listH = fitHeight(LIST_H, 86);
    this.sel = Math.min(this.sel, Math.max(0, n - 1));
    const tall = this.ask.tall ? TALL_H : ROW_H;
    const tops = [];
    let total = 0;
    for (const r of rows) {
      tops.push(total);
      total += r.kind === "item" ? tall : ROW_H;
    }
    tops.push(total);
    const fixed = total > listH;
    this.maxScroll = Math.max(0, total - listH);
    if (n && !this.wheel) {
      this.scroll = Math.min(this.scroll, tops[this.sel]);
      this.scroll = Math.max(this.scroll, tops[this.sel + 1] - listH);
    }
    this.wheel = false;
    this.scroll = Math.max(0, Math.min(this.scroll, this.maxScroll));
    const list = [];
    rows.forEach((r, i) => {
      const h = tops[i + 1] - tops[i];
      if (!fixed) list.push(this.row(t, r, i, h));
      else if (tops[i + 1] > this.scroll && tops[i] < this.scroll + listH) {
        list.push(div().absolute().left(0).right(0).top(tops[i] - this.scroll).h(h).child(this.row(t, r, i, h)));
      }
    });
    const moveTo = (top) => {
      this.scroll = Math.max(0, Math.min(top, this.maxScroll));
      this.wheel = true;
    };
    const leave = () => { this.answer(null); closeOverlay(this.overlay); };
    return onTab(this.appear.on(popupCard(t, v_flex().id("dactyl-rex-ask"))), (by) => { if (n) this.sel = (this.sel + by + n) % n; }).w(fitWidth(WIDTH)).pb(10)
      .track_focus(this.handle)
      .on_key_down((e, cx) => {
        const step = { down: 1, up: -1, pagedown: 8, pageup: -8 }[e.key];
        if (e.key === "escape") {
          cx.stop_propagation();
          leave();
        } else if (step && n) {
          cx.stop_propagation();
          this.sel = Math.max(0, Math.min(n - 1, this.sel + step));
          cx.notify();
        }
      })
      .child(h_flex().h(34).px(18).pt(8).gap(10).items_center().flex_none()
        .child(div().flex_1().min_w(0).truncate().text_size(13).font_medium().text_color(t.foreground).child(spec.title))
        .child(escButton(t, "ra-close", leave).mr(-8)))
      .child(h_flex().h(40).px(18).items_center().flex_none()
        .child(field(t, this.input, 15)))
      .child(n
        ? div().id("ra-rows").relative().when(fixed, (el) => el.h(listH).overflow_hidden())
            .on_scroll_wheel((e, cx) => {
              moveTo(this.scroll - e.delta.y / (Number(settings()?.zoom) || 1));
              this.bar.wake(cx);
              this.elastic.push(e, { top: this.scroll, view: listH, content: this.maxScroll + listH }, cx);
              cx.notify();
            })
            .children(fixed ? this.elastic.rows([div().id("ra-pull").relative().size_full().children(list)]) : [v_flex().children(list)])
            .when(fixed, (el) => el.child(this.bar.draw("ra-bar", t, { top: this.scroll, view: listH, content: total }, moveTo)))
        : div().px(18).py(12).text_size(13).text_color(t.dim).child(this.ask.items.length ? "No matches" : "Nothing to choose from"));
  }
}
