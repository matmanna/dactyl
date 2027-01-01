// run: node clients/linux/tools/test-retry.mjs
// a render herdr-app cut off is asked for again, a limited number of times
import { fakeHost, fakeClock } from "./harness.mjs";

const reads = { spaces: 0, panes: 0, terminals: 0 };
globalThis.H = Object.fromEntries(Object.keys(reads).map((n) => [n, () => { reads[n]++; return []; }]));
const load = fakeHost();
const { retryRender, whole } = await load("dactyl-retry.js");
const { drawnPanes, drawnTerminals } = await load("dactyl-once.js");

let bad = 0;
const check = (name, got) => { console.log(`${name.padEnd(62)}${got ? "yes" : "NO"}`); if (!got) bad++; };
// steps the loop, then stops it
async function run(view, steps) {
  const done = new Error("done");
  let asked = 0, recovered = 0, at = 0, loop;
  const cx = { spawn: (f) => { loop = f(cx); }, notify: () => asked++, sleep: async () => { if (at === steps.length) throw done; steps[at++](view); } };
  retryRender(view, cx, () => recovered++);
  await loop.catch((e) => { if (e !== done) throw e; });
  return { asked, recovered };
}

const nothing = () => {};
const fine = await run({ cut: false }, [nothing, nothing]);
check("a view that renders is left alone", fine.asked === 0 && fine.recovered === 0);
const once = await run({ cut: true, lost: true }, [nothing, nothing, (v) => { v.cut = false; }, nothing]);
check("a cut render is asked for again, then recovered once", once.asked === 2 && once.recovered === 1);
const stuck = await run({ cut: true }, Array(30).fill(nothing));
check("one that never finishes stops being asked for", stuck.asked === 10);

// a view that is always on screen: a draw that is cut off never returns, which a throw stands in for
const clock = fakeClock();
const turn = () => new Promise((done) => setImmediate(done));
function screen(cuts) {
  const at = clock.now, view = {}, drawn = [], cx = { spawn: (f) => void f(cx), sleep: (ms) => new Promise((done) => clock.after(ms, done)), notify: () => show() };
  const show = () => {
    try {
      whole(view, cx, () => {
        drawn.push(clock.now - at);
        drawnPanes();
        drawnPanes();
        if (drawn.length <= cuts) throw new Error("cut");
      });
    } catch {}
  };
  return { show, drawn };
}
const pass = async (ms) => { for (let i = 0; i < ms; i += 50) { clock.pass(50); await turn(); } };
const steady = screen(0);
steady.show();
check("a draw asks the window for a list once", reads.panes === 1);
await turn();
await pass(5000);
check("a whole draw is not asked for again", steady.drawn.length === 1);
drawnPanes();
drawnPanes();
check("outside a draw every read is a new one", reads.panes === 3);
const cut = screen(2);
cut.show();
await turn();
const before = reads.terminals;
drawnTerminals();
drawnTerminals();
check("nor does a cut draw leave its lists behind", reads.terminals === before + 2);
await pass(5000);
check("a cut one is asked for again soon, then later", String(cut.drawn) === "0,100,300");
const never = screen(Infinity);
never.show();
await turn();
await pass(60000);
check("and not for ever", never.drawn.length === 11);
check("each cut is counted, with the time of the last", globalThis.dactylCuts.Object.times === 13 && globalThis.dactylCuts.Object.at > clock.now - 60000);

// a cut comes after 50 ms, and with 54 terminals one read of these takes up to 1.4 ms
const { draw } = await import("./drawn.mjs");
for (const [name, file] of [["the top bar", "topbar.js"], ["the sidebar", "sidebar.js"]]) {
  const show = await draw(file);
  const count = {};
  const host = globalThis.H;
  globalThis.H = { ...host, ...Object.fromEntries(["keys", "spaces", "panes", "terminals"].map((n) => [n, () => { count[n] = (count[n] ?? 0) + 1; return host[n](); }])) };
  show();
  globalThis.H = host;
  const most = Math.max(...Object.values(count));
  check(`${name} reads each list once for a draw`, count.keys === 1 && most === 1);
  if (most > 1) console.log(count);
}
process.exit(bad ? 1 : 0);
