// built on the native checkbox announced as a switch: the native switch ignores focus styles
import { div } from "gpui-kit";
import { Checkbox } from "gpui-base";
import { theme } from "herdr";
import { MS, reduced } from "./dactyl-motion.js";

const W = 32;
const H = 18;
const KNOB = 12;
const PAD = 3;
const CLEAR = "#00000000";

export const knobAt = (on) => (on ? W - KNOB - PAD : PAD);

// controlled: draw it with the current value, store what onChange gives you, then cx.notify()
export function switchControl({ id, on, disabled = false, label, onChange }) {
  const t = theme();
  const still = reduced();
  const ease = (el, property) => (still ? el : el.transition(property, { duration: MS, easing: "ease-out" }));
  const fill = (name, color, shown) => ease(div().id(`${id}-${name}`).absolute().inset_0().rounded(H).bg(color).opacity(shown ? 1 : 0), "opacity");
  const knob = ease(div().id(`${id}-knob`).absolute().top(PAD).left(knobAt(on)).size(KNOB), "left")
    .child(div().absolute().inset_0().rounded(KNOB).bg(t.dim))
    .child(fill("knob-on", t.accent_foreground, on));
  return Checkbox.new(id).role("switch").checked(Boolean(on)).disabled(disabled).accessibility_label(label).tab_index(0).tab_stop(!disabled)
    .flex().flex_none().w(W + 8).p(2).rounded(H).border(2).border_color(CLEAR)
    .focus((s) => s.border_color(disabled ? CLEAR : t.accent))
    .when(!disabled, (el) => el.cursor_pointer().on_change((next, cx) => onChange?.(next, cx)))
    .when(disabled, (el) => el.opacity(0.4))
    .child(div().relative().w(W).h(H)
      .child(div().absolute().inset_0().rounded(H).bg(t.hover))
      .child(fill("on", t.accent, on))
      .child(div().absolute().inset_0().rounded(H).border(1).border_color(on ? CLEAR : t.dim))
      .child(knob));
}
