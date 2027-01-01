// what the settings screen shows, apart from how it draws it
import { SECTIONS } from "./dactyl-open-settings.js";

import { LOOKS, paletteOf } from "./dactyl-look.js";

export { SECTIONS };


// each section's icon in the sidebar, and the group it sits in: a new group starts after a gap
const MARKS = {
  appearance: ["sun", 0],
  layout: ["panels", 0],
  closing: ["close", 0],
  terminal: ["terminal", 1],
  blocks: ["blocks", 1],
  keyboard: ["keyboard", 1],
  notifications: ["bell", 1],
  machines: ["server", 1],
  agents: ["bot", 1],
  server: ["plug", 1],
  about: ["info", 2],
};

const BETA = new Set(["blocks"]);

export function navItems(sections) {
  let last;
  return sections.map(([id, label], i) => {
    const [icon, group = last] = MARKS[id] ?? ["dot"];
    const gap = i > 0 && group !== last;
    last = group;
    return { id, label, icon, gap, beta: BETA.has(id) };
  });
}

export function sectionId(name) {
  return SECTIONS.some(([s]) => s === name) ? name : SECTIONS[0][0];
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

export function themeLabel(name) {
  if (!name.startsWith("dactyl")) return title(name);
  const rest = name.replace(/^dactyl-?/, "").replace(/(^|-)light$/, "").replace(/^my-/, "");
  return rest ? title(rest) : "Dactyl";
}

const title = (s) => s.replace(/(^|[ -])([a-z])/g, (_m, a, b) => (a === "-" ? " " : a) + b.toUpperCase());

// every palette, whatever the look, under the halves that "Light or dark" can show
export function themeGroups(all, layout, appearance, picked) {
  const ours = LOOKS.includes(layout);
  const list = all.filter((t) => paletteOf(t.name) === t.name && (!ours || t.name.startsWith("dactyl")));
  return ["dark", "light"].filter((half) => appearance === half || appearance === "system").map((half) => ({
    half,
    title: half === "dark" ? "Dark theme" : "Light theme",
    items: list.filter((t) => Boolean(t.light) === (half === "light"))
      .map((t) => ({ name: t.name, label: themeLabel(t.name), colors: t.colors, current: paletteOf(picked[half] ?? "") === t.name }))
      .sort((a, b) => (b.label === "Dactyl") - (a.label === "Dactyl") || a.label.localeCompare(b.label)),
  })).filter((g) => g.items.length);
}

export const TILE = 100;
const NARROW = 600;

// width is in window pixels, which zoom scales, and the sizes here are from before zoom
export function fitted(width, zoom = 1, height = Infinity) {
  const wide = Math.round(width / zoom);
  const tall = height / zoom;
  const narrow = wide < NARROW;
  return { narrow, icons: narrow && (wide < 480 || tall < 400), short: tall < 300, columns: Math.max(1, Math.floor((wide - (narrow ? 0 : 172) - 36) / (TILE + 4))) };
}

const THEME_WORDS = "theme color colour scheme";
const ADD_WORDS = "own custom import ghostty colors colours file new create";

// the previews as list rows, so the keyboard and scrolling treat each line of them as a row.
// add is the label of a last tile, for a theme of your own
export function themeRows(groups, query, columns, add = null) {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const inAll = (text) => words.every((w) => text.toLowerCase().includes(w));
  return groups.flatMap(({ half, title, items: own }, g) => {
    const last = add && g === groups.length - 1;
    const items = last ? [...own, { name: "add", label: add, add: true }] : own;
    const named = inAll(THEME_WORDS) ? [] : items.filter((i) => inAll(i.add ? `${THEME_WORDS} ${ADD_WORDS} ${i.label}` : i.label));
    const shown = words.length && named.length ? named : items;
    return Array.from({ length: Math.ceil(shown.length / columns) }, (_v, n) => ({
      section: "appearance", id: `theme-${half}-${n}`, type: "themes", title: n ? "" : named.length === 1 && named[0].add ? "Themes" : title,
      items: shown.slice(n * columns, (n + 1) * columns),
      words: `${THEME_WORDS} ${title} ${shown.map((i) => i.label).join(" ")}${shown.some((i) => i.add) ? ` ${ADD_WORDS}` : ""}`,
    }));
  });
}

export function withPath(data, key, value) {
  const [head, ...rest] = key.split(".");
  const next = { ...(data ?? {}) };
  if (rest.length) next[head] = withPath(typeof next[head] === "object" ? next[head] : {}, rest.join("."), value);
  else if (value === undefined) delete next[head];
  else next[head] = value;
  return next;
}
