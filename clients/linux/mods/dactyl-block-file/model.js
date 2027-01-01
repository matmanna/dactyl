// what a person did in a block file, on top of what the file says. an answer is saved beside the words it answers, and
// one whose words have changed is not an answer any more. blockfile.py says the same for the command line
// kept: { id: { kind, asks, on | text | ticks, added | marks } }

const has = (o, key) => Object.prototype.hasOwnProperty.call(o, key);
const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const KINDS = { on: "boolean", text: "string" };

export const each = (parts, out = []) => {
  for (const p of parts ?? []) {
    out.push(p);
    each(p.parts, out);
  }
  return out;
};

export const partsOf = (block) => [...each(block?.parts), ...each(block?.foot)];
export const named = (block, id) => partsOf(block).find((p) => p.id === id) ?? null;

// the saved text as kept, without anything of another shape
export function keptFrom(text) {
  let kept;
  try { kept = JSON.parse(text)?.kept; } catch {}
  return isObject(kept) ? Object.fromEntries(Object.entries(kept).filter(([, e]) => isObject(e))) : {};
}

function said(part, kept, name) {
  const e = has(kept, part.id) ? kept[part.id] : null;
  if (!e || e.kind !== part.part || e.asks !== part.asks || !has(e, name)) return null;
  const v = e[name];
  if (has(KINDS, name)) return typeof v === KINDS[name] ? v : null;
  return name === "added" ? (Array.isArray(v) ? v.filter((t) => typeof t === "string") : null) : isObject(v) ? v : null;
}

function put(part, kept, changes) {
  const names = { check: ["on"], field: ["text"], list: ["ticks", "added"], grid: ["marks"] }[part.part] ?? [];
  const old = Object.fromEntries(names.map((n) => [n, said(part, kept, n)]).filter(([, v]) => v !== null));
  return { ...kept, [part.id]: { kind: part.part, asks: part.asks, ...old, ...changes } };
}

export const fieldText = (part, kept) => said(part, kept, "text") ?? part.text ?? "";
export const isOn = (part, kept) => said(part, kept, "on") ?? Boolean(part.on);
export const setText = (part, kept, text) => put(part, kept, { text });
export const setOn = (part, kept, on) => put(part, kept, { on });

const addedTo = (part, kept) => said(part, kept, "added") ?? [];

// an item the person added goes once the file has one with its text
export function listItems(part, kept) {
  const own = part.items ?? [];
  const added = addedTo(part, kept);
  if (!added.length) return own;
  const known = new Set(own.flatMap((i) => [i.text, i.id]));
  return [...own, ...added.filter((text) => !known.has(text)).map((text) => ({ id: text, text, added: true }))];
}

export function ticked(part, kept, item) {
  if (item.done) return false;
  const ticks = said(part, kept, "ticks");
  const e = ticks && has(ticks, item.id) ? ticks[item.id] : null;
  if (!item.added && isObject(e) && e.text === item.text) return Boolean(e.on);
  return Boolean(item.added || item.ticked || addedTo(part, kept).includes(item.text));
}

export function setTick(part, kept, item, on) {
  if (item.done) return kept;
  const added = addedTo(part, kept);
  // one the person added goes when its tick is taken away
  if (item.added) return put(part, kept, { added: on ? [...added.filter((t) => t !== item.text), item.text] : added.filter((t) => t !== item.text) });
  return put(part, kept, { ticks: { ...said(part, kept, "ticks"), [item.id]: { on, text: item.text } } });
}

export function add(part, kept, text) {
  const words = text.trim();
  if (!words || listItems(part, kept).some((i) => i.text === words)) return kept;
  return put(part, kept, { added: [...addedTo(part, kept), words] });
}

const of = (item) => item.picture?.src ?? item.file ?? null;
const labelOf = (part, as) => {
  const s = part.states?.find((x) => x.id === as);
  return s ? s.label ?? s.id : null;
};

// a mark is for the picture that was looked at, so a new version of it waits again
function stateFrom(part, marks, item) {
  const m = marks && has(marks, item.id) ? marks[item.id] : null;
  return isObject(m) && m.name === item.name && m.of === of(item) && (m.label ?? null) === labelOf(part, m.as) ? m.as : item.state ?? null;
}
export const stateOf = (part, kept, item) => stateFrom(part, said(part, kept, "marks"), item);

export function setMark(part, kept, item, as) {
  return put(part, kept, { marks: { ...said(part, kept, "marks"), [item.id]: { as, label: labelOf(part, as), name: item.name, of: of(item) } } });
}

const ALL = "";
export const WAITING = "-";

export function filters(part, kept) {
  const all = part.items ?? [];
  const marks = said(part, kept, "marks");
  const count = new Map();
  for (const i of all) {
    const state = stateFrom(part, marks, i);
    count.set(state, (count.get(state) ?? 0) + 1);
  }
  return [
    { id: ALL, label: "All", count: all.length },
    { id: WAITING, label: "To review", count: count.get(null) ?? 0 },
    ...(part.states ?? []).map((s) => ({ id: s.id, label: s.label ?? s.id, count: count.get(s.id) ?? 0 })),
  ];
}

export function gridItems(part, kept, filter = ALL) {
  const all = part.items ?? [];
  if (filter === ALL) return all;
  const marks = said(part, kept, "marks");
  return all.filter((i) => stateFrom(part, marks, i) === (filter === WAITING ? null : filter));
}

