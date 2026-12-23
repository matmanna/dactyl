// setup writes dactyl.first_run into a new app home, so a home that was already in use never sees the welcome
import { shared, setShared, openOverlay, checking } from "herdr";

let greeted = false;

// true for as long as the first start lasts: switching layouts starts the top bar again
export function welcomeOnce() {
  if (greeted) return true;
  if (checking() || shared("dactyl.first_run") !== true) return false;
  greeted = true;
  setShared("dactyl.first_run", false);
  openOverlay({ mod: "dactyl-welcome", kind: "dialog", modal: true, width: 1, height: 1, frame: "none" });
  return true;
}
