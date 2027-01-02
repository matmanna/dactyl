// shared by every dactyl mod: install.sh copies this file and the generated data modules into each mod folder
import { div, image, svg } from "gpui-kit";
import { appHome, readTextFile, checking, theme, shared, settings } from "herdr";
import { TILES } from "./dactyl-icon-data.js";
import { SIMPLE, HAND_TILES } from "./dactyl-simple-icons.js";
import { blockTitle, folderName, pluginTitle, pageState, STARTING } from "./dactyl-bar.js";
import { placeOfTab } from "./dactyl-tabplace.js";
import { repeat } from "./dactyl-repeat.js";
import { drawnTerminals } from "./dactyl-once.js";
import { WELCOME } from "./dactyl-welcome.js";

const BASE = "dactyl/icons";
const HOLD_MS = 1000;
const FALLBACK_TILE = "#3A3F4B";
const LETTER_TILES = ["#2F6FD6", "#D9643A", "#2EAD5B", "#8E5BD8", "#C2185B", "#0F8B8D", "#B7791F", "#5C6BC0"];
const ATTENTION = "#2F6FD6";
// lighter top edge on stack slivers so dark ones stay visible on a dark row
export const SLIVER_EDGE = "#FFFFFF24";

export function lightTheme() {
  const hex = theme()?.chrome ?? "#000000";
  const v = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  return (v[0] * 299 + v[1] * 587 + v[2] * 114) / 1000 > 140;
}

// herdr program key (or a key added by dactyl's programs.json) -> dactyl tile name
export const KEY_TO_TILE = {
  claude: "claude-code", codex: "codex", opencode: "opencode", pi: "pi", crush: "crush",
  gemini: "gemini", cursor: "cursor", agent: "cursor", "cursor-agent": "cursor", amp: "amp",
  copilot: "copilot", goose: "goose", kiro: "kiro", grok: "grok", ollama: "ollama",
  droid: "droid", devin: "devin", junie: "junie", bob: "bob", omp: "omp",
  [WELCOME]: "dactyl",

  shell: "shell", nvim: "neovim", vim: "vim", vi: "vim", hx: "helix", emacs: "emacs",
  emacsclient: "emacs", micro: "micro", kak: "kakoune", htop: "htop", btop: "btop", k9s: "k9s",
  yazi: "yazi", ranger: "folder", lf: "folder", nnn: "folder", bat: "bat", less: "file",
  more: "file", delta: "delta", rclone: "rclone", tmux: "tmux",

  python: "python", node: "node", tsc: "typescript", bun: "bun", ruby: "ruby", go: "go",
  cargo: "rust", rustc: "rust", swift: "swift", zig: "zig", php: "php", iex: "elixir",
  dart: "dart", julia: "julia", clang: "clang", deno: "deno", java: "java", kotlin: "kotlin",

  git: "git", lazygit: "git", gh: "github", glab: "gitlab", jj: "jj", pnpm: "pnpm", uv: "uv",
  pixi: "pixi", brew: "homebrew", nix: "nix", mise: "mise", turbo: "turborepo", bazel: "bazel",
  gradle: "gradle", task: "task", moon: "moon",

  vite: "vite", vitest: "tests", jest: "tests", pytest: "tests", expo: "expo", next: "nextjs",
  flutter: "flutter", jupyter: "jupyter", stripe: "stripe", shopify: "shopify",

  psql: "postgres", "redis-cli": "redis", sqlite3: "sqlite", duckdb: "duckdb",
  snowsql: "snowflake", mysql: "database", mongosh: "database", jq: "json", glow: "markdown",

  docker: "docker", podman: "podman", orb: "orbstack", kubectl: "kubernetes", helm: "kubernetes",
  tilt: "tilt", terraform: "terraform", tofu: "terraform", packer: "packer", vagrant: "vagrant",
  vault: "vault", consul: "consul", nomad: "nomad", waypoint: "waypoint", vercel: "vercel",
  wrangler: "cloudflare", railway: "railway", render: "render", heroku: "heroku", modal: "modal",
  tailscale: "tailscale", caddy: "caddy", az: "azure", gcloud: "google-cloud",
};
// vercel's fx; unconfirmed command name, and `fx` is also a json viewer
KEY_TO_TILE.fx = "fx";

