const LOOKS = ["dactyl", "dactyl-glass", "dactyl-frost"];
const PREFIX = /^dactyl(-(glass|frost))?(?=-|$)/;

export const inLayout = (layout, theme) => LOOKS.includes(layout) && PREFIX.exec(theme)?.[0] === layout;

// "" for the default pair, "-charcoal" for the charcoal pair, any other theme is a family of its own
export function familyOf(theme) {
  const rest = theme.replace(PREFIX, "");
  const pair = /^(-charcoal)?(-light)?$/.exec(rest);
  return pair ? (pair[1] ?? "") : rest;
}

// each layout stores its own theme, so the one in use has to be put on the layout being switched to
export function carryTheme(before, layout, current, themes) {
  if (!before || before.layout === layout || !inLayout(layout, current)) return null;
  const find = (name) => themes.find((x) => x.name === name);
  const light = Boolean(find(current)?.light);
  const named = (look, family) => look + family + (light && (family === "" || family === "-charcoal") ? "-light" : "");
  const family = familyOf(current);
  const was = before.family ?? "";
  if (was === family) return null;
  if (!family) {
    const to = find(named(layout, was));
    // a theme of the other half would not show, and would be asked for again and again
    return to && Boolean(to.light) === light ? to.name : null;
  }
  // back to the default only if this theme could have been kept where the person left it
  return !was && find(named(before.layout, family)) ? named(layout, "") : null;
}

const HEX = /^#[0-9a-f]{6}([0-9a-f]{2})?$/i;
const channels = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

// how far a fill stands out from what it is painted on, as the largest step of any channel
export function standsOut(fill, on) {
  if (!HEX.test(fill ?? "") || !HEX.test(on ?? "")) return 255;
  const alpha = fill.length === 9 ? parseInt(fill.slice(7), 16) / 255 : 1;
  const under = channels(on);
  return Math.round(Math.max(...channels(fill).map((c, i) => Math.abs(c - under[i]) * alpha)));
}

// for rows in a popup: several themes give hover, selected or raised (nearly) the popup's own color.
// only those are swapped for a wash of the text color; current is the fill of a selected raised row
export function onPopover(t) {
  const on = t.popover ?? t.chrome;
  const wash = (alpha) => (HEX.test(t.foreground ?? "") ? t.foreground.slice(0, 7) + alpha : t.selected);
  const hover = standsOut(t.hover, on) < 8 ? wash("0C") : t.hover;
  const selected = standsOut(t.selected, on) < 12 ? wash("17") : t.selected;
  return { ...t, hover, selected, current: standsOut(t.raised, on) < 12 ? selected : t.raised };
}
