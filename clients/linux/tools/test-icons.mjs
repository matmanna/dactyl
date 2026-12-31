// run: node clients/linux/tools/test-icons.mjs
import { cpSync, existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join } from "node:path";

const client = new URL("../", import.meta.url).pathname;
const out = mkdtempSync(join(tmpdir(), "icons-"));
process.on("exit", () => rmSync(out, { recursive: true, force: true }));
writeFileSync(join(out, "package.json"), '{"type":"module"}');
for (const f of readdirSync(join(client, "shared"))) {
  writeFileSync(join(out, f), readFileSync(join(client, "shared", f), "utf8").replace(/from "(herdr|gpui-kit|gpui-base)"/g, 'from "./host.js"'));
}
writeFileSync(join(out, "host.js"), `
const make = () => { const el = new Proxy({}, { get: (_t, name) => (name === "then" || typeof name === "symbol" ? undefined : () => el) }); return el; };
export const div = make, svg = make;
export const image = (path) => { globalThis.drawn.push(path); return make(); };
export const settings = () => ({ zoom: globalThis.zoom });
export const theme = () => ({ chrome: "#17181B" }), terminals = () => [], shared = () => null, checking = () => true, window = () => null, appHome = () => "", readTextFile = async () => null;
export const machines = () => [], spaces = () => [], panes = () => [], setShared = () => null, openOverlay = () => null, run = () => null;
`);
cpSync(join(client, "icons"), join(out, "dactyl/icons"), { recursive: true });
execFileSync("python3", ["-I", join(client, "setup/small-icons.py"), join(out, "dactyl/icons")]);
const { tile, deck, stack, Recency } = await import(join(out, "dactyl-icons.js"));

let failed = 0;
const eq = (name, got, want) => {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (!ok) failed++;
  console.log(`${name.padEnd(62)}${ok ? "yes" : `NO  got ${JSON.stringify(got)} want ${JSON.stringify(want)}`}`);
};
const claude = { key: "claude", name: "claude" }, git = { key: "git", name: "git" }, astro = { key: "program", name: "astro" };
const draw = (zoom, what) => {
  globalThis.zoom = zoom;
  globalThis.drawn = [];
  what();
  return globalThis.drawn;
};

eq("at 100% a tile is the full file", draw(1, () => tile(claude, 20)), ["dactyl/icons/tiles/claude-code.svg"]);
eq("with no zoom set too", draw(undefined, () => tile(claude, 20)), ["dactyl/icons/tiles/claude-code.svg"]);
eq("zoomed in too", draw(2, () => tile(claude, 20)), ["dactyl/icons/tiles/claude-code.svg"]);
eq("at 50% it is the smallest copy", draw(0.5, () => tile(claude, 20)), ["dactyl/icons/small/12/tiles/claude-code.svg"]);

// the window draws a file at twice its stated height
const wrong = [], missing = [];
for (let z = 5; z < 10; z++) {
  for (const h of [18, 20, 22, 24, 28]) {
    const paths = draw(z / 10, () => { tile(claude, h); tile(astro, h); stack([git, claude], h); deck([git], h); });
    for (const p of paths) {
      if (!existsSync(join(out, p))) { missing.push(p); continue; }
      const ratio = (2 * Number(readFileSync(join(out, p), "utf8").match(/ height="([\d.]+)"/)[1])) / (h * z / 10);
      if (ratio < 1.88 || ratio > 3) wrong.push([p, h, z, ratio]);
    }
    for (const p of draw(z / 10, () => deck([claude, git, astro, null], h))) {
      if (!existsSync(join(out, p))) missing.push(p);
      if (!p.includes("/small/")) wrong.push([p, h, z]);
    }
  }
}
eq("every copy a zoomed-out window asks for exists", missing, []);
eq("and is two to three times the size it is drawn at", wrong, []);
// a program that was just focused waits a moment before it moves to the front
const recency = new Recency();
const timers = [];
const cx = { timer: { after: (_ms, fn) => timers.push(fn) }, notify() {} };
const shell = { key: "shell", shell: true };
const focusOn = (program) => [claude, shell].map((p) => ({ program: p, focused: p === program }));
const drawTabs = (tabs, now) => { for (const [id, on] of tabs) recency.order(id, focusOn(on), now); recency.schedule(cx); };
const fire = () => timers.splice(0).forEach((fn) => fn(cx));
drawTabs([["a", claude], ["b", claude]], 0);
eq("nothing waits at first", timers.length, 0);
drawTabs([["a", shell], ["b", claude]], 10);
eq("a newly focused program is drawn again after the hold", timers.length, 1);
fire();
eq("and is in front then", recency.order("a", focusOn(shell), 2000).programs[0].key, "shell");
drawTabs([["a", shell], ["b", shell]], 2010);
fire();
drawTabs([["a", shell]], 4000);
eq("a tab closed during the hold stops the redraws", timers.length, 0);

if (failed) process.exit(1);
