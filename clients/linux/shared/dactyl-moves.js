// tabs into splits and panes back to tabs, one after the other
import { run, spaces, panes, focused, notify, setShared } from "herdr";
import { dactyl, dactylWith, lastLine } from "./dactyl-command.js";
import { whyNotSplit, whyNotTab, homeOf, nameOf, paneName, wasTab } from "./dactyl-pull.js";
import { whyNotInto, wholeTab, takers, whyNowhere } from "./dactyl-into.js";

export const UNDO_MOVE = "dactyl-topbar.undo_move";
const GO = "move_go:";
const WAY = { left: "left", right: "right", up: "above", down: "below" };
const KEPT = 5;
// looked up when its turn comes, so two quick presses take back two moves
const LAST = "last";

// a view that closes drops what it waits for, so the bar does the work
export const move = (job) => run(`dactyl-topbar.${GO}${JSON.stringify(job)}`);

// a name given to the pane stays in sight on its tab
const called = (p) => (p.name && !wasTab(p.terminal).name ? [`--label=${p.name}`] : []);
const placed = ({ after }) => (after === undefined ? [] : after === null ? ["--index=1"] : [`--after=window:${after}`]);

const say = (title, body, level = "info") => notify({ title, body, level, timeout: 4000 });
const closing = (name) => `${name || "Its session"} had no other tab and closed`;
const lead = (tab) => panes().find((p) => p.tab === tab && p.terminal);

export class Moves {
  constructor(nav) {
    this.nav = nav;
    this.undos = [];
    this.count = 0;
    this.line = Promise.resolve();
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
    // the first look at the layout is taken when the move before it is done
    this.line = this.line.then(() => (job.undo ? this.back(job.undo, cx) : this.go(job, cx))).catch((e) => say(job.undo ? "Not undone" : "Not moved", String(e?.message ?? e), "error"))
      .then(() => { if (job.key) setShared("dactyl.move.done", job.key); });
    return this.line;
  }

  swap({ pane, target }) {
    const [a, b] = [pane, target].map((id) => panes().find((p) => p.pane === id));
    if (!a || !b || a.tab !== b.tab) return false;
    run("pane.swap", { pane, target });
    return [a, b];
  }

  async go(job, cx) {
    const { tab, pane } = job;
    if (job.into) return this.send(job, cx);
    if (job.target) {
      const both = this.swap(job);
      if (!both) return say("Panes not swapped", "That pane is closed", "warning");
      run("pane.focus", { pane });
      return this.told(`${paneName(both[0])} swapped with ${paneName(both[1])}`, { swap: job });
    }
    const why = tab ? whyNotSplit(tab, job.shown) : whyNotTab(pane);
    if (why) return say(tab ? "Tab not moved" : "Pane not moved", why, "warning");
    const held = panes().find((p) => (tab ? p.tab === tab && p.terminal : p.pane === pane));
    if (tab && !panes().some((p) => p.tab === job.shown && p.terminal === job.beside)) return say("Tab not moved", "That pane is closed", "warning");
    const title = tab ? nameOf(tab) : paneName(held);
    const r = await dactyl(tab
      ? ["window", "join", `window:${tab}`, WAY[job.way], `block:${job.beside}`, "--json"]
      : ["block", "part", `block:${held.terminal}`, ...placed(job), ...called(held), "--json"], { timeout: 15000 });
    if (r.code !== 0) throw new Error(lastLine(r));
    const done = JSON.parse(r.stdout);
    const to = done.window_id.replace(/^window:/, "");
    const there = await this.until(cx, () => panes().find((p) => p.terminal === held.terminal && p.tab === to));
    if (tab || job.follow) {
      if (there) run("pane.focus", { pane: there.pane });
    } else {
      const stays = panes().find((p) => p.pane === job.back && p.tab !== to) ?? lead(job.shown);
      if (stays) run("pane.focus", { pane: stays.pane });
    }
    this.told(tab ? `${title} moved into the split` : `${title} moved to its own tab`, { undo: done.undo });
  }

  // the view stays where it is, unless the session in view gives its last tab and closes
  async send(job, cx) {
    const why = whyNotInto(job, job.into);
    if (why) return say(job.tab ? "Tab not moved" : "Pane not moved", why, "warning");
    const whole = wholeTab(job);
    const held = whole ? lead(whole) : panes().find((p) => p.pane === job.pane);
    const home = homeOf(held.tab);
    const title = whole ? nameOf(whole) : paneName(held);
    const closes = Boolean(whole) && home.tabs.length === 1;
    const shown = Boolean(whole) && home.active && home.tabs.some((t) => t.active && t.id === whole);
    const r = await dactyl([...(whole ? ["window", "move", `window:${whole}`] : ["block", "part", `block:${held.terminal}`, ...called(held)]), `--to=session:${job.into}`, "--json"], { timeout: 15000 });
    if (r.code !== 0) throw new Error(lastLine(r));
    const done = JSON.parse(r.stdout);
    const to = done.window_id.replace(/^window:/, "");
    await this.until(cx, () => homeOf(to)?.id === job.into && panes().some((p) => p.tab === to));
    if (shown && closes) this.show(to);
    else if (home.active && focused()?.pane) run("pane.focus", { pane: focused().pane });
    const name = spaces().find((s) => s.id === job.into)?.name || "the other session";
    this.told(`${title} moved to ${name}`, { undo: done.undo, show: shown ? whole : null }, closes ? closing(home.name) : undefined);
  }

  show(tab) {
    const home = homeOf(tab);
    if (!home) return;
    run("space.select", { id: home.id });
    run("tab.select", { id: tab });
  }

  told(title, undo, body) {
    // the last one undone is remembered over a restart, so no number comes twice
    const n = this.count = Math.max(this.count + 1, Date.now());
    this.undos = [...this.undos, { n, ...undo }].slice(-KEPT);
    notify({ title, ...(body ? { body } : {}), level: "info", timeout: 6000, action: { name: `${UNDO_MOVE}:${n}`, args: {} } });
  }

  // the window follows the layout a moment after it is written
  async until(cx, look) {
    for (let i = 0; i < 80; i++) {
      const got = look();
      if (got) return got;
      await cx.sleep(25);
    }
    return null;
  }

  async back(n, cx) {
    const it = n === LAST ? this.undos.at(-1) : this.undos.find((u) => u.n === n);
    if (!it) return say("Not undone", "That move is too long ago", "warning");
    const r = it.swap ? { code: this.swap(it.swap) ? 0 : 1, stderr: "changed since" } : await dactylWith(JSON.stringify(it.undo), ["window", "restore", "--json"], { timeout: 15000 });
    const gone = r.code !== 0 && /session is closed/.test(r.stderr);
    const changed = gone || (r.code !== 0 && /changed since/.test(r.stderr));
    if (r.code !== 0) say("Not undone", gone ? "The session it came from is closed" : changed ? "Its panes have changed since" : lastLine(r), "warning");
    // a later move can be what changed them, and it can be undone first
    if (changed && this.undos.at(-1) !== it) return;
    this.undos = this.undos.filter((u) => u !== it);
    setShared("dactyl.move.undone", it.n);
    if (r.code !== 0) return;
    const [left] = JSON.parse(r.stdout || "{}").closed_sessions ?? [];
    if (left !== undefined) say("Move undone", closing(left));
    if (!it.show) return;
    const from = it.undo.sent.to;
    await this.until(cx, () => homeOf(it.show) && homeOf(it.show).id !== from);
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
    else if (command.startsWith(GO)) cx.spawn((cx) => this.add(JSON.parse(command.slice(GO.length)), cx));
    else return false;
    return true;
  }
}
