// tabs into splits and panes back to tabs, one after the other
import { run, spaces, panes, focused, notify, setShared } from "herdr";
import { lastLine } from "./dactyl-command.js";
import { ask, tabIn, nameOn, unknown } from "./dactyl-movejob.js";
import { whyNotSplit, whyNotTab, serverOn, homeOf, nameOf, paneName, wasTab, boxesOf } from "./dactyl-pull.js";
import { treeOf } from "./dactyl-picture.js";
import { MOVING } from "./dactyl-notice.js";
import { whyNotInto, wholeTab, takers, whyNowhere } from "./dactyl-into.js";

export const UNDO_MOVE = "dactyl-topbar.undo_move";
const GO = "move_go:";
const WAY = { left: "left", right: "right", up: "above", down: "below" };
const KEPT = 5;
const LAST = "last";
// a move that takes longer is shown to be on its way
const SLOW = 500;

// a view that closes drops what it waits for, so the bar does the work
export const move = (job) => run(`dactyl-topbar.${GO}${JSON.stringify(job)}`);

// a tab let go on another one
export const joinTabs = (tab, onto) => move({ tab, way: "right", shown: onto, onto: true });

// the join command only takes a pane to go beside, so a dropped tab goes beside the one furthest right
async function rightmost(tab) {
  const own = panes().filter((p) => p.tab === tab && p.terminal);
  if (own.length > 1) {
    try {
      const boxes = Object.entries(boxesOf(await treeOf(tab), { x: 0, y: 0, w: 1, h: 1 }))
        .sort(([, a], [, b]) => b.x + b.w - a.x - a.w || b.h - a.h || a.y - b.y);
      for (const [id] of boxes) {
        const found = own.find((p) => p.terminal === id || p.terminal.endsWith(`/${id}`));
        if (found) return found.terminal;
      }
    } catch {}
  }
  return own.at(-1)?.terminal;
}

// a name given to the pane stays in sight on its tab
const called = (p) => (p.name && !wasTab(p.terminal).name ? p.name : undefined);

const say = (title, body, level = "info") => notify({ title, body, level, timeout: 4000 });
const closing = (name) => `${name || "Its session"} had no other tab and closed`;
// a Rex session without tabs goes on, and the sidebar only lists those with one
const emptied = (name, on) => (on.startsWith("rex:") ? `${name || "Its session"} has no tabs now. It stays on ${nameOn(on)}, not in the sidebar` : closing(name));
const lead = (tab) => panes().find((p) => p.tab === tab && p.terminal);

export class Moves {
  constructor(nav) {
    this.nav = nav;
    // the moves that can be taken back, and those still to come, in the order they were asked for
    this.undos = [];
    this.due = [];
    this.undone = [];
    this.count = 0;
    // one for each server: a slow one holds up no other
    this.lines = {};
  }

  get line() {
    return Promise.all(Object.values(this.lines));
  }

  // the tab in view goes beside the pane used before it, any other tab beside the pane in view
  splitTab(way, id) {
    const home = spaces().find((s) => (id ? s.tabs.some((t) => t.id === id) : s.active));
    const shown = home?.tabs.find((t) => t.active)?.id;
    const tab = id || shown;
    if (!tab) return say("Tab not moved", "No tab is open", "warning");
    const list = home.tabs.filter((t) => !t.settled).map((t) => t.id);
    const used = [...this.nav.list].reverse().filter((p) => p.tab !== tab && list.includes(p.tab) && panes().some((x) => x.pane === p.pane && x.terminal));
    const at = list.indexOf(tab);
    const beside = tab !== shown ? shown : used[0]?.tab ?? list[at - 1] ?? list[at + 1];
    if (!beside) return say("Tab not moved", "This session has no other tab", "warning");
    const last = used.find((p) => p.tab === beside)?.pane;
    const pane = panes().find((p) => p.pane === last) ?? lead(beside);
    move({ tab, way, beside: pane?.terminal, shown: beside });
  }

  partPane(id) {
    const pane = id || focused()?.pane;
    move({ pane, follow: true });
  }

  // the palette lists the sessions, and searches them
  pickSession(it) {
    if (!takers(it).length) return say("tab" in it ? "Tab not moved" : "Pane not moved", whyNowhere(it), "warning");
    setShared("dactyl.palette.start", { into: it, at: Date.now() });
    run("mod.open", { name: "dactyl-palette" });
  }

