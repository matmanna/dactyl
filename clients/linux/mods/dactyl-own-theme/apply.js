// asks setup/import-theme.py, the one place that writes themes, and puts a theme on or takes it off
import { appHome, exec, readTextFile, settings, setShared, shared, themes } from "herdr";
import { LOOKS, paletteOf } from "./dactyl-look.js";
import { storedThemes, wear } from "./dactyl-wear.js";
import { editJson } from "./dactyl-save.js";

const ASK_MS = 20000;
const BACK = "dactyl.look.back";

export const onGlass = () => LOOKS.includes(shared("layout")) && shared("layout") !== "dactyl";
export const mine = () => themes().filter((t) => /^dactyl-my-/.test(t.name));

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
  if (Boolean(settings()?.dark) === made.light) {
    await editJson(`${appHome()}/settings.json`, (data) => ({ ...(data ?? {}), appearance: halfOf(made.light) }));
  }
  wear({ pick: made.name });
  if (LOOKS.includes(shared("layout"))) await until(cx, async () => (await halvesOf(made.name)).length > 0);
}

async function letGo(cx, name, half) {
  wear({ pick: stock(half) });
  if (LOOKS.includes(shared("layout"))) await until(cx, async () => !(await halvesOf(name)).includes(half));
}

export async function takeAway(cx, name) {
  for (const half of await halvesOf(name)) await letGo(cx, name, half);
  // glass keeps the solid theme it stands in for
  const back = shared(BACK) ?? {};
  if (Object.values(back).includes(name)) setShared(BACK, Object.fromEntries(Object.entries(back).filter(([, v]) => v !== name)));
  if ((await halvesOf(name)).length) throw new Error("The theme is still in use");
  await ask({ do: "remove", name });
  await until(cx, () => !themes().some((t) => t.name === name), 3000);
}
