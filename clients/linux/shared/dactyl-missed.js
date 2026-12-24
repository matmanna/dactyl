// notices the desktop would not take, kept until the window is in front again
import { shared, setShared, notify, window, checking } from "herdr";

const KEY = "dactyl.notices.missed";
const KEPT = 5;

const list = () => (Array.isArray(shared(KEY)) ? shared(KEY) : []);
const about = (n) => n.action?.args?.terminal ?? null;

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
    for (;;) {
      await cx.sleep(1000);
      showMissed();
    }
  });
}
