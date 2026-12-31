// the clicks on a tab that do more than choose it: the middle button closes, a double click renames
import { askClose } from "./dactyl-close.js";

let held = null;
let last = null;

// closes on the release, so moving off the tab calls it off. dragging() is true while the left button holds a tab
export const middleCloses = (el, id, dragging) => el
  .on_mouse_down("middle", (_e, cx) => { cx.stop_propagation(); held = dragging() ? null : id; })
  .on_mouse_down_out(() => { if (held === id) held = null; })
  .on_mouse_up("middle", () => {
    if (held !== id) return;
    held = null;
    askClose("tab.close", { id });
  });

// the first click can move the rows, and then the second lands on another one
export function clickedTwice(id, e) {
  const again = last === id && e.click_count === 2;
  last = id;
  return again;
}
