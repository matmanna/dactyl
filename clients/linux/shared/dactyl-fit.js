import { div } from "gpui-kit";
import { sliding } from "./dactyl-motion.js";
import { layout, run, settings, shared, setShared, checking } from "herdr";

const EDGE = 8;
// the width of a sidebar that the window folded
export const FOLDED = "dactyl.sidebar.folded";
// and of one that a narrow window made smaller
const WIDE = "dactyl.sidebar.wide";
// what the bar and a terminal need beside the sidebar
const WORK = 340;
const BUTTON = 60;

// the window's size as a mod draws it: zoom scales window pixels
function room() {
  const size = globalThis.window?.viewport_size?.();
  const zoom = Number(settings()?.zoom) || 1;
  return size ? { width: size.width / zoom, height: size.height / zoom } : { width: Infinity, height: Infinity };
}

// herdr-app keeps the width a popup asked for, also in a smaller window, and cuts it off below this share of the height
const TALLEST = 0.85;
export const fitWidth = (width) => Math.min(width, room().width - 2 * EDGE);
export const fitHeight = (height, around = 0) => Math.max(0, Math.min(height, Math.floor(room().height * TALLEST) - around));
export const fitRows = (rows, height, around) => Math.max(1, Math.floor(fitHeight(rows * height, around) / height));

// a dialog keeps its height too, and is centered in the window
export const fitDialog = (card, width, height) => div().size_full().flex().items_center().justify_center()
  .child(card.w(fitWidth(width)).h(Math.min(height, room().height - 2 * EDGE)));

// what the bar has room for beside this many window buttons. the palette has the commands of the buttons it leaves out
export function barRoom(width, buttons = 0) {
  const free = width - buttons * 36;
  return { names: free >= 440, more: free >= 300, tabs: free >= 180 };
}

const mostBeside = (width) => Math.max(160, Math.round(width - BUTTON));

// one opened in a narrow window leaves the button that closes it in view
export function widthToOpen(px) {
  const { width } = room();
  if (width >= px + WORK || px <= mostBeside(width)) return px;
  setShared(WIDE, shared(WIDE) ?? px);
  return mostBeside(width);
}

// the sidebar goes when the window gets too narrow for it and comes back with the width, unless it was opened by hand meanwhile
export class SideFold {
  resized() {
    const { width } = room();
    const side = layout()?.children?.find((n) => n.id === "sidebar");
    if (checking() || !side || width === Infinity || sliding()) return;
    const px = shared(WIDE) ?? shared(FOLDED) ?? side.size?.px ?? 272;
    const narrow = width < px + WORK;
    const crossed = width !== this.width && narrow !== this.narrow;
    this.width = width;
    if (crossed) {
      this.narrow = narrow;
      if (narrow && !side.hidden) {
        setShared(FOLDED, px);
        return run("layout.hide", { id: "sidebar" });
      }
      if (!narrow) {
        if (px !== side.size?.px) run("layout.resize", { id: "sidebar", px });
        if (shared(FOLDED) && side.hidden) run("layout.show", { id: "sidebar" });
        setShared(WIDE, null);
        setShared(FOLDED, null);
      }
    }
    const most = mostBeside(width);
    if (narrow && !side.hidden && (side.size?.px ?? 272) > most) {
      setShared(WIDE, px);
      run("layout.resize", { id: "sidebar", px: most });
    }
  }

  drawn(shown, cx) {
    if (shown && this.shown === false) {
      if (shared(FOLDED)) setShared(FOLDED, null);
      cx.timer.after(0, () => this.resized());
    }
    this.shown = shown;
  }
}
