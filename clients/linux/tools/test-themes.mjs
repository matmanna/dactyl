import { readFileSync, readdirSync } from "node:fs";
import { fakeHost, ratio as contrast } from "./harness.mjs";
import { planLook, paletteOf, formOf, mismatched, seeThrough } from "../shared/dactyl-look.js";
import { themeGroup, MORE } from "../shared/dactyl-themes.js";

const dir = new URL("../theme/", import.meta.url);
const load = (n) => JSON.parse(readFileSync(new URL(`${n}.json`, dir), "utf8"));
let failed = 0, checked = 0;

const rgba = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)).concat(h.length > 7 ? parseInt(h.slice(7, 9), 16) / 255 : 1);
const over = (top, under) => {
  const [r, g, b, a] = rgba(top), u = rgba(under);
  return "#" + [r, g, b].map((v, i) => Math.round(v * a + u[i] * (1 - a)).toString(16).padStart(2, "0")).join("");
};
const ratio = (a, b) => contrast(rgba(a), rgba(b));

const all = readdirSync(dir).filter((f) => f.endsWith(".json")).map((f) => f.replace(".json", "")).sort();
const names = all.filter((n) => n.includes("charcoal"));
// the extra themes keep their own terminal colors, so those are listed rather than required
const extra = all.filter((n) => themeGroup(n) === MORE);
for (const name of [...names, ...extra]) {
  const theme = load(name), c = theme.colors;
  const glass = /glass|frost/.test(name);
  let worst = { text: [99], control: [99] };
  const need = (kind, label, fg, bg) => {
    const r = ratio(over(fg, bg), bg), min = kind === "text" ? 4.5 : 3;
    checked++;
    if (r < worst[kind][0]) worst[kind] = [r, label];
    if (r < min) { failed++; console.log(`FAIL ${name}: ${label} ${r.toFixed(2)} < ${min}`); }
  };
  // a translucent theme is checked over the brightest and darkest thing that can be behind it
  for (const backdrop of glass ? ["#000000", "#FFFFFF"] : ["#000000"]) {
    const chrome = over(c.chrome, over(c.chrome, backdrop));
    const well = glass ? over(c.well, over(c.well, over(c.chrome, backdrop))) : c.well;
    const popover = over(c.popover, chrome);
    const grounds = { chrome, well, popover, "selected row": over(c.selected, popover), "hovered row": over(c.hover, chrome), "selected tab": over(c.raised, chrome) };
    for (const [where, bg] of Object.entries(grounds)) {
      for (const token of ["foreground", "muted", "dim", "blocked", "needs", "done", "failed"]) need("text", `${token} on ${where}`, c[token], bg);
      for (const token of ["accent", "working", "idle", "unknown", "blocked", "done", "failed"]) need("control", `${token} mark on ${where}`, c[token], bg);
    }
    need("text", "text on accent", c.accent_foreground, c.accent);
    need("text", "text on button", c.solid_foreground, c.solid);
    need("text", "selected terminal text", c.foreground, c.selection);
    need("control", "cursor", c.cursor, well);
    need("control", "field border on popover", c.input, popover);
    need("control", "field border on window", c.input, chrome);
    // ansi 0 is the palette's own black; 8 is the grey programs use for comments
    if (!extra.includes(name)) theme.ansi.forEach((color, i) => { if (i !== 0) need(i === 8 ? "control" : "text", `ansi ${i}`, color, well); });
  }
  console.log(`${name}: worst text ${worst.text[0].toFixed(2)} (${worst.text[1]}), worst control ${worst.control[0].toFixed(2)} (${worst.control[1]})`);
}

// the terminal in every other built-in look
for (const name of all.filter((n) => !names.includes(n) && !extra.includes(n))) {
  const theme = load(name), c = theme.colors;
  let worst = [99];
  for (const backdrop of /glass|frost/.test(name) ? ["#000000", "#FFFFFF"] : ["#000000"]) {
    const ground = c.well.length > 7 ? over(c.well, over(c.well, over(c.chrome, backdrop))) : c.well;
    for (const [label, color, min] of [["text", theme.foreground, 4.5], ["cursor", theme.cursor, 3], ...theme.ansi.map((x, i) => [`ansi ${i}`, x, i === 8 ? 3 : 4.5]).slice(1)]) {
      const r = ratio(color, ground);
      checked++;
      if (r / min < worst[0]) worst = [r / min, `${label} ${r.toFixed(2)} of ${min}`];
      if (r < min) { failed++; console.log(`FAIL ${name}: terminal ${label} ${r.toFixed(2)} < ${min}`); }
    }
  }
  console.log(`${name}: closest terminal colour is ${worst[1]}`);
}

