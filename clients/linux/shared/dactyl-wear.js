// keeps the layout and the theme a matching pair. mods ask with wear(), the top bar carries it out,
// because it is still there after the asking popup closes and after a layout switch
import { run, shared, setShared, theme, themes, appHome, readTextFile } from "herdr";
import { LOOKS, planLook, mismatched, paletteOf } from "./dactyl-look.js";

const WANT = "dactyl.look.want";
const BACK = "dactyl.look.back";

export function wear(want) {
  if (!LOOKS.includes(shared("layout"))) {
    if (want.pick) run("app.theme", { name: want.pick });
    else run("layout.switch", { name: want.look });
    return;
  }
  setShared(WANT, { ...want, from: shared(WANT)?.plan, at: Date.now() });
}

export const wanted = () => shared(WANT);

export const shownTheme = () => {
  const t = theme();
  return themes().find((x) => ["background", "chrome", "foreground", "accent"].every((k) => x.colors[k] === t[k]))?.name;
};

// each layout keeps its own pair. a pick is kept beside the layout file and later folded into it,
// so the pick is read first: once it is gone, the file has it
export async function storedThemes(layout) {
  const read = async (file) => {
    try { return JSON.parse((await readTextFile(`${appHome()}/layouts/${file}.json`)) ?? "{}").theme; } catch { return undefined; }
  };
  const picked = await read(`.state/${layout}`);
  return { ...(await read(layout)), ...picked };
}

export async function settle(cx) {
  let want = shared(WANT);
  if (!want) {
    // a switch or a pick still under way looks mismatched for a moment
    await cx.sleep(700);
    if (shared(WANT) || !mismatched(shared("layout"), theme())) return;
    want = { at: Date.now() };
  }
  if (!want.plan) {
    const layout = want.from?.layout ?? shared("layout");
    const stored = want.from?.themes ?? await storedThemes(layout);
    const half = themes().find((x) => x.name === shownTheme())?.light ? "light" : "dark";
    const plan = planLook({ layout, themes: stored, back: shared(BACK) ?? {}, half }, want, themes());
    // a newer pick wins
    if ((shared(WANT)?.at ?? want.at) !== want.at) return;
    setShared(BACK, plan.back);
    want = { at: want.at, plan };
    setShared(WANT, want);
  }
  const { layout, themes: pair } = want.plan;
  let sent = -Infinity;
  for (let i = 0; i < 60 && Date.now() - want.at < 15000; i++) {
    if (shared(WANT)?.at !== want.at) return;
    const live = shared("layout");
    const have = await storedThemes(live);
    const send = (names) => {
      if (i - sent < 10) return;
      sent = i;
      for (const name of names) run("app.theme", { name });
    };
    if (live !== layout) {
      // glass keeps its own pair, so an opaque theme is taken out of it before leaving
      const stale = live === "dactyl" || i > 20 ? [] : ["light", "dark"].filter((h) => have[h] && paletteOf(have[h]) === have[h]);
      if (stale.length) send(stale.map((h) => (h === "light" ? `${live}-light` : live)));
      else if (i % 15 === 0) run("layout.switch", { name: layout });
    } else {
      // a theme is only sent once its layout is up, or it is stored in the one being left
      const off = ["light", "dark"].filter((h) => have[h] !== pair[h]);
      if (!off.length) break;
      send(off.map((h) => pair[h]));
    }
    await cx.sleep(100);
  }
  if (shared(WANT)?.at === want.at) setShared(WANT, null);
}
