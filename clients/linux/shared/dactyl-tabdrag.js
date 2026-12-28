// a tab dragged along the bar to a new place
export const SLOP = 6;
export const EDGE = 28;
const OUT = 24;

// the gap a pointer is over: 0 is before the first tab, widths.length after the last
export function gapAt(widths, x) {
  let start = 0, gap = 0;
  for (const w of widths) {
    if (x < start + w / 2) break;
    start += w;
    gap++;
  }
  return gap;
}

// the place tab.move takes, from 1 and counting tabs put away. null when nothing would change
export function placeOf(tabs, id, gap) {
  const shown = tabs.filter((t) => !t.settled);
  const from = shown.findIndex((t) => t.id === id);
  if (from < 0 || gap === null || gap === from || gap === from + 1) return null;
  const beside = shown[gap > from ? gap - 1 : gap];
  return beside ? tabs.indexOf(beside) + 1 : null;
}

// the tab to bring into view when the pointer waits at an end of a bar that has more tabs there
export function hiddenAt(widths, offset, view, x) {
  const side = x < EDGE ? -1 : x > view - EDGE ? 1 : 0;
  if (!side) return null;
  let start = 0, found = null;
  for (let i = 0; i < widths.length; i++) {
    const end = start + widths[i];
    if (side < 0 && start < offset - 1) found = i;
    if (side > 0 && end > offset + view + 1) return i;
    start = end;
  }
  return found;
}

export class TabDrag {
  constructor() {
    this.id = null;
    this.stop();
  }

  // moved outlives the drag: the click that ends one must not select
  press(id, space, at) {
    Object.assign(this, { id, space, from: at, on: false, gap: null, at: null, moved: false });
  }

  stop() {
    Object.assign(this, { id: null, on: false, gap: null, at: null });
  }

  // e is a move measured against the bar's tab area. true when the drag has just begun
  move(e) {
    if (this.id === null) return false;
    if (e.pressed_button !== "left") { this.stop(); return false; }
    const began = !this.on && Math.hypot(e.position.x - this.from.x, e.position.y - this.from.y) >= SLOP;
    if (began) this.on = this.moved = true;
    if (this.on) {
      const { x, y } = e.local_position;
      this.at = { x, view: e.bounds.width, inside: y > -OUT && y < e.bounds.height + OUT };
    }
    return began;
  }

  // ids and widths of the tabs as they are drawn now
  aim(space, ids, widths, offset) {
    if (this.id === null) return;
    const from = ids.indexOf(this.id);
    if (space !== this.space || from < 0) return this.stop();
    if (!this.on || !this.at) return;
    const x = Math.min(Math.max(this.at.x, 0), this.at.view);
    const gap = this.at.inside ? gapAt(widths, x + offset) : null;
    this.gap = gap === from || gap === from + 1 ? null : gap;
  }

  // the place to move the tab to, or null
  drop(space, tabs) {
    const place = this.on && space === this.space ? placeOf(tabs, this.id, this.gap) : null;
    const id = this.id;
    this.stop();
    return place === null ? null : { id, index: place };
  }
}
