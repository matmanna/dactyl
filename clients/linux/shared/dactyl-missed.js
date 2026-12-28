// notices for a desktop that cannot show them (no notify-send), kept until the window is in front again
import { exec, shared, setShared, notify, window, checking } from "herdr";
import { behind, repeat } from "./dactyl-repeat.js";

const KEY = "dactyl.notices.missed";
const NONE = "dactyl.notices.no_desktop";
const KEPT = 5;

const list = () => (Array.isArray(shared(KEY)) ? shared(KEY) : []);
const about = (n) => n.action?.args?.terminal ?? null;

export const noDesktop = () => shared(NONE) === true;

// asked ahead of time: a toast that waited for the answer would be on screen, empty
export async function findDesktop() {
  const none = await exec("notify-send", ["--version"], { timeout: 5000 }).then((r) => r.code !== 0, () => true);
  if (none !== noDesktop()) setShared(NONE, none);
}

export function keepMissed({ title, body, level, icon, action }) {
  const from = action?.args?.terminal;
  // a newer notice about an agent takes the older one's place
  const others = from ? list().filter((n) => about(n) !== from) : list();
  setShared(KEY, [...others, { title, body, level, icon, action }].slice(-KEPT));
}

export function showMissed() {
  const missed = list();
  if (!missed.length || !window()?.active) return;
  setShared(KEY, []);
  for (const { title, body, level, icon, action } of missed) {
    notify({ title: title ?? "Dactyl", body: body ?? "", level: level ?? "info", timeout: 15000, ...(icon && { icon }), ...(action && { action }) });
  }
}

export function watchMissed(cx) {
  if (checking()) return;
  cx.spawn(async (cx) => {
    await findDesktop();
    repeat(cx, 1000, showMissed, behind);
  });
}
