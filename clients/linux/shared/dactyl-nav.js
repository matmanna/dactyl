export function cyclePane(ids, current, step) {
  if (!ids.length) return null;
  const at = ids.indexOf(current);
  if (at < 0) return ids[0];
  if (ids.length < 2) return null;
  return ids[(at + step + ids.length) % ids.length];
}

export function newPane(before, after) {
  const had = new Set(before);
  const made = after.filter((id) => !had.has(id));
  return made.length === 1 ? made[0] : null;
}

// a terminal cell is about twice as tall as it is wide
export function bestFit(cols, rows, cellRatio = 2.1) {
  if (!(cols > 0) || !(rows > 0)) return "right";
  return cols >= rows * cellRatio ? "right" : "down";
}

export function gridSize(scroll, read) {
  const row = read?.rows?.[read.rows.length - 1];
  const cols = row ? row.cells.reduce((n, c) => n + (c.wide ? 2 : 1), 0) : 0;
  const rows = scroll?.len ?? read?.total ?? 0;
  return { cols, rows };
}

const same = (a, b) => Boolean(a && b) && a.pane === b.pane;

export class NavHistory {
  constructor(max = 50) {
    this.max = max;
    this.list = [];
    this.at = -1;
    this.expect = null;
  }

  observe(place, now = Date.now()) {
    if (!place?.pane) return;
    if (this.expect) {
      if (place.pane === this.expect) {
        this.expect = null;
        return;
      }
      // a jump across sessions passes through other panes on the way
      if (now < this.until) return;
      this.expect = null;
    }
    if (same(this.list[this.at], place)) return;
    this.list = this.list.slice(0, this.at + 1);
    this.list.push({ space: place.space, tab: place.tab, pane: place.pane });
    if (this.list.length > this.max) this.list.shift();
    this.at = this.list.length - 1;
  }

  step(by, alive, now = Date.now()) {
    let i = this.at + by;
    while (i >= 0 && i < this.list.length && alive && !alive.has(this.list[i].pane)) i += by;
    if (i < 0 || i >= this.list.length) return null;
    this.at = i;
    this.expect = this.list[i].pane;
    this.until = now + 400;
    return this.list[i];
  }

  back(alive, now) { return this.step(-1, alive, now); }
  forward(alive, now) { return this.step(1, alive, now); }
}
