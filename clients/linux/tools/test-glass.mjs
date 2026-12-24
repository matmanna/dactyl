import { readFileSync, readdirSync } from "node:fs";

const load = (path) => JSON.parse(readFileSync(new URL(`../${path}.json`, import.meta.url), "utf8"));
let failed = 0, checked = 0;
const check = (name, ok) => { checked++; if (!ok) { failed++; console.log(`FAIL ${name}`); } };

const merge = (node, patch) => {
  for (const [key, value] of Object.entries(patch)) {
    if (value && typeof value === "object" && !Array.isArray(value) && node[key]) merge(node[key], value);
    else node[key] = value;
  }
};
const path = (node, id) => {
  if (node.id === id) return [node];
  for (const child of node.children ?? []) {
    const rest = path(child, id);
    if (rest) return [node, ...rest];
  }
  return null;
};
const alpha = (hex) => (hex.length > 7 ? parseInt(hex.slice(7, 9), 16) / 255 : 1);
const stacked = (hexes) => 1 - hexes.reduce((clear, hex) => clear * (1 - alpha(hex)), 1);
const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const over = (hex, under) => rgb(hex).map((v, i) => v * alpha(hex) + under[i] * (1 - alpha(hex)));
const luminance = (colour) => colour.map((v) => v / 255).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
  .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
const ratio = (a, b) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

const themes = readdirSync(new URL("../theme/", import.meta.url)).map((f) => f.replace(".json", ""));
for (const look of ["glass", "frost"]) {
  const layout = load(`layout/dactyl-${look}`);
  for (const name of themes.filter((n) => n.startsWith(`dactyl-${look}`)).sort()) {
    const c = load(`theme/${name}`).colors;
    const row = [];
    for (const { value: gaps } of layout.options.pane_gaps.choices) {
      const tree = structuredClone(layout);
      for (const [id, patch] of Object.entries(tree.options.pane_gaps.set[gaps])) merge(path(tree, id).at(-1), patch);
      const under = path(tree, "main").map((node) => node.background).filter(Boolean).map((token) => c[token]);
      const pane = [...under, c[path(tree, "main").at(-1).content.pane.background]];
      // one chrome layer and two well layers under a terminal, one of each in the gaps
      check(`${name} gaps ${gaps}: terminal ${stacked(pane).toFixed(3)}`, Math.abs(stacked(pane) - stacked([c.chrome, c.well, c.well])) < 0.001);
      check(`${name} gaps ${gaps}: gap area ${stacked(under).toFixed(3)}`, Math.abs(stacked(under) - stacked([c.chrome, c.well])) < 0.001);
      const panel = path(tree, "panel").map((node) => node.background).filter(Boolean).map((token) => c[token]);
      check(`${name} gaps ${gaps}: files panel ${stacked(panel).toFixed(3)}`, Math.abs(stacked(panel) - stacked([c.chrome, c.chrome])) < 0.001);
      for (const backdrop of [[0, 0, 0], [255, 255, 255]]) {
        for (const [where, layers] of [["terminal", pane], ["files panel", panel]]) {
          const ground = layers.reduce((below, hex) => over(hex, below), backdrop);
          for (const token of ["foreground", "muted", "dim"]) {
            const r = ratio(rgb(c[token]), ground);
            check(`${name} gaps ${gaps}: ${where} ${token} over ${backdrop[0] ? "white" : "black"} ${r.toFixed(2)} < 4.5`, r >= 4.5);
          }
        }
      }
      // state colours: text at 4.5:1, dots at 3:1, on the bars, a pane, a popup and a selected row
      const grounds = { bar: panel, pane, popup: [c.popover], "selected row": [...panel, c.raised] };
      for (const backdrop of [[0, 0, 0], [128, 128, 128], [255, 255, 255]]) {
        for (const [where, layers] of Object.entries(grounds)) {
          const ground = layers.reduce((below, hex) => over(hex, below), backdrop);
          // "Needs you" sits on a wash of its own colour
          const chip = over(`${c.blocked}26`, ground);
          for (const [token, value, need, on] of [["blocked", c.blocked, 4.5, ground], ["needs", c.needs, 4.5, ground],
            ["failed", c.failed, 4.5, ground], ["done", c.done, 3, ground], ["finished", c.finished ?? c.select, 3, ground],
            ["working", c.working, 4.5, ground], ...(where === "pane" ? [["blocked chip", c.blocked, 4.5, chip]] : [])]) {
            const r = ratio(rgb(value), on);
            check(`${name} gaps ${gaps}: ${where} ${token} over ${backdrop[0]} ${r.toFixed(2)} < ${need}`, r >= need);
          }
        }
      }
      const zero = c.background.length > 7 && alpha(c.background) === 0 && c.background.slice(0, 7) === c.well.slice(0, 7);
      check(`${name}: reverse video text is the terminal colour, drawn at no alpha`, zero);
      row.push(`${gaps} ${Math.round(stacked(pane) * 255)}/${Math.round(stacked(under) * 255)}`);
    }
    console.log(`${name}: terminal/gap alpha of 255 by pane gaps: ${row.join(", ")}`);
  }
}

console.log(`${checked} checks, ${failed} failed`);
process.exit(failed ? 1 : 0);
