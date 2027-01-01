// a draw asks the window for the same lists many times, and each answer is a new copy that takes up to a few ms.
// so that code which runs commands never sees an old list, answers are kept only inside keeping()
import { spaces, panes, terminals } from "herdr";

let kept = null;

export function keeping(draw) {
  kept = new Map();
  const drawn = draw();
  kept = null;
  return drawn;
}

// herdr-app ends a draw that runs long without running its finally blocks
export const forget = () => { kept = null; };

export const once = (read) => () => {
  if (!kept) return read();
  if (!kept.has(read)) kept.set(read, read());
  return kept.get(read);
};

export const drawnSpaces = once(spaces);
export const drawnPanes = once(panes);
export const drawnTerminals = once(terminals);
