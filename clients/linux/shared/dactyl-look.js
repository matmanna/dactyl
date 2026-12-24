const LOOKS = ["dactyl", "dactyl-glass", "dactyl-frost"];

export const inLayout = (layout, theme) => LOOKS.includes(layout) && (theme === layout || theme === `${layout}-light` || theme === `${layout}-charcoal` || theme === `${layout}-charcoal-light` || (layout === "dactyl" && /^dactyl-(black|night|catppuccin-mocha)$/.test(theme)));

// each layout stores its own theme, so charcoal has to be put on the one being switched to
export function carryCharcoal(before, layout, current) {
  if (!before || before.layout === layout || !inLayout(layout, current)) return null;
  const light = current.endsWith("-light") ? "-light" : "";
  const plain = layout + light;
  const charcoal = `${layout}-charcoal${light}`;
  if (before.charcoal && current === plain) return charcoal;
  if (!before.charcoal && current === charcoal) return plain;
  return null;
}
