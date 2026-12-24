// herdr-app stops a render that runs long and keeps the old picture until something changes, so ask again
// the view marks itself: `if (this.cut) this.lost = true; this.cut = true` first and `this.cut = false` last
const TRIES = 10;

export function retryRender(view, cx, recovered) {
  cx.spawn(async (cx) => {
    for (let tries = 0; ;) {
      await cx.sleep(300);
      if (view.cut) {
        if (tries++ < TRIES) cx.notify();
        continue;
      }
      tries = 0;
      // a box that was never drawn could not take the keyboard
      if (view.lost) {
        view.lost = false;
        recovered(cx);
      }
    }
  });
}
