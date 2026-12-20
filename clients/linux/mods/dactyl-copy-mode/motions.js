const SHIFTED = { 1: "!", 2: "@", 3: "#", 4: "$", 5: "%", 6: "^", 7: "&", 8: "*", 9: "(", 0: ")", "[": "{", "]": "}", "/": "?", ";": ":", ",": "<", ".": ">", "-": "_", "=": "+", "'": '"', "`": "~", "\\": "|" };
const OPEN = { "(": ")", "[": "]", "{": "}" };
const CLOSE = { ")": "(", "]": "[", "}": "{" };
const CHUNK = 64;
const MAX_COUNT = 9999;

export function keyToken(e) {
  const m = e.modifiers ?? {};
  const key = String(e.key ?? "");
  if (!m.control && !m.alt && !m.platform) {
    const ch = e.key_char;
    if (typeof ch === "string" && [...ch].length === 1 && ch >= " " && ch !== "\x7f") return ch;
    if (key === "space") return " ";
    if ([...key].length === 1) return m.shift ? (SHIFTED[key] ?? key.toUpperCase()) : key;
  }
  return [m.control && "ctrl", m.alt && "alt", m.shift && "shift", key].filter(Boolean).join("-");
}

// read(from, count) is herdr's terminalRows for one terminal
export class Grid {
  constructor(read) {
    this.read = read;
    this.cache = new Map();
    this.total = read(0, 1)?.total ?? 0;
  }

  row(n) {
    if (n < 0 || n >= this.total) return null;
    if (!this.cache.has(n)) {
      const from = Math.max(0, Math.min(n - (n % CHUNK), this.total - 1));
      const got = this.read(from, CHUNK)?.rows ?? [];
      got.forEach((r, i) => this.cache.set(from + i, parse(r)));
      if (!this.cache.has(n)) this.cache.set(n, parse({ cells: [], wrapped: false }));
    }
    return this.cache.get(n);
  }

  end(n) { return this.row(n)?.end ?? -1; }
  wrapped(n) { return Boolean(this.row(n)?.wrapped); }
  at(p) { return this.row(p.row)?.cols[p.col] ?? ""; }

  cls(p, big) {
    const ch = this.at(p);
    if (!ch || ch === " ") return 0;
    return big || /[\p{L}\p{N}_]/u.test(ch) ? 1 : 2;
  }

  next(p) {
    if (p.col < this.end(p.row)) return { pos: { row: p.row, col: p.col + 1 }, broke: false };
    if (p.row + 1 >= this.total) return null;
    return { pos: { row: p.row + 1, col: 0 }, broke: !this.wrapped(p.row) };
  }

  prev(p) {
    const col = Math.min(p.col, Math.max(this.end(p.row), 0));
    if (col > 0) return { pos: { row: p.row, col: col - 1 }, broke: false };
    if (p.row < 1) return null;
    return { pos: { row: p.row - 1, col: Math.max(this.end(p.row - 1), 0) }, broke: !this.wrapped(p.row - 1) };
  }
}

function parse(r) {
  const cols = [];
  const colOf = [];
  let text = "";
  for (const c of r.cells ?? []) {
    const ch = c.text || " ";
    for (let i = 0; i < ch.length; i++) colOf.push(cols.length);
    text += ch;
    cols.push(ch);
    if (c.wide) cols.push(ch);
  }
  let end = cols.length - 1;
  while (end >= 0 && cols[end] === " ") end--;
  return { cols, end, wrapped: Boolean(r.wrapped), text, colOf };
}

function wordForward(g, p, big) {
  const c = g.cls(p, big);
  let q = p;
  if (c !== 0) {
    for (;;) {
      const n = g.next(q);
      if (!n) return q;
      q = n.pos;
      if (n.broke || g.cls(q, big) !== c) break;
    }
  }
  while (g.cls(q, big) === 0) {
    const n = g.next(q);
    if (!n) return q;
    q = n.pos;
  }
  return q;
}

function wordEdge(g, p, big, step) {
  let n = step(p);
  if (!n) return p;
  let q = n.pos;
  while (g.cls(q, big) === 0) {
    n = step(q);
    if (!n) return q;
    q = n.pos;
  }
  const c = g.cls(q, big);
  for (;;) {
    n = step(q);
    if (!n || n.broke || g.cls(n.pos, big) !== c) return q;
    q = n.pos;
  }
}

function paragraph(g, p, by) {
  let row = p.row + by;
  while (row > 0 && row < g.total - 1 && g.end(row) >= 0) row += by;
  return { row: Math.max(0, Math.min(row, g.total - 1)), col: 0 };
}

function bracket(g, p) {
  let at = p;
  while (!OPEN[g.at(at)] && !CLOSE[g.at(at)]) {
    if (at.col >= g.end(at.row)) return p;
    at = { row: at.row, col: at.col + 1 };
  }
  const ch = g.at(at);
  const forward = Boolean(OPEN[ch]);
  const other = forward ? OPEN[ch] : CLOSE[ch];
  let depth = 0;
  let q = at;
  for (let i = 0; i < 20000; i++) {
    const here = g.at(q);
    if (here === ch) depth++;
    else if (here === other && --depth === 0) return q;
    const n = forward ? g.next(q) : g.prev(q);
    if (!n) break;
    q = n.pos;
  }
  return p;
}

