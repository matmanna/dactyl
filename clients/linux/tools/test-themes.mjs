import { readFileSync, readdirSync } from "node:fs";
import { carryTheme, inLayout } from "../shared/dactyl-look.js";
import { themeGroup, MORE } from "../shared/dactyl-themes.js";

const dir = new URL("../theme/", import.meta.url);
const load = (n) => JSON.parse(readFileSync(new URL(`${n}.json`, dir), "utf8"));
let failed = 0, checked = 0;

const rgba = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)).concat(h.length > 7 ? parseInt(h.slice(7, 9), 16) / 255 : 1);
const over = (top, under) => {
  const [r, g, b, a] = rgba(top), u = rgba(under);
  return "#" + [r, g, b].map((v, i) => Math.round(v * a + u[i] * (1 - a)).toString(16).padStart(2, "0")).join("");
};
const luminance = (h) => rgba(h).slice(0, 3).map((v) => v / 255).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
  .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
const ratio = (a, b) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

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
const listed = readdirSync(dir).filter((f) => f.endsWith(".json")).map((f) => f.replace(".json", ""))
  .concat(["", "-glass", "-frost"].map((l) => `dactyl${l}-my-tide`))
  .map((name) => ({ name, light: name.endsWith("-light") }));
const carry = (family, from, to, theme) => carryTheme({ layout: from, family }, to, theme, listed);
check("charcoal follows into glass", carry("-charcoal", "dactyl", "dactyl-glass", "dactyl-glass") === "dactyl-glass-charcoal");
check("and into light frost", carry("-charcoal", "dactyl", "dactyl-frost", "dactyl-frost-light") === "dactyl-frost-charcoal-light");
check("leaving charcoal in glass leaves it in solid", carry("", "dactyl-glass", "dactyl", "dactyl-charcoal") === "dactyl");
check("a theme the person chose there stays", carry("-charcoal", "dactyl-glass", "dactyl", "dactyl-night") === null);
check("a theme with no glass form is not undone", carry("", "dactyl-glass", "dactyl", "dactyl-night") === null);
check("an imported theme follows into glass", carry("-my-tide", "dactyl", "dactyl-glass", "dactyl-glass") === "dactyl-glass-my-tide");
check("and leaving it in glass leaves it in solid", carry("", "dactyl-glass", "dactyl", "dactyl-my-tide") === "dactyl");
check("a dark theme is not put on the light half", carry("-my-tide", "dactyl", "dactyl-glass", "dactyl-glass-light") === null);
check("nothing moves without a layout switch", carry("-charcoal", "dactyl", "dactyl", "dactyl") === null);
check("every charcoal theme belongs to a layout", wanted.every((n) => ["dactyl", "dactyl-glass", "dactyl-frost"].some((l) => inLayout(l, n))));
const text = (f) => readFileSync(new URL(`../${f}`, import.meta.url), "utf8");
for (const name of ["dactyl-charcoal", "dactyl-glass-charcoal"]) check(`the welcome offers ${name}`, text("mods/dactyl-welcome/main.js").includes(`"${name}"`));

console.log(`${checked} checks, ${failed} failed`);
process.exit(failed ? 1 : 0);
