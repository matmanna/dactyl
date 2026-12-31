import { div } from "gpui-kit";
import { h_flex } from "gpui-base";
import { ringed } from "./dactyl-tabs.js";

const HEX = /^#[0-9a-f]{6}/i;

// a dialog's button: the one Enter takes is a wash of the text color, with its key beside the label. ring: tab is on it
export function dialogButton(t, id, label, { key = "", strong = false, ring = false } = {}) {
  const ink = (alpha) => (HEX.test(t.foreground ?? "") ? t.foreground.slice(0, 7) + alpha : t.selected);
  const el = ringed(h_flex().id(id).flex_none().h(28).px(9).gap(8).items_center().rounded(8).cursor_pointer().text_size(13), ring, t);
  return (strong
    ? el.bg(ink("1A")).text_color(t.foreground).font_medium().hover((s) => s.bg(ink("29")))
    : el.text_color(t.muted).hover((s) => s.bg(t.hover).text_color(t.foreground)))
    .child(label).when(Boolean(key), (e) => e.child(div().text_size(11).text_color(t.dim).child(key)));
}
