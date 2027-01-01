// what a person did in a block file, on top of what the file says. kept: { id: value }, as it is saved

export const each = (parts, out = []) => {
  for (const p of parts ?? []) {
    out.push(p);
    each(p.parts, out);
  }
  return out;
};

export const partsOf = (block) => [...each(block?.parts), ...each(block?.foot)];
export const named = (block, id) => partsOf(block).find((p) => p.id === id) ?? null;

// an item the person added goes once the file has one with its text
export function listItems(part, kept) {
  const own = part.items ?? [];
  const added = (kept[part.id]?.added ?? []).filter((text) => !own.some((i) => i.text === text || i.id === text));
  return [...own, ...added.map((text) => ({ id: text, text, added: true }))];
}

export function ticked(part, kept, item) {
  if (item.done) return false;
  const said = kept[part.id]?.ticks?.[item.id];
  return said ?? Boolean(item.ticked || item.added);
}

// a mark is for the picture that was looked at, so a new version of it waits again
export function stateOf(part, kept, item) {
  const said = kept[part.id]?.marks?.[item.id];
  return said && said.of === (item.picture?.src ?? null) ? said.as : item.state ?? null;
}

const ALL = "";
export const WAITING = "-";

export function filters(part, kept) {
  const all = part.items ?? [];
  const count = (state) => all.filter((i) => stateOf(part, kept, i) === state).length;
  return [
    { id: ALL, label: "All", count: all.length },
    { id: WAITING, label: "To review", count: count(null) },
    ...(part.states ?? []).map((s) => ({ id: s.id, label: s.label ?? s.id, count: count(s.id) })),
  ];
}

export function gridItems(part, kept, filter = ALL) {
  const all = part.items ?? [];
  return filter === ALL ? all : all.filter((i) => stateOf(part, kept, i) === (filter === WAITING ? null : filter));
}

export function mark(part, kept, item, as) {
  const old = kept[part.id] ?? {};
  const next = stateOf(part, kept, item) === as ? null : as;
  return { ...kept, [part.id]: { ...old, marks: { ...old.marks, [item.id]: { as: next, of: item.picture?.src ?? null } } } };
}

export function tick(part, kept, item) {
  if (item.done) return kept;
  const old = kept[part.id] ?? {};
  // one the person added goes when its tick is taken away
  if (item.added) return { ...kept, [part.id]: { ...old, added: old.added.filter((text) => text !== item.text) } };
  return { ...kept, [part.id]: { ...old, ticks: { ...old.ticks, [item.id]: !ticked(part, kept, item) } } };
}

export function add(part, kept, text) {
  const said = text.trim();
  if (!said || listItems(part, kept).some((i) => i.text === said)) return kept;
  const old = kept[part.id] ?? {};
  return { ...kept, [part.id]: { ...old, added: [...(old.added ?? []), said] } };
}

export const fieldText = (part, kept) => kept[part.id] ?? part.text ?? "";
export const isOn = (part, kept) => kept[part.id] ?? Boolean(part.on);

// what an agent or a script reads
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
const lines = (list) => list.map((text) => `- ${text}`).join("\n");

// the text a button sends, or null when all that it names is empty
export function textToSend(block, kept, template) {
  let asked = 0;
  let empty = 0;
  const text = template.replace(NAMED, (_all, id, state) => {
    const p = named(block, id);
    const said = !p ? "" : p.part === "list" ? lines(listItems(p, kept).filter((i) => ticked(p, kept, i)).map((i) => i.text))
      : p.part === "grid" ? lines(gridItems(p, kept, state ?? ALL).map((i) => (i.name === i.file ? i.name : `${i.name} (${i.file})`)))
        : p.part === "field" ? fieldText(p, kept).trim() : p.part === "check" ? (isOn(p, kept) ? "yes" : "no") : "";
    asked++;
    if (!said) empty++;
    return said || "(none)";
  });
  return asked && asked === empty ? null : text;
}

// {name} and the like in a text that is about the chosen picture or item
export function about(text, item, part, kept) {
  const state = item && part?.part === "grid" ? stateOf(part, kept, item) : null;
  const facts = { ...item, size: item?.picture?.size?.join(" x ") ?? "", state: part?.states?.find((s) => s.id === state)?.label ?? state ?? "To review" };
  return text.replace(NAMED, (all, name) => (name in facts || ["note", "file", "name", "text"].includes(name) ? String(facts[name] ?? "") : all)).replace(/ +$/gm, "");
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

// a line through the numbers, in percent of its box
export function sparkPoints(points) {
  const low = Math.min(...points);
  const span = Math.max(...points) - low || 1;
  return points.map((v, i) => [points.length < 2 ? 0 : (i / (points.length - 1)) * 100, 94 - ((v - low) / span) * 88]);
}

// which bars have room for their words: each shown one may be as wide as the bars up to the next
export const everyNth = (count, width, least) => Math.max(1, Math.ceil((least * count) / Math.max(1, width)));
