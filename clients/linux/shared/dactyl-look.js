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