const SLUG_BG = {};
for (const [slug, bg] of Object.values(SIMPLE)) SLUG_BG[slug] = bg;
for (const [slug, bg] of Object.values(HAND_TILES)) SLUG_BG[slug] = bg;

// the raw "programs" object of the app home's programs.json; only "icon" and dactyl's "simpleicon" are read
let USER = {};

export async function loadUserPrograms() {
  try {
    const text = await readTextFile(`${appHome()}/programs.json`);
    const next = (text ? JSON.parse(text).programs : null) ?? {};
    const changed = JSON.stringify(next) !== JSON.stringify(USER);
    USER = next;
    return changed;
  } catch (_e) {
    return false;
  }
}

// call from init: reads programs.json now and every 15 s, re-rendering when it changes
export function watchUserPrograms(cx) {
  if (checking()) return;
  repeat(cx, 15000, async (cx) => { if (await loadUserPrograms()) cx.notify(); });
}

// first word of the process name: bundler and some runners set the title to "jekyll serve --port 4001"
export function commandOf(program) {
  return String(program?.name ?? "").trim().split(/\s+/)[0].split("/").pop();
}

let SEEN = { at: 0, map: new Map() };
function terminalOf(address) {
  const now = Date.now();
  // a terminal made a moment ago may not be in the copy
  if (now - SEEN.at > 100 || !SEEN.map.has(address)) SEEN = { at: now, map: new Map(drawnTerminals().map((t) => [t.address, t])) };
  return SEEN.map.get(address) ?? null;
}

export { STARTING };
const BLOCK = { key: "dactyl-block", icon: `${BASE}/marks/lua-block.svg`, tint: true, tile: "#5B616E", color: "#FFFFFF" };

const WEB = { key: "dactyl-browser", icon: `${BASE}/marks/web-page.svg`, tint: true, tile: "#0F8B8D", color: "#FFFFFF" };

const PAGE = { key: WELCOME, name: "Welcome", icon: "mods/dactyl-welcome/mark.svg", tint: true, tile: "#6C93FF", color: "#FFFFFF" };

// for a moment the window draws a new pane as a shell, before it knows the terminal
function startingTitle(pane) {
  const s = shared(STARTING);
  return pane.program?.shell && s && Date.now() - s.at < 2000 && !s.before.includes(pane.terminal) ? s.title : null;
}

// a plugin block's pane runs the plugin's own program, so the pane is read as a block
export function asBlock(pane) {
  if (pane?.mod === WELCOME) return { ...pane, name: pane.name || "Welcome", program: PAGE };
  if (!pane?.terminal) return pane;
  const terminal = terminalOf(pane.terminal);
  const page = pageState(terminal);
  // a page program names its terminal after the page
  if (page) return { ...pane, page, labels: {}, program: { ...WEB, name: pane.title && pane.title !== pane.terminal ? pane.title : "Browser" } };
  const title = terminal ? pluginTitle(terminal) : startingTitle(pane);
  if (!title || pane.program?.key === "dactyl-block") return pane;
  return { ...pane, labels: { ...terminal?.labels, "dactyl.block": title }, program: { ...BLOCK, name: title } };
}

// a pane's program, plus the foreground process name core reports, used when herdr could not name it
export function paneProgram(pane) {
  const program = asBlock(pane)?.program ?? null;
  if (!program || program.key !== "program" || !pane.terminal) return program;
  const fg = terminalOf(pane.terminal)?.foreground?.name;
  return fg ? { ...program, fg } : program;
}

function byCommand(cmd) {
  const pin = USER[cmd];
  if (pin && typeof pin.simpleicon === "string" && SLUG_BG[pin.simpleicon]) return { kind: "si", name: pin.simpleicon, bg: SLUG_BG[pin.simpleicon] };
  const t = KEY_TO_TILE[cmd];
  if (t && TILES[t]) return { kind: "tile", name: t, bg: TILES[t][0] };
  if (t && HAND_TILES[t]) return { kind: "si", name: HAND_TILES[t][0], bg: HAND_TILES[t][1] };
  if (!(pin && pin.simpleicon === false) && SIMPLE[cmd]) return { kind: "si", name: SIMPLE[cmd][0], bg: SIMPLE[cmd][1] };
  return null;
}

