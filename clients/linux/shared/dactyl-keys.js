import { panes, focused, run, terminalRows, settings, setShared } from "herdr";
import { cyclePane, newPane, bestFit, gridSize, NavHistory } from "./dactyl-nav.js";
import { ExtraCommands } from "./dactyl-extra.js";
import { RexActions } from "./dactyl-rexkeys.js";
import { Moves } from "./dactyl-moves.js";

const OVERLAYS = { host: "host", go_dir: "dir", insert_path: "path" };

function here() {
  const f = focused();
  if (!f) return null;
  const all = panes();
  const pane = f.pane ?? all.find((p) => p.focused)?.pane ?? null;
  const mine = all.filter((p) => p.tab === f.tab);
  return { f, pane, mine, info: mine.find((p) => p.pane === pane) ?? null };
}

function cellRatio() {
  const s = settings() ?? {};
  const line = Number(s.terminal_line_height) || 1;
  const cell = Number(s.terminal_cell_width) || 1;
  return 2.1 * (line / cell);
}

function autoDirection(info) {
  if (!info?.terminal) return "right";
  let read = null;
  try {
    const total = terminalRows(info.terminal, 0, 1)?.total ?? 0;
    read = total ? terminalRows(info.terminal, total - 1, 1) : null;
  } catch {}
  const { cols, rows } = gridSize(info.scroll, read);
  return bestFit(cols, rows, cellRatio());
}

export class KeyCommands {
  constructor() {
    this.nav = new NavHistory();
    this.extra = new ExtraCommands();
    this.rex = new RexActions();
    this.moves = new Moves(this.nav);
  }

  observe() {
    const f = focused();
    if (f?.pane) this.nav.observe({ space: f.space, tab: f.tab, pane: f.pane });
    this.extra.observe();
  }

  split(direction, first, cx) {
    const at = here();
    if (!at?.pane) return;
    const before = at.mine.map((p) => p.pane);
    run("pane.split", { direction, pane: at.pane });
    if (!first) return;
    const place = () => {
      const made = newPane(before, panes().filter((p) => p.tab === at.f.tab).map((p) => p.pane));
      if (made) run("pane.swap", { pane: made, target: at.pane });
      return Boolean(made);
    };
    if (place()) return;
    cx.spawn(async (cx) => {
      for (let i = 0; i < 25; i++) {
        await cx.sleep(40);
        if (place()) return;
      }
    });
  }

  cycle(step) {
    const at = here();
    if (!at) return;
    const next = cyclePane(at.mine.map((p) => p.pane), at.pane, step);
    if (next) run("pane.focus", { pane: next });
  }

  travel(by) {
    const alive = new Set(panes().map((p) => p.pane));
    const to = by < 0 ? this.nav.back(alive) : this.nav.forward(alive);
    if (!to) return;
    const f = focused();
    if (f?.space !== to.space) run("space.select", { id: to.space });
    if (f?.tab !== to.tab) run("tab.select", { id: to.tab });
    run("pane.focus", { pane: to.pane });
  }

  run(command, cx) {
    if (command === "split_left") this.split("right", true, cx);
    else if (command === "split_up") this.split("down", true, cx);
    else if (command === "split_auto") this.split(autoDirection(here()?.info), false, cx);
    else if (command === "pane_next") this.cycle(1);
    else if (command === "pane_prev") this.cycle(-1);
    else if (command === "back") this.travel(-1);
    else if (command === "forward") this.travel(1);
    else if (command === "go") {
      setShared("dactyl.palette.start", { query: "@", at: Date.now() });
      run("mod.open", { name: "dactyl-palette" });
    } else if (OVERLAYS[command]) {
      setShared("dactyl.go.mode", { mode: OVERLAYS[command], at: Date.now() });
      run("mod.open", { name: "dactyl-go" });
    } else return this.moves.run(command, cx) || this.rex.run(command, cx) || this.extra.run(command, cx);
    return true;
  }
}
