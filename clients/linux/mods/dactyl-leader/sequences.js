const MODS = ["ctrl", "alt", "shift", "super"];
const ALIAS = { esc: "escape", return: "enter", spc: "space", cmd: "super", control: "ctrl", option: "alt", meta: "alt", win: "super" };
const SHIFTED = { 1: "!", 2: "@", 3: "#", 4: "$", 5: "%", 6: "^", 7: "&", 8: "*", 9: "(", 0: ")", "-": "_", "=": "+", "[": "{", "]": "}", ";": ":", "'": '"', ",": "<", ".": ">", "/": "?", "`": "~", "\\": "|" };

// one chord in rex or keys.json spelling ("ctrl+b", "ctrl-b", "shift+c", "space") as the token a key press produces
export function normalizeChord(text) {
  const raw = String(text ?? "").trim();
  if (!raw) return null;
  if ([...raw].length === 1) return raw;
  const parts = raw.split(/[+-](?=.)/).map((p) => p.toLowerCase()).map((p) => ALIAS[p] ?? p);
  const key = parts.pop();
  const mods = new Set(parts);
  if (!key || parts.some((m) => !MODS.includes(m))) return null;
  const only = (m) => mods.size === 1 && mods.has(m);
  if (!mods.size) return key === "space" ? " " : key;
  if (only("shift") && [...key].length === 1) return /[a-z]/.test(key) ? key.toUpperCase() : SHIFTED[key] ?? null;
  return [...MODS.filter((m) => mods.has(m)), key === "space" ? "space" : key].join("-");
}

export function eventToken(e) {
  const m = e.modifiers ?? {};
  const key = String(e.key ?? "");
  if (!m.control && !m.alt && !m.platform) {
    const ch = e.key_char;
    if (typeof ch === "string" && [...ch].length === 1 && ch >= " " && ch !== "\x7f") return ch;
    if (key === "space") return " ";
    if ([...key].length === 1) return m.shift ? (/[a-z]/.test(key) ? key.toUpperCase() : SHIFTED[key] ?? key) : key;
  }
  return [m.control && "ctrl", m.alt && "alt", m.shift && "shift", m.platform && "super", key].filter(Boolean).join("-");
}

export const show = (token) => (token === " " ? "space" : token.replace(/-/g, "+"));

function walk(tree, tokens) {
  let node = tree;
  for (const t of tokens) {
    node.next ??= new Map();
    if (!node.next.has(t)) node.next.set(t, {});
    node = node.next.get(t);
  }
  return node;
}

// file: { sequences: { "ctrl+b>c": action }, modes: { name: { "h": action } } }; an action is a keys.json action, or "mode:<name>"
export function parse(file) {
  const errors = [];
  const tree = {};
  const modes = new Map();
  for (const [seq, action] of Object.entries(file?.sequences ?? {})) {
    const tokens = seq.split(">").map(normalizeChord);
    if (!tokens.length || tokens.some((t) => !t)) { errors.push(`bad sequence: ${seq}`); continue; }
    const node = walk(tree, tokens);
    if (node.next?.size) { errors.push(`${seq} is the start of a longer sequence`); continue; }
    node.action = action;
  }
  (function conflicts(node, path) {
    for (const [t, child] of node.next ?? []) {
      if (child.action && child.next?.size) errors.push(`${[...path, t].map(show).join(">")} is also the start of a longer sequence`);
      conflicts(child, [...path, t]);
    }
  })(tree, []);
  for (const [name, binds] of Object.entries(file?.modes ?? {})) {
    const map = new Map();
    for (const [chord, action] of Object.entries(binds)) {
      const t = normalizeChord(chord);
      if (!t) errors.push(`bad key in mode ${name}: ${chord}`);
      else map.set(t, action);
    }
    modes.set(name, map);
  }
  const used = (a) => (typeof a === "string" && a.startsWith("mode:") ? a.slice(5) : null);
  const all = [];
  (function collect(node) { for (const c of node.next?.values() ?? []) { if (c.action) all.push(c.action); collect(c); } })(tree);
  for (const m of modes.values()) all.push(...m.values());
  for (const a of all) if (used(a) && !modes.has(used(a))) errors.push(`no mode named ${used(a)}`);
  return { tree, modes, errors };
}

// the keys init.lua binds in its modes, as modes of the panel
export function pluginModes({ bindings, modes }) {
  const out = new Map();
  for (const b of bindings) {
    if (!b.mode) continue;
    const token = normalizeChord(b.keys);
    if (!out.has(b.mode)) out.set(b.mode, new Map());
    const { args, action } = b;
    const change = action === "client.mode.enter" ? `mode:${args?.name}` : action?.startsWith("client.mode.exit") ? "exit" : null;
    if (token) out.get(b.mode).set(token, change ?? { command: b.command });
  }
  for (const m of modes) {
    if (!out.has(m.name)) out.set(m.name, new Map());
    out.get(m.name).exclusive = m.exclusive;
  }
  for (const map of out.values()) map.passes = !map.exclusive;
  return out;
}

// a token as keys.json spells the press
export const tokenKeys = (token) => (token === " " ? "space" : /^[A-Z]$/.test(token) ? `shift-${token.toLowerCase()}` : token);

export class Leader {
  constructor(parsed, prefix = null, start = {}) {
    this.tree = parsed.tree;
    this.modes = parsed.modes;
    this.path = [];
    this.node = parsed.tree;
    this.mode = start.mode && this.modes.has(start.mode) ? start.mode : null;
    this.once = Boolean(start.once);
    if (prefix) this.feed(prefix);
  }

  options() {
    if (this.mode) return [...(this.modes.get(this.mode)?.keys() ?? [])].map(show);
    return [...(this.node.next?.keys() ?? [])].map(show);
  }

  label() {
    return this.mode ? `mode ${this.mode}` : this.path.map(show).join(" ");
  }

  // { done, run?, pass? }: run is an action to execute, pass a press for the terminal; done ends the overlay
  feed(token) {
    if (this.mode) {
      if (token === "escape") return { done: true };
      const mode = this.modes.get(this.mode);
      const action = mode?.get(token);
      if (!action) return mode?.passes ? { done: false, pass: tokenKeys(token) } : { done: false };
      const r = this.take(action);
      return this.once && r.run ? { ...r, done: true } : r;
    }
    if (token === "escape") return { done: true };
    const child = this.node.next?.get(token);
    if (!child) return { done: true };
    this.path.push(token);
    this.node = child;
    return child.action ? this.take(child.action) : { done: false };
  }

  take(action) {
    if (action === "exit") return { done: true };
    if (typeof action === "string" && action.startsWith("mode:")) {
      this.mode = action.slice(5);
      this.node = this.tree;
      this.path = [];
      return { done: false };
    }
    return { done: !this.mode, run: action };
  }
}

// "name", "name:value" (value fills the command's first argument), or { command, args }
export function toRun(action, commandList) {
  if (action && typeof action === "object") return action.command ? [action.command, action.args ?? {}] : null;
  if (typeof action !== "string" || !action) return null;
  const i = action.indexOf(":");
  if (i < 0) return [action, {}];
  const name = action.slice(0, i);
  const first = commandList?.find((c) => c.name === name)?.args?.[0]?.name;
  const value = action.slice(i + 1);
  return first ? [name, { [first]: /^-?\d+$/.test(value) ? Number(value) : value }] : [name, {}];
}
