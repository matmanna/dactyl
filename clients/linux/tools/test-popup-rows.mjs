// run: node clients/linux/tools/test-popup-rows.mjs
// every shipped theme: a hovered and a selected popup row can be told from the popup itself
import { readFileSync, readdirSync, writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const here = new URL("..", import.meta.url).pathname;
const out = mkdtempSync(join(tmpdir(), "rows-"));
writeFileSync(join(out, "package.json"), '{"type":"module"}');
writeFileSync(join(out, "look.js"), readFileSync(`${here}shared/dactyl-look.js`, "utf8"));
const { onPopover, standsOut } = await import(join(out, "look.js"));

let bad = 0;
const check = (name, ok) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) bad++; };
check("a see-through fill counts for as much as it covers", standsOut("#FFFFFF00", "#000000") === 0 && standsOut("#FFFFFF80", "#000000") === 128);

for (const file of readdirSync(`${here}theme`).filter((f) => f.endsWith(".json"))) {
  const t = JSON.parse(readFileSync(`${here}theme/${file}`, "utf8")).colors;
  const got = onPopover(t);
  const [hover, selected, current] = [got.hover, got.selected, got.current].map((c) => standsOut(c, t.popover));
  const kept = (key, least) => standsOut(t[key], t.popover) < least || got[key] === t[key];
  check(`${file.slice(0, -5)}: hover ${hover}, selected ${selected}`, hover >= 8 && selected >= 12 && current >= 12 && selected > hover);
  check(`${file.slice(0, -5)}: what already showed is unchanged`, kept("hover", 8) && kept("selected", 12) && got.raised === t.raised && (standsOut(t.raised, t.popover) < 12 || got.current === t.raised));
}

process.exit(bad ? 1 : 0);