// what `dactyl block answers` prints
export function answers(block, kept) {
  const out = {};
  for (const p of partsOf(block)) {
    if (p.part === "list") out[p.id] = { ticked: listItems(p, kept).filter((i) => ticked(p, kept, i)).map((i) => i.id), added: listItems(p, kept).filter((i) => i.added).map((i) => i.text) };
    else if (p.part === "grid") out[p.id] = Object.fromEntries((p.states ?? []).map((s) => [s.id, gridItems(p, kept, s.id).map((i) => i.id)]));
    else if (p.part === "field") out[p.id] = fieldText(p, kept);
    else if (p.part === "check") out[p.id] = isOn(p, kept);
  }
  return out;
}

const NAMED = /\{([A-Za-z][\w-]*)(?::([\w-]+))?\}/g;
const lines = (list) => list.map((text) => `- ${text.replace(/\n/g, "\n  ")}`).join("\n");

// the text a button sends, or null when all that it names is empty. a line break at its end could be taken for enter
export function textToSend(block, kept, template) {
  let asked = 0;
  let empty = 0;
  const text = template.replace(NAMED, (_all, id, state) => {
    const p = named(block, id);
    const words = !p ? "" : p.part === "list" ? lines(listItems(p, kept).filter((i) => ticked(p, kept, i)).map((i) => i.text))
      : p.part === "grid" ? lines(gridItems(p, kept, state ?? ALL).map((i) => (i.name === i.file ? i.name : `${i.name} (${i.file})`)))
        : p.part === "field" ? fieldText(p, kept).trim() : p.part === "check" ? (isOn(p, kept) ? "yes" : "no") : "";
    asked++;
    if (!words) empty++;
    return words || "(none)";
  }).trimEnd();
  return !text || (asked && asked === empty) ? null : text;
}

// {name} and the like in a text that is about the chosen picture or item
export function about(text, item, part, kept) {
  const state = item && part?.part === "grid" ? stateOf(part, kept, item) : null;
  const facts = { name: item?.name, file: item?.file, text: item?.text, note: item?.note, size: item?.picture?.size?.join(" x "), state: labelOf(part ?? {}, state) ?? "To review" };
  return text.replace(NAMED, (all, name) => (has(facts, name) ? String(facts[name] ?? "") : all)).replace(/ +$/gm, "");
}

// the window says that a program is an agent once it reported a state. the same names as in agentprompts.py
export const AGENTS = ["aider", "amp", "bob", "claude", "codex", "copilot", "crush", "droid", "gemini", "goose", "kimi", "omp", "opencode", "pi", "qwen"];
const isAgent = (p) => Boolean(p.program?.agent || p.status) || AGENTS.includes(p.program?.key);

// the agent a button means: in this tab first, then in this session. to: a part of its name, or nothing for any
export function agentFor(panes, spaces, tab, to) {
  const space = spaces.find((s) => s.tabs?.some((x) => x.id === tab));
  const near = new Set(space?.tabs?.map((x) => x.id));
  const fits = (p) => !to || [p.name, p.program?.key, p.program?.name, p.app].some((n) => String(n ?? "").toLowerCase().includes(to.toLowerCase()));
  const found = panes.filter((p) => p.terminal && !p.terminal.includes("/") && near.has(p.tab) && isAgent(p) && fits(p));
  return found.find((p) => p.tab === tab) ?? found[0] ?? null;
}

// a send moves the keyboard to the agent, where enter sends the text. not before the key that pressed the button is up,
// and not while a second press of it may follow
export class Keys {
  constructor() { this.held = null; this.at = -Infinity; }

  down(key, now) { this.held = key; this.at = now; }

  up(key, now) {
    if (this.held === key) this.held = null;
    this.at = now;
  }

  // without a key up and without repeats the key went up somewhere else
  quiet(now) { return now - this.at > (this.held === null ? 600 : 2500); }
}

export const change = (item, part) => {
  const by = item.change;
  if (by === undefined) return null;
  const better = item.better ?? part.better;
  const good = !by || !better ? null : (by < 0) === (better === "lower");
  return { text: `${by > 0 ? "+" : ""}${by}%`, tone: good === null ? "dim" : good ? "good" : "bad" };
};

// the largest box of a picture's shape that fits, since the window stretches or cuts what it is given
export function contain(size, width, height) {
  const [w, h] = size ?? [1, 1];
  const by = Math.min(width / w, height / h);
  return [Math.max(1, Math.round(w * by)), Math.max(1, Math.round(h * by))];
}

// how many lines a text takes at 13 px, a little more than it does
export function linesFor(text, width) {
  const fit = Math.max(40, width);
  return String(text).split("\n").reduce((n, line) => {
    let px = 0;
    for (const c of line) px += c < "\u0300" ? 7.6 : 14;
    return n + Math.max(1, Math.ceil((px * 1.06) / fit));
  }, 0);
}

// a line through the numbers, in percent of its box
export function sparkPoints(points) {
  const low = Math.min(...points);
  const span = Math.max(...points) - low || 1;
  return points.map((v, i) => [points.length < 2 ? 0 : (i / (points.length - 1)) * 100, 94 - ((v - low) / span) * 88]);
}

// which bars have room for their words: each shown one may be as wide as the bars up to the next
export const everyNth = (count, width, least) => Math.max(1, Math.ceil((least * count) / Math.max(1, width)));