  add(job, cx) {
    // an undo waits for the move it takes back, which can still be on its way
    if (this.undone.includes(job.undo) || this.undos.some((u) => u.taken && u.n === job.undo)) return Promise.resolve();
    const it = job.undo ? this.take(job.undo) : { on: serverOn(homeOf(job.tab ?? panes().find((p) => p.pane === job.pane)?.tab)) };
    if (!it) return Promise.resolve(say("Not undone", "That move is too long ago", "warning"));
    if (!job.undo) this.due.push(it);
    // the first look at the layout is taken when the move before it is done
    const turn = (this.lines[it.on] ?? Promise.resolve()).then(() => this.shown(it, job, cx, job.undo ? this.back(it, cx) : this.go(job, cx, it)))
      .catch((e) => say(job.undo ? "Not undone" : "Not moved", String(e?.message ?? e), "error"))
      .then(() => {
        this.due = this.due.filter((d) => d !== it);
        if (job.key) setShared("dactyl.move.done", job.key);
      });
    this.lines[it.on] = turn;
    return turn;
  }

  // the move an undo is for. two quick presses are for two moves
  take(n) {
    const it = [...this.undos, ...this.due].filter((u) => (n === LAST ? !u.taken : u.n === n)).at(-1);
    if (it) it.taken = true;
    return it;
  }

  // on another server it can take a while, and then a notice says so until it is done
  async shown(it, job, cx, work) {
    if (!it.on) return work;
    let over = false;
    const wait = Math.max(Date.now(), this.waits ?? 0) + 1;
    this.waits = wait;
    cx.spawn(async (cx) => {
      await cx.sleep(SLOW);
      if (!over) notify({ title: job.undo ? "Undoing the move..." : "Moving...", body: `Waiting for ${nameOn(it.on)}`, level: "info", timeout: 120000, action: { name: `${MOVING}${wait}`, args: {} } });
    });
    try {
      return await work;
    } finally {
      over = true;
      this.waited = [...(this.waited ?? []), wait].slice(-9);
      setShared("dactyl.move.waited", this.waited);
    }
  }

  // whether the answer says it was done
  took(r, what, on) {
    if (r.code === 0) return true;
    if (!unknown(r)) throw new Error(lastLine(r));
    say(what, r.ended ? `No answer from ${nameOn(on)}` : `The connection to ${nameOn(on)} was lost`, "warning");
    return false;
  }

  swap({ pane, target }) {
    const [a, b] = [pane, target].map((id) => panes().find((p) => p.pane === id));
    if (!a || !b || a.tab !== b.tab) return false;
    run("pane.swap", { pane, target });
    return [a, b];
  }

  async go(job, cx, it) {
    const { tab, pane } = job;
    const { on } = it;
    if (job.into) return this.send(job, cx, it);
    if (job.target) {
      const both = this.swap(job);
      if (!both) return say("Panes not swapped", "That pane is closed", "warning");
      run("pane.focus", { pane });
      return this.told(`${paneName(both[0])} swapped with ${paneName(both[1])}`, it, { swap: job });
    }
    // a tab can close while the layout is read
    const beside = job.onto ? await rightmost(job.shown) : job.beside;
    const why = tab ? whyNotSplit(tab, job.shown) : whyNotTab(pane);
    if (why) return say(tab ? "Tab not moved" : "Pane not moved", why, "warning");
    const held = panes().find((p) => (tab ? p.tab === tab && p.terminal : p.pane === pane));
    if (tab && !panes().some((p) => p.tab === job.shown && p.terminal === beside)) return say("Tab not moved", "That pane is closed", "warning");
    const home = homeOf(held.tab);
    const inView = home.active ? home.tabs.find((t) => t.active && (t.id === tab || t.id === job.shown))?.id : undefined;
    const title = tab ? nameOf(tab) : paneName(held);
    const r = await ask(on, tab ? { do: "join", tab, way: WAY[job.way], beside } : { do: "part", terminal: held.terminal, after: job.after, label: called(held) });
    if (!this.took(r, `Not known if ${title} moved`, on)) return;
    const done = JSON.parse(r.stdout);
    const to = tabIn(on, done);
    const there = await this.until(cx, on, () => panes().find((p) => p.terminal === held.terminal && p.tab === to));
    if (job.onto && !inView) {
      if (home.active && focused()?.pane) run("pane.focus", { pane: focused().pane });
    } else if (tab || job.follow) {
      if (there) run("pane.focus", { pane: there.pane });
    } else {
      const stays = panes().find((p) => p.pane === job.back && p.tab !== to) ?? lead(job.shown);
      if (stays) run("pane.focus", { pane: stays.pane });
    }
    this.told(tab ? `${title} moved into the split` : `${title} moved to its own tab`, it, { undo: done.undo, show: job.onto && inView === tab ? tab : null });
  }

