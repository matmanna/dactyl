// what the "Add a theme" panel shows, apart from how it draws it
export const TILE = 100;
export const GAP = 4;
export const MANY = 12;
export const HUES = ["Black", "Red", "Green", "Yellow", "Blue", "Magenta", "Cyan", "White"];
export const MAIN = [["background", "Background"], ["foreground", "Text"], ["accent", "Accent"]];
// down the normal colors and across to the bright ones, as they are drawn
export const FIELDS = [...MAIN.map(([id]) => id), ...HUES.flatMap((_h, i) => [`ansi${i}`, `ansi${i + 8}`])];

const TITLES = { now: "In use in Ghostty", own: "Your Ghostty themes", shipped: "Shipped with Ghostty" };

export const colorName = (i) => (i < 8 ? HUES[i] : `Bright ${HUES[i - 8].toLowerCase()}`);
// as many columns as fit, and the width that makes them reach the other edge
export function gridIn(width) {
  const columns = Math.max(1, Math.floor((width + GAP) / (TILE + GAP)));
  return { columns, tile: Math.floor((width - GAP * (columns - 1)) / columns) };
}

// found is what import-theme.py says is there
export function groupsOf(found, query) {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  return Object.entries(TITLES).map(([where, title]) => ({
    title, items: found.filter((f) => f.id.startsWith(`${where}/`) && words.every((w) => f.name.toLowerCase().includes(w))),
  })).filter((g) => g.items.length);
}

// headings and lines of tiles, each one child of the list. from is the place of a line's first tile among all tiles
export function linesOf(groups, columns, most) {
  const out = [];
  let from = 0;
  for (const { title, items } of groups) {
    if (from >= most) break;
    out.push({ title });
    for (let n = 0; n < items.length && from + n < most; n += columns) out.push({ from: from + n, items: items.slice(n, n + columns) });
    from += items.length;
  }
  return out;
}

// the tile an arrow goes to, or -1 when up leaves the first line
export function moved(lines, at, key) {
  const rows = lines.filter((l) => l.items);
  const last = rows.length ? rows.at(-1).from + rows.at(-1).items.length - 1 : -1;
  if (key === "left") return Math.max(0, at - 1);
  if (key === "right") return Math.min(last, at + 1);
  const n = rows.findIndex((r) => at >= r.from && at < r.from + r.items.length);
  const to = rows[n + (key === "down" ? 1 : -1)];
  if (!to) return key === "up" ? -1 : at;
  return to.from + Math.min(at - rows[n].from, to.items.length - 1);
}

const plain = (color) => String(color ?? "").slice(0, 7);

// the values to start from: a theme's file, or what the window shows when it has none
export function valuesOf(file, shown) {
  const from = file ?? { background: shown.background, foreground: shown.foreground, colors: shown, ansi: Array.from({ length: 16 }, (_v, i) => shown[`ansi${i}`]) };
  return {
    fields: { background: plain(from.background), foreground: plain(from.foreground), accent: plain(from.colors.accent), ...Object.fromEntries(from.ansi.map((c, i) => [`ansi${i}`, plain(c)])) },
    kept: { background: plain(from.background), cursor: plain(from.cursor), selection: plain(from.selection) },
  };
}

// cursor and selection are not asked for, so they stay as they were until the background is another one
export function colorsOf(fields, kept) {
  const same = fields.background.toLowerCase() === kept.background.toLowerCase();
  return { background: fields.background, foreground: fields.foreground, accent: fields.accent,
    ansi: Array.from({ length: 16 }, (_v, i) => fields[`ansi${i}`]), ...(same ? { cursor: kept.cursor, selection: kept.selection } : {}) };
}
