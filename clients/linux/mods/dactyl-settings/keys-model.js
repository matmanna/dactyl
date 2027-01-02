// keys.json as the keyboard screen reads and writes it
import { LAYOUTS } from "./dactyl-arrange.js";
import { GROUPS, LISTED, nameFor, parts, setPlugins } from "./keys-names.js";

// the window app's own rename calls a session a space
const ASKING = { "space.rename": "dactyl-topbar.rename_session" };
const ORDER = ["ctrl", "alt", "shift", "cmd", "fn"];
const MOD_NAMES = { control: "ctrl", secondary: "ctrl", super: "cmd", win: "cmd", platform: "cmd", function: "fn" };
// a US keyboard: the symbol typed with shift, and the key it is on
const UNDER = { "~": "`", "!": "1", "@": "2", "#": "3", $: "4", "%": "5", "^": "6", "&": "7", "*": "8", "(": "9", ")": "0", _: "-", "+": "=", "{": "[", "}": "]", "|": "\\", ":": ";", '"': "'", "<": ",", ">": ".", "?": "/" };
const OVER = Object.fromEntries(Object.entries(UNDER).map(([a, b]) => [b, a]));
const CAPS = { ctrl: "Ctrl", alt: "Alt", shift: "Shift", cmd: "Super", fn: "Fn", escape: "Esc", pageup: "PageUp", pagedown: "PageDown" };

function split(stroke) {
  const bits = stroke.endsWith("-") ? [...stroke.slice(0, -1).split("-").filter(Boolean), "-"] : stroke.split("-");
  let key = bits.pop() ?? "";
  const mods = new Set(bits.map((m) => m.toLowerCase()).map((m) => MOD_NAMES[m] ?? m));
  if (/^[A-Z]$/.test(key)) mods.add("shift");
  key = key.toLowerCase();
  if (UNDER[key]) {
    key = UNDER[key];
    mods.add("shift");
  }
  return { mods: ORDER.filter((m) => mods.has(m)), key };
}

// one spelling for each key press, so "ctrl-?" and "ctrl-shift-/" are the same key
export const norm = (chord) => String(chord).split(" ").filter(Boolean).map((s) => {
  const { mods, key } = split(s);
  return [...mods, key].join("-");
}).join(" ");

export const caps = (chord) => norm(chord).split(" ").map((s, i) => {
  let { mods, key } = split(s);
  if (i && mods.length === 1 && mods[0] === "shift" && OVER[key]) [mods, key] = [[], OVER[key]];
  // split reads "shift" back out of a symbol, never adds it to a normal spelling
  return [...mods, key].map((w) => CAPS[w] ?? (w.length === 1 ? w.toUpperCase() : w[0].toUpperCase() + w.slice(1)));
});

export const chordText = (chord) => caps(chord).map((c) => c.join("+")).join(" then ");

// how a key press is written to the file: a shifted symbol by the symbol, which is what the window reports
export function spell(chord) {
  const { mods, key } = split(chord);
  if (mods.includes("shift") && OVER[key]) return [...mods.filter((m) => m !== "shift"), OVER[key]].join("-");
  return [...mods, key].join("-");
}

// what a terminal program cannot do without
const CONTROL = new Set([..."acdehijklmruwz[", "enter", "tab", "space"]);

export function refusal(chord) {
  const { mods, key } = split(chord);
  if (norm(chord) === "ctrl-alt-shift-escape") return "Dactyl keeps this one for recovery";
  if (!mods.some((m) => m === "ctrl" || m === "alt" || m === "cmd") && !/^f\d+$/.test(key)) return "The terminal needs this key for typing";
  if (mods.length === 1 && mods[0] === "ctrl" && CONTROL.has(key)) return "Programs in the terminal use this key";
  return null;
}

const family = (layout) => (LAYOUTS.includes(layout) ? LAYOUTS : [layout]);
const sections = (scope, layout) => (scope === "terminal" ? ["terminal"] : ["global", ...family(layout).map((l) => `layout:${l}`)]);
const SCOPES = ["window", "terminal"];
const spelled = (value) => (typeof value === "string" ? value : JSON.stringify(value));

export const rowId = (action) => {
  const n = nameFor(action);
  return `${n.group}/${n.title}`;
};

