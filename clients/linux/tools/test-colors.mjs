// run: node clients/linux/tools/test-colors.mjs
import { readFileSync, writeFileSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const out = mkdtempSync(join(tmpdir(), "colors-"));
writeFileSync(join(out, "package.json"), '{"type":"module"}');
writeFileSync(join(out, "herdr.js"), ["appHome", "exec", "hc", "shared", "setShared", "terminals", "spaces", "panes", "theme", "checking"]
  .map((n) => `export const ${n} = (...a) => globalThis.H.${n}(...a);`).join("\n"));
for (const f of ["dactyl-colors.js", "dactyl-once.js"]) writeFileSync(join(out, f), readFileSync(new URL(`../shared/${f}`, import.meta.url), "utf8").replace('from "herdr"', 'from "./herdr.js"'));
const { TerminalColors, following, setFollowing } = await import(join(out, "dactyl-colors.js"));
rmSync(out, { recursive: true });

let failed = 0;
const eq = (name, got, want) => {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (!ok) failed++;
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${ok ? "" : ` got ${JSON.stringify(got)}`}`);
};

const store = {};
const now = { look: "#17181B", list: ["t1"] };
let ran = [];
globalThis.H = {
  appHome: () => "/app", checking: () => false,
  shared: (k) => store[k], setShared: (k, v) => { store[k] = v; },
  theme: () => ({ background: now.look, foreground: "#ECEDEF", accent: "#2F6FD6" }),
  terminals: () => now.list.map((address) => ({ address })),
  hc: async ([, address]) => { if (address === "t9") throw new Error("gone"); return { stdout: JSON.stringify({ pid: Number(address.slice(1)) + 100 }) }; },
  exec: async (_cmd, args) => { ran.push(args.slice(2).join(" ")); },
};
const colors = new TerminalColors();
const step = async (change = {}) => {
  Object.assign(now, change);
  ran = [];
  const tasks = [];
  colors.observe({ spawn: (f) => tasks.push(f()) });
  await Promise.all(tasks);
  return ran;
};

eq("terminals follow unless turned off", following(), true);
eq("a window that opens waits for the shells it finds", await step(), ["ready 101"]);
eq("nothing new, nothing sent", await step(), []);
eq("a new terminal waits for its shell", await step({ list: ["t1", "t2"] }), ["ready 102"]);
eq("charcoal clears every terminal at once", await step({ look: "#101010" }), ["now 101 102"]);
eq("only the see-through part changed", await step({ look: "#10101000" }), []);
eq("another machine's terminals are left alone", await step({ list: ["t1", "t2", "box/t1"] }), []);
eq("a terminal that ended meanwhile is skipped", await step({ list: ["t1", "t9"], look: "#FFFFFF" }), ["now 101"]);
setFollowing(false);
eq("turned off, a theme change leaves programs' colors", await step({ look: "#000000" }), []);
eq("turned off, so does a new terminal", await step({ list: ["t1", "t3"] }), []);
setFollowing(true);
eq("turned on, they follow right away", await step(), ["now 101 103"]);

process.exit(failed ? 1 : 0);
