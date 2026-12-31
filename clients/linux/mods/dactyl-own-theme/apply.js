// asks setup/import-theme.py, the one place that writes themes, and puts a theme on or takes it off
import { appHome, exec, layouts, notify, readTextFile, settings, setShared, shared, themes } from "herdr";
import { LOOKS, paletteOf } from "./dactyl-look.js";
import { storedThemes, wear } from "./dactyl-wear.js";
import { editJson } from "./dactyl-save.js";
import { themeTitle } from "./dactyl-themes.js";

const ASK_MS = 20000;
const BACK = "dactyl.look.back";

export const onGlass = () => LOOKS.includes(shared("layout")) && shared("layout") !== "dactyl";
export const mine = () => themes().filter((t) => /^dactyl-my-[a-z0-9][a-z0-9-]*$/.test(t.name));

// throws an Error with a field, or with wrong: { color: message }
export async function ask(request) {
  const updater = ((await readTextFile(`${appHome()}/dactyl/updater`)) ?? "").trim();
  const script = updater.replace(/update\.py$/, "import-theme.py");
  if (!script || script === updater) throw new Error("Dactyl's files were not found on this computer");
  const r = await exec("python3", ["-I", script, "--out", `${appHome()}/themes`, "--window", JSON.stringify(request)], { timeout: ASK_MS });
  let said = null;
  try { said = JSON.parse(r.stdout); } catch {}
  if (!said) throw new Error((r.stderr || "").trim().split("\n").pop() || "The theme could not be made");
  if (said.error) throw Object.assign(new Error(said.error), { field: said.field, wrong: said.wrong });
  return said;
}

async function until(cx, test, ms = 6000) {
  for (let waited = 0; waited < ms; waited += 100) {
    if (await test()) return true;
    await cx.sleep(100);
  }
  return false;
}

const halfOf = (light) => (light ? "light" : "dark");
const stock = (half) => (half === "light" ? "dactyl-light" : "dactyl");

async function halvesOf(name) {
  const stored = await storedThemes(shared("layout"));
  return ["light", "dark"].filter((h) => paletteOf(stored[h] ?? "") === name);
}

// made is what ask() said about the theme it wrote
export async function putOn(cx, made) {
  // the window looks at the themes folder a moment after a file is written
  const form = onGlass() ? made.name.replace(/^dactyl/, shared("layout")) : made.name;
  const same = (t) => ["background", "foreground", "accent"].every((k) => t.colors[k]?.slice(0, 7).toLowerCase() === made.colors[k].toLowerCase());
  const seen = await until(cx, () => themes().some((t) => t.name === made.name && same(t)) && themes().some((t) => t.name === form));
  if (!seen) throw new Error("The theme was saved, but the window did not find it");
  // an edit can make a dark theme light, and then its old half must let go of it
  for (const half of await halvesOf(made.name)) if (half !== halfOf(made.light)) await letGo(cx, made.name, half);
  const other = Boolean(settings()?.dark) === made.light;
  const system = (settings()?.appearance ?? "system") === "system";
  if (other && !system) {
    await editJson(`${appHome()}/settings.json`, (data) => ({ ...(data ?? {}), appearance: halfOf(made.light) }));
  }
  wear({ pick: made.name });
  await until(cx, async () => (await halvesOf(made.name)).length > 0);
  if (other && system) notify({ title: `${themeTitle(made.name)} is now your ${halfOf(made.light)} theme` });
}

async function letGo(cx, name, half) {
  wear({ pick: stock(half) });
  await until(cx, async () => !(await halvesOf(name)).includes(half));
}

// the window refuses a whole layout whose saved pair names a theme that is gone
async function letGoSaved(name, next) {
  for (const layout of layouts()) {
    const look = LOOKS.includes(layout) ? layout : "dactyl";
    const instead = (half) => {
      const form = next && next.light === (half === "light") ? next.name.replace(/^dactyl/, look) : null;
      return themes().some((t) => t.name === form) ? form : stock(half).replace(/^dactyl/, look);
    };
    for (const file of [`.state/${layout}`, layout]) {
      const path = `${appHome()}/layouts/${file}.json`;
      let pair;
      try { pair = JSON.parse(await readTextFile(path))?.theme; } catch { continue; }
      const halves = ["light", "dark"].filter((h) => paletteOf(String(pair?.[h] ?? "")) === name);
      if (halves.length) await editJson(path, (data) => ({ ...data, theme: { ...data.theme, ...Object.fromEntries(halves.map((h) => [h, instead(h)])) } }));
    }
  }
}

// next is what a renamed theme is called now
export async function takeAway(cx, name, next = null) {
  for (const half of await halvesOf(name)) await letGo(cx, name, half);
  // glass keeps the solid theme it stands in for
  const back = shared(BACK) ?? {};
  if (Object.values(back).includes(name)) setShared(BACK, Object.fromEntries(Object.entries(back).filter(([, v]) => v !== name)));
  if ((await halvesOf(name)).length) throw new Error("The theme is still in use");
  await letGoSaved(name, next);
  await ask({ do: "remove", name });
  await until(cx, () => !themes().some((t) => t.name === name), 3000);
}
