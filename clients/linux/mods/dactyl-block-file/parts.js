// draws the parts of a block file. `on` is the view: its size, what has the keyboard, and what a press does
import { div, svg, image, PathBuilder } from "gpui-kit";
import { h_flex, v_flex, v_virtual_list } from "gpui-base";
import { dialogButton } from "./dactyl-button.js";
import { field } from "./dactyl-field.js";
import { scrollbar } from "./dactyl-scrollbar.js";
import { ringed } from "./dactyl-tabs.js";
import * as model from "./model.js";

const paint = (path, color) => globalThis.window.paint_path(path, color);
const SIZES = { title: 17, body: 13, small: 12 };
export const GAP = 8;
const LABEL = 24;
const WRAP = 460;

export const toneOf = (t, tone) => ({ good: t.done, bad: t.failed, warn: t.needs ?? t.blocked, accent: t.select ?? t.accent, dim: t.muted }[tone] ?? t.foreground);
const wash = (t, alpha) => (/^#[0-9a-f]{6}/i.test(t.foreground ?? "") ? t.foreground.slice(0, 7) + alpha : t.raised);
const heading = (t, label) => div().text_size(13).font_semibold().text_color(t.foreground).child(label);
export const isLong = (rows) => rows.length > 60;

function text(t, p, on) {
  const host = p.of ? model.named(on.block, p.of) : null;
  const item = host ? on.chosen(host) : null;
  if (host && !item) return div();
  const said = host ? model.about(p.text, item, host, on.kept) : p.text;
  const el = div().min_w(0).text_size(SIZES[p.size] ?? 13).text_color(p.tone ? toneOf(t, p.tone) : p.size === "small" ? t.muted : t.foreground).child(said);
  return p.size === "title" ? el.font_semibold() : el;
}

const fitted = (src, size, width, height) => {
  const [w, h] = model.contain(size, width, height);
  return (src ? image(src) : div()).w(w).h(h).flex_none();
};
const noPicture = (t, why) => div().size_full().flex().items_center().justify_center().px(6).text_size(12).text_center().text_color(t.muted).child(why);

function picture(t, p, on) {
  const found = p.of ? on.chosen(model.named(on.block, p.of))?.picture : p.picture;
  const high = Math.max(64, Math.round(Math.min(p.height ?? 200, on.high * 0.34)));
  return div().w_full().h(high).flex_none().flex().items_center().justify_center().rounded(8).overflow_hidden().bg(wash(t, "0A"))
    .child(found?.src ? fitted(on.art(found), found.size, on.inner, high) : noPicture(t, found?.missing ?? "Nothing chosen"));
}

const button = (t, p, on) => on.stop(p, dialogButton(t, `b-${on.nth(p)}`, p.label, { key: p.key?.toUpperCase() ?? "", strong: p.strong, ring: on.ring(p) })
  .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
  .on_click((_e, cx) => on.press(p, cx)), (cx, key) => on.press(p, cx, key));

const box = (t, is, off = false) => div().size(15).flex_none().rounded(4).border_1().flex().items_center().justify_center()
  .border_color(is ? t.select ?? t.accent : off ? t.border : t.dim).when(is, (e) => e.bg(t.select ?? t.accent).child(svg("mods/dactyl-block-file/check.svg").size(11).text_color(t.accent_foreground ?? "#FFFFFF")));

function check(t, p, on) {
  const flip = (cx) => {
    const to = !model.isOn(p, on.kept);
    on.change((kept) => model.setOn(p, kept, to), cx);
  };
  return on.stop(p, ringed(h_flex().id(`c-${p.id}`), on.ring(p), t).self_start().gap(8).px(6).py(4).items_center().rounded(6).text_size(13).text_color(t.foreground)
    .on_mouse_down("left", (_e, cx) => { cx.stop_propagation(); on.take(p.id, cx); }).on_click((_e, cx) => flip(cx))
    .child(box(t, model.isOn(p, on.kept))).child(div().min_w(0).child(p.label)), flip);
}

function typed(t, p, on, id, state) {
  return h_flex().id(`f-${id}`).flex_1().min_w(0).h(30).px(9).items_center().rounded(8).border_1().border_color(on.typing === id ? t.select ?? t.accent : t.border)
    .on_mouse_down("left", (_e, cx) => { cx.stop_propagation(); on.type(id, cx); }).child(field(t, state));
}

function input(t, p, on) {
  const state = on.fields.get(p.id);
  return v_flex().gap(5).flex_none().when(Boolean(p.label), (e) => e.child(div().text_size(12).text_color(t.muted).child(p.label)))
    .child(h_flex().when(Boolean(state), (e) => e.child(on.stop(p, typed(t, p, on, p.id, state), (cx) => on.type(p.id, cx)))));
}

function item(t, p, on, entry, tall) {
  return h_flex().w_full().items_start().gap(9).px(8).py(6).rounded(6).flex_none().when(Boolean(tall), (e) => e.h(tall).overflow_hidden())
    .when(Boolean(p.ticks), (e) => e.child(div().pt(2).child(entry.done ? div().size(15).flex().items_center().justify_center().child(svg("mods/dactyl-block-file/check.svg").size(12).text_color(t.done)) : box(t, model.ticked(p, on.kept, entry)))))
    .child(v_flex().flex_1().min_w(0).gap(2)
      .child(div().text_size(13).text_color(entry.done ? t.muted : t.foreground).child(entry.text))
      .when(hasNote(entry), (e) => e.child(h_flex().flex_wrap().gap(7).text_size(12).text_color(t.muted)
        .when(Boolean(entry.note), (x) => x.child(div().min_w(0).child(entry.note)))
        .when(entry.plus !== undefined, (x) => x.child(div().text_color(t.done).child(`+${entry.plus}`)))
        .when(entry.minus !== undefined, (x) => x.child(div().text_color(t.failed).child(`-${entry.minus}`))))));
}

const hasNote = (entry) => Boolean(entry.note || entry.plus !== undefined || entry.minus !== undefined);
const numbersOf = (entry) => ` +${entry.plus ?? ""} -${entry.minus ?? ""}`;

function list(t, p, on, fills) {
  const items = model.listItems(p, on.kept);
  const at = on.cursor(p, items);
  const here = on.ring(p);
  const flip = (entry, cx) => {
    if (!p.ticks || !entry || entry.done) return;
    const to = !model.ticked(p, on.kept, entry);
    on.change((kept) => model.setTick(p, kept, entry, to), cx);
  };
  const id = `l-${p.id}`;
  let room;
  if (isLong(items)) {
    const wide = on.inner - 16 - (p.ticks ? 24 : 0);
    const tall = (e) => 14 + on.lines(e.text, wide) * 21 + (hasNote(e) ? 2 + on.lines((e.note ?? "") + numbersOf(e), wide) * 20 : 0);
    const sizes = items.map(tall);
    const press = (key, cx) => {
      const i = Number(key);
      on.move(p, i, cx, false);
      flip(items[i], cx);
    };
    const rows = v_virtual_list(id, items.length, sizes, String, ({ start, end }) => items.slice(start, end).map((e, n) => item(t, p, on, e, sizes[start + n])
      .when(here && start + n === at, (el) => el.bg(t.selected)).hover((s) => s.bg(t.hover)))).track_scroll(on.scroll(p.id, true)).on_item_click(press).size_full();
    room = scrollbar(id, v_flex().w_full().when(fills, (e) => e.flex_1().min_h(0)).when(!fills, (e) => e.h(longHeight(on)))
      .on_mouse_down("left", (_e, cx) => { cx.stop_propagation(); on.take(p.id, cx); }).child(rows), fills);
  } else {
    const rows = items.map((e, i) => item(t, p, on, e).id(`i-${p.id}-${i}`).when(here && i === at, (el) => el.bg(t.selected)).hover((s) => s.bg(t.hover))
      .on_mouse_down("left", (_e, cx) => { cx.stop_propagation(); on.take(p.id, cx); on.move(p, i, cx, false); })
      .on_click((_e, cx) => flip(e, cx)));
    const say = items.length ? [] : [div().px(8).py(6).text_size(13).text_color(t.muted).child(p.empty ?? "Nothing here yet")];
    const all = v_flex().id(id).w_full().children([...rows, ...say]);
    room = fills ? scrollbar(id, all.h_full().min_h(0).overflow_y_scroll().track_scroll(on.scroll(p.id)), true) : all.flex_none();
  }
  const el = on.stop(p, v_flex().min_w(0).gap(6).when(fills, (e) => e.flex_1().min_h(90)).when(!fills, (e) => e.flex_none())
    .when(Boolean(p.label), (e) => e.child(heading(t, p.label))).child(room), (cx) => {
    const all = model.listItems(p, on.kept);
    flip(all[on.cursor(p, all)], cx);
  });
  const more = `${p.id}+`;
  const state = on.fields.get(more);
  return state ? el.child(h_flex().flex_none().child(on.stop({ id: more }, typed(t, p, on, more, state), (cx) => on.type(more, cx)))) : el;
}

const longHeight = (on) => Math.round(Math.max(120, Math.min(300, on.high * 0.4)));

export function gridShape(width, size = 104) {
  const wide = Math.max(1, width);
  const columns = Math.max(1, Math.floor((wide + GAP) / (Math.min(size, wide) + GAP)));
  return { columns, cell: Math.floor((wide - GAP * (columns - 1)) / columns) };
}

function tabs(t, p, on) {
  const now = on.filter(p);
  const id = `${p.id}/filter`;
  const all = model.filters(p, on.kept);
  const next = (cx, by = 1) => on.setFilter(p, all[(all.findIndex((f) => f.id === now) + by + all.length) % all.length].id, cx);
  return on.stop({ id, turn: next }, ringed(h_flex().id(`g-${p.id}-filter`), on.ring({ id }), t).self_start().flex_wrap().gap(2).rounded(8).flex_none().children(all.map((f) => h_flex().id(`g-${p.id}-${f.id || "all"}`).h(26).px(9).gap(6).items_center().rounded(7).text_size(12.5)
    .text_color(f.id === now ? t.foreground : t.muted).when(f.id === now, (e) => e.bg(wash(t, "17"))).hover((s) => s.text_color(t.foreground))
    .on_mouse_down("left", (_e, cx) => { cx.stop_propagation(); on.take(p.id, cx); }).on_click((_e, cx) => on.setFilter(p, f.id, cx))
    .child(f.label).child(div().text_color(t.dim).child(String(f.count))))), next);
}

function grid(t, p, on, fills) {
  const items = on.shownIn(p);
  const at = on.cursor(p, items);
  const { columns, cell } = gridShape(on.inner - 12, p.size ?? 104);
  const high = Math.round(Math.min(cell, (p.size ?? 104) * 1.25));
  const row = high + LABEL + GAP;
  const count = Math.ceil(items.length / columns);
  on.columns.set(p.id, columns);
  const handle = on.scroll(p.id, true);
  const draw = (i) => {
    const item = items[i];
    const state = p.states?.find((s) => s.id === model.stateOf(p, on.kept, item));
    const pic = item.picture ?? {};
    const mine = i === at;
    return v_flex().w(cell).h(high + LABEL).flex_none().gap(3)
      .child(div().relative().w(cell).h(high).flex().items_center().justify_center().rounded(7).overflow_hidden().border(mine ? 2 : 1).border_color(mine ? (on.ring(p) ? t.select ?? t.accent : t.dim) : "#00000000").bg(wash(t, "0A"))
        .child(pic.src && !pic.heavy ? fitted(on.art(pic), pic.size, cell - 2, high - 2).when(Boolean(state), (e) => e.opacity(0.55)) : noPicture(t, pic.heavy ? "Too large for a small picture" : pic.missing ?? ""))
        .when(Boolean(state), (e) => e.child(div().absolute().right(5).top(5).px(5).h(17).flex().items_center().rounded(5).bg(t.background).text_size(11).font_medium().text_color(toneOf(t, state?.tone)).child(state?.label ?? state?.id ?? ""))))
      .child(div().text_size(12).truncate().text_color(mine ? t.foreground : t.muted).child(item.name));
  };
  const rows = v_virtual_list(`v-${p.id}`, count, row, (r) => `r${r}`, ({ start, end }) => Array.from({ length: end - start }, (_, n) => h_flex().h(row).gap(GAP).items_start()
    .children(Array.from({ length: Math.min(columns, items.length - (start + n) * columns) }, (_x, c) => draw((start + n) * columns + c))))).track_scroll(handle).size_full();
  const area = v_flex().relative().w_full().when(fills, (e) => e.flex_1().min_h(Math.min(row, 120))).when(!fills, (e) => e.h(Math.min(count, 2) * row))
    .on_mouse_down("left", (e, cx) => {
      cx.stop_propagation();
      on.take(p.id, cx);
      const x = (e.local_position?.x ?? -1) / on.zoom;
      const y = (e.local_position?.y ?? 0) / on.zoom + handle.offset().y;
      const c = Math.floor(x / (cell + GAP));
      const i = Math.floor(y / row) * columns + c;
      if (x >= 0 && c < columns && i < items.length) on.move(p, i, cx, false);
    });
  return v_flex().min_w(0).gap(8).when(fills, (e) => e.flex_1().min_h(0)).when(!fills, (e) => e.flex_none())
    .when(Boolean(p.label), (e) => e.child(heading(t, p.label)))
    .when(Boolean(p.filter), (e) => e.child(tabs(t, p, on)))
    .child(on.stop(p, items.length ? scrollbar(`v-${p.id}`, area.child(rows), fills) : area.child(div().text_size(13).text_color(t.muted).child(p.empty ?? "No pictures here")), () => {}));
}

const shown = (value, unit) => (typeof value === "number" ? `${Math.round(value * 1000) / 1000}${unit ? ` ${unit}` : ""}` : value);

function bars(t, p, on) {
  const items = p.items;
  const high = Math.max(56, Math.round(Math.min(p.height ?? 140, on.high * 0.34)));
  const most = Math.max(...items.map((i) => i.value), p.limit?.value ?? 0) || 1;
  const nth = model.everyNth(items.length, on.inner, 44);
  const up = (v) => Math.round((v / most) * high);
  const line = PathBuilder.stroke(1).dash_array([4, 4]).move_to("0%", "50%").line_to("100%", "50%").build();
  return v_flex().flex_none().gap(8)
    .child(h_flex().justify_between().gap(10).child(heading(t, p.label ?? ""))
      .when(Boolean(p.limit), (e) => e.child(div().text_size(12).text_color(t.muted).child(`${p.limit?.label ?? "Limit"} ${shown(p.limit?.value, p.unit)}`))))
    .child(div().relative().w_full().h(high + 18)
      .child(h_flex().absolute().left(0).right(0).bottom(0).h(high + 18).items_end().gap(items.length > 24 ? 2 : 6).children(items.map((i, n) => v_flex().flex_1().min_w(0).items_center().gap(3)
        .child(div().w_full().max_w(64).h(Math.max(2, up(i.value))).rounded_t(4).bg(i.tone ? toneOf(t, i.tone) : n === items.length - 1 ? toneOf(t, "accent") : wash(t, "33"))))))
      .when(Boolean(p.limit), (e) => e.child(paint(line, t.foreground).absolute().left(0).right(0).bottom(up(p.limit?.value ?? 0) - 4).h(8)))
      .child(h_flex().absolute().left(0).right(0).bottom(0).h(high + 18).items_end().gap(items.length > 24 ? 2 : 6).children(items.map((i, n) => v_flex().flex_1().min_w(0).items_center()
        .pb(Math.max(2, up(i.value)) + 2).when(!(n % nth), (e) => e.child(div().px(3).rounded(3).bg(t.background).h(15).flex().items_center().text_size(11.5).whitespace_nowrap().text_color(t.muted).child(String(i.value))))))))
    .child(h_flex().gap(items.length > 24 ? 2 : 6).children(items.map((i, n) => div().flex_1().min_w(0).h(16).flex().justify_center().whitespace_nowrap().text_size(11.5).text_color(t.muted).child(n % nth ? "" : i.label))));
}

function spark(t, points) {
  const all = model.sparkPoints(points);
  const path = all.slice(1).reduce((b, [x, y]) => b.line_to(`${x}%`, `${y}%`), PathBuilder.stroke(1.5).move_to(`${all[0][0]}%`, `${all[0][1]}%`)).build();
  return paint(path, t.muted).w(84).h(20).flex_none();
}

function numbers(t, p, on) {
  const tight = on.inner < 380;
  const long = isLong(p.items);
  const tall = (i) => (i.note ? 54 : 34);
  const draw = (i, n) => {
    const moved = model.change(i, p);
    return h_flex().w_full().gap(12).items_center().when(n > 0, (e) => e.border_t(1).border_color(t.border)).when(long, (e) => e.h(tall(i)).overflow_hidden().pr(8)).when(!long, (e) => e.py(7))
      .child(v_flex().flex_1().min_w(0).child(div().text_size(13).text_color(t.foreground).when(long, (e) => e.truncate()).child(i.label)).when(Boolean(i.note), (e) => e.child(div().text_size(12).text_color(t.muted).when(long, (x) => x.truncate()).child(i.note))))
      .when((i.points?.length ?? 0) > 1 && !tight, (e) => e.child(spark(t, i.points)))
      .child(div().flex_none().min_w(64).text_right().text_size(13).font_medium().text_color(t.foreground).child(shown(i.value, p.unit)))
      .child(div().flex_none().w(52).text_right().text_size(12.5).text_color(moved ? toneOf(t, moved.tone) : t.muted).child(moved?.text ?? ""));
  };
  const el = v_flex().flex_none().when(Boolean(p.label), (e) => e.child(div().pb(4).child(heading(t, p.label))));
  if (!long) return el.children(p.items.map(draw));
  const id = `n-${on.nth(p)}`;
  // half a row at the end shows that there are more
  const high = longHeight(on);
  return el.child(scrollbar(id, v_flex().w_full().h(high - (high % 34) + 17).child(v_virtual_list(id, p.items.length, p.items.map(tall), String,
    ({ start, end }) => p.items.slice(start, end).map((i, n) => draw(i, start + n))).track_scroll(on.scroll(on.nth(p), true)).size_full())));
}

function row(t, p, on) {
  const wide = on.inner >= WRAP;
  const only = p.parts.every((x) => x.part === "button" || x.part === "check");
  if (only) return h_flex().flex_none().flex_wrap().gap(6).items_center().children(p.parts.map((x) => draw(t, x, on)));
  return (wide ? h_flex().items_start() : v_flex()).flex_none().gap(wide ? 16 : 10).children(p.parts.map((x) => v_flex().min_w(0).when(wide, (e) => e.flex_1().w(0)).child(draw(t, x, on, false, wide ? p.parts.length : 1))));
}

const column = (t, p, on) => v_flex().min_w(0).flex_none().gap(8).children(p.parts.map((x) => draw(t, x, on)));
const line = (t) => div().w_full().h(1).flex_none().bg(t.border);

const DRAW = { text, picture, button, check, field: input, list, grid, bars, numbers, row, column, line };

export function draw(t, part, on, fills = false, share = 1) {
  const inner = on.inner;
  on.inner = Math.floor((inner - 16 * (share - 1)) / share);
  try {
    return DRAW[part.part](t, part, on, fills);
  } finally {
    on.inner = inner;
  }
}
