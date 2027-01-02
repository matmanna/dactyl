// the top bar asks git where each tab is and watches for a switch, every list reads what it wrote
import { shared, setShared, watchFolder } from "herdr";
import { git } from "./dactyl-git.js";
import { folderName } from "./dactyl-bar.js";
import { PLACES, placeMode } from "./dactyl-tabplace.js";

const REX = /^rx[0-9a-f]{8}-/;

export class TabPlaces {
  constructor() {
    this.seen = new Map();
    this.watches = new Map();
    this.shown = new Map();
  }

  follow(spaces, panes, cx) {
    const on = Boolean(placeMode());
    const first = new Map();
    for (const p of panes) if (!first.has(p.tab)) first.set(p.tab, p);
    const out = new Map();
    const used = new Map();
    for (const space of on ? spaces : []) {
      // a rex server's folders are not ones git can be asked about from here
      if (REX.test(space.id)) continue;
      for (const tab of space.tabs ?? []) {
        const pane = first.get(tab.id);
        if (!pane?.cwd) continue;
        const machine = pane.terminal?.includes("/") ? pane.terminal.split("/")[0] : space.machine ?? null;
        const key = JSON.stringify([machine, pane.cwd, pane.branch ?? null]);
        const entry = this.seen.get(key) ?? { cwd: pane.cwd, on: machine };
        used.set(key, entry);
        if (!this.seen.has(key)) {
          this.seen.set(key, entry);
          this.look(entry, cx);
        }
        // the name before stays while git is asked, so a cd does not flash the program's
        const place = entry.done ? entry.place : this.shown.get(tab.id);
        if (place) out.set(tab.id, place);
      }
    }
    this.seen = used;
    this.shown = out;
    this.unwatch();
    const next = Object.fromEntries(out);
    if (JSON.stringify(next) !== JSON.stringify(shared(PLACES) ?? {})) setShared(PLACES, next);
  }

  unwatch() {
    const dirs = new Set([...this.seen.values()].map((e) => e.dir));
    for (const [dir, watch] of this.watches) {
      if (dirs.has(dir)) continue;
      this.watches.delete(dir);
      watch.pending?.cancel();
    }
  }

  look(entry, cx) {
    const asked = (entry.asked = (entry.asked ?? 0) + 1);
    cx.spawn(async (cx) => {
      const at = { cwd: entry.cwd, on: entry.on, timeout: 8000 };
      const found = await git(["rev-parse", "--show-toplevel", "--absolute-git-dir"], at).catch(() => null);
      const head = found?.code === 0 ? await git(["symbolic-ref", "--short", "-q", "HEAD"], at).catch(() => null) : null;
      if (asked !== entry.asked) return;
      const [top, dir] = found?.code === 0 ? found.stdout.split("\n") : [];
      entry.done = true;
      entry.place = top ? { folder: folderName(top), branch: head?.code === 0 ? head.stdout.trim() : null } : null;
      // only this computer's folders can be watched; elsewhere a switch shows at the next cd
      entry.dir = entry.on ? undefined : dir;
      if (entry.dir) this.watch(entry.dir, cx);
      cx.notify();
    });
  }

  watch(dir, cx) {
    if (this.watches.has(dir)) return;
    const watch = {};
    this.watches.set(dir, watch);
    const slashed = (p) => p.replace(/\\/g, "/");
    cx.spawn(async (cx) => {
      while (this.watches.get(dir) === watch) {
        watch.pending = watchFolder(dir);
        const paths = await watch.pending.catch(() => []);
        if (!paths.length) return;
        if (!paths.some((p) => [slashed(dir), `${slashed(dir)}/HEAD`].includes(slashed(p)))) continue;
        for (const entry of this.seen.values()) if (entry.dir === dir) this.look(entry, cx);
      }
    });
  }
}
