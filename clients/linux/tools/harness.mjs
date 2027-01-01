import { readFileSync, writeFileSync, readdirSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

let failed = 0;
const wrong = (got, want) => `NO  got ${JSON.stringify(got)} want ${JSON.stringify(want)}`;
export const eq = (name, got, want) => {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (!ok) failed++;
  console.log(`${name.padEnd(62)}${ok ? "yes" : wrong(got, want)}`);
};
export const check = (name, ok, got) => {
  if (!ok) failed++;
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${ok || got === undefined ? "" : ` ${JSON.stringify(got)}`}`);
};
export const finish = () => process.exit(failed ? 1 : 0);

// colours are [r, g, b], 0 to 255
const luminance = (rgb) => rgb.slice(0, 3).map((v) => v / 255).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
  .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
export const ratio = (a, b) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

// replaces Date.now, and runs a timer only when pass() reaches it
export const fakeClock = () => {
  const clock = {
    now: 1000000, timers: [],
    after: (ms, fn) => clock.timers.push({ at: clock.now + ms, fn }),
    pass(ms, cx) {
      const until = clock.now + ms;
      for (;;) {
        clock.timers.sort((a, b) => a.at - b.at);
        if (!clock.timers.length || clock.timers[0].at > until) break;
        const t = clock.timers.shift();
        clock.now = t.at;
        t.fn(cx);
      }
      clock.now = until;
    },
  };
  Date.now = () => clock.now;
  return clock;
};

const GPUI = `
const used = new WeakSet();
const make = (kind, args) => {
  const node = { kind, args, calls: [], kids: [] };
  const el = new Proxy(node, { get(t, name) {
    if (name in t) return t[name];
    if (name === "then" || typeof name === "symbol") return undefined;
    return (...a) => {
      if (name === "when") { if (a[0]) a[1](el); return el; }
      if (name === "child" || name === "children") {
        for (const kid of [a[0]].flat()) {
          if (kid?.calls) { if (used.has(kid)) throw new Error("element was already added to a parent"); used.add(kid); }
          t.kids.push(kid);
        }
      } else t.calls.push([name, ...a]);
      return el;
    };
  } });
  return el;
};
export const div = (...a) => make("div", a), h_flex = (...a) => make("h_flex", a), v_flex = (...a) => make("v_flex", a);
export const svg = (...a) => make("svg", a), image = (...a) => make("image", a);
export class View {}
export const Popup = { new: (...a) => make("popup", a) };
export const Scrollbar = { vertical: (...a) => make("scrollbar", a) };
export const Input = { new: (...a) => make("input", a) }, Checkbox = { new: (...a) => make("checkbox", a) };
export const InputState = { new: (o) => { let text = o?.value ?? ""; const on = {}; return { sets: 0, on(e, f) { (on[e] ??= []).push(f); }, emit(e, cx) { for (const f of on[e] ?? []) f({}, cx); }, type(v, cx) { text = v; this.emit("change", cx); }, value: () => text, focus() {}, blur() {}, release() {}, set_value(v) { text = v; this.sets++; }, set_selected_range() {} }; } };
export const Textarea = { new: (...a) => make("textarea", a) };
export const TextareaState = { new: () => { let text = ""; return { on(_e, f) { this.changed = f; }, value: () => text, set_value: (v) => { text = v; }, focus() {}, blur() {}, release() {}, set_auto_grow() {} }; } };
export const ScrollHandle = { new: () => ({ offset: () => ({ x: 0, y: 0 }), scroll_to_item() {} }) }, VirtualListScrollHandle = ScrollHandle;
`;

// copies shared/ and the named mod files beside stand-ins for herdr-app: herdr calls go to globalThis.H, elements record their calls
export const fakeHost = (files = {}) => {
  const root = new URL("..", import.meta.url).pathname;
  const out = mkdtempSync(join(tmpdir(), "dactyl-host-"));
  process.on("exit", () => rmSync(out, { recursive: true, force: true }));
  writeFileSync(join(out, "package.json"), '{"type":"module"}');
  const names = { herdr: new Set(), gpui: new Set() };
  const copy = (from, to) => writeFileSync(join(out, to), readFileSync(root + from, "utf8")
    .replace(/^import \{([^}]*)\} from "(herdr|gpui)(?:-kit|-base)?";/gm, (_m, list, host) => {
      for (const n of list.split(",")) names[host].add(n.trim().split(/\s+as\s+/)[0]);
      return `import {${list}} from "./${host}.js";`;
    }));
  for (const f of readdirSync(`${root}shared`)) copy(`shared/${f}`, f);
  for (const [to, from] of Object.entries(files)) copy(from, to);
  writeFileSync(join(out, "herdr.js"), [...names.herdr].filter(Boolean).map((n) => `export const ${n} = (...a) => globalThis.H.${n}(...a);`).join("\n"));
  const other = [...names.gpui].filter((n) => n && !new RegExp(`\\b${n}\\b`).test(GPUI));
  writeFileSync(join(out, "gpui.js"), GPUI + other.map((n) => `export const ${n} = class {};\n`).join(""));
  return (file) => import(join(out, file));
};
