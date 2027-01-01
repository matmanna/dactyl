const SEP = /[\s:.\-_/\\()]/;

export const SCOPES = { ">": "command", "@": "place", "#": "setting", ":": "look" };

export function parseQuery(raw) {
  let text = String(raw ?? "").replace(/^\s+/, "");
  let scope = null;
  if (text && SCOPES[text[0]]) {
    scope = SCOPES[text[0]];
    text = text.slice(1);
  }
  return { scope, q: text.toLowerCase().trim().replace(/\s+/g, " ") };
}

function wordStarts(t) {
  const out = [];
  for (let i = 0; i < t.length; i++) {
    if (!SEP.test(t[i]) && (i === 0 || SEP.test(t[i - 1]))) out.push(i);
  }
  return out;
}

function wordAt(t, start) {
  let end = start;
  while (end < t.length && !SEP.test(t[end])) end++;
  return t.slice(start, end);
}

const range = (from, n) => Array.from({ length: n }, (_v, i) => from + i);
const penalty = (t) => Math.min(t.length, 60) * 0.5;

// distance from a to the closest prefix of b, with swaps of neighbours counted once
function prefixDistance(a, b) {
  const cols = Math.min(b.length, a.length + 2);
  let before = null;
  let prev = range(0, cols + 1);
  for (let i = 1; i <= a.length; i++) {
    const row = [i];
    for (let j = 1; j <= cols; j++) {
      let d = Math.min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      if (before && i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) d = Math.min(d, before[j - 2] + 1);
      row.push(d);
    }
    before = prev;
    prev = row;
  }
  return Math.min(...prev.slice(Math.max(0, a.length - 2)));
}

function typoWord(token, t, starts) {
  if (token.length < 4) return -1;
  const allowed = token.length >= 8 ? 2 : 1;
  for (const s of starts) {
    if (t[s] !== token[0]) continue;
    const w = wordAt(t, s);
    if (w.length + allowed < token.length) continue;
    if (prefixDistance(token, w) <= allowed) return s;
  }
  return -1;
}

function tokensInOrder(tokens, t, starts) {
  const hits = [];
  let from = 0;
  for (const tok of tokens) {
    let found = -1;
    for (let k = from; k < starts.length; k++) {
      if (t.startsWith(tok, starts[k])) { found = k; break; }
    }
    if (found < 0) return null;
    hits.push(...range(starts[found], tok.length));
    from = found + 1;
  }
  return hits;
}

function tokensAnyOrder(tokens, t, starts) {
  const used = new Set();
  const hits = [];
  for (const tok of tokens) {
    const s = starts.find((x) => !used.has(x) && t.startsWith(tok, x));
    if (s === undefined) return null;
    used.add(s);
    hits.push(...range(s, tok.length));
  }
  return hits.sort((a, b) => a - b);
}

function acronym(q, t, starts) {
  if (q.length < 2 || q.length > starts.length) return null;
  for (let k = 0; k + q.length <= starts.length; k++) {
    let ok = true;
    for (let i = 0; i < q.length; i++) {
      if (t[starts[k + i]] !== q[i]) { ok = false; break; }
    }
    if (ok) return { hits: range(k, q.length).map((i) => starts[i]), first: k };
  }
  return null;
}

function subsequence(q, t, startSet, preferStarts) {
  const hits = [];
  let at = 0;
  let sum = 0;
  for (const ch of q) {
    let i = -1;
    if (preferStarts) {
      for (let j = at; j < t.length; j++) {
        if (t[j] === ch && startSet.has(j)) { i = j; break; }
      }
    }
    if (i < 0) i = t.indexOf(ch, at);
    if (i < 0) return null;
    const run = hits.length > 0 && i === at;
    sum += (startSet.has(i) ? 12 : 0) + (run ? 8 : 0) - (hits.length ? Math.min(i - at, 8) : Math.min(i, 4));
    hits.push(i);
    at = i + 1;
  }
  return { hits, quality: sum / q.length };
}

const prepared = new Map();

function maskOf(s) {
  let m = 0;
  for (let i = 0; i < s.length; i++) {
    const c = s.charCodeAt(i);
    if (c !== 32) m |= 1 << (c & 31);
  }
  return m;
}

function prepare(text) {
  let p = prepared.get(text);
  if (p) return p;
  const t = text.toLowerCase();
  const starts = wordStarts(t);
  p = { t, starts, startSet: new Set(starts), mask: maskOf(t) };
  if (prepared.size >= 8000) prepared.clear();
  prepared.set(text, p);
  return p;
}

let asked = { q: null, mask: 0, typos: 0 };

// every way of matching needs each letter of the query, apart from the typos a word may have
function cannotMatch(q, mask) {
  if (asked.q !== q) {
    const typos = q.split(" ").reduce((n, tok) => n + (tok.length >= 8 ? 2 : tok.length >= 4 ? 1 : 0), 0);
    asked = { q, mask: maskOf(q), typos };
  }
  let missing = asked.mask & ~mask;
  for (let n = 0; missing; n++, missing &= missing - 1) {
    if (n >= asked.typos) return true;
  }
  return false;
}

