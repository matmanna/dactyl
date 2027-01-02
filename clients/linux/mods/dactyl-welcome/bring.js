// the setups found on this computer as the rows of "Bring your setup", and what is ticked in them
import { choicesOf, troubles, amountOf } from "./dactyl-bring.js";

const count = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const listed = (names, all = names.length) => {
  const shown = names.slice(0, 3);
  if (!shown.length) return `${all}`;
  return all > shown.length ? `${shown.join(", ")} and ${all - shown.length} more` : shown.join(", ");
};
const upper = (s) => s.charAt(0).toUpperCase() + s.slice(1);

const LABELS = { sessions: "Sessions", look: "Look", keys: "Shortcuts", machines: "Machines", plugins: "Plugins", config: "Keys and actions" };
const ORDER = ["sessions", "config", "look", "keys", "plugins", "machines"];

function detailOf(kind, items) {
  const [it] = items;
  if (kind === "sessions") return it.ways ? `${it.count} running` : listed(it.names, it.left) + (it.terminals ? ` (${it.terminals} terminal${it.terminals === 1 ? "" : "s"})` : "");
  if (kind === "look") {
    const theme = items.find((i) => i.kind === "theme");
    const font = items.find((i) => i.kind === "settings");
    // Rex gives its terminals colors without a name
    return [theme?.id === "rex.theme" ? "Terminal colors" : theme?.names.join(" and "), [font?.font, font?.font_size].filter(Boolean).join(" ") || (font && "terminal settings")].filter(Boolean).join(", ");
  }
  if (kind === "keys") return `${it.left}${it.skipped ? `, ${it.skipped} left out` : ""}`;
  return listed(it.names, it.left);
}

// one row for each thing a source has: a choice to tick, or a line that says how it is
function rowsOf(source) {
  const rows = new Map();
  for (const c of choicesOf(source)) {
    const kind = c.kind === "live" ? "sessions" : c.kind;
    const row = rows.get(kind) ?? { kind, ways: {}, on: false };
    row.ways[c.kind === "live" ? "live" : "copy"] = c.ids;
    row.way = row.ways.live ? "live" : "copy";
    row.usual = row.on = row.on || c.chosen;
    rows.set(kind, row);
  }
  for (const [kind, row] of rows) {
    const items = source.items.filter((i) => row.ways[row.way].some((id) => id.split(":")[0] === i.id));
    Object.assign(row, { id: `${source.id}.${kind}`, label: LABELS[kind], detail: detailOf(kind, items), count: items[0]?.left, terminals: items[0]?.terminals, items, state: "ready",
      colors: items.find((i) => i.kind === "theme")?.themes?.find((x) => x.background && x.foreground) });
  }
  for (const i of source.items) {
    const kind = i.kind === "theme" || i.kind === "settings" ? "look" : i.kind;
    if (rows.has(kind) || !LABELS[kind]) continue;
    const row = { id: `${source.id}.${kind}`, kind, label: LABELS[kind], items: [i] };
    if (i.why === "not-running") rows.set(kind, { ...row, state: "away", detail: "Not running" });
    else if (i.state === "automatic") rows.set(kind, { ...row, state: "used", detail: kind === "config" ? "In use, from init.lua" : listed(i.names) });
    else if (i.state === "done") rows.set(kind, { ...row, state: "used", detail: "In Dactyl" });
  }
  return ORDER.map((k) => rows.get(k)).filter(Boolean);
}

export function sourcesOf(found, before = []) {
  const was = new Map(before.flatMap((s) => s.rows).map((r) => [r.id, r]));
  return (found?.sources ?? []).map((s) => {
    const rows = rowsOf(s).map((r) => {
      const old = was.get(r.id);
      return old?.state === "ready" && r.state === "ready" ? { ...r, on: old.on, way: r.ways[old.way] ? old.way : r.way } : r;
    });
    return { id: s.id, name: s.name, rows };
  }).filter((s) => s.rows.some((r) => r.state !== "used") || (s.id === "rex" && s.rows.length));
}

export const ready = (sources) => sources.some((s) => s.rows.some((r) => r.state === "ready"));
export const away = (sources) => sources.some((s) => s.rows.some((r) => r.state === "away"));
export const chosen = (source) => source.rows.filter((r) => r.state === "ready" && r.on);

// what the row of a source says it brings
export function summaryOf(source) {
  const parts = [];
  for (const r of source.rows) {
    if (r.state === "used" ? r.kind !== "config" : !r.on || r.state !== "ready") continue;
    if (r.kind === "sessions") parts.push(r.way === "live" ? `${r.count} live session${r.count === 1 ? "" : "s"}` : amountOf(r.count, r.terminals));
    else if (r.kind === "config") parts.push("keys and actions");
    else if (r.kind === "look") {
      const has = (kind) => r.items.some((i) => i.kind === kind);
      parts.push(has("theme") ? (has("settings") ? "theme and font" : "theme") : "font");
    } else if (r.kind === "keys") parts.push(count(r.count, "shortcut"));
    else parts.push(count(r.count, r.kind.slice(0, -1)));
  }
  if (away([source]) && !ready([source])) return "Not running";
  return parts.length ? upper(parts.join(", ")) : "Nothing chosen";
}

// what to copy, in order: [{ row, id }]
export function planOf(sources) {
  const all = sources.flatMap((s) => chosen(s).map((row) => ({ source: s, row })));
  return all.flatMap(({ row }) => row.ways[row.way].map((id) => ({ row, id })));
}

// the shells a plan of rows not yet copied would start
export function shellsOf(plan) {
  const rows = [...new Set(plan.map((p) => p.row))].filter((r) => r.kind === "sessions" && r.way === "copy");
  return { sessions: rows.reduce((n, r) => n + (r.count ?? 0), 0), terminals: rows.reduce((n, r) => n + (r.terminals ?? 0), 0) };
}

// lines: what apply said for the ids of a row so far
export function progressOf(row, lines, now) {
  const ids = row.ways?.[row.way] ?? [];
  const said = ids.map((id) => lines.get(id)).filter(Boolean);
  const wrong = troubles(said);
  if (ids.includes(now)) return { state: "working" };
  if (!said.length || said.some((l) => l.state === "stopped")) return null;
  return wrong.length ? { state: "failed", text: wrong.join(". ") } : { state: "done" };
}