// precedence: user programs.json, dactyl tile, herdr icon on a tile, simple icons, letter
export function resolve(program) {
  if (!program || program.shell || program.key === "shell") return { kind: "tile", name: "shell", bg: TILES.shell[0] };
  const key = program.key;
  const own = USER[key];
  if (own && typeof own.simpleicon === "string" && SLUG_BG[own.simpleicon]) return { kind: "si", name: own.simpleicon, bg: SLUG_BG[own.simpleicon] };
  if (own && own.icon && !String(own.icon).startsWith("dactyl/")) return { kind: "herdr", bg: program.tile ?? FALLBACK_TILE };
  const t = KEY_TO_TILE[key];
  if (t && TILES[t]) return { kind: "tile", name: t, bg: TILES[t][0] };
  if (t && HAND_TILES[t]) return { kind: "si", name: HAND_TILES[t][0], bg: HAND_TILES[t][1] };
  if (key !== "program") return { kind: "herdr", bg: program.tile ?? FALLBACK_TILE };
  const cmd = commandOf(program);
  const hit = byCommand(cmd) ?? (program.fg ? byCommand(program.fg) : null);
  return hit ?? { kind: "letter", bg: letterColor(cmd) };
}

// one entry per distinct icon, so lazygit and git share a slot
export function identity(program) {
  const r = resolve(program);
  if (r.kind === "tile" || r.kind === "si") return `${r.kind}:${r.name}`;
  if (r.kind === "letter") return `program:${commandOf(program)}`;
  return `key:${program.key}`;
}

export function tileColor(program) {
  return resolve(program).bg;
}

function letterColor(name) {
  let h = 0;
  for (const ch of String(name ?? "")) h = (h * 31 + ch.codePointAt(0)) >>> 0;
  return LETTER_TILES[h % LETTER_TILES.length];
}

function letterOf(name) {
  const base = String(name ?? "").split("/").pop().replace(/^[^\p{L}\p{N}]+/u, "");
  return (base[0] ?? "?").toUpperCase();
}

const WIDE = 82 / 64;
const radius = (h, wide) => (wide ? (h * 18) / 64 : h * 0.234);

function darken(hex, amount) {
  if (!hex || hex.length < 7) return hex;
  const c = [1, 3, 5].map((i) => Math.round(parseInt(hex.slice(i, i + 2), 16) * (1 - amount)));
  return "#" + c.map((v) => v.toString(16).padStart(2, "0")).join("");
}

// tile heights setup/small-icons.py writes copies for
const SMALL = [12, 16, 24];

// the window drops pixels when it shrinks a file far below its stated size, so a zoomed-out one draws a smaller copy
export function artDir(tall) {
  const zoom = Number(settings()?.zoom) || 1;
  const n = zoom < 1 ? SMALL.find((s) => s >= tall * zoom * 0.94) : null;
  return n ? `${BASE}/small/${n}` : BASE;
}

function assetPath(r, wide, tall) {
  const dir = r.kind === "tile" ? "tiles" : "si";
  return `${artDir(tall)}/${dir}/${r.name}${wide ? "-wide" : ""}.svg`;
}

// a finished tile: a dactyl or simple icons svg when there is one, else herdr's icon or a letter on a flat tile
export function tile(program, h, opts = {}) {
  const wide = Boolean(opts.wide);
  const w = wide ? Math.round(h * WIDE) : h;
  const r = resolve(program);
  if (r.kind === "tile" || r.kind === "si") return image(assetPath(r, wide, h)).w(w).h(h).flex_none();
  const box = div().w(w).h(h).flex_none().flex().items_center().justify_center()
    .rounded(radius(h, wide)).bg(r.bg);
  const mark = h * 0.59;
  if (r.kind === "herdr" && program.icon && program.tint) return box.child(svg(program.icon).size(mark).flex_none().text_color(program.color ?? "#FFFFFF"));
  if (r.kind === "herdr" && program.icon) return box.child(image(program.icon).w(mark).h(mark).flex_none());
  return box.child(div().text_size(Math.round(h * 0.5)).font_semibold().text_color("#FFFFFF").child(letterOf(commandOf(program))));
}

export function describe(programs, attention) {
  const names = programs.map((p) => p?.name ?? "shell");
  let s = names[0] ?? "shell";
  if (names.length > 1) s += ", with " + (names.length === 2 ? names[1] : names.slice(1, -1).join(", ") + " and " + names[names.length - 1]);
  return attention ? s + ", needs your input" : s;
}

