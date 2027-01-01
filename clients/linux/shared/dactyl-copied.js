// the sign that something was copied. it never holds the copied text
import { shared, setShared, openOverlay, closeOverlay, settings, terminals, focused, checking } from "herdr";
import { selectedText } from "./dactyl-selection.js";
import { headOf, paneAt, panesArea } from "./dactyl-heads.js";

export const SHOW = "dactyl.copied.show";
const OPEN = "dactyl.copied.overlay";
export const SHOWN = 1200;
export const WIDTH = 132;
export const HEIGHT = 30;
const GAP = 11;
const TOP = 64;
const NEAR = 24;
// what a pane header has at its right end, all its buttons shown
const BUTTONS = 170;
// a longer selection is not read for its number of lines
const MAX_ROWS = 128;
const HEADER = 32;
// the headers say their places just after a press
const ASKS = [0, 8, 24];

export const showsCopied = () => shared(SHOW) !== false;

// in window px. over the middle of a pane's header and left of its buttons, or under a header without the room
export function placeFor(width, zoom = 1, pointer = null, head = null) {
  const [w, h, near] = [WIDTH * zoom, HEIGHT * zoom, NEAR * zoom];
  const [left, top, wide, high] = head ?? [0, (TOP - GAP) * zoom, width, 0];
  const last = Math.max(left, left + wide - w);
  const middle = Math.min(Math.max(left, left + (wide - w) / 2), last);
  const free = high ? left + wide - BUTTONS * zoom - w : last;
  const under = free < left;
  const most = under ? last : free;
  let x = Math.min(middle, most);
  let y = under ? top + high + GAP * zoom : top + GAP * zoom;
  // an overlay takes the presses on it, so it opens beside a pointer that is where it would be
  if (pointer && pointer.x > x - near && pointer.x < x + w + near && pointer.y > y - near && pointer.y < y + h + near) {
    if (pointer.x + near <= most) x = pointer.x + near;
    else if (pointer.x - near - w >= left) x = pointer.x - near - w;
    else y = Math.max(y, pointer.y) + near;
  }
  return { x: Math.round(Math.max(0, Math.min(x, width - w))), y: Math.round(y) };
}

// under the top headers, for a pane that is not known
function topOf(zoom) {
  const area = panesArea();
  return area && [area.x, area.y + HEADER * zoom, area.w, 0];
}

// true when it shows
export function copied({ lines = 0, pane = null, pointer = null } = {}) {
  if (checking() || !showsCopied()) return false;
  const before = shared(OPEN);
  // the record outlives the window, and a later start gives the same id to something else
  if (before && Math.abs(Date.now() - before.at) < SHOWN) closeOverlay(before.id);
  const view = globalThis.window;
  const zoom = Number(settings()?.zoom) || 1;
  const id = openOverlay({
    mod: "dactyl-copied", kind: "window", frame: "none", width: WIDTH, height: HEIGHT,
    at: placeFor(view?.viewport_size?.().width ?? 0, zoom, pointer ?? view?.mouse_position?.(), (pane && headOf(pane)) ?? topOf(zoom)),
    props: { amount: lines > 1 ? `${lines} lines` : "" },
  });
  setShared(OPEN, { id, at: Date.now() });
  return true;
}

// how many lines a selection has, 0 for one with nothing in it and 1 when it was too long to count
export function linesOf(address, selection) {
  const rows = Math.abs(selection.end.row - selection.start.row) + 1;
  if (rows > MAX_ROWS) return 1;
  const text = selectedText(address, selection);
  return text.trim() ? text.split("\n").length : 0;
}

// at: what focused() says, or the same for another terminal
export function copiedSelection(at = focused(), pointer = null) {
  const terminal = at?.shown ?? at?.terminal;
  const lines = terminal && at.selection ? linesOf(terminal, at.selection) : 0;
  if (lines) copied({ lines, pane: at.pane, pointer });
}

const key = (t) => (t.selection ? JSON.stringify(t.selection) : null);

// herdr-app copies a mouse selection when the button is let go and tells nobody, so this looks for a selection the press made.
// one that was there before also changes when its text wraps anew or its history is cut
export class MouseCopies {
  press(e, cx) {
    this.before = null;
    if (e.button !== "left" || checking() || settings()?.copy_on_select === false || !showsCopied()) return;
    const keys = new Map(terminals().map((t) => [t.address, key(t)]));
    const shift = Boolean(e.modifiers?.shift);
    const before = this.before = { tab: focused()?.tab, keys, count: e.click_count, shift, pane: shift ? paneAt(e.position) : null };
    if (![...keys.values()].some(Boolean)) return;
    // a press on a terminal drops its old selection first
    cx.timer.after(0, () => {
      for (const t of terminals()) if (!t.selection) keys.set(t.address, null);
    });
    if (before.pane === undefined) this.ask(before, e.position, cx);
  }

  ask(before, point, cx, [wait, ...rest] = ASKS) {
    before.asking = true;
    cx.timer.after(wait, (cx) => {
      before.pane = paneAt(point);
      if (before.pane === undefined && rest.length) return this.ask(before, point, cx, rest);
      before.asking = false;
      before.then?.();
    });
  }

  // a third click and a shift-click start from a selection that is there
  goesOn({ pane, count, shift }, f, terminal) {
    if (shift) return !f.pane || f.pane === pane;
    return count > 2 && this.made === terminal;
  }

  release(e) {
    const { before } = this;
    this.before = null;
    if (!before) return;
    const f = focused();
    const terminal = f?.shown ?? f?.terminal;
    const t = f?.tab === before.tab && terminal ? terminals().find((x) => x.address === terminal) : null;
    const was = before.keys.get(terminal) ?? null;
    const fresh = Boolean(t?.selection) && key(t) !== was;
    const end = () => {
      const made = fresh && (!was || this.goesOn(before, f, terminal));
      this.made = made ? terminal : null;
      if (made) copiedSelection({ terminal, pane: f.pane, selection: t.selection }, e.position);
    };
    // what the press was on is not known yet when the button was quick
    if (fresh && was && before.asking) before.then = end;
    else end();
  }
}
