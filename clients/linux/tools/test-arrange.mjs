// run: node clients/linux/tools/test-arrange.mjs
import { readFileSync, writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const here = new URL("..", import.meta.url).pathname;
const src = readFileSync(`${here}shared/dactyl-arrange.js`, "utf8").replace(/^import .* from "herdr";$/m, "");
const file = join(mkdtempSync(join(tmpdir(), "arrange-")), "arrange.mjs");
writeFileSync(file, src);
const { arranged, LAYOUTS } = await import(file);

let bad = 0;
const check = (name, ok) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) bad++; };
const ids = (t) => t.children.map((n) => n.id).join(" ");
const node = (t, id) => (t.id === id ? t : (t.children ?? []).map((c) => node(c, id)).find(Boolean));

for (const name of LAYOUTS) {
  const tree = JSON.parse(readFileSync(`${here}layout/${name}.json`, "utf8"));
  check(`${name}: shipped as left and top`, arranged(tree, { side: "left", bar: "top" }) === null);
  check(`${name}: sidebar starts hidden, and is the first choice`, tree.options.sidebar.default === "hidden" && tree.options.sidebar.choices[0].value === "hidden" && node(tree, "sidebar").hidden === true);
  const gaps = tree.options.pane_gaps;
  const shipped = node(tree, "main").content.pane.gap;
  check(`${name}: every gap choice sets its own gap`, gaps.choices.every(({ value }) => {
    const gap = gaps.set[value]?.main?.content?.pane?.gap;
    return value === "off" ? gap <= 1 : gap === Number(value);
  }) && gaps.default === String(shipped));
  const moved = arranged(tree, { side: "right", bar: "bottom" });
  check(`${name}: sidebar goes last`, ids(moved) === "work sidebar");
  check(`${name}: bar goes last`, ids(node(moved, "work")) === "work-bottom work-body tabs");
  check(`${name}: margins swap`, node(moved, "sheet-right-margin").hidden && !node(moved, "sheet-left-margin").hidden);
  check(`${name}: applying twice changes nothing`, arranged(moved, { side: "right", bar: "bottom" }) === null);
  const back = arranged(moved, { side: "left", bar: "top" });
  check(`${name}: and back`, ids(back) === ids(tree) && ids(node(back, "work")) === ids(node(tree, "work")));
}
check("another layout is left alone", arranged({ children: [{ id: "main" }] }, { side: "right", bar: "top" }) === null);
process.exit(bad ? 1 : 0);
