// herdr-app stops a render that runs long and keeps the old picture until something changes, so ask again
import { keeping, forget } from "./dactyl-once.js";

const TRIES = 10;

// the view marks itself: `if (this.cut) this.lost = true; this.cut = true` first and `this.cut = false` last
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

const SOON = 100;

// herdr-app logs nothing about a cut, so the diagnostics page reads these. every mod has the same globalThis
const note = (view) => {
  const all = (globalThis.dactylCuts ??= {});
  const name = view.constructor.name;
  all[name] = { times: (all[name]?.times ?? 0) + 1, at: Date.now() };
};

// for a view that is always on screen: `render(cx) { return whole(this, cx, () => ...); }`. it asks again only after a cut,
// and waits longer each time so that a busy computer gets some rest
export function whole(view, cx, draw) {
  view.cut = true;
  cx.spawn(async (cx) => {
    await null;
    if (!view.cut) return;
    forget();
    note(view);
    const tries = view.tries ?? 0;
    if (tries >= TRIES) return;
    await cx.sleep(SOON * 2 ** Math.min(tries, 5));
    if (!view.cut) return;
    view.tries = tries + 1;
    cx.notify();
  });
  const drawn = keeping(draw);
  view.cut = false;
  view.tries = 0;
  return drawn;
}
