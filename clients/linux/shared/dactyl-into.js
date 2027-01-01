// a tab or a pane held over the sidebar's sessions, to go into one of them
import { spaces, panes, shared, setShared } from "herdr";
import { away, whyNotTab } from "./dactyl-pull.js";

const HELD = "dactyl.into";
export const SAME = "It is in that session already";

// { tab or pane, home, over }. who holds it says what and from which session, and the sidebar says which one it is over
export const heldInto = () => shared(HELD) ?? null;
export function holdInto(next) {
  if (JSON.stringify(heldInto()) !== JSON.stringify(next)) setShared(HELD, next);
}

const tabOf = ({ tab, pane }, all) => tab ?? all.find((p) => p.pane === pane)?.tab;
const homeIn = (list, tab) => list.find((s) => s.tabs.some((t) => t.id === tab));

// the tab that moves as it is: one that is held, or the one of a pane that is alone in it
export function wholeTab(it, all = panes()) {
  const tab = tabOf(it, all);
  return it.tab || all.filter((p) => p.tab === tab).length === 1 ? tab : null;
}

// why it cannot leave its session, whichever it would go to
function whyStays(it, all, home) {
  if (!home) return it.tab ? "That tab is closed" : "That pane is closed";
  if (away(home)) return "Only sessions on this computer can give and take tabs";
  const whole = wholeTab(it, all);
  if (!whole) return whyNotTab(it.pane);
  return all.some((p) => p.tab === whole && p.terminal) ? null : "Only tabs with a terminal can move to another session";
}

function whyNotThere(there, home) {
  if (!there) return "That session is closed";
  if (away(there)) return "Only sessions on this computer can give and take tabs";
  return there.id === home.id ? SAME : null;
}

// why a tab or a pane cannot go into a session, or null
export function whyNotInto(it, into) {
  const all = panes(), list = spaces();
  const home = homeIn(list, tabOf(it, all));
  return whyStays(it, all, home) ?? whyNotThere(list.find((s) => s.id === into), home);
}

// the sessions it can go into
export function takers(it) {
  const all = panes(), list = spaces();
  const home = homeIn(list, tabOf(it, all));
  if (!home || list.length < 2 || whyStays(it, all, home)) return [];
  return list.filter((s, i) => list.findIndex((x) => x.id === s.id) === i && !whyNotThere(s, home));
}

// why there is nowhere to go
export function whyNowhere(it) {
  const all = panes(), list = spaces();
  const home = homeIn(list, tabOf(it, all));
  return whyStays(it, all, home) ?? list.map((s) => whyNotThere(s, home)).find((why) => why && why !== SAME) ?? "There is no other session";
}

// e is a move of the pointer measured against a session's rows. view is where the list shows, in window pixels
export function aimInto(id, e, view) {
  const held = heldInto();
  if (!held) return;
  if (e.pressed_button !== "left") return holdInto(null);
  const { x, y } = e.local_position;
  const shown = !view || (e.position.y >= view.y && e.position.y < view.y + view.height);
  if (shown && held.home !== id && x >= 0 && y >= 0 && x < e.bounds.width && y < e.bounds.height) holdInto({ ...held, over: id });
  else if (held.over === id) holdInto({ ...held, over: null });
}