const check = (name, ok) => { checked++; if (!ok) { failed++; console.log(`FAIL ${name}`); } };
const wanted = ["", "-glass", "-frost"].flatMap((look) => ["", "-light"].map((end) => `dactyl${look}-charcoal${end}`));
check(`charcoal comes in every look: ${wanted.filter((n) => !names.includes(n))}`, wanted.every((n) => names.includes(n)));
const grey = (h) => h.slice(1, 3) === h.slice(3, 5) && h.slice(3, 5) === h.slice(5, 7);
const meaning = ["blocked", "needs", "done", "failed"];
for (const name of names) {
  const tinted = Object.entries(load(name).colors).filter(([k, v]) => !meaning.includes(k) && !grey(v)).map(([k]) => k);
  check(`${name} is neutral: ${tinted}`, tinted.length === 0);
  const hues = load(name).ansi.slice(1, 7);
  check(`${name} ansi colours differ`, new Set(hues).size === 6 && hues.every((h) => !grey(h)));
}
// clicks each look in the welcome, outside a dactyl layout, where a pick goes straight to the app
const picks = [];
globalThis.H = new Proxy({ run: (name, args) => picks.push(args.name), shared: () => "main", readTextFile: async () => null, writeTextFile: async () => {} }, { get: (t, k) => t[k] ?? (() => []) });
const Welcome = (await fakeHost({ "welcome.js": "mods/dactyl-welcome/main.js" })("welcome.js")).default;
const welcome = Object.assign(new Welcome(), { elastic: { attach: (el) => el, rows: (r) => r }, hop() {}, dissolve: (_cx, change) => change() });
const click = (node) => {
  if (!node?.calls) return;
  const said = (name) => node.calls.find((c) => c[0] === name)?.[1];
  if (said("id")?.startsWith("welcome-look-")) said("on_click")({}, {});
  node.kids.forEach(click);
};
click(welcome.sheet(load("dactyl").colors, { all: [], at: 0, glass: false, side: "left", bar: "top", gaps: "8" }));
check(`the welcome's themes all ship: ${picks}`, picks.length > 0 && picks.every((n) => all.includes(n)));
for (const name of ["dactyl-charcoal", "dactyl-catppuccin-mocha"]) check(`the welcome offers ${name}`, picks.includes(name));

// every look with every palette, picked and toggled
const shipped = all.map((name) => ({ name, light: load(name).colors.background > "#8" }));
const listed = shipped.concat(["", "-glass", "-frost"].map((l) => ({ name: `dactyl${l}-my-tide`, light: false })), { name: "dactyl-my-bare", light: false });
const palettes = listed.filter((t) => paletteOf(t.name) === t.name);
const lookOf = (name) => /^dactyl-(glass|frost)/.exec(name)?.[0] ?? "dactyl";
const paired = (p) => ["light", "dark"].every((h) => lookOf(p.themes[h]) === p.layout && listed.some((t) => t.name === p.themes[h]));
const pair = (look) => ({ light: look === "dactyl" ? "dactyl-light" : `${look}-light`, dark: look });
const after = (now, want) => {
  const half = now.half ?? "dark";
  return { back: {}, ...planLook({ back: {}, ...now, half }, want, listed), half };
};
const looks = ["dactyl", "dactyl-glass", "dactyl-frost"];
for (const look of looks) {
  for (const { name, light } of palettes) {
    const half = light ? "light" : "dark";
    const picked = after({ layout: look, themes: pair(look), half }, { pick: name });
    const form = formOf(name, look, listed);
    check(`${look} pick ${name}: ${picked.layout} ${picked.themes[half]}`, paired(picked) && picked.layout === (form ? look : "dactyl") && picked.themes[half] === (form ?? name));
    for (const to of looks) {
      const there = after(picked, { look: to });
      check(`${picked.layout} with ${name} to ${to}`, paired(there) && there.layout === to);
      const home = after(there, { look: "dactyl" });
      check(`${name} to ${to} and off: ${home.themes[half]}`, paired(home) && home.themes[half] === name);
    }
  }
  for (const { name, light } of listed) {
    const half = light ? "light" : "dark";
    const mended = after({ layout: look, themes: { ...pair(look), [half]: name }, half }, {});
    check(`${look} showing ${name} is put right: ${mended.layout} ${mended.themes[half]}`, paired(mended) && paletteOf(mended.themes[half]) === paletteOf(name));
  }
}
const stuck = after({ layout: "dactyl-glass", themes: { light: "dactyl-glass-light", dark: "dactyl-catppuccin-mocha" } }, {});
check("glass stuck on mocha turns glass off and keeps mocha", stuck.layout === "dactyl" && stuck.themes.dark === "dactyl-catppuccin-mocha");
check("a solid charcoal under glass gets its glass form", after({ layout: "dactyl-glass", themes: { light: "dactyl-glass-light", dark: "dactyl-charcoal" } }, {}).themes.dark === "dactyl-glass-charcoal");
const both = after({ layout: "dactyl", themes: { light: "dactyl-merino-light", dark: "dactyl-night" } }, { look: "dactyl-glass" });
const off = after(after(both, { pick: "dactyl-charcoal" }), { look: "dactyl" });
check("both halves come back, unless picked over in glass", off.themes.light === "dactyl-merino-light" && off.themes.dark === "dactyl-charcoal");
check("an opaque window is a mismatch in glass", mismatched("dactyl-glass", load("dactyl-catppuccin-mocha").colors)
  && !mismatched("dactyl-glass", load("dactyl-glass").colors) && mismatched("dactyl", load("dactyl-frost").colors) && !mismatched("main", load("dactyl-glass").colors));
for (const look of ["glass", "frost"]) check(`${look} themes are see through`, all.filter((n) => n.startsWith(`dactyl-${look}`)).every((n) => seeThrough(load(n).colors)));

console.log(`${checked} checks, ${failed} failed`);
process.exit(failed ? 1 : 0);