const px = Math.round;
const CLEAR = "#00000000";

// a see-through color painted again over itself turns into a halo, so those rows get no ring around the cards
export function ringOf(behind, chrome) {
  const solid = behind.length < 9 || behind.slice(7).toLowerCase() === "ff";
  return { solid, card: solid ? behind : CLEAR, deck: solid ? behind : "#00000038", dot: (solid ? behind : chrome).slice(0, 7) };
}

// the state dot in a ring-coloured cutout, centred on (x, y); it stops shrinking below 8 px so small decks keep it readable
function cutout(x, y, k, ring, color) {
  const d = 2 * px(Math.max(14 * k, 8) / 2), o = d + 2 * Math.max(px(4 * k), 2);
  return div().absolute().left(px(x) - o / 2).top(px(y) - o / 2).size(o).rounded(o / 2).bg(ring).flex().items_center().justify_center()
    .child(div().size(d).rounded(d / 2).flex_none().bg(color));
}

function rect(x, y, w, h, r, color) {
  return div().absolute().left(x).top(y).w(w).h(h).rounded(r).bg(color);
}

// geometry of brand/tools/build_icons.py (wide-stack branch), in units of a 64 unit tall front tile:
// box (STACK_W + 12) x 84, front tile at (4, 16), sliver d at (4 + 5d, 16 - 8d), (STACK_W - 10d) x 30, radius 10
const STACK_W = 82;

export function stackSize(h) {
  const k = h / 64;
  return { w: (STACK_W + 12) * k, h: 84 * k, frontTop: 16 * k, frontCenter: 48 * k };
}

// where the cards of a stack sit, on whole pixels so every ring keeps one thickness
export function stackCards(count, h) {
  const k = h / 64;
  const ring = Math.max(1, px(2 * k));
  const front = { x: px(4 * k), y: px(16 * k), w: px(STACK_W * k), h };
  const behind = [];
  for (let d = Math.min(2, count - 1); d >= 1; d--) {
    behind.push({ d, x: px((4 + 5 * d) * k), y: px((16 - 8 * d) * k), w: px((STACK_W - 10 * d) * k), h: px(30 * k) });
  }
  return { ring, front, behind };
}

// front tile with up to 2 slivers above it; programs[0] is the front tile
export function stack(programs, h, opts = {}) {
  const chrome = theme()?.chrome ?? "#17181B";
  const ring = ringOf(opts.ring ?? chrome, chrome);
  const list = programs.slice(0, 3);
  const k = h / 64;
  const layers = [];
  const cards = stackCards(list.length, h);
  const r = cards.ring;
  for (const { d, x, y, w, h: tall } of cards.behind) {
    layers.push(rect(x - r, y - r, w + 2 * r, tall + 2 * r, 12 * k, ring.card));
    let sliver = rect(x, y, w, tall, 10 * k, darken(tileColor(list[d]), 0.1 * d));
    if (opts.edge ?? true) sliver = sliver.border_t(1).border_color(lightTheme() ? "#00000024" : SLIVER_EDGE);
    layers.push(sliver);
  }
  const f = cards.front;
  if (list.length > 1) layers.push(rect(f.x - r, f.y - r, f.w + 2 * r, f.h + 2 * r, 20.5 * k, ring.card));
  layers.push(div().absolute().left(f.x).top(f.y).child(tile(list[0] ?? null, h, { wide: true })));
  if (opts.attention) layers.push(cutout((STACK_W - 2) * k, 13 * k, k, ring.dot, opts.attentionColor ?? ATTENTION));
  const size = stackSize(h);
  let el = div().id(opts.id ?? "dactyl-stack").relative().w(size.w).h(size.h).flex_none().children(layers)
    .accessibility_label(describe(list, opts.attention));
  if (opts.tooltip !== false) el = el.tooltip(describe(programs, opts.attention));
  if (opts.dim) el = el.opacity(0.45);
  return el;
}

// a pane in one of these states brings its program to the front, where the dot sits
const URGENT = { blocked: 0, failed: 1, done: 2 };

// deck of wide tiles fanned to the right; rotation comes from pre-rotated files (the toolkit has no rotate)
const DECK = [[0, 0, -5, 1.0], [52, 3, 3, 0.94], [94, 5, 8, 0.89], [130, 7, 12, 0.85]];
const CW = 104, CH = 92;

