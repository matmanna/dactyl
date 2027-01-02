// shortcut presets: Dactyl's keys with a preset's on top, and the person's own changes on top of that
import { norm } from "./keys-model.js";

const copy = (data) => JSON.parse(JSON.stringify(data ?? {}));
const object = (v) => Boolean(v) && typeof v === "object" && !Array.isArray(v);
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const at = (file, scope, key) => (Object.hasOwn(file?.[scope] ?? {}, key) ? file[scope][key] : undefined);
const entries = (file) => Object.entries(file ?? {}).flatMap(([scope, binds]) => Object.entries(binds).map(([key, value]) => [scope, key, value]));
const strokes = (key) => norm(key).split(" ");

// one of the two starts with the other
const overlaps = (a, b) => a.slice(0, b.length).join(" ") === b.slice(0, a.length).join(" ");

export const platformOf = (name) => (name === "macos" || name === "windows" ? name : "linux");
export const offered = (presets, platform) => Object.keys(presets ?? {}).filter((id) => presets[id].platforms?.includes(platform) ?? true);
const forPlatform = (part, platform) => part?.[platform] ?? part?.all;
export const addsOf = (presets, id, platform) => forPlatform(presets?.[id]?.keys, platform) ?? {};
export const warningOf = (presets, id, platform) => forPlatform(presets?.[id]?.warn, platform) ?? null;
export const unmappedOf = (presets, id, platform) => forPlatform(presets?.[id]?.unmapped, platform) ?? [];

// a preset's keys take the place of whatever they would hide, or be hidden by
export function compose(base, adds) {
  const wanted = entries(adds).map(([, key]) => strokes(key));
  const out = {};
  for (const [scope, binds] of Object.entries(base ?? {})) {
    out[scope] = Object.fromEntries(Object.entries(binds).filter(([key]) => !wanted.some((w) => overlaps(w, strokes(key)))));
  }
  for (const [scope, binds] of Object.entries(adds)) out[scope] = { ...out[scope], ...binds };
  return out;
}

// the person's changes over a preset. had is their keys.json: what is in it already is never taken for hidden
export function apply(composed, own, had) {
  const out = copy(composed);
  for (const [scope, keys] of Object.entries(own?.removed ?? {})) for (const key of keys) delete out[scope]?.[key];
  const mine = entries(own?.set);
  for (const [scope, key] of mine) {
    const want = strokes(key);
    for (const [other, have] of entries(out)) {
      const theirs = strokes(have);
      if (other === scope && have === key) continue;
      const shadows = theirs.length !== want.length || other === scope || (scope === "global" && other.startsWith("layout:"));
      if (overlaps(want, theirs) && shadows && !same(at(had, other, have), out[other][have])) delete out[other][have];
    }
  }
  for (const [scope, key, value] of mine) (out[scope] ??= {})[key] = value;
  return out;
}

// what keys.json has that the preset and the record of changes do not explain is a new change of theirs
export function ownChanges(file, composed, own) {
  const applied = apply(composed, own, file);
  const expected = entries(applied);
  // most of it gone means the file was replaced, not edited
  if (expected.filter(([s, k]) => at(file, s, k) === undefined).length > expected.length / 2) return own ?? { set: {}, removed: {} };
  const set = copy(own?.set);
  const removed = copy(own?.removed);
  const seen = new Set();
  for (const [scope, key] of [...entries(file), ...expected]) {
    const id = JSON.stringify([scope, key]);
    if (seen.has(id)) continue;
    seen.add(id);
    const now = at(file, scope, key);
    if (same(now, at(applied, scope, key))) continue;
    delete set[scope]?.[key];
    if (removed[scope]) removed[scope] = removed[scope].filter((k) => k !== key);
    if (same(now, at(composed, scope, key))) continue;
    if (now !== undefined) (set[scope] ??= {})[key] = now;
    else (removed[scope] ??= []).push(key);
  }
  const full = (v) => Object.fromEntries(Object.entries(v).filter(([, x]) => Object.keys(x).length));
  return { set: full(set), removed: full(removed) };
}

export function checked(file) {
  if (!object(file) || !Object.values(file).every(object)) throw new Error("keys.json has a part that is not a list of shortcuts, so nothing was changed");
  return file;
}

export const parseState = (text) => {
  const state = text === null ? {} : JSON.parse(text);
  if (!object(state)) throw new Error("not a preset record");
  return { preset: "dactyl", own: { set: {}, removed: {} }, ...state };
};

// everything that choosing a preset writes. file is keys.json, null when there is none
export function switchTo({ file, state, base, presets, platform, to, shipped }) {
  const from = compose(base, addsOf(presets, state.preset, platform));
  const own = file === null ? state.own : ownChanges(checked(file), from, state.own);
  const defaults = compose(base, addsOf(presets, to, platform));
  const keys = apply(defaults, own, file);
  const added = entries(addsOf(presets, to, platform));
  const held = added.filter(([s, k, v]) => !same(at(keys, s, k), v));
  // install.sh updates what still holds the recorded value, and does not bring back what is recorded and gone
  const record = copy(defaults);
  for (const [scope, key, value] of entries(shipped)) if (value === null) (record[scope] ??= {})[key] = null;
  return {
    keys, defaults, shipped: record, blocked: held.length,
    state: { preset: to, own, keys: added.filter(([s, k, v]) => same(at(keys, s, k), v)).map(([, k]) => k) },
  };
}
