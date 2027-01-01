// tab in a dialog, a menu or a list
import { div } from "gpui-kit";
import { theme, checking, props, shared, setShared, keys } from "herdr";

const CONTEXT = "DactylTabs";
const BACK = "dactyl-step-back";
export const BACK_CONTEXT = "DactylStepBack";
const KEYS = [["tab", "dactyl-tab-next", 1], ["shift-tab", "dactyl-tab-back", -1]];

const OWN = [...KEYS.map(([keystroke, action]) => [keystroke, action, CONTEXT]), ["escape", BACK, BACK_CONTEXT]]
  .flatMap(([keystroke, action, context]) => [context, `${context} > Input`].map((context) => ({ keystroke, action, context })));
const LOOK_MS = 300;
const AGAIN = 5;

// the window forgets bindings when it reads keys.json again, which draws nothing, so an open view looks for a change.
// keys() can show the new ones before the window has forgotten, so they are bound at the next looks too
export function keepBound(cx, bindings) {
  cx.bind_keys(bindings);
  let seen = JSON.stringify(keys());
  let left = 0;
  cx.timer.every(LOOK_MS, (cx) => {
    const now = JSON.stringify(keys());
    if (now !== seen) left = AGAIN;
    seen = now;
    if (left-- > 0) cx.bind_keys(bindings);
    else left = 0;
  });
}

// herdr-app moves the keyboard on tab before a key handler hears it, out of the dialog, so the dialog binds tab for itself
export function bindTabs(cx) {
  if (!checking()) keepBound(cx, OWN);
}

// for a view that knows keys.json was written: the same keys can have been written again
export const bindAgain = (cx) => cx.bind_keys(OWN);

const SIDES = ["back", "forward"];
const COVERED = "dactyl.overlay.pressed";

// the mouse's back and forward buttons are for the window under an overlay. the press can close the overlay, so it is noted too
export const covers = (el) => {
  const note = () => { if (props()?.overlay) setShared(COVERED, Date.now()); };
  return SIDES.reduce((out, side) => out.on_window_mouse_up(side, note), el.child(div().absolute().size(0)
    .on_mouse_down_out((e) => { if (SIDES.includes(e.button)) note(); })));
};

// for the bar. the overlay hears the same release, before or after it
export const uncovered = (cx, go) => cx.timer.after(20, (cx) => {
  // a clock set back leaves a time ahead of now
  if (Math.abs(Date.now() - (Number(shared(COVERED)) || 0)) > 1000) go(cx);
  else setShared(COVERED, null);
});

// turn(by, cx): 1 for tab, -1 for shift and tab. context: the element's own, if it has one. an element keeps the last context it is given
export const onTab = (el, turn, context = "") => KEYS.reduce(
  (out, [, action, by]) => out.on_action(action, (_e, cx) => { cx.stop_propagation(); turn(by, cx); cx.notify(); }),
  covers(el).key_context(`${context} ${CONTEXT}`.trim()));

// escape closes an overlay before a key handler hears it. while there is a step to take back first, the element with the keyboard takes it
export const onBack = (el, steps, back) => (steps ? el.key_context(BACK_CONTEXT).on_action(BACK, (_e, cx) => { cx.stop_propagation(); back(cx); }) : el);

// for a view that takes every key as it comes
export const tabKey = (by) => ({ key: "tab", keystroke: by < 0 ? "shift-tab" : "tab", modifiers: { shift: by < 0 } });

// a place in a list of n where -1 is the search field above it
export const wrapped = (at, n) => (at >= n ? -1 : at < -1 ? n - 1 : at);

export const ringed = (el, on, t = theme()) => el.border_1().border_color(on ? t.select ?? t.accent : "#00000000");

// the controls of a dialog in the order tab takes them. the dialog keeps the keyboard, or its text field does while none is ringed
export class Stops {
  constructor(cx, handle, field = null) {
    Object.assign(this, { handle, field, at: -1, presses: [] });
    bindTabs(cx);
  }

  step(by) {
    const all = this.presses.length;
    const first = this.field ? -1 : 0;
    const from = this.at < first ? (by > 0 ? all - 1 : 0) : this.at;
    this.at = all ? first + ((from - first + by + all - first) % (all - first)) : -1;
    (this.at < 0 && this.field ? this.field : this.handle).focus();
  }

  on(el, presses) {
    this.presses = presses;
    this.at = Math.min(this.at, presses.length - 1);
    return onTab(el, (by) => this.step(by));
  }

  // true when the key pressed the ringed control
  key(e, cx) {
    if (this.at < 0 || (e.key !== "enter" && e.key !== "space")) return false;
    // a click put the keyboard back in the field
    if (this.field && !this.handle.is_focused()) {
      this.at = -1;
      cx.notify();
      return false;
    }
    cx.stop_propagation();
    this.presses[this.at](cx);
    return true;
  }
}
