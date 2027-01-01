// the sign that something was copied. it never holds the copied text
import { shared, setShared, openOverlay, closeOverlay, settings, terminals, focused, checking } from "herdr";
import { selectedText } from "./dactyl-selection.js";

export const SHOW = "dactyl.copied.show";
const OPEN = "dactyl.copied.overlay";
export const SHOWN = 1200;
export const WIDTH = 132;
export const HEIGHT = 30;
const TOP = 64;
const NEAR = 24;
// a longer selection is not read for its number of lines
const MAX_ROWS = 128;

export const showsCopied = () => shared(SHOW) !== false;

// in window px. an overlay takes the presses on it, so it opens beside a pointer that is where it would be
export function placeFor(width, zoom = 1, pointer = null) {
  const [w, h, top] = [WIDTH * zoom, HEIGHT * zoom, TOP * zoom];
  let x = (width - w) / 2;
  if (pointer && Math.abs(pointer.x - width / 2) < w / 2 + NEAR && pointer.y > top - NEAR && pointer.y < top + h + NEAR) x = pointer.x + NEAR;
  return { x: Math.max(0, Math.round(Math.min(x, width - w))), y: Math.round(top) };
}

export function copied(lines = 0, pointer = null) {
  if (checking() || !showsCopied()) return;
  const before = shared(OPEN);
  // the record outlives the window, and a later start gives the same id to something else
  if (before && Math.abs(Date.now() - before.at) < SHOWN) closeOverlay(before.id);
  const zoom = Number(settings()?.zoom) || 1;
  const width = globalThis.window?.viewport_size?.().width ?? 0;
  const id = openOverlay({
    mod: "dactyl-copied", kind: "window", frame: "none", width: WIDTH, height: HEIGHT,
    at: placeFor(width, zoom, pointer),
    props: { amount: lines > 1 ? `${lines} lines` : "" },
  });
  setShared(OPEN, { id, at: Date.now() });
}

// how many lines a selection has, 0 for one with nothing in it and 1 when it was too long to count
export function linesOf(address, selection) {
  const rows = Math.abs(selection.end.row - selection.start.row) + 1;
  if (rows > MAX_ROWS) return 1;
  const text = selectedText(address, selection);
  return text.trim() ? text.split("\n").length : 0;
}

export function copiedSelection({ terminal, selection } = focused() ?? {}, pointer = null) {
  const lines = terminal && selection ? linesOf(terminal, selection) : 0;
  if (lines) copied(lines, pointer);
}

const key = (t) => (t.selection ? JSON.stringify(t.selection) : null);

// herdr-app copies a mouse selection when the button is let go and tells nobody, so this compares the selection before the press and after it
export class MouseCopies {
  press(e, cx) {
    this.before = null;
    if (e.button !== "left" || checking() || settings()?.copy_on_select === false || !showsCopied()) return;
    const keys = new Map(terminals().map((t) => [t.address, key(t)]));
    this.before = { tab: focused()?.tab, keys };
    // a new drag first drops the old selection, and may end up with the same one
    if ([...keys.values()].some(Boolean)) cx.timer.after(0, () => { for (const t of terminals()) if (!t.selection) keys.set(t.address, null); });
  }

  release(e) {
    const { before } = this;
    this.before = null;
    if (!before || focused()?.tab !== before.tab) return;
    const t = terminals().find((x) => x.selection && (before.keys.get(x.address) ?? null) !== key(x));
    if (t) copiedSelection({ terminal: t.address, selection: t.selection }, e.position);
  }
}
