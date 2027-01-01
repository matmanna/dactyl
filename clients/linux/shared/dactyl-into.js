// a tab or a pane held over the sidebar's sessions, to go into one of them
import { spaces, panes, shared, setShared } from "herdr";
import { whyNotTab } from "./dactyl-pull.js";
import { serverIdOf } from "./dactyl-rexhost.js";

const HELD = "dactyl.into";
const FAR = 24;
const WAITS = 1000;
export const SAME = "It is in that session already";

// { tab or pane, home, over, seen, dropped }. the holder sets what and its home, the sidebar what it is over and has drawn as the target
// a drop that was not drawn soon, as in a window that was hidden, would surprise later
export const staleInto = () => Boolean(shared(HELD)?.dropped) && !(Math.abs(Date.now() - shared(HELD).dropped) < WAITS);
export const markedInto = () => (staleInto() ? null : shared(HELD) ?? null);
export const heldInto = () => (markedInto()?.dropped ? null : markedInto());
export function holdInto(next) {
  if (JSON.stringify(heldInto()) !== JSON.stringify(next)) setShared(HELD, next);
}

export function clearInto() {
  if (shared(HELD)) setShared(HELD, null);
}

const jobOf = ({ tab, pane, over }) => (tab ? { tab, into: over } : { pane, into: over });

// begins a hold. returns the move of the drop before it, if that still waits to be drawn
export function startInto(it, home) {
  const before = markedInto();
  setShared(HELD, { ...it, home, over: null });
  return before?.dropped ? jobOf(before) : null;
}

// what a release does: the move, or null. a session not drawn as the target yet gets it once it is, unless the pointer hardly moved
export function dropInto(moved = FAR) {
  const held = heldInto();
  const ready = Boolean(held?.over) && held.seen === held.over;
  if (held?.over && !ready && moved >= FAR) setShared(HELD, { ...held, dropped: Date.now() });
  else holdInto(null);
  return ready ? jobOf(held) : null;
}

// the sidebar has drawn a session as the target. returns the move that waited for it
export function seenInto(over) {
  const held = markedInto();
  if (!held || held.over !== over) return null;
  if (!held.dropped) holdInto({ ...held, seen: over });
  else setShared(HELD, null);
  return held.dropped ? jobOf(held) : null;
}

const tabOf = ({ tab, pane }, all) => tab ?? all.find((p) => p.pane === pane)?.tab;
const homeIn = (list, tab) => list.find((s) => s.tabs.some((t) => t.id === tab));

// the tab that moves as it is: one that is held, or the one of a pane that is alone in it
export function wholeTab(it, all = panes()) {
  const tab = tabOf(it, all);
  return it.tab || all.filter((p) => p.tab === tab).length === 1 ? tab : null;
}

const closed = (it) => ("tab" in it ? (it.tab ? "That tab is closed" : "No tab is open") : it.pane ? "That pane is closed" : "No pane is in view");

// why it cannot leave its session, whichever it would go to
function whyStays(it, all) {
  const whole = wholeTab(it, all);
  if (!whole) return whyNotTab(it.pane);
  return all.some((p) => p.tab === whole && p.terminal) ? null : "Only tabs with a terminal can move to another session";
}

const LATER = { machine: "This does not work on another machine yet", rex: "This does not work in Rex sessions yet" };

function whyNotThere(there, home) {
  if (!there) return "That session is closed";
  if (there.id === home.id) return SAME;
  const [from, to] = [home, there].map((s) => ({ machine: s.machine || "", rex: serverIdOf(s) || "" }));
  if (from.machine !== to.machine) return "Programs cannot move between machines";
  if (from.rex !== to.rex) return from.rex && to.rex ? "Programs cannot move between Rex servers" : "Programs cannot move between Rex and Dactyl";
  return from.rex ? LATER.rex : from.machine ? LATER.machine : null;
}

// why a tab or a pane cannot go into a session, or null
export function whyNotInto(it, into) {
  const all = panes(), list = spaces();
  const home = homeIn(list, tabOf(it, all));
  return home ? whyNotThere(list.find((s) => s.id === into), home) ?? whyStays(it, all) : closed(it);
}

// the sessions it can go into
export function takers(it) {
  const all = panes(), list = spaces();
  const home = homeIn(list, tabOf(it, all));
  if (!home) return [];
  const open = list.filter((s, i) => list.findIndex((x) => x.id === s.id) === i && !whyNotThere(s, home));
  return open.length && !whyStays(it, all) ? open : [];
}

// why there is nowhere to go
export function whyNowhere(it) {
  const all = panes(), list = spaces();
  const home = homeIn(list, tabOf(it, all));
  if (!home) return closed(it);
  const why = list.map((s) => whyNotThere(s, home)).filter((x) => x !== SAME);
  if (!why.length) return "There is no other session";
  return why.includes(null) ? whyStays(it, all) : why.find((x) => Object.values(LATER).includes(x)) ?? why[0];
}

// e is a move of the pointer measured against a session's rows. view is where the list shows, in window pixels
export function aimInto(id, e, view) {
  const held = heldInto();
  if (!held) return;
  if (e.pressed_button !== "left") return holdInto(null);
  const { x, y } = e.local_position;
  const shown = !view || (e.position.y >= view.y && e.position.y < view.y + view.height);
  const on = shown && held.home !== id && x >= 0 && y >= 0 && x < e.bounds.width && y < e.bounds.height;
  if (on !== (held.over === id)) holdInto({ ...held, over: on ? id : null, seen: null });
}
