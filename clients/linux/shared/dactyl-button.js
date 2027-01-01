// every button of a popup, a dialog or Settings is one of these. DESIGN.md says which is for what
import { div } from "gpui-kit";
import { h_flex } from "gpui-base";
import { ringed } from "./dactyl-tabs.js";

const HEX = /^#[0-9a-f]{6}/i;
const inkOf = (t) => (alpha) => (HEX.test(t.foreground ?? "") ? t.foreground.slice(0, 7) + alpha : t.selected);

const box = (id) => h_flex().id(id).flex_none().h(28).items_center().justify_center().rounded(8).text_size(13);
// the edge makes it lead over a segment that is on, which is as dark in light themes
const washed = (el, t, ring) => {
  const ink = inkOf(t);
  return el.bg(ink("29")).border(1).border_color(ring ? t.select ?? t.accent : ink("29")).text_color(t.foreground).font_medium().hover((s) => s.bg(ink("38")));
};
const plain = (el, t) => el.text_color(t.muted).hover((s) => s.bg(t.hover).text_color(t.foreground));
const pressed = (el) => el.active((s) => s.opacity(0.8));

// strong: the one Enter takes, a wash of the text color. key goes beside the label. ring: tab is on it
export function dialogButton(t, id, label, { key = "", strong = false, ring = false } = {}) {
  const el = ringed(box(id).px(9).gap(8), ring, t);
  return pressed((strong ? washed : plain)(el, t, ring))
    .child(label).when(Boolean(key), (e) => e.child(div().text_size(11).text_color(strong ? inkOf(t)("D9") : t.dim).child(key)));
}

// does something at once, at the end of a row or beside a field. its edge is ink: several themes' border is the popup's own color
export function outlineButton(t, id, label, { strong = false, ring = false } = {}) {
  const ink = inkOf(t);
  const el = box(id).min_w(28).px(10).border(1).border_color(ring ? t.select ?? t.accent : ink("29"));
  return pressed(strong ? washed(el, t, ring) : el.text_color(t.foreground).hover((s) => s.bg(t.hover))).child(label);
}

// one of several in a list's row, where an edge on each would be too much
export const rowButton = (t, id, label, { ring = false } = {}) =>
  pressed(ringed(h_flex().id(id).flex_none().h(24).px(8).items_center().rounded(6).text_size(12), ring, t))
    // the row has t.hover under the pointer already
    .text_color(t.muted).hover((s) => s.bg(inkOf(t)("1A")).text_color(t.foreground)).child(label);

// one of a set where one is on
export const segment = (t, id, label, on, { ring = false } = {}) => ringed(box(id).px(10), ring, t)
  .text_color(on ? t.foreground : t.muted).when(on, (e) => e.bg(t.selected).font_medium())
  .hover((s) => s.bg(on ? t.selected : t.hover).text_color(t.foreground)).child(label);

// closes a popup, in its top right corner. press does what the key does
export const escButton = (t, id, press, { ring = false } = {}) =>
  pressed(plain(ringed(h_flex().id(id).flex_none().h(28).px(8).items_center().rounded(8).text_size(12), ring, t), t))
    .on_click((_e, cx) => press(cx)).child("Esc");
