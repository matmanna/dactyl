// run: node clients/linux/tools/test-buttons.mjs [clients/linux of another checkout]
// buttons and popups come from shared/dactyl-button.js and popupCard, so they look alike
import { readFileSync, readdirSync } from "node:fs";
import { check, eq, fakeHost, finish } from "./harness.mjs";
import { standsOut, popupCard } from "../shared/dactyl-look.js";

const here = process.argv[2] ? `${process.argv[2]}/` : new URL("..", import.meta.url).pathname;
const at = (text, i) => text.slice(0, i).split("\n").length;

const CARDS = ["dactyl-menu/main.js"];
// the welcome page has larger controls of its own, and a worktree's verbs sit on the selected row's accent
const BUTTONS = ["dactyl-welcome/main.js", "dactyl-worktrees/main.js"];

// an id, then calls up to on_click with no child or second id between: a button written on the spot
const CHAIN = /\.id\((?:[^()]|\([^()]*\))*\)((?:(?!\.child|\.id\(|;)[\s\S]){0,600}?)\.on_click\(/g;
const handMade = (calls) => /\.h\((2[2-9]|30)\)/.test(calls) && [".px(", ".rounded(", ".text_size("].every((c) => calls.includes(c)) && !calls.includes(".w_full()");
const CARD = /\.rounded\(1[1-9]\)\s*\.bg\(t\.popover|\.bg\(t\.popover[^)]*\)\s*\.rounded\(1[1-9]\)/g;

const buttons = [];
const cards = [];
for (const mod of readdirSync(`${here}mods`)) {
  for (const file of readdirSync(`${here}mods/${mod}`).filter((f) => f.endsWith(".js"))) {
    const name = `${mod}/${file}`;
    const text = readFileSync(`${here}mods/${name}`, "utf8");
    if (!CARDS.includes(name)) for (const m of text.matchAll(CARD)) cards.push(`${name}:${at(text, m.index)}`);
    const allowed = BUTTONS.includes(name);
    for (const m of text.matchAll(CHAIN)) if (!allowed && handMade(m[1])) buttons.push(`${name}:${at(text, m.index)}`);
  }
}
eq("no mod writes its own button, use dactyl-button.js", buttons, []);
eq("no mod writes its own popup card, use popupCard", cards, []);
if (process.argv[2]) finish();

globalThis.H = { theme: () => ({}), checking: () => false, props: () => ({}), shared: () => null, setShared() {} };
const { dialogButton, outlineButton, rowButton, segment, escButton } = await fakeHost()("dactyl-button.js");
const last = (el, name) => el.calls.filter((c) => c[0] === name).at(-1)?.[1];
const theme = { foreground: "#ECEDEF", muted: "#A4A7AE", dim: "#8A8E96", hover: "#303030", selected: "#404040", border: "#34363C", popover: "#2A2C31", accent: "#2F6FD6" };
const strong = [dialogButton(theme, "a", "Save", { strong: true }), outlineButton(theme, "b", "Connect", { strong: true })];
eq("the main button has one look beside a field and in a dialog", ["h", "bg", "rounded", "text_size", "text_color"].map((c) => last(strong[0], c) === last(strong[1], c)), Array(5).fill(true));
const all = { dialogButton: dialogButton(theme, "a", "x", { ring: true }), outlineButton: outlineButton(theme, "a", "x", { ring: true }), rowButton: rowButton(theme, "a", "x", { ring: true }), segment: segment(theme, "a", "x", true, { ring: true }), escButton: escButton(theme, "a", () => {}, { ring: true }) };
for (const [name, el] of Object.entries(all)) eq(`${name}: tab's ring is the accent`, last(el, "border_color"), theme.accent);
let closed = 0;
escButton(theme, "a", () => closed++).calls.find((c) => c[0] === "on_click")[1]({}, {});
eq("Esc can be clicked", closed, 1);

const faint = readdirSync(`${here}theme`).filter((f) => f.endsWith(".json")).filter((file) => {
  const t = JSON.parse(readFileSync(`${here}theme/${file}`, "utf8")).colors;
  return standsOut(last(outlineButton(t, "a", "x"), "border_color"), t.popover) < 20;
});
eq("an outlined button's edge shows on the popup in every theme", faint, []);
check("popupCard sets ground, edge and corners", ["bg", "border", "border_color", "rounded"].every((name) => {
  const seen = [];
  const el = new Proxy({}, { get: (_t, call) => (...a) => { seen.push([call, ...a]); return el; } });
  popupCard(theme, el);
  return seen.some((c) => c[0] === name);
}));
finish();
