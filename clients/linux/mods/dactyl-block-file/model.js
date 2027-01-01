// what a person did in a block file, on top of what the file says. blockfile.py says the same for the command line.
// typed text and added items are the person's own, and stay with the part's id. a tick, a check and a mark are kept under
// the words that they were given to, so they come back when the words do
// kept: { text: { id: text }, added: { id: [text] }, checks, ticks: { id: { words: on } }, marks: { id: { words: { as, label } } } }

const has = (o, key) => Object.prototype.hasOwnProperty.call(o, key);
const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const KINDS = ["text", "added", "checks", "ticks", "marks"];
// how many answers of a part are kept for words that are not in the file now
const PAST = 200;
// the window reads a file of 1 MB at most
const LONGEST = 900000;
export const FIELD = 100000;

// the key of an answer: the item and the words it was given to. blockfile.py makes the same one
export const wordsOf = (id, text, ...more) => [id === text ? "" : id, text, ...more].join("\n");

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
  return Object.fromEntries(KINDS.map((k) => [k, isObject(kept) && has(kept, k) && isObject(kept[k]) ? kept[k] : {}]));
}

const TYPES = { text: (v) => typeof v === "string", added: Array.isArray, checks: isObject, ticks: isObject, marks: isObject };
function said(kept, kind, id) {
  const all = kept[kind];
  return all && has(all, id) && TYPES[kind](all[id]) ? all[id] : null;
}
const put = (kept, kind, id, value) => ({ ...kept, [kind]: { ...kept[kind], [id]: value } });

// the newest goes last, and the oldest of those that are for other words goes first
function under(kept, kind, id, words, value, now) {
  const { [words]: _old, ...rest } = said(kept, kind, id) ?? {};
  const all = Object.keys(rest);
  if (all.length > now.length + PAST) {
    const here = new Set(now.map((w) => w()));
    const past = all.filter((k) => !here.has(k));
    for (const k of past.slice(0, past.length - PAST)) delete rest[k];
  }
  return put(kept, kind, id, { ...rest, [words]: value });
}
const at = (kept, kind, id, words) => {
  const all = said(kept, kind, id);
  return all && has(all, words) ? all[words] : null;
};

// the words of an answer without the id of its item
const afterId = (words) => words.slice(words.indexOf("\n") + 1);
const memo = (make) => {
  const known = new WeakMap();
  return (from, ...more) => {
    if (!known.has(from)) known.set(from, make(from, ...more));
    return known.get(from);
  };
};
// which words are there once in the items of a part
const single = memo((items, wordsFor) => {
  const once = new Map();
  for (const i of items) {
    const words = afterId(wordsFor(i));
    once.set(words, !once.has(words));
  }
  return once;
});
const byWords = memo((all) => new Map(Object.keys(all).map((key) => [afterId(key), all[key]])));

// an item may get another id, or its first one. its words tell which it is when no other item has them
function answerTo(kept, kind, part, item, wordsFor) {
  const all = said(kept, kind, part.id);
  if (!all) return null;
  const words = wordsFor(item);
  if (has(all, words)) return all[words];
  const rest = afterId(words);
  return part.items && single(part.items, wordsFor).get(rest) ? byWords(all).get(rest) ?? null : null;
}

export const fieldText = (part, kept) => said(kept, "text", part.id) ?? part.text ?? "";
export const setText = (part, kept, text) => put(kept, "text", part.id, text.slice(0, FIELD));
export const isOn = (part, kept) => {
  const on = at(kept, "checks", part.id, part.label);
  return typeof on === "boolean" ? on : Boolean(part.on);
};
export const setOn = (part, kept, on) => under(kept, "checks", part.id, part.label, on, []);

export const asks = (block) => partsOf(block).some((p) => ["check", "field", "grid", "list"].includes(p.part));

const addedTo = (part, kept) => (said(kept, "added", part.id) ?? []).filter((t) => typeof t === "string");

// an item the person added goes once the file has one with its text
export function listItems(part, kept) {
  const own = part.items ?? [];
  const added = addedTo(part, kept);
  if (!added.length) return own;
  const known = new Set(own.flatMap((i) => [i.text, i.id]));
  return [...own, ...added.filter((text) => !known.has(text)).map((text) => ({ id: text, text, added: true }))];
}

const itemWords = (item) => wordsOf(item.id, item.text);
const tickOf = (part, kept, item) => {
  const on = answerTo(kept, "ticks", part, item, itemWords);
  return typeof on === "boolean" ? on : null;
};
export function ticked(part, kept, item, added = null) {
  if (item.done) return false;
  return Boolean(item.added || (tickOf(part, kept, item) ?? (item.ticked || (added ?? addedTo(part, kept)).includes(item.text))));
}

