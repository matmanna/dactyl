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

// block is a block type's flavor: the blocks section then opens at that block's settings.
// more is { plugin, press }: a plugin's name or "add", and the row of its page to press
export function openSettings(section, block, more = {}) {
  const open = shared("dactyl.settings.open");
  if (open) closeOverlay(open);
  openOverlay({ mod: "dactyl-settings", kind: "dialog", width: 1, height: 1, frame: "none", props: { section, block, ...more } });
}