// the bindings in force under a layout: its own section replaces the global one key by key
function inForce(file, layout) {
  const out = [];
  for (const scope of SCOPES) {
    const found = new Map();
    for (const section of scope === "terminal" ? ["terminal"] : ["global", `layout:${layout}`]) {
      for (const [key, value] of Object.entries(file?.[section] ?? {})) found.set(norm(key), { scope, section, key, value });
    }
    for (const [chord, e] of found) {
      if (e.value === null || e.value === "terminal") continue;
      out.push({ ...e, chord, action: spelled(e.value), id: rowId(spelled(e.value)) });
    }
  }
  return out;
}

// what holds a press, or the start of it: a plugin's key can be several presses
function holders(file, layout, chord, id) {
  const want = norm(chord).split(" ");
  return inForce(file, layout).filter((e) => {
    const have = e.chord.split(" ");
    const n = Math.min(have.length, want.length);
    return e.id !== id && have.slice(0, n).join(" ") === want.slice(0, n).join(" ");
  });
}

export function rows(file, defaults, layout, plugins = []) {
  setPlugins(plugins);
  const list = new Map();
  const row = (action) => {
    const n = nameFor(action);
    const id = `${n.group}/${n.title}`;
    if (!list.has(id)) list.set(id, { id, group: n.group, title: n.title, order: n.order, action, keys: [], defaults: [] });
    return list.get(id);
  };
  for (const action of LISTED) row(action);
  for (const [from, into] of [[defaults, "defaults"], [file, "keys"]]) {
    for (const e of inForce(from, layout)) {
      const r = row(e.action);
      if (!r[into].includes(e.chord)) r[into].push(e.chord);
    }
  }
  for (const b of plugins) {
    if (b.mode) continue;
    const r = row(b.command);
    const chord = norm(b.keys);
    r.plugin = true;
    if (b.typed) continue;
    if (!r.defaults.includes(chord)) r.defaults.push(chord);
    if (!r.keys.includes(chord)) {
      (r.wants ??= []).push({ chord, command: b.command, titles: [...new Set(holders(file, layout, chord, r.id).map((e) => nameFor(e.action).title))] });
    }
  }
  for (const r of list.values()) {
    r.changed = Boolean(defaults) && (r.keys.length !== r.defaults.length || r.keys.some((k) => !r.defaults.includes(k)));
    // defaults first and in their own order, so a changed key stands after them
    r.keys.sort((a, b) => (r.defaults.indexOf(a) + 1 || 99) - (r.defaults.indexOf(b) + 1 || 99));
  }
  return [...list.values()].sort((a, b) => GROUPS.indexOf(a.group) - GROUPS.indexOf(b.group) || a.order - b.order || a.title.localeCompare(b.title));
}

const HELD = new Set(["ctrl", "alt", "shift", "super"]);

// a query that starts with a modifier asks for one key press, not for letters anywhere
function pressed(list, words) {
  return list.filter((r) => r.keys.some((k) => {
    const have = chordText(k).toLowerCase().split("+");
    const last = have[have.length - 1];
    return words.every((w) => (HELD.has(w) ? have.includes(w) : w.length > 1 ? last.startsWith(w) : last === w));
  }));
}

export function filterRows(list, query) {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return list;
  const parts = query.toLowerCase().split(/[\s+]+/).filter(Boolean);
  if (HELD.has(parts[0])) return pressed(list, parts);
  return list.filter((r) => {
    const keys = r.keys.map(chordText).join(" ").toLowerCase();
    const hay = `${r.group} ${r.title} ${keys} ${keys.replace(/\+/g, " ")}`.toLowerCase();
    return words.every((w) => hay.includes(w));
  });
}

// the other action a key press is on, if any
export function owner(file, layout, chord, id) {
  const titles = [...new Set(holders(file, layout, chord, id).map((e) => nameFor(e.action).title))];
  if (!titles.length) return null;
  return titles.length > 2 ? `${titles[0]} and ${titles.length - 1} more` : titles.join(" and ");
}

export const bound = (file, layout, chord) => inForce(file, layout).some((e) => e.chord === norm(chord));

const copy = (file) => JSON.parse(JSON.stringify(file ?? {}));

