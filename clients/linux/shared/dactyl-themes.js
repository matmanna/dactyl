const BUILT_IN = /^dactyl(-(glass|frost))?(-(charcoal|black|night|catppuccin-mocha))?(-light)?$/;
const MINE = /^dactyl(-(glass|frost))?-my-/;

export const MORE = "More themes";
export const IMPORTED = "Imported themes";

export function themeGroup(name) {
  if (MINE.test(name)) return IMPORTED;
  return BUILT_IN.test(name) || !name.startsWith("dactyl") ? null : MORE;
}

export const themeTitle = (name) => name.replace(/^dactyl-((glass|frost)-)?(my-)?/, "").replace(/(^|[ -])([a-z])/g, (_m, a, b) => (a === "-" ? " " : a) + b.toUpperCase());
export const themeLabel = (name) => name.replace(/^dactyl-?/, "Dactyl ").trim().replace(/(^|[ -])([a-z])/g, (_m, a, b) => (a === "-" ? " " : a) + b.toUpperCase());
