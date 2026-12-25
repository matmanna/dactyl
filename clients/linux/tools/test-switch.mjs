// run: node clients/linux/tools/test-switch.mjs
import { check, fakeHost, finish } from "./harness.mjs";

const load = fakeHost();
let options = { reduce_motion: "off" };
globalThis.H = {
  theme: () => ({ accent: "a", accent_foreground: "f", dim: "d", hover: "h" }), layoutOptions: () => options, window: () => null, run: () => {},
  shared: () => null, setShared: () => {}, exec: async () => {}, checking: () => true,
};
const { switchControl, knobAt } = await load("dactyl-switch.js");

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
options = { reduce_motion: "on" };
check("reduce motion: it jumps", !moves(draw({ on: true })));

finish();
