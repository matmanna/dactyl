// a drag from another program, held over a tab or session, opens it
export const HOLD = 500;

export class DragHold {
  constructor() {
    this.ours = false;
    this.id = null;
    this.lit = null;
    this.turn = 0;
  }

  // a press in this window means the drag is the app's own
  press(cx) {
    this.ours = true;
    this.stop(cx);
  }

  release(cx) {
    this.ours = false;
    this.stop(cx);
  }

  // the pointer is on a target; open is null when there is nothing to switch to
  move(id, button, open, cx) {
    if (!button) return this.release(cx);
    if (button !== "left" || this.ours || this.id === id) return;
    this.stop();
    this.id = id;
    this.lit = open ? id : null;
    const turn = this.turn;
    if (open) cx.timer.after(HOLD, (cx2) => {
      if (turn !== this.turn) return;
      this.lit = null;
      cx2.notify();
      open();
    });
    cx.notify();
  }

  // every move in the window, measured against the held target's box
  track(id, e, cx) {
    const at = e.local_position;
    if (at.x < 0 || at.y < 0 || at.x >= e.bounds.width || at.y >= e.bounds.height) this.leave(id, cx);
  }

  leave(id, cx) {
    if (this.id === id) this.stop(cx);
  }

  stop(cx) {
    if (this.id === null) return;
    this.id = this.lit = null;
    this.turn++;
    cx?.notify();
  }
}

// the list may have changed while the drag was held
export function openHeld(spaces, run, spaceId, tabId) {
  const space = spaces.find((s) => s.id === spaceId);
  const tab = space?.tabs?.find((t) => t.id === tabId);
  if (!space || (tabId && (!tab || tab.settled))) return;
  if (!space.active) run("space.select", { id: spaceId });
  if (tab) run("tab.select", { id: tabId });
}