  // the view stays where it is, unless the session in view gives its last tab and closes
  async send(job, cx, it) {
    const { on } = it;
    const why = whyNotInto(job, job.into);
    if (why) return say(job.tab ? "Tab not moved" : "Pane not moved", why, "warning");
    const whole = wholeTab(job);
    const held = whole ? lead(whole) : panes().find((p) => p.pane === job.pane);
    const home = homeOf(held.tab);
    const title = whole ? nameOf(whole) : paneName(held);
    const closes = Boolean(whole) && home.tabs.length === 1;
    const shown = Boolean(whole) && home.active && home.tabs.some((t) => t.active && t.id === whole);
    const r = await ask(on, whole ? { do: "move", tab: whole, to: job.into } : { do: "part", terminal: held.terminal, label: called(held), to: job.into });
    if (!this.took(r, `Not known if ${title} moved`, on)) return;
    const done = JSON.parse(r.stdout);
    const to = tabIn(on, done);
    await this.until(cx, on, () => homeOf(to)?.id === job.into && panes().some((p) => p.tab === to));
    if (shown && closes) this.show(to);
    else if (home.active && focused()?.pane) run("pane.focus", { pane: focused().pane });
    const name = spaces().find((s) => s.id === job.into)?.name || "the other session";
    this.told(`${title} moved to ${name}`, it, { undo: done.undo, show: shown ? whole : null, into: job.into }, closes ? emptied(home.name, on) : undefined);
  }

  show(tab) {
    const home = homeOf(tab);
    if (!home) return;
    run("space.select", { id: home.id });
    run("tab.select", { id: tab });
  }

  told(title, it, undo, body) {
    // the last one undone is remembered over a restart, so no number comes twice
    const n = this.count = Math.max(this.count + 1, Date.now());
    this.undos = [...this.undos, Object.assign(it, { n, ...undo })].slice(-KEPT);
    notify({ title, ...(body ? { body } : {}), level: "info", timeout: 6000, action: { name: `${UNDO_MOVE}:${n}`, args: {} } });
  }

  // the window follows the layout a moment after it is written
  async until(cx, on, look) {
    for (let i = 0; i < (on ? 400 : 80); i++) {
      const got = look();
      if (got) return got;
      await cx.sleep(25);
    }
    return null;
  }

  async back(it, cx) {
    // it was not made after all, and that has been told
    if (!it.n) return;
    if (!this.undos.includes(it)) return say("Not undone", "That move is too long ago", "warning");
    let r;
    try {
      r = it.swap ? { code: this.swap(it.swap) ? 0 : 1, stderr: "changed since" } : await ask(it.on, { do: "undo", undo: it.undo });
    } finally {
      it.taken = false;
    }
    if (unknown(r)) return this.took(r, "Not known if the move was undone", it.on);
    const gone = r.code !== 0 && /session is closed/.test(r.stderr);
    const changed = gone || (r.code !== 0 && /changed since/.test(r.stderr));
    if (r.code !== 0) say("Not undone", gone ? "The session it came from is closed" : changed ? "Its panes have changed since" : lastLine(r), "warning");
    // a later move can be what changed them, and it can be undone first
    if (changed && this.undos.filter((u) => u.on === it.on).at(-1) !== it) return;
    this.undos = this.undos.filter((u) => u !== it);
    setShared("dactyl.move.undone", it.n);
    if (r.code !== 0) return;
    this.undone = [...this.undone, it.n].slice(-9);
    const { closed_sessions: [left] = [], renamed = {}, tabs = {} } = JSON.parse(r.stdout || "{}");
    for (const u of this.undos) {
      for (const [was, now] of Object.entries(renamed)) if (u.undo) u.undo = JSON.parse(JSON.stringify(u.undo).replaceAll(was, now));
      u.show = tabs[u.show] ?? u.show;
    }
    if (left !== undefined) say("Move undone", closing(left));
    if (!it.show) return;
    await this.until(cx, it.on, () => homeOf(it.show) && homeOf(it.show).id !== it.into);
    this.show(it.show);
  }

  run(command, cx) {
    const [name, id] = command.split(/:(.*)/s);
    const way = /^tab_split_(left|right|up|down)$/.exec(name)?.[1];
    if (way) this.splitTab(way, id);
    else if (name === "pane_to_tab") this.partPane(id);
    else if (name === "tab_to_session") this.pickSession({ tab: id || spaces().find((s) => s.active)?.tabs.find((t) => t.active)?.id });
    else if (name === "pane_to_session") this.pickSession({ pane: id || focused()?.pane });
    else if (name === "undo_move") cx.spawn((cx) => this.add({ undo: Number(id) || LAST }, cx));
    // a click on the notice of a move on its way
    else if (name === "move_wait") return true;
    else if (command.startsWith(GO)) cx.spawn((cx) => this.add(JSON.parse(command.slice(GO.length)), cx));
    else return false;
    return true;
  }
}