export function move(g, p, to, view) {
  const lastRow = Math.max(0, g.total - 1);
  const rowTo = (row) => ({ row: Math.max(0, Math.min(row, lastRow)), col: p.col });
  const len = Math.max(1, view?.len ?? 1);
  const top = view?.top ?? 0;
  switch (to) {
    case "left": return { row: p.row, col: Math.max(0, Math.min(p.col, Math.max(g.end(p.row), 0)) - 1) };
    case "right": return { row: p.row, col: Math.min(p.col + 1, Math.max(g.end(p.row), 0)) };
    case "up": return rowTo(p.row - 1);
    case "down": return rowTo(p.row + 1);
    case "word_forward": return wordForward(g, p, false);
    case "big_word_forward": return wordForward(g, p, true);
    case "word_backward": return wordEdge(g, p, false, (q) => g.prev(q));
    case "big_word_backward": return wordEdge(g, p, true, (q) => g.prev(q));
    case "word_end": return wordEdge(g, p, false, (q) => g.next(q));
    case "big_word_end": return wordEdge(g, p, true, (q) => g.next(q));
    case "line_start": return { row: p.row, col: 0 };
    case "line_first_non_blank": {
      const cols = g.row(p.row)?.cols ?? [];
      const at = cols.findIndex((c) => c !== " ");
      return { row: p.row, col: Math.max(at, 0) };
    }
    case "line_end": return { row: p.row, col: Math.max(g.end(p.row), 0) };
    case "screen_top": return rowTo(top);
    case "screen_middle": return rowTo(top + Math.floor((len - 1) / 2));
    case "screen_bottom": return rowTo(top + len - 1);
    case "half_page_up": return rowTo(p.row - Math.max(1, Math.floor(len / 2)));
    case "half_page_down": return rowTo(p.row + Math.max(1, Math.floor(len / 2)));
    case "page_up": return rowTo(p.row - len);
    case "page_down": return rowTo(p.row + len);
    case "history_top": return { row: 0, col: 0 };
    case "history_bottom": return { row: lastRow, col: 0 };
    case "paragraph_backward": return paragraph(g, p, -1);
    case "paragraph_forward": return paragraph(g, p, 1);
    case "matching_bracket": return bracket(g, p);
    default: return p;
  }
}

export function findChar(g, p, ch, forward, till) {
  const cols = g.row(p.row)?.cols ?? [];
  const by = forward ? 1 : -1;
  for (let col = p.col + by * (till ? 2 : 1); col >= 0 && col < cols.length; col += by) {
    if (cols[col] === ch) return { row: p.row, col: till ? col - by : col };
  }
  return null;
}

export function search(g, p, query, forward) {
  if (!query) return null;
  const fold = query === query.toLowerCase();
  const text = (n) => {
    const r = g.row(n);
    return r ? { r, s: fold ? r.text.toLowerCase() : r.text } : null;
  };
  const by = forward ? 1 : -1;
  for (let row = p.row; row >= 0 && row < g.total; row += by) {
    const line = text(row);
    if (!line) continue;
    const { colOf } = line.r;
    let i;
    if (row !== p.row) i = forward ? line.s.indexOf(query) : line.s.lastIndexOf(query);
    else {
      const from = forward ? colOf.findIndex((c) => c > p.col) : colOf.findLastIndex((c) => c < p.col);
      i = from < 0 ? -1 : forward ? line.s.indexOf(query, from) : line.s.lastIndexOf(query, from);
    }
    if (i >= 0) return { row, col: colOf[i] };
  }
  return null;
}

const MOTIONS = {
  h: "left", left: "left", l: "right", right: "right", k: "up", up: "up", j: "down", down: "down",
  w: "word_forward", b: "word_backward", e: "word_end", W: "big_word_forward", B: "big_word_backward", E: "big_word_end",
  0: "line_start", home: "line_start", "^": "line_first_non_blank", $: "line_end", end: "line_end",
  H: "screen_top", M: "screen_middle", L: "screen_bottom",
  "ctrl-u": "half_page_up", "ctrl-d": "half_page_down", "ctrl-b": "page_up", pageup: "page_up", "ctrl-f": "page_down", pagedown: "page_down",
  g: "history_top", G: "history_bottom", "{": "paragraph_backward", "}": "paragraph_forward", "%": "matching_bracket",
};
const EXTEND = {
  "shift-left": "left", "shift-right": "right", "shift-up": "up", "shift-down": "down",
  "alt-shift-left": "word_backward", "alt-shift-right": "word_forward",
  "shift-home": "line_start", "shift-end": "line_end", "shift-pageup": "page_up", "shift-pagedown": "page_down",
};
const MODIFIERS = new Set(["shift", "control", "ctrl", "alt", "super", "cmd", "platform", "function", "fn", "capslock"]);
const SCROLL = { "ctrl-y": -1, "ctrl-e": 1 };