// one query against one text: { score, hits } or null
export function scoreText(q, text, opts = {}) {
  if (!q) return { score: 0, hits: [] };
  const { t, starts, startSet, mask } = prepare(text);
  if (cannotMatch(q, mask)) return null;
  const all = range(0, q.length);
  if (t === q) return { score: 1000, hits: all };
  if (t.startsWith(q)) return { score: 900 - penalty(t), hits: all };
  const at = starts.findIndex((s) => t.startsWith(q, s));
  if (at >= 0) return { score: 800 - at * 2 - penalty(t), hits: range(starts[at], q.length) };
  const tokens = q.split(" ");
  if (tokens.length > 1) {
    const ordered = tokensInOrder(tokens, t, starts);
    if (ordered) return { score: 780 - penalty(t), hits: ordered };
    const any = tokensAnyOrder(tokens, t, starts);
    if (any) return { score: 760 - penalty(t), hits: any };
  }
  const tight = q.replace(/ /g, "");
  const initials = opts.wordsOnly ? null : acronym(tight, t, starts);
  if (initials) {
    let shared = 0;
    while (shared < tight.length && t[shared] === tight[shared]) shared++;
    return { score: 700 + shared * 3 - initials.first * 2 - penalty(t), hits: initials.hits };
  }
  const inside = t.indexOf(q);
  if (inside >= 0 && (!opts.wordsOnly || q.length >= 3)) return { score: 600 - penalty(t), hits: range(inside, q.length) };
  if (!opts.wordsOnly && tight.length >= 2) {
    const a = subsequence(tight, t, startSet, false);
    const b = a && subsequence(tight, t, startSet, true);
    const best = a && b && b.quality > a.quality ? b : a;
    if (best && best.quality >= -3) return { score: 400 + best.quality * 8 - penalty(t), hits: best.hits };
  }
  if (tokens.every((tok) => starts.some((s) => t.startsWith(tok, s)) || typoWord(tok, t, starts) >= 0)) {
    const hits = [];
    for (const tok of tokens) {
      const exact = starts.find((s) => t.startsWith(tok, s));
      if (exact !== undefined) hits.push(...range(exact, tok.length));
    }
    return { score: 250 - penalty(t), hits: [...new Set(hits)].sort((x, y) => x - y) };
  }
  return null;
}

const masks = new WeakMap();

function entryMask(entry) {
  let m = masks.get(entry);
  if (m === undefined) {
    m = [entry.title, ...(entry.aliases ?? []), ...(entry.leads ?? []), entry.where ?? ""].reduce((all, text) => all | prepare(text).mask, 0);
    masks.set(entry, m);
  }
  return m;
}

// what an entry scores for a word it leads: above a title that starts with the word, below one that is the word
const LEAD = 905;

// an entry is { title, aliases?: string[], where?: string, boost?: number, leads?: string[] }
export function scoreEntry(q, entry) {
  if (!q) return { score: 0, hits: [] };
  if (cannotMatch(q, entryMask(entry))) return null;
  let best = scoreText(q, entry.title);
  for (const alias of entry.aliases ?? []) {
    const s = scoreText(q, alias, { wordsOnly: true });
    const capped = s && Math.min(s.score, 900) - 150;
    if (s && (!best || capped > best.score)) best = { score: capped, hits: [] };
  }
  if (entry.where) {
    const s = scoreText(q, entry.where, { wordsOnly: true });
    const place = s && Math.min(s.score, 900) - 250;
    if (s && (!best || place > best.score)) best = { score: place, hits: [] };
  }
  if (q.length >= 3 && !(best?.score >= LEAD) && entry.leads?.some((w) => w.startsWith(q))) return { score: LEAD, hits: best?.hits ?? [], lead: true };
  if (best) return best;
  const tokens = q.split(" ");
  if (tokens.length < 2) return null;
  const fields = [entry.title, ...(entry.aliases ?? []), entry.where ?? ""];
  const hits = [];
  let worst = Infinity;
  for (const tok of tokens) {
    const inTitle = scoreText(tok, entry.title, { wordsOnly: true });
    let top = inTitle?.score ?? -Infinity;
    for (let i = 1; i < fields.length; i++) {
      const s = scoreText(tok, fields[i], { wordsOnly: true });
      if (s && Math.min(s.score, 900) - 150 > top) top = Math.min(s.score, 900) - 150;
    }
    if (top === -Infinity) return null;
    if (inTitle) hits.push(...inTitle.hits);
    worst = Math.min(worst, top);
  }
  return { score: Math.min(worst, 600) - 150, hits: [...new Set(hits)].sort((a, b) => a - b) };
}

// entries keep their order on equal scores; recent is a list of ids, newest first
export function rank(raw, entries, recent = []) {
  const { scope, q } = parseQuery(raw);
  const pool = scope ? entries.filter((e) => (e.scopes ?? [e.scope]).includes(scope)) : entries;
  if (!q) return pool.map((e) => ({ e, score: 0, hits: [] }));
  const out = [];
  pool.forEach((e, i) => {
    const s = scoreEntry(q, e);
    if (!s) return;
    const r = recent.indexOf(e.id);
    out.push({ e, hits: s.hits, score: s.score + (s.lead ? Math.max(0, e.boost ?? 0) : e.boost ?? 0) + (r >= 0 ? Math.max(0, 30 - r * 3) : 0), i });
  });
  return out.sort((a, b) => b.score - a.score || a.i - b.i);
}
