// files dragged from another program over a pane of another machine. the app refuses folders and large files there,
// so for as long as the drag lasts a cover over the pane takes the drop
import { openOverlay, closeOverlay, shared, settings, spaces, terminals } from "herdr";
import { layersOf } from "./dactyl-layers.js";
import { boxesOf, paneGap, panesArea, saidPlaces, shownPanes } from "./dactyl-heads.js";
import { FLOATS } from "./dactyl-float.js";
import { headersHidden } from "./dactyl-reveal.js";
import { popupIsOpen } from "./dactyl-popup.js";
import { remotePane } from "./dactyl-transfers.js";

// every pane header has said where it is by then
const WAIT = 80;

// undefined while a shown pane has no known place
export function boxAt(point) {
  const tab = spaces().find((s) => s.active)?.tabs?.find((t) => t.active);
  if (!tab || popupIsOpen()) return null;
  if ((shared(FLOATS) ?? []).some((f) => !f.minimized) || layersOf(terminals()).some((l) => l.window === tab.id && l.state !== "minimized")) return null;
  const area = panesArea();
  if (!area) return null;
  const shown = shownPanes();
  let boxes;
  if (headersHidden()) boxes = shown.length === 1 ? [{ pane: shown[0].pane, ...area }] : [];
  else {
    const heads = saidPlaces(shown);
    if (heads.some(([, at]) => !at)) return undefined;
    boxes = boxesOf(heads, area, paneGap());
  }
  return boxes.find((b) => point.x >= b.x && point.y >= b.y && point.x < b.x + b.w && point.y < b.y + b.h) ?? null;
}

export class Drops {
  constructor() {
    this.at = null;
    this.ready = false;
    this.covered = null;
    this.overlay = null;
    this.turn = 0;
  }

  // every move in the window. ours: the drag began in it
  move(e, ours, cx) {
    if (e.pressed_button !== "left" || ours) return this.end();
    const first = !this.at;
    this.at = e.position;
    if (this.ready) this.follow(cx);
    else if (first) this.wait(cx);
  }

  wait(cx) {
    this.ready = false;
    const turn = this.turn;
    cx.timer.after(WAIT, (cx) => {
      if (turn !== this.turn) return;
      this.ready = true;
      this.follow(cx);
    });
  }

  follow(cx) {
    const box = boxAt(this.at);
    // the headers say their places with the move that asked, so the cover stays until the next look
    if (box === undefined) return this.overlay ? this.wait(cx) : undefined;
    const pane = box ? remotePane(box.pane) : null;
    const covered = pane ? Object.values(box).join() : null;
    if (covered === this.covered) return;
    if (this.overlay) closeOverlay(this.overlay);
    this.covered = covered;
    const zoom = Number(settings()?.zoom) || 1;
    this.overlay = pane ? openOverlay({ mod: "dactyl-drop", kind: "window", frame: "none", at: { x: Math.round(box.x), y: Math.round(box.y) },
      width: Math.round(box.w / zoom), height: Math.round(box.h / zoom), props: { target: pane } }) : null;
  }

  end() {
    if (!this.at) return;
    if (this.overlay) closeOverlay(this.overlay);
    this.at = this.covered = this.overlay = null;
    this.ready = false;
    this.turn++;
  }
}
