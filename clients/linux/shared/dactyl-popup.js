// popups that know of each other: closeOverlay takes the id of an overlay, never a mod's name
import { shared, setShared, closeOverlay, checking } from "herdr";
import { dismissedByThisPress } from "./dactyl-bar.js";

const NAMES = ["dactyl-palette", "dactyl-device-switcher", "dactyl-activity", "dactyl-ports", "dactyl-pane-menu", "dactyl-rex-ask", "dactyl-files"];
const key = (name) => `dactyl.popup.${name}`;

export function closePopup(name) {
  const id = shared(key(name))?.id;
  if (id) closeOverlay(id);
  return Boolean(id);
}

export const popupIsOpen = () => NAMES.some((name) => shared(key(name))?.id);

export function popupOpened(name, id, of) {
  if (checking()) return;
  for (const other of NAMES) {
    const old = shared(key(other))?.id;
    if (old && old !== id) closeOverlay(old);
  }
  setShared(key(name), { id, of });
}

export function popupClosed(name, id, of) {
  if (checking() || (shared(key(name))?.id ?? id) !== id) return;
  setShared(key(name), { at: Date.now(), of });
}

export const wasDismissed = (name, of) => dismissedByThisPress(shared(key(name)), of, Date.now());

// a window that quit with a popup open leaves its record behind
export function forgetPopups() {
  if (!checking()) for (const name of NAMES) setShared(key(name), null);
}
