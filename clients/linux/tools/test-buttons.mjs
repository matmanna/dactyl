// run: node clients/linux/tools/test-buttons.mjs [clients/linux of another checkout]
// a reminder to use shared/dactyl-button.js and popupCard: it catches the usual copies, not every one
import { readFileSync, readdirSync } from "node:fs";
import { check, eq, fakeHost, finish, ratio } from "./harness.mjs";
import { standsOut, popupCard } from "../shared/dactyl-look.js";

const here = process.argv[2] ? `${process.argv[2]}/` : new URL("..", import.meta.url).pathname;

// by file and id, each with a look of its own: DESIGN.md says why for the welcome page
const OWN = [
  "dactyl-menu/main.js dactyl-menu",
  "dactyl-leader/main.js dactyl-leader",
  "dactyl-copy-mode/main.js dactyl-copy-mode",
  "dactyl-welcome/main.js welcome-",
  "dactyl-worktrees/main.js id",
];
// the parts themselves
const PARTS = ["shared/dactyl-button.js", "shared/dactyl-look.js"];

// where the bracket opened at i closes, past strings and nested ones
function closes(text, i) {
  const ends = [];
  for (let k = i; k < text.length; k++) {
    const c = text[k];
    if (c === "\\") k++;
    else if (ends.at(-1) === "`" && c !== "`" && !(c === "$" && text[k + 1] === "{")) continue;
    else if (c === "`") { if (ends.at(-1) === "`") ends.pop(); else ends.push("`"); }
    else if (c === '"') { do { k++; if (text[k] === "\\") k++; } while (k < text.length && text[k] !== '"'); }
    else if (c === "/" && text[k + 1] === "/" && /\s/.test(text[k - 1] ?? "")) k = text.indexOf("\n", k);
    else if ("([{".includes(c)) ends.push(c);
    else if (")]}".includes(c)) { ends.pop(); if (!ends.length) return k; }
  }
  return text.length;
}

