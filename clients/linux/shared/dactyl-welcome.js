// the welcome page is a pane in a tab of its own. setup writes dactyl.first_run into a new app home, so a home that
// was already in use only shows it when asked
import { shared, setShared, openOverlay, checking, run, spaces, panes, machines } from "herdr";
import { drawnPanes } from "./dactyl-once.js";

export const WELCOME = "dactyl-welcome";
// { at, shrink }: the opening is on screen, and since when its picture shrinks
export const FILM = "dactyl.opening";
// { top, size }: where the page has its icon, from the top of the pane's content
export const LAND = "dactyl.welcome.icon";
// a pane's border and header
export const HEADER = 33;

const NAME = "Welcome";
// { layout, first }: the layout the top bar last started in
const RUN = "dactyl.welcome.run";
// set while the page is open, so that the next start knows it was left in the middle. "alone" when a session was made for it
const OPEN = "dactyl.welcome.open";
// the session that was made for the page
const MADE = "dactyl.welcome.made";
export const LONGEST = 6000;

let greeted = false;

const mine = () => panes().filter((p) => p.mod === WELCOME);
const spaceOf = (pane) => spaces().find((s) => s.tabs.some((t) => t.id === pane.tab));

async function until(cx, test, ms = 5000) {
  for (let waited = 0; waited < ms; waited += 20) {
    const got = test();
    if (got) return got;
    await cx.sleep(20);
  }
  return null;
}

const ready = (cx) => until(cx, () => machines()[0]?.layout === "ready", 120000);

export function filming() {
  const film = shared(FILM);
  return film && Date.now() - film.at < LONGEST ? film : null;
}

// the window had no session before the page, as on a first start
export const alone = () => shared(OPEN) === "alone";

// the opening still fills the window. what shows for a moment before it is there stays empty
export const covered = () => Boolean(filming()) && !filming().shrink;

// the picture that fills the window and shrinks into the page's icon
export function playOpening() {
  if (filming()) return;
  setShared(LAND, null);
  setShared(FILM, { at: Date.now() });
  openOverlay({ mod: "dactyl-opening", kind: "window", frame: "none", width: 1, height: 1, at: { x: 0, y: 0 } });
}

// shows the page that is open, or opens it. a new space comes with a terminal, which goes once the page is there
export async function openWelcome(cx) {
  if (!(await ready(cx))) return;
  const [open] = mine();
  if (open) return void run("pane.focus", { pane: open.pane });
  setShared(OPEN, spaces().length ? true : "alone");
  if (spaces().length) return void run("tab.new", { name: NAME, mod: WELCOME });
  run("space.new", { name: NAME });
  // another program can make a session at the same moment
  const made = await until(cx, () => spaces().find((s) => s.name === NAME && s.tabs.length));
  if (!made) return;
  setShared(MADE, made.id);
  const first = made.tabs[0].id;
  run("tab.new", { name: NAME, space: made.id, mod: WELCOME });
  if (await until(cx, () => mine().length) && panes().filter((p) => p.tab === first).length === 1) run("tab.close", { id: first, confirmed: true });
}

// the space that was made for the page goes by its folder again when it stays
function unname() {
  if (spaces().some((s) => s.id === shared(MADE) && s.name === NAME)) run("space.rename", { id: shared(MADE), name: "" });
  setShared(MADE, null);
}

// closes the page and shows the space given, or one that is there, or a new terminal
export async function leaveWelcome(cx, goal) {
  for (const pane of mine()) {
    const space = spaceOf(pane);
    if (!space) continue;
    const next = spaces().find((s) => s.id === goal) ?? spaces().find((s) => s.id !== space.id);
    const sole = panes().filter((p) => p.tab === pane.tab).length === 1;
    if (!sole) run("pane.close", { pane: pane.pane });
    else if (space.tabs.length > 1) {
      if (goal && next) run("space.select", { id: next.id });
      run("tab.close", { id: pane.tab, confirmed: true });
    } else if (next) {
      run("space.select", { id: next.id });
      run("space.close", { id: space.id, confirmed: true });
    } else {
      unname();
      run("tab.new", { space: space.id });
      if (await until(cx, () => spaceOf(pane)?.tabs.length > 1)) run("tab.close", { id: pane.tab, confirmed: true });
    }
  }
}

// a page that was open when Dactyl was last closed is not carried on with. the window may drop it by itself, and
// its session with it, a moment after the start
async function leftOpen(cx) {
  if (!(await ready(cx))) return;
  if (shared(OPEN) === "alone" && !shared(MADE)) setShared(MADE, spaces().find((s) => s.name === NAME)?.id);
  setShared(OPEN, null);
  await leaveWelcome(cx);
  unname();
  for (let i = 0, empty = 0; i < 50; i++) {
    empty = spaces().length ? 0 : empty + 1;
    if (empty > 5) return void run("space.new", {});
    await cx.sleep(100);
  }
}

// true for as long as the first start lasts. switching layouts starts the top bar again, with nothing left in memory,
// so another layout than last time means the window has been open all along
export function welcomeOnce(cx) {
  if (greeted) return true;
  if (checking()) return false;
  const before = shared(RUN);
  const now = shared("layout");
  const switched = Boolean(before) && before.layout !== now;
  const first = shared("dactyl.first_run") === true;
  greeted = first || (switched && before.first);
  setShared(RUN, { layout: now, first: greeted });
  if (!first) {
    if (!switched && shared(OPEN)) cx.spawn(leftOpen);
    return greeted;
  }
  setShared("dactyl.first_run", false);
  setShared(OPEN, true);
  playOpening();
  cx.spawn(openWelcome);
  return true;
}

// closing the page's tab, when it is the last one, would leave an empty window. call see from render
export class WelcomeWatch {
  see(cx) {
    const open = drawnPanes().some((p) => p.mod === WELCOME);
    if (this.open && !open && !checking()) {
      setShared(OPEN, null);
      cx.timer.after(300, () => (spaces().length ? unname() : run("space.new", {})));
    }
    this.open = open;
  }
}
