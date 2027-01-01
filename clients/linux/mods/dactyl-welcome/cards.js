// the theme cards of "Make it yours"
import { paletteOf } from "./dactyl-look.js";
import { themeTitle } from "./dactyl-themes.js";

const FIRST = ["dactyl", "dactyl-rose-pine", "dactyl-gruvbox-dark", "dactyl-alpine-milk", "dactyl-merino-dark"];
export const REX = "dactyl-merino-dark";
const NAMES = { dactyl: "Dactyl Dark", "dactyl-light": "Dactyl Light", "dactyl-gruvbox-dark": "Gruvbox" };

export const nameOf = (name) => NAMES[name] ?? themeTitle(name);

// the theme in use is among the ones shown without scrolling, and so are the person's own. after a Rex setup Rex's comes first
export function cardsOf(themes, now, rex) {
  const solid = themes.filter((t) => t.name.startsWith("dactyl") && paletteOf(t.name) === t.name);
  const has = new Map(solid.map((t) => [t.name, t]));
  const own = now && (!FIRST.includes(now) || FIRST.indexOf(now) > 3) ? [now] : [];
  // import-theme.py names what was brought over like this
  const brought = solid.map((t) => t.name).filter((n) => n.startsWith("dactyl-my-"));
  const order = [...new Set([...own, ...brought, ...(rex ? [REX] : []), ...FIRST, ...solid.map((t) => t.name)])];
  return order.map((n) => has.get(n)).filter(Boolean);
}
