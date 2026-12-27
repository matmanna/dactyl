// periodic work that stops while nobody can see its result
import { window } from "herdr";

export const hidden = () => window()?.visible === false;
export const behind = () => hidden() || window()?.active === false;

const owed = new Map();

// runs work at once, then ms after each run ends. a turn that falls while away() is skipped, and wake() makes up for it
export function repeat(cx, ms, work, away = hidden) {
  const turn = async (cx) => {
    if (away()) return void owed.set(turn, away);
    owed.delete(turn);
    await work(cx);
  };
  cx.spawn(async (cx) => {
    await work(cx);
    for (;;) {
      await cx.sleep(ms);
      await turn(cx);
    }
  });
}

// call from render: the app draws the mods again when the window is shown or gains focus
export function wake(cx) {
  for (const [turn, away] of owed) {
    if (away()) continue;
    owed.delete(turn);
    cx.spawn(turn);
  }
}
