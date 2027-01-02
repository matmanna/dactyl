// notices for a desktop that cannot show them (no notify-send), kept until the window is in front again,
// and the taking back of a question's notice once nothing is asked any more
import { shared, setShared, notify, window, checking, terminals, exec, appHome } from "herdr";
import { behind, repeat } from "./dactyl-repeat.js";
import { canNotifyOutside, onMac } from "./dactyl-desktop.js";

const KEY = "dactyl.notices.missed";
const NONE = "dactyl.notices.no_desktop";
const ASKING = "dactyl.notices.asking";
const KEPT = 5;

const list = () => (Array.isArray(shared(KEY)) ? shared(KEY) : []);
const about = (n) => n.action?.args?.terminal ?? null;

export const noDesktop = () => shared(NONE) === true;

// asked ahead of time: a toast that waited for the answer would be on screen, empty
export async function findDesktop() {
  const none = !(await canNotifyOutside());
  if (none !== noDesktop()) setShared(NONE, none);
}

// true once the terminal reports something other than blocked, or nothing, or is gone from this computer.
// an unlisted one of another machine, or an empty list, says nothing
export function answered(address, known = terminals()) {
  const t = known.find((x) => x.address === address);
  return t ? t.report?.state !== "blocked" : known.length > 0 && !address.includes("/");
}

export const noticeKey = (name) => String(name).replace(/[^\w.-]/g, "_");

const asking = () => (Array.isArray(shared(ASKING)) ? shared(ASKING) : []);

// whether the desktop notice now up for this terminal is about a question
export function asksOutside(address, asks) {
  const others = asking().filter((a) => a !== address);
  if (asks || others.length !== asking().length) setShared(ASKING, asks ? [...others, address] : others);
}

export function closeAnswered() {
  const open = asking();
  if (!open.length) return;
  const known = terminals();
  const over = open.filter((a) => answered(a, known));
  if (!over.length) return;
  setShared(ASKING, open.filter((a) => !over.includes(a)));
  // macos leaves one posted after this moment, which is a newer question
  const now = String(Date.now() / 1000);
  const scripts = `${appHome()}/mods/dactyl-toast`;
  for (const a of over) exec("sh", onMac() ? [`${scripts}/notify-mac.sh`, "--drop", a, now] : [`${scripts}/notify.sh`, "--drop", noticeKey(a)]).catch(() => {});
}

export function keepMissed({ title, body, level, icon, action, asks }) {
  const from = action?.args?.terminal;
  // a newer notice about an agent takes the older one's place
  const others = from ? list().filter((n) => about(n) !== from) : list();
  setShared(KEY, [...others, { title, body, level, icon, action, ...(asks && { asks }) }].slice(-KEPT));
}

export function showMissed() {
  const missed = list();
  if (!missed.length || !window()?.active) return;
  setShared(KEY, []);
  for (const { title, body, level, icon, action, asks } of missed) {
    if (asks && answered(asks)) continue;
    notify({ title: title ?? "Dactyl", body: body ?? "", level: level ?? "info", timeout: 15000, ...(icon && { icon }), ...(action && { action }) });
  }
}

export function watchMissed(cx) {
  if (checking()) return;
  cx.spawn(async (cx) => {
    await findDesktop();
    repeat(cx, 1000, showMissed, behind);
    // also while the window is minimized, which is when the notice is on the desktop
    repeat(cx, 1000, closeAnswered, () => false);
  });
}
