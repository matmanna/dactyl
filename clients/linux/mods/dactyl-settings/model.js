// what the settings screen shows, apart from how it draws it
import { SECTIONS } from "./dactyl-open-settings.js";

export { SECTIONS };

// herdr-app's section names, for anything still asking with them
const ALIASES = { look: "appearance", alerts: "notifications", updates: "about", privacy: "about" };

export function sectionId(name) {
  const id = ALIASES[name] ?? name;
  return SECTIONS.some(([s]) => s === id) ? id : SECTIONS[0][0];
}

export function filterRows(rows, query, section) {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return rows.filter((r) => r.section === section);
  const titles = Object.fromEntries(SECTIONS);
  return rows.filter((r) => {
    const text = [r.title, r.note, r.words, titles[r.section]].join(" ").toLowerCase();
    return words.every((w) => text.includes(w));
  });
}

const round = (v) => Math.round(v * 100) / 100;

export const range = (from, to, by) => Array.from({ length: Math.round((to - from) / by) + 1 }, (_v, i) => round(from + i * by));

export const percent = (v) => `${Math.round(v * 100)}%`;

// the next value up or down a list, from a value that may not be on it
export function stepped(values, now, by) {
  if (by > 0) return values.find((v) => v > now + 1e-6) ?? values[values.length - 1];
  return [...values].reverse().find((v) => v < now - 1e-6) ?? values[0];
}

// the window hands some numbers back a hair off what was written
export const same = (a, b) => (typeof a === "number" && typeof b === "number" ? Math.abs(a - b) < 1e-4 : a === b);

export function turned(values, now, by, wrap = false) {
  const at = values.findIndex((v) => same(v, now));
  const next = at + by;
  if (wrap) return values[(next + values.length) % values.length];
  return values[Math.max(0, Math.min(values.length - 1, at < 0 ? 0 : next))];
}

const GLASS = /^dactyl-(glass|frost)/;

export function themeLabel(name) {
  if (!name.startsWith("dactyl")) return title(name);
  const rest = name.replace(/^dactyl-?/, "").replace(/^(glass|frost)-?/, "").replace(/(^|-)light$/, "").replace(/^my-/, "");
  return rest ? title(rest) : "Dactyl";
}

const title = (s) => s.replace(/(^|[ -])([a-z])/g, (_m, a, b) => (a === "-" ? " " : a) + b.toUpperCase());

// a glass layout only works with its own themes, and they only work with it
export function themeChoices(all, layout, light) {
  const look = layout === "dactyl-glass" ? "dactyl-glass" : layout === "dactyl-frost" ? "dactyl-frost" : null;
  const ours = /^dactyl(-(glass|frost))?$/.test(layout ?? "");
  return all
    .filter((t) => Boolean(t.light) === light)
    .filter((t) => (look ? t.name.startsWith(look) : !ours || (t.name.startsWith("dactyl") && !GLASS.test(t.name))))
    .map((t) => ({ value: t.name, label: themeLabel(t.name) }));
}

export function withPath(data, key, value) {
  const [head, ...rest] = key.split(".");
  const next = { ...(data ?? {}) };
  if (rest.length) next[head] = withPath(typeof next[head] === "object" ? next[head] : {}, rest.join("."), value);
  else if (value === undefined) delete next[head];
  else next[head] = value;
  return next;
}
