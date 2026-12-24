// run: node clients/linux/tools/test-scroll.mjs
import { readFileSync, writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const shared = new URL("../shared/", import.meta.url).pathname;
const out = mkdtempSync(join(tmpdir(), "scroll-"));
writeFileSync(join(out, "package.json"), '{"type":"module"}');
for (const f of ["dactyl-scroll.js", "dactyl-motion.js"]) {
  writeFileSync(join(out, f), readFileSync(shared + f, "utf8").replace(/from "(herdr|gpui-base)"/g, 'from "./host.js"'));
}
writeFileSync(join(out, "host.js"), `
export const ScrollHandle = { new: () => ({}) };
export const layoutOptions = () => globalThis.world.options;
export const window = () => ({ visible: globalThis.world.visible }), layout = {}, run = () => {};
export const shared = () => null, setShared = () => {}, exec = async () => {}, checking = () => true;
`);
globalThis.world = { options: { reduce_motion: "off" }, visible: true };

let clock = 1000000;
Date.now = () => clock;
const timers = [];
let drawn = 0;
const cx = { notify() { drawn++; }, timer: { after: (ms, fn) => timers.push({ at: clock + ms, fn }) } };
const pass = (ms) => {
  const until = clock + ms;
  for (;;) {
    timers.sort((a, b) => a.at - b.at);
    if (!timers.length || timers[0].at > until) break;
    const t = timers.shift();
    clock = t.at;
    t.fn(cx);
  }
  clock = until;
};

const { Elastic, give, pushed, notched, CAP, WHEEL_CAP, QUIET, HOLD, BACK } = await import(join(out, "dactyl-scroll.js"));

let bad = 0;
const check = (name, ok) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) bad++; };

check("no push, no give", give(0, CAP) === 0 && give(-5, CAP) === 0);
const steps = [50, 100, 150, 200].map((x) => give(x, CAP));
check("it gives less the further it is pushed", steps.every((v, i) => i === 0 || v > steps[i - 1]) && steps[1] - steps[0] < steps[0] && steps[3] - steps[2] < steps[2] - steps[1]);
check("never past the cap, which is at most 48", give(1e9, CAP) <= CAP && CAP <= 48);

const long = { view: 200, content: 600 };
check("inside the bounds nothing is pushed", pushed({ ...long, top: 200 }, 30) === 0 && pushed({ ...long, top: 200 }, -30) === 0);
check("past the top", pushed({ ...long, top: 0 }, 30) === 1 && pushed({ ...long, top: 0 }, -30) === 0);
check("past the bottom", pushed({ ...long, top: 400 }, -30) === -1 && pushed({ ...long, top: 400 }, 30) === 0);
check("content shorter than its box does not bounce", pushed({ view: 200, content: 120, top: 0 }, 30) === 0 && pushed({ view: 200, content: 200, top: 0 }, -30) === 0);

const lines = (y) => ({ delta: { x: 0, y: y * 21 }, delta_lines: { x: 0, y }, touch_phase: "moved" });
const pixels = (y, touch_phase = "moved") => ({ delta: { x: 0, y }, touch_phase });
check("a wheel notch is told from a trackpad", notched(lines(3)) && !notched(pixels(12)) && !notched(lines(0.4)));

const top = { ...long, top: 0 };
const bottom = { ...long, top: 400 };
const fresh = () => { timers.length = 0; drawn = 0; clock += 5000; return new Elastic(null); };
const row = () => {
  const calls = [];
  const el = new Proxy({ calls }, { get: (t, n) => (n in t ? t[n] : (...a) => { calls.push([n, ...a]); return el; }) });
  return el;
};

{
  const e = fresh();
  const r = row();
  e.push(pixels(30), { ...long, top: 100 }, cx);
  e.rows([r]);
  check("normal scrolling draws nothing, starts nothing and leaves rows alone", drawn === 0 && timers.length === 0 && r.calls.length === 0);
  e.push(lines(3), top, cx);
  check("a notch gives a small bounce", e.pull > 0 && e.pull <= WHEEL_CAP);
  e.rows([r]);
  check("rows follow at once", r.calls.some((c) => c[0] === "top" && c[1] === e.pull) && r.calls.some((c) => c[0] === "transition" && c[2].duration === 1));
  pass(QUIET);
  const back = row();
  e.rows([back]);
  check("then spring back", e.pull === 0 && back.calls.some((c) => c[0] === "transition" && c[2].duration === BACK));
  pass(1000);
  const rest = row();
  e.rows([rest]);
  check("and settle with no timer left", e.phase === "rest" && timers.length === 0 && rest.calls.length === 0);
}
{
  const e = fresh();
  const seen = [];
  for (let i = 0; i < 6; i++) { e.push(pixels(-20), bottom, cx); seen.push(e.pull); clock += 16; }
  check("a trackpad stretches it further with every event", seen.every((v, i) => v < 0 && (i === 0 || v < seen[i - 1])) && -seen[5] <= CAP);
  check("with one timer, not one an event", timers.length === 1);
}
{
  const e = fresh();
  let t = 0;
  for (; t < 2000; t += 16) { e.push(pixels(3), top, cx); pass(16); }
  check("momentum does not hold it stretched", e.pull === 0 && e.phase === "rest" && timers.length === 0);
  pass(QUIET);
  e.push(pixels(20), top, cx);
  check("a new gesture after a pause bounces again", e.pull > 0);
}
{
  const e = fresh();
  e.push(pixels(40), top, cx);
  e.push(pixels(0, "ended"), top, cx);
  check("lifting the fingers lets go at once", e.phase === "back" && e.pull === 0);
  pass(HOLD);
  e.push(pixels(40), top, cx);
  e.push(pixels(-40), top, cx);
  check("scrolling the other way lets go", e.phase === "back" && e.pull === 0);
  pass(1000);
  check("and settles", e.phase === "rest" && timers.length === 0);
}
{
  const e = fresh();
  e.push(lines(3), { view: 200, content: 150, top: 0 }, cx);
  check("a short list never moves", e.pull === 0 && drawn === 0 && timers.length === 0);
  world.options = { reduce_motion: "on" };
  e.push(lines(3), top, cx);
  check("reduce motion: no bounce", e.pull === 0 && drawn === 0 && timers.length === 0);
  world.options = { reduce_motion: "off" };
  world.visible = false;
  e.push(lines(3), top, cx);
  check("hidden: no bounce", e.pull === 0 && timers.length === 0);
  world.visible = true;
  e.push(lines(3), top, cx);
  world.options = { reduce_motion: "on" };
  pass(1000);
  check("turned off mid bounce, it is at rest at once", e.phase === "rest" && e.pull === 0 && timers.length === 0);
}

process.exit(bad ? 1 : 0);