// the calls on an element, in any order, children and all. those after a helper that wraps it count too: this.appear.on(div()).h(28)
export function chains(text) {
  const found = [];
  for (const m of text.matchAll(/(?<![\w.])(?:div|h_flex|v_flex)\(\)/g)) {
    const calls = new Map();
    let k = m.index + m[0].length;
    let start = m.index;
    for (;;) {
      const next = /^\s*(?:\/\/[^\n]*\n\s*)*\.(\w+)\(/.exec(text.slice(k, k + 400));
      if (next) {
        const open = k + next[0].length - 1;
        const end = closes(text, open);
        calls.set(next[1], text.slice(open + 1, end));
        k = end + 1;
        continue;
      }
      const wrap = /(?<![\w.)])[\w.]+\($/.exec(text.slice(Math.max(0, start - 40), start));
      if (!wrap || /child(ren)?\($/.test(wrap[0])) break;
      start -= wrap[0].length;
      k = closes(text, start + wrap[0].length - 1) + 1;
    }
    found.push({ line: text.slice(0, m.index).split("\n").length, calls });
  }
  return found;
}

const has = (calls, ...names) => names.every((n) => calls.has(n));
// a list's row fills its width or has text of its own size in its children
const isButton = (calls, height) => has(calls, "on_click", "h", "px", "rounded", "text_size") && !["w_full", "flex_1", "mx", "w"].some((n) => calls.has(n)) && height >= 22 && height <= 34;
const isCard = (calls) => has(calls, "bg", "border", "border_color", "rounded") && /^t\.(popover|chrome)\b/.test(calls.get("bg")) && Number(calls.get("rounded")) >= 10;

export function handMade(name, text) {
  const consts = Object.fromEntries([...text.matchAll(/^const (\w+) = (\d+);/gm)].map((m) => [m[1], Number(m[2])]));
  const out = { buttons: [], cards: [] };
  for (const { line, calls } of chains(text)) {
    const id = (calls.get("id") ?? "").replace(/^["`]/, "");
    if (PARTS.includes(name) || OWN.some((o) => `${name} ${id}`.startsWith(o))) continue;
    const h = calls.get("h");
    if (isButton(calls, Number(consts[h] ?? h))) out.buttons.push(`${name}:${line}`);
    if (isCard(calls)) out.cards.push(`${name}:${line}`);
  }
  return out;
}

const files = [
  ...readdirSync(`${here}mods`).flatMap((mod) => readdirSync(`${here}mods/${mod}`).filter((f) => f.endsWith(".js")).map((f) => [`${mod}/${f}`, `mods/${mod}/${f}`])),
  ...readdirSync(`${here}shared`).map((f) => [`shared/${f}`, `shared/${f}`]),
];
const all = files.map(([name, path]) => handMade(name, readFileSync(here + path, "utf8")));
eq("no button drawn on the spot, use dactyl-button.js", all.flatMap((a) => a.buttons), []);
eq("no popup card drawn on the spot, use popupCard", all.flatMap((a) => a.cards), []);
if (process.argv[2]) finish();

const made = (text) => { const { buttons, cards } = handMade("x/main.js", text); return [buttons.length, cards.length]; };
const look = ".px(8).rounded(7).text_size(12)";
eq("a button is seen with its label first, its height in a constant, or wrapped", [
  `div().id("a").h(26)${look}.child("Go").on_click(() => go())`, `const H = 34;\ndiv().id("a").h(H)${look}.on_click(go).child("Go")`, `ringed(div().id("a"), on, t).h(24)${look}.on_click(go)`, `this.stops.on(div().id("a")).h(24)${look}.on_click(go)`,
].map(made), Array(4).fill([1, 0]));
eq("and a card in any order, on either ground", ["v_flex().border(1).border_color(t.border).rounded(10).bg(t.popover)", 'v_flex().id("a").bg(t.chrome).rounded(14).p(8).border(1).border_color(t.border)', 'onTab(this.appear.on(v_flex().id("a")), (by) => step(by)).w(300).rounded(12).bg(t.popover).border(1).border_color(t.border)'].map(made), Array(3).fill([0, 1]));
eq("a row of a list and a chip are neither", [`h_flex().id("a").w_full().h(32)${look}.on_click(go)`, `h_flex().id("a").h(32).px(8).rounded(8).on_click(go).child(div().text_size(13).child("x"))`, `div().h(22)${look}.child("Beta")`].map(made), Array(3).fill([0, 0]));

globalThis.H = { theme: () => ({}), checking: () => false, props: () => ({}), shared: () => null, setShared() {} };
const { dialogButton, outlineButton, rowButton, segment, escButton } = await fakeHost()("dactyl-button.js");
const last = (el, name) => el.calls.filter((c) => c[0] === name).at(-1)?.[1];
const theme = { foreground: "#ECEDEF", muted: "#A4A7AE", dim: "#8A8E96", hover: "#303030", selected: "#404040", border: "#34363C", popover: "#2A2C31", accent: "#2F6FD6" };
const strong = [dialogButton(theme, "a", "Save", { strong: true }), outlineButton(theme, "b", "Connect", { strong: true })];
eq("the main button has one look beside a field and in a dialog", ["h", "bg", "rounded", "text_size", "text_color", "border_color"].map((c) => last(strong[0], c) === last(strong[1], c)), Array(6).fill(true));
check("and an edge that the chosen one of a set lacks", last(strong[0], "border_color") !== "#00000000" && last(segment(theme, "a", "x", true), "border_color") === "#00000000");
const parts = { dialogButton: dialogButton(theme, "a", "x", { ring: true }), strong: dialogButton(theme, "a", "x", { ring: true, strong: true }), outlineButton: outlineButton(theme, "a", "x", { ring: true }), rowButton: rowButton(theme, "a", "x", { ring: true }), segment: segment(theme, "a", "x", true, { ring: true }), escButton: escButton(theme, "a", () => {}, { ring: true }) };
for (const [name, el] of Object.entries(parts)) eq(`${name}: tab's ring is the accent`, last(el, "border_color"), theme.accent);
let closed = 0;
escButton(theme, "a", () => closed++).calls.find((c) => c[0] === "on_click")[1]({}, {});
eq("Esc can be clicked", closed, 1);

const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const over = (hex, under) => { const a = hex.length > 7 ? parseInt(hex.slice(7), 16) / 255 : 1; return rgb(hex).map((c, i) => c * a + under[i] * (1 - a)); };
const faint = [];
const hard = [];
for (const file of readdirSync(`${here}theme`).filter((f) => f.endsWith(".json"))) {
  const t = JSON.parse(readFileSync(`${here}theme/${file}`, "utf8")).colors;
  if (standsOut(last(outlineButton(t, "a", "x"), "border_color"), t.popover) < 20) faint.push(file);
  const main = dialogButton(t, "a", "x", { strong: true, key: "Enter" });
  const ground = over(last(main, "bg"), rgb(t.popover));
  const key = main.kids.at(-1);
  if ([last(main, "text_color"), last(key, "text_color")].some((c) => ratio(over(c, ground), ground) < 4.5)) hard.push(file);
}
eq("an outlined button's edge shows on the popup in every theme", faint, []);
eq("the main button and its key can be read in every theme", hard, []);
check("popupCard sets ground, edge and corners", ["bg", "border", "border_color", "rounded"].every((name) => {
  const seen = [];
  const el = new Proxy({}, { get: (_t, call) => (...a) => { seen.push([call, ...a]); return el; } });
  popupCard(theme, el);
  return seen.some((c) => c[0] === name);
}));
finish();