// term: { grid(), view(), select(at, to, mode), copy(), scroll(lines) }
export class CopyMode {
  constructor(term) {
    this.term = term;
    this.cur = { row: 0, col: 0 };
    this.anchor = null;
    this.mode = "cell";
    this.count = "";
    this.pending = null;
    this.typing = null;
    this.lastSearch = null;
    this.lastFind = null;
    this.done = null;
  }

  start(cursor) {
    const g = this.term.grid();
    this.cur = cursor ?? { row: Math.max(0, g.total - 1), col: 0 };
    this.show();
  }

  show() {
    this.term.select(this.anchor ?? this.cur, this.cur, this.anchor ? this.mode : "cell");
  }

  take() {
    const n = this.count ? Math.min(parseInt(this.count, 10), MAX_COUNT) : 1;
    this.count = "";
    return n;
  }

  go(to, n) {
    const g = this.term.grid();
    const view = this.term.view();
    for (let i = 0; i < n; i++) {
      const next = move(g, this.cur, to, view);
      if (next.row === this.cur.row && next.col === this.cur.col) break;
      this.cur = next;
    }
  }

  find(spec, n) {
    const g = this.term.grid();
    for (let i = 0; i < n; i++) {
      const hit = findChar(g, this.cur, spec.ch, spec.forward, spec.till);
      if (!hit) break;
      this.cur = hit;
    }
  }

  seek(forward, n) {
    if (!this.lastSearch) return;
    const g = this.term.grid();
    for (let i = 0; i < n; i++) {
      const hit = search(g, this.cur, this.lastSearch.query, forward);
      if (!hit) break;
      this.cur = hit;
    }
  }

  select(mode) {
    if (this.anchor && this.mode === mode) this.anchor = null;
    else {
      this.anchor = this.anchor ?? { ...this.cur };
      this.mode = mode;
    }
  }

  key(token) {
    if (this.done || MODIFIERS.has(token.split("-").pop())) return;
    if (this.typing) {
      if (token === "escape") this.typing = null;
      else if (token === "backspace") this.typing.text = [...this.typing.text].slice(0, -1).join("");
      else if (token === "enter") {
        const { forward, text } = this.typing;
        this.typing = null;
        if (text) this.lastSearch = { query: text, forward };
        this.seek(forward, this.take());
        this.show();
      } else if ([...token].length === 1) this.typing.text += token;
      return;
    }
    if (this.pending) {
      const spec = this.pending;
      this.pending = null;
      if ([...token].length !== 1) return;
      this.lastFind = { ...spec, ch: token };
      this.find(this.lastFind, this.take());
      this.show();
      return;
    }
    if (/^[1-9]$/.test(token) || (token === "0" && this.count)) {
      this.count += token;
      return;
    }
    if (token === "escape" || token === "q") {
      this.done = "exit";
      return;
    }
    if (MOTIONS[token]) this.go(MOTIONS[token], this.take());
    else if (EXTEND[token]) {
      if (!this.anchor) this.select("cell");
      this.go(EXTEND[token], this.take());
    } else if (SCROLL[token]) {
      this.term.scroll(SCROLL[token] * this.take());
      return;
    } else if (token === "v") this.select("cell");
    else if (token === "V") this.select("line");
    else if (token === "o") {
      if (this.anchor) [this.anchor, this.cur] = [this.cur, this.anchor];
    } else if (token === "y" || token === "enter") {
      if (this.anchor) {
        this.show();
        this.term.copy();
        this.done = "yank";
      } else this.done = "exit";
      return;
    } else if (token === "D") {
      this.anchor = { ...this.cur };
      this.mode = "cell";
      this.go("line_end", 1);
      this.show();
      this.term.copy();
      this.done = "yank";
      return;
    } else if (token === "/" || token === "?") {
      this.typing = { forward: token === "/", text: "" };
      return;
    } else if (token === "n" || token === "N") {
      if (this.lastSearch) this.seek(token === "n" ? this.lastSearch.forward : !this.lastSearch.forward, this.take());
    } else if ("fFtT".includes(token) && token.length === 1) {
      this.pending = { forward: token === "f" || token === "t", till: token === "t" || token === "T" };
      return;
    } else if (token === ";" || token === ",") {
      if (this.lastFind) this.find({ ...this.lastFind, forward: token === ";" ? this.lastFind.forward : !this.lastFind.forward }, this.take());
    } else return;
    this.show();
  }

  label() {
    if (this.typing) return `${this.typing.forward ? "/" : "?"}${this.typing.text}`;
    const parts = [];
    if (this.anchor) parts.push(this.mode === "line" ? "line selection" : "selection");
    if (this.count) parts.push(this.count);
    return parts.join("  ");
  }
}