function strip(data, scope, layout, chord) {
  for (const section of sections(scope, layout)) {
    for (const key of Object.keys(data[section] ?? {})) if (norm(key) === chord) delete data[section][key];
  }
}

export function remove(file, layout, id, chord) {
  const data = copy(file);
  for (const e of inForce(file, layout)) if (e.id === id && e.chord === norm(chord)) strip(data, e.scope, layout, e.chord);
  return data;
}

// gives an action a key, taking it from anything else; replace names a key the action gives up
export function assign(file, defaults, layout, row, chord, replace = null) {
  // where the action is bound now, else where it shipped: a layout's own binding before the global one
  const pick = (from) => {
    const mine = inForce(from, layout).filter((e) => e.id === row.id);
    return mine.find((e) => e.section.startsWith("layout:")) ?? mine[0];
  };
  const like = pick(file) ?? pick(defaults);
  const { command, arg } = parts(row.action);
  const bound = like?.value ?? (command === "mod.open" && arg ? { command, args: { name: arg } } : row.action);
  const value = ASKING[bound] ?? bound;
  const data = replace ? remove(file, layout, row.id, replace) : copy(file);
  for (const e of holders(data, layout, chord, row.id)) strip(data, e.scope, layout, e.chord);
  for (const scope of SCOPES) strip(data, scope, layout, norm(chord));
  const into = like?.section.startsWith("layout:") ? family(layout).map((l) => `layout:${l}`) : [like?.section ?? "global"];
  for (const section of into) (data[section] ??= {})[spell(chord)] = value;
  return data;
}

export const clashes = (row) => (row.wants ?? []).flatMap((w) => w.titles.map((title) => ({ chord: w.chord, title })));

// gives a plugin's action the keys it asked for, off whatever has them now
export function grant(file, layout, row) {
  const data = copy(file);
  for (const w of row.wants ?? []) {
    for (const e of holders(file, layout, w.chord, row.id)) strip(data, e.scope, layout, e.chord);
    (data.global ??= {})[w.chord.split(" ").map(spell).join(" ")] = w.command;
  }
  return data;
}

// the shipped bindings of the given rows, spelled as shipped
function restore(data, defaults, layout, wanted) {
  for (const scope of SCOPES) {
    for (const section of sections(scope, layout)) {
      for (const [key, value] of Object.entries(defaults?.[section] ?? {})) {
        if (wanted(rowId(spelled(value)))) (data[section] ??= {})[key] = value;
      }
    }
  }
  return data;
}

// which shipped keys of an action something else holds now
export function taken(file, layout, row) {
  if (row.plugin) return clashes(row);
  return row.defaults.map((chord) => ({ chord, title: owner(file, layout, chord, row.id) })).filter((x) => x.title);
}

export function reset(file, defaults, layout, row) {
  if (row.plugin) {
    return grant(row.keys.filter((k) => !row.defaults.includes(k)).reduce((data, chord) => remove(data, layout, row.id, chord), file), layout, row);
  }
  let data = copy(file);
  for (const chord of row.keys) data = remove(data, layout, row.id, chord);
  for (const scope of SCOPES) {
    for (const e of inForce(defaults, layout)) {
      if (e.id !== row.id || e.scope !== scope) continue;
      for (const held of holders(data, layout, e.chord, row.id)) strip(data, held.scope, layout, held.chord);
      strip(data, scope, layout, e.chord);
    }
  }
  return restore(data, defaults, layout, (id) => id === row.id);
}

// puts every shipped binding back; bindings of commands this screen has no name for stay
export function resetAll(file, defaults, layout) {
  const data = copy(file);
  for (const scope of SCOPES) {
    const shipped = new Set(sections(scope, layout).flatMap((s) => Object.keys(defaults?.[s] ?? {}).map(norm)));
    for (const section of sections(scope, layout)) {
      for (const [key, value] of Object.entries(data[section] ?? {})) {
        const known = value !== null && value !== "terminal" && nameFor(spelled(value)).order < 900 && nameFor(spelled(value)).group !== "Plugins";
        if (known || shipped.has(norm(key))) delete data[section][key];
      }
    }
  }
  return restore(data, defaults, layout, () => true);
}
