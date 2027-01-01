// the one notice, ever, that asks for a star on GitHub: on a later day than the first start, in a calm moment
import { appHome, readTextFile, writeTextFile, checking, exec, home, notify, panes, shared, window } from "herdr";
import { questions } from "./dactyl-system.js";
import { lightTheme } from "./dactyl-icons.js";
import { WELCOME } from "./dactyl-welcome.js";

export const REPO = "https://github.com/matmanna/dactyl";
const FIRST_MS = 180000;
const AGAIN_MS = 300000;
const SETTLE_MS = 3000;
const DAY = /^\d{4}-\d\d-\d\d$/;

const file = () => `${appHome()}/dactyl/star.json`;

export function localDay(at = new Date()) {
  const two = (n) => String(n).padStart(2, "0");
  return `${at.getFullYear()}-${two(at.getMonth() + 1)}-${two(at.getDate())}`;
}

// "record" the first day, "wait" for a later one, "due", or "never"
export function plan(state, today) {
  if (!state) return "record";
  if (state.shown || state.starred || !DAY.test(state.first)) return "never";
  // a clock that was moved back starts the count again
  if (today < state.first) return "record";
  return today > state.first ? "due" : "wait";
}

// throws when the file cannot be read or is damaged, and then nothing is shown
async function read() {
  const text = await readTextFile(file());
  const state = text === null ? null : JSON.parse(text);
  if (text !== null && (typeof state !== "object" || !state || Array.isArray(state))) throw new Error("star.json is damaged");
  return { text, state };
}

// refused when the file changed since it was read
const write = (state, text) => writeTextFile(file(), JSON.stringify(state, null, 2) + "\n", text);

async function next() {
  const { text, state } = await read();
  const today = localDay();
  const step = plan(state, today);
  if (step === "record") await write({ ...state, first: today }, text);
  return step;
}

const inFront = () => Boolean(window()?.active && window()?.visible) && shared("dactyl.notify")?.window !== false;

// in front, with no dialog, card, menu, welcome page or other notice open
async function calm() {
  if (!inFront() || panes().some((p) => p.mod === WELCOME)) return false;
  try {
    const r = await exec(...questions(home(), appHome()).status, { timeout: 8000 });
    return r.code === 0 && JSON.parse(r.stdout).overlays?.length === 0 && inFront();
  } catch {
    return false;
  }
}

// written before the notice appears, then read again: of two windows only the last writer goes on
async function claim(cx) {
  const { text, state } = await read();
  if (plan(state, localDay()) !== "due") return false;
  const by = `${Date.now()}-${Math.random()}`;
  await write({ ...state, shown: localDay(), by }, text);
  await cx.sleep(1000);
  return (await read()).state?.by === by;
}

export function watchStar(cx) {
  if (checking()) return;
  cx.spawn(async (cx) => {
    try {
      if ((await next()) === "never") return;
      await cx.sleep(FIRST_MS);
      for (let mine = false; ; await cx.sleep(AGAIN_MS)) {
        if (!inFront()) continue;
        const step = mine ? "due" : await next();
        if (step === "never") return;
        if (step !== "due" || !(await calm())) continue;
        await cx.sleep(SETTLE_MS);
        if (!mine) {
          if (!(await calm())) continue;
          if (!(await claim(cx))) return;
          mine = true;
        }
        if ((await read()).state?.starred) return;
        if (!(await calm())) continue;
        notify({
          title: "Star Dactyl on GitHub", body: "Any support is appreciated :)", level: "info", timeout: 15000,
          icon: `mods/dactyl-toast/star${lightTheme() ? "-light" : ""}.svg`, action: { name: "dactyl-topbar.star" },
        });
        return;
      }
    } catch {}
  });
}

export function openStar(cx) {
  cx.open_url(REPO);
  cx.spawn(async () => {
    try {
      const { text, state } = await read();
      const today = localDay();
      await write({ first: today, ...state, starred: today }, text);
    } catch {}
  });
}
