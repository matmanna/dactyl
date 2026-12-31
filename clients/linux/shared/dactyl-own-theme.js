// adding a theme of your own: opening the panel, and the small pictures of themes
import { div, svg } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { openOverlay, home } from "herdr";
import { windowsPath } from "./dactyl-paths.js";

export const ADD_YOUR_OWN = "Add your own";
export const PICTURE = 44;

// the tool that writes theme files needs python, which windows does not come with
export const canAddTheme = () => !windowsPath(home());

// more is { view: "mine" }, { edit: a theme of yours } or { back: true } to return to settings
export function openOwnTheme(more = {}) {
  openOverlay({ mod: "dactyl-own-theme", kind: "dialog", width: 1, height: 1, frame: "none", props: more });
}

// a small window in a theme's own colors
export function themePicture(c, line) {
  const dot = (color) => div().size(6).rounded_full().flex_none().bg(color);
  return v_flex().w_full().h(PICTURE).flex_none().rounded(7).overflow_hidden().bg(c.background).border(2).border_color(line)
    .child(h_flex().w_full().h(10).flex_none().px(5).items_center().bg(c.chrome).child(div().w(16).h(3).rounded(2).bg(c.accent)))
    .child(v_flex().flex_1().px(6).justify_center().gap(4)
      .child(div().w(46).h(3).rounded(2).bg(c.foreground))
      .child(h_flex().gap(4).children([1, 2, 3, 4, 5].map((n) => dot(c[`ansi${n}`] ?? c.foreground)))));
}

export function addPicture(t) {
  return div().w_full().h(PICTURE).flex_none().flex().items_center().justify_center().rounded(7).border(1).border_dashed().border_color(t.dim)
    .child(svg("mods/dactyl-topbar/plus.svg").size(16).text_color(t.muted));
}
