// what every menu shares: which way it opens from the pointer, and the keys that move along it
import { div } from "gpui-kit";
import { v_flex } from "gpui-base";
import { settings, checking } from "herdr";

// the space herdr-app keeps between a popup and the window's edge
const EDGE = 8;
// a second click this near the first and this soon after it is the same click, not a choice
const STILL = 6;
const AGAIN = 500;

// room to leave under a menu so that it ends at y instead of being pushed over it
export function lift(height, y, view) {
  const under = view - EDGE - y;
  return height <= under ? 0 : Math.max(0, Math.min(under, view - 2 * EDGE - height));
}

export class FromPointer {
  constructor(keyboard = false) {
    this.at = keyboard || checking() ? null : (globalThis.window?.mouse_position?.() ?? null);
    this.pressed = this.at;
    this.since = Date.now();
    this.height = 0;
  }

  // the item the menu starts on: none for the mouse
  get first() {
    return this.at ? -1 : 0;
  }

  // the menu shows something else, chosen where the pointer is now
  turn() {
    if (this.at) this.pressed = globalThis.window.mouse_position();
    this.since = Date.now();
  }

  // true while a click can still be the one that opened what the menu shows
  still() {
    const now = this.at && Date.now() - this.since < AGAIN && globalThis.window.mouse_position();
    return Boolean(now) && Math.hypot(now.x - this.pressed.x, now.y - this.pressed.y) < STILL;
  }

  place(menu, close) {
    if (!this.at) return menu;
    const room = this.height ? lift(this.height, this.at.y, globalThis.window.viewport_size().height) : 0;
    return v_flex().w_full()
      .child(div().opacity(this.height ? 1 : 0).child(menu)
        .on_size_change((size, cx) => { if (size.height !== this.height) { this.height = size.height; cx.notify(); } }))
      .when(room > 0, (el) => el.child(div().id("menu-room").h(room / (Number(settings()?.zoom) || 1))
        .on_mouse_down("left", close).on_mouse_down("right", close)));
  }
}

// the item a key moves to, or null when the key does not move
export function menuMove(e, labels, at) {
  const n = labels.length;
  const mods = e.modifiers ?? {};
  if (!n || mods.control || mods.alt || mods.platform) return null;
  if (e.key === "down") return (at + 1) % n;
  if (e.key === "up") return at < 0 ? n - 1 : (at + n - 1) % n;
  if (e.key === "home") return 0;
  if (e.key === "end") return n - 1;
  const typed = (e.key_char ?? "").toLowerCase();
  if (!typed.trim()) return null;
  for (let i = 1; i <= n; i++) {
    const to = (Math.max(at, -1) + i) % n;
    if (labels[to].toLowerCase().startsWith(typed)) return to;
  }
  return null;
}
