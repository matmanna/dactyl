// the settings screen's sections, and opening it at one of them
import { openOverlay, closeOverlay, shared } from "herdr";

export const SECTIONS = [
  ["appearance", "Appearance"],
  ["layout", "Layout"],
  ["closing", "Closing"],
  ["terminal", "Terminal"],
  ["blocks", "Blocks"],
  ["keyboard", "Keyboard"],
  ["notifications", "Notifications"],
  ["machines", "Machines"],
  ["agents", "Agents"],
  ["server", "Server"],
  ["about", "About"],
];

export function openSettings(section) {
  const open = shared("dactyl.settings.open");
  if (open) closeOverlay(open);
  openOverlay({ mod: "dactyl-settings", kind: "dialog", width: 1, height: 1, frame: "none", props: { section } });
}
