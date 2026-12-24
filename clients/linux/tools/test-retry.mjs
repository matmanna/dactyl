// run: node clients/linux/tools/test-retry.mjs
// a render herdr-app cut off is asked for again, a limited number of times
import { retryRender } from "../shared/dactyl-retry.js";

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
process.exit(bad ? 1 : 0);