const laidOut = new Map();
function deckLayout(n) {
  if (!laidOut.has(n)) laidOut.set(n, layDeck(n));
  return laidOut.get(n);
}

function layDeck(n) {
  const layers = [];
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  for (let i = 0; i < n; i++) {
    const [x, y, deg, s] = DECK[i];
    const a = (deg * Math.PI) / 180, c = Math.cos(a), sn = Math.sin(a);
    const rot = (px, py) => [px * c - py * sn, px * sn + py * c];
    const [ox, oy] = rot((s - 1) * 41, (s - 1) * 32);
    const cx = x + 41 + ox, cy = y + 32 + oy;
    for (const [px, py] of [[-44.5, -35.5], [44.5, -35.5], [-44.5, 35.5], [44.5, 35.5]]) {
      const [rx, ry] = rot(px * s, py * s);
      minX = Math.min(minX, cx + rx); maxX = Math.max(maxX, cx + rx);
      minY = Math.min(minY, cy + ry); maxY = Math.max(maxY, cy + ry);
    }
    const [dx, dy] = rot(37 * s, -28 * s);
    layers.push({ cx, cy, s, dot: [cx + dx, cy + dy] });
  }
  return { layers, minX, minY, w: maxX - minX, h: maxY - minY };
}

// width a deck of n programs takes at front tile height h, so tabs can reserve it
export function deckWidth(n, h) {
  if (n <= 1) return 89 * (h / 64);
  return deckLayout(Math.max(1, Math.min(4, n))).w * (h / 64);
}

export function deck(programs, h, opts = {}) {
  const chrome = theme()?.chrome ?? "#17181B";
  const ring = ringOf(opts.ring ?? chrome, chrome);
  const list = programs.slice(0, 4);
  const n = Math.max(1, list.length);
  const k = h / 64;
  if (n === 1) {
    const pad = Math.max(1, px(3.5 * k));
    const flat = [div().absolute().left(pad).top(pad).child(tile(list[0] ?? null, h, { wide: true }))];
    if (opts.attention) flat.push(cutout(80 * k, 8 * k, k, ring.dot, opts.attentionColor ?? ATTENTION));
    let one = div().id(opts.id ?? "dactyl-deck").relative().w(89 * k).h(71 * k).flex_none().children(flat)
      .accessibility_label(describe(list, opts.attention));
    if (opts.tooltip !== false) one = one.tooltip(describe(programs, opts.attention));
    return one;
  }
  const L = deckLayout(n);
  const out = [];
  for (let i = n - 1; i >= 0; i--) {
    const { cx, cy, s } = L.layers[i];
    const left = px((cx - (CW / 2) * s - L.minX) * k), top = px((cy - (CH / 2) * s - L.minY) * k);
    const bw = CW * s * k, bh = CH * s * k;
    out.push(svg(`${BASE}/deck/ring.${i}.svg`).absolute().left(left).top(top).w(bw).h(bh).text_color(ring.deck));
    const r = resolve(list[i] ?? null);
    if (r.kind === "tile" || r.kind === "si") {
      const dir = r.kind === "tile" ? "tiles" : "si";
      out.push(image(`${artDir(64 * s * k)}/deck/${dir}/${r.name}.${i}.svg`).absolute().left(left).top(top).w(bw).h(bh));
    } else {
      const th = 64 * s * k, tw = 82 * s * k;
      out.push(div().absolute().left(px((cx - 41 * s - L.minX) * k)).top(px((cy - 32 * s - L.minY) * k)).child(tile(list[i] ?? null, th, { wide: true })).w(tw).h(th));
    }
  }
  if (opts.attention) {
    const [dx, dy] = L.layers[0].dot;
    out.push(cutout((dx - L.minX) * k, (dy - L.minY) * k, k, ring.dot, opts.attentionColor ?? ATTENTION));
  }
  let el = div().id(opts.id ?? "dactyl-deck").relative().w(L.w * k).h(L.h * k).flex_none().children(out)
    .accessibility_label(describe(list, opts.attention));
  if (opts.tooltip !== false) el = el.tooltip(describe(programs, opts.attention));
  return el;
}

// per-session order of programs, most recently active first, kept in the mod's memory
export class Recency {
  constructor() {
    this.lists = new Map();
    this.pending = new Map();
    this.drawn = new Set();
  }