export function setTick(part, kept, item, on) {
  if (item.done) return kept;
  const added = addedTo(part, kept);
  // one the person added goes when its tick is taken away
  if (item.added) return put(kept, "added", part.id, on ? [...added.filter((t) => t !== item.text), item.text] : added.filter((t) => t !== item.text));
  return under(kept, "ticks", part.id, itemWords(item), on, (part.items ?? []).map((i) => () => itemWords(i)));
}

export function add(part, kept, text) {
  const words = text.trim().slice(0, FIELD);
  if (!words || listItems(part, kept).some((i) => i.text === words)) return kept;
  return put(kept, "added", part.id, [...addedTo(part, kept), words]);
}

const of = (item) => item.picture?.src ?? item.file ?? null;
const labelOf = (part, as) => {
  const s = part.states?.find((x) => x.id === as);
  return s ? s.label ?? s.id : null;
};

// a mark is for the picture that was looked at, so a new version of it waits again
const pictureWords = (item) => wordsOf(item.id, item.name, of(item) ?? "");
export function stateOf(part, kept, item) {
  const m = answerTo(kept, "marks", part, item, pictureWords);
  return isObject(m) && (m.label ?? null) === labelOf(part, m.as) ? m.as : item.state ?? null;
}

export function setMark(part, kept, item, as) {
  return under(kept, "marks", part.id, pictureWords(item), { as, label: labelOf(part, as) }, (part.items ?? []).map((i) => () => pictureWords(i)));
}

// what is written. when that is too long for the window to read again, only what the file asks for now, and nothing when
// that is too long as well
export function written(file, block, kept) {
  const text = (all) => `${JSON.stringify({ file, kept: all }, null, 1)}\n`;
  const whole = text(kept);
  const fits = (out) => out.length < LONGEST / 3 || out.length + 2 * (out.match(/[^\0-\x7f]/g)?.length ?? 0) < LONGEST;
  if (fits(whole)) return whole;
  const now = { text: [], added: [], checks: [], ticks: [], marks: [] };
  for (const p of partsOf(block)) {
    const kinds = { field: ["text"], list: ["added", "ticks"], check: ["checks"], grid: ["marks"] }[p.part] ?? [];
    const check = p.part === "check";
    const words = new Set(check ? [p.label] : (p.items ?? []).map((i) => afterId(p.part === "grid" ? pictureWords(i) : itemWords(i))));
    for (const kind of kinds) {
      const all = said(kept, kind, p.id);
      if (all !== null) now[kind].push([p.id, kind === "text" || kind === "added" ? all : Object.fromEntries(Object.entries(all).filter(([k]) => words.has(check ? k : afterId(k))))]);
    }
  }
  const short = text(Object.fromEntries(Object.entries(now).map(([k, v]) => [k, Object.fromEntries(v)])));
  if (!fits(short)) throw new Error("They are too long");
  return short;
}

// how many answers of the person were for words that the file has changed from one version to the next, where the block
// shows something else now
export function cleared(before, after, kept) {
  let count = 0;
  for (const p of partsOf(before)) {
    const now = named(after, p.id);
    if (!now || now.part !== p.part) continue;
    if (p.part === "check") count += Number(at(kept, "checks", p.id, p.label) !== null && isOn(now, kept) !== isOn(p, kept));
    if (p.part !== "list" && p.part !== "grid") continue;
    const list = p.part === "list";
    const shows = list ? (part, i) => ticked(part, kept, i) : (part, i) => stateOf(part, kept, i);
    const answered = (i) => (list ? !i.done && tickOf(p, kept, i) !== null : answerTo(kept, "marks", p, i, pictureWords) !== null);
    const words = (i) => (list ? i.text : i.name);
    const items = now.items ?? [];
    const old = new Set((p.items ?? []).map(words));
    const byId = new Map(items.map((i) => [i.id, i]));
    const byText = new Map();
    for (const i of items) byText.set(words(i), byText.has(words(i)) ? null : i);
    // an item without an id of its own is a new one when its words change
    const fresh = items.filter((i) => i.id === words(i) && !old.has(words(i)));
    for (const i of p.items ?? []) {
      if (!answered(i)) continue;
      const is = shows(p, i);
      const next = byText.get(words(i)) ?? byId.get(i.id);
      if (next) count += Number(!next.done && shows(now, next) !== is && (list || is === null || of(next) === of(i)));
      else if (i.id === words(i) && !byText.has(words(i))) {
        const at = fresh.findIndex((n) => !n.done && shows(now, n) !== is);
        if (at >= 0) count += fresh.splice(at, 1).length;
      }
    }
  }
  return count;
}

const ALL = "";
export const WAITING = "-";

export function filters(part, kept) {
  const all = part.items ?? [];
  const count = new Map();
  for (const i of all) {
    const state = stateOf(part, kept, i);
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
  return all.filter((i) => stateOf(part, kept, i) === (filter === WAITING ? null : filter));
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
