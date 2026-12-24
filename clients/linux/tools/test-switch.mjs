// run: node clients/linux/tools/test-switch.mjs
import { readFileSync, writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const shared = new URL("../shared/", import.meta.url).pathname;
const out = mkdtempSync(join(tmpdir(), "switch-"));
writeFileSync(join(out, "package.json"), '{"type":"module"}');
for (const f of ["dactyl-switch.js", "dactyl-motion.js"]) {
  writeFileSync(join(out, f), readFileSync(shared + f, "utf8").replace(/from "(herdr|gpui-kit|gpui-base)"/g, 'from "./host.js"'));
}
writeFileSync(join(out, "host.js"), `
const make = () => {
  const node = { calls: [], kids: [] };
  const el = new Proxy(node, { get(t, name) {
    if (name in t) return t[name];
    if (name === "then" || typeof name === "symbol") return undefined;
    return (...a) => {
      if (name === "when") { if (a[0]) a[1](el); return el; }
      if (name === "child") t.kids.push(a[0]);
      else t.calls.push([name, ...a]);
      return el;
    };
  } });
  return el;
};
export const div = make, Checkbox = { new: make };
export const theme = () => ({ accent: "a", accent_foreground: "f", dim: "d", hover: "h" });
export const layoutOptions = () => globalThis.options;
export const shared = () => null, setShared = () => {}, exec = async () => {}, checking = () => true, window = () => null, layout = {}, run = () => {};
`);

globalThis.options = { reduce_motion: "off" };
const { switchControl, knobAt } = await import(join(out, "dactyl-switch.js"));

let bad = 0;
const check = (name, ok) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) bad++; };
const walk = (n, seen = []) => { seen.push(n); for (const k of n.kids) walk(k, seen); return seen; };
const call = (n, name) => n.calls.find((c) => c[0] === name);
const draw = (more) => switchControl({ id: "s", on: false, label: "Sound", ...more });
const moves = (el) => walk(el).some((n) => call(n, "transition"));

let got = null;
const off = draw({ onChange: (v) => (got = v) });
call(off, "on_change")[1](true, {});
check("a change reports the new value", got === true);
check("it is announced as a switch with its label and value", call(off, "role")[1] === "switch" && call(off, "accessibility_label")[1] === "Sound" && call(off, "checked")[1] === false);
check("it has a focus ring and is a tab stop", Boolean(call(off, "focus")) && call(off, "tab_stop")[1] === true);
check("the knob sits at the other end when on", knobAt(true) > knobAt(false) && walk(draw({ on: true })).some((n) => call(n, "left")?.[1] === knobAt(true)));
const dead = draw({ disabled: true, onChange: () => {} });
check("disabled takes no input", !call(dead, "on_change") && call(dead, "disabled")[1] === true && call(dead, "tab_stop")[1] === false);
check("it slides", moves(off));
globalThis.options = { reduce_motion: "on" };
check("reduce motion: it jumps", !moves(draw({ on: true })));

process.exit(bad ? 1 : 0);