  // panes: the session's panes; returns programs front first, plus whether one is blocked
  order(id, panesOfSession, now = Date.now()) {
    this.drawn.add(id);
    const byId = new Map();
    let focusedId = null;
    let blockedId = null;
    let urgency = 9;
    for (const p of panesOfSession) {
      if (p.mod && p.mod !== WELCOME) continue;
      const program = paneProgram(p);
      const key = identity(program);
      if (!byId.has(key)) byId.set(key, program);
      if (p.focused) focusedId = key;
      const u = URGENT[p.status] ?? 9;
      if (u < urgency) { urgency = u; blockedId = key; }
    }
    const keys = [...byId.keys()];
    let list = (this.lists.get(id) ?? []).filter((x) => byId.has(x));
    if (!list.length && keys.length) list = [focusedId ?? keys[0]];
    if (focusedId && list[0] !== focusedId) {
      const p = this.pending.get(id);
      if (!p || p.key !== focusedId) this.pending.set(id, { key: focusedId, at: now });
      else if (now - p.at >= HOLD_MS) {
        list = [focusedId, ...list.filter((x) => x !== focusedId)];
        this.pending.delete(id);
      }
    } else this.pending.delete(id);
    for (const x of keys) if (!list.includes(x)) list.push(x);
    this.lists.set(id, list);
    const shown = blockedId ? [blockedId, ...list.filter((x) => x !== blockedId)] : list;
    return { programs: shown.map((x) => byId.get(x)), attention: urgency === 0 };
  }

  waiting() {
    return this.pending.size > 0;
  }

  // re-render once the hold has passed so a held program can move to the front
  schedule(cx) {
    // a tab or session that was closed or is not shown is never ordered again
    for (const id of this.pending.keys()) if (!this.drawn.has(id)) this.pending.delete(id);
    this.drawn.clear();
    if (!this.waiting() || this.timer || !cx?.timer?.after) return;
    this.timer = true;
    cx.timer.after(HOLD_MS + 50, (cx2) => { this.timer = false; cx2.notify(); });
  }
}

const cleanTitle = (s) => (s ?? "").replace(/^[^\p{L}\p{N}\p{Ps}\p{Pi}]+/u, "").trim();

// pi writes "\u03c0 - session - folder", omp "\u03c0 > session" with a sign for its state, both only the folder before there is a session
const SIGNED = /^(?:\S+ )?\u03c0(?:-\S+)?(?: [^\p{L}\p{N}\s]+|:)(?: +(.*))?$/u;
function sessionTitle(title, cwd) {
  const [signed, rest = ""] = SIGNED.exec(title ?? "") ?? [];
  if (signed === undefined) return title;
  const folder = folderName(cwd ?? "");
  return rest === folder ? "" : rest.endsWith(` - ${folder}`) ? rest.slice(0, -folder.length - 3) : rest;
}

// where the tab is, when the setting asks for that and nobody named the tab
export function placedLabel(tab, pane) {
  const program = asBlock(pane)?.program;
  const given = tab.named && !(program?.agent && tab.name === program.name);
  return given ? null : placeOfTab(tab.id);
}

export const tabLabel = (tab, pane) => placedLabel(tab, pane) ?? ownLabel(tab, pane);

// the agent's title, which a name from the tab's place would otherwise hide
export function tabTip(tab, pane) {
  const placed = placedLabel(tab, pane);
  if (!placed || !asBlock(pane)?.program?.agent) return null;
  const own = ownLabel(tab, pane);
  return own === placed ? null : own;
}

// a tab's name, or its agent's live title when nobody named the tab
export function ownLabel(tab, pane) {
  const lead = asBlock(pane);
  const prog = lead?.program?.name;
  const base = tab.named ? tab.name : blockTitle(lead) ?? prog ?? "Terminal";
  if (!lead?.program?.agent || shared("dactyl.tabs.task") === false) return base;
  const title = sessionTitle(lead.title, lead.cwd);
  const live = cleanTitle(title);
  const path = /^[~/]/.test((title ?? "").replace(/^[^\p{L}\p{N}~/]+/u, ""));
  const telling = live && live !== lead.terminal && live !== prog && !path && !live.includes("@") && live.toLowerCase() !== lead.program.key;
  return (tab.name === prog || !tab.named) && telling ? live : base;
}
