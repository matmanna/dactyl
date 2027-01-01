import { run, exec, notify, spaces, panes, terminals, focused, machines, agents, shared, setShared, openOverlay, closeOverlay, updates, checking, appHome, readTextFile } from "herdr";
import { snapshot, diffClosed, withoutTerminals, remember, reopenSteps, describe } from "./dactyl-undo.js";
import { toggle, settle } from "./dactyl-unread.js";
import { placeAt } from "./dactyl-status.js";
import { PROBE, parseProbe, fullscreenPlan, readyToUpdate } from "./dactyl-system.js";
import { onWindows } from "./dactyl-host.js";
import { checkUpdate, installUpdate } from "./dactyl-update.js";
import { askClose } from "./dactyl-close.js";
import { START, JOB, DONE, WATCHED } from "./dactyl-worktrees.js";
import { removeWorktree, renameWorktree } from "./dactyl-worktree-work.js";
import { FLOATS, add, drop, patch, allPlan, onePlan, keepSteps, layoutFor, floatKey } from "./dactyl-float.js";
import { layerOf, asFloats } from "./dactyl-layers.js";
import { setLayer } from "./dactyl-rexkeys.js";
import { pageCommand, pageDevtools, pageTool } from "./dactyl-web.js";
import { reveal } from "./dactyl-reveal.js";
import { refreshServers } from "./dactyl-rexhost.js";

export const UNDO = "dactyl.undo";
export const UNREAD = "dactyl.unread";
const CONFIRM = "dactyl.confirm";
// a held key comes again faster than a person presses twice
const REPEAT = 120;

const say = (title, body, level = "info") => notify({ title, body, level, timeout: 4000 });

function confirm(spec) {
  setShared(CONFIRM, { ...spec, at: Date.now() });
  run("mod.open", { name: "dactyl-confirm" });
}

export class ExtraCommands {
  constructor() {
    this.last = null;
    this.waiting = false;
    this.closed = 0;
  }

  observe() {
    if (checking()) return;
    const list = spaces();
    const snap = snapshot(list, panes(), terminals(), machines());
    const parked = new Set((shared(FLOATS) ?? []).map((f) => f.terminal));
    const gone = withoutTerminals(diffClosed(this.last, snap), parked);
    this.last = snap;
    if (gone.length) setShared(UNDO, remember(shared(UNDO), gone));
    const flags = shared(UNREAD) ?? {};
    const next = settle(flags, list);
    if (next !== flags) setShared(UNREAD, next);
    const floats = shared(FLOATS) ?? [];
    if (floats.length && snap.ready) {
      const live = new Set(terminals().map((t) => t.address));
      const kept = floats.filter((f) => live.has(f.terminal));
      if (kept.length !== floats.length) setShared(FLOATS, kept);
    }
  }

  undoClose() {
    const list = shared(UNDO) ?? [];
    const entry = list[list.length - 1];
    if (!entry) return say("Undo close", "Nothing closed to reopen");
    setShared(UNDO, list.slice(0, -1));
    const snap = snapshot(spaces(), panes(), terminals(), machines());
    const current = { spaces: new Set(snap.spaces.keys()), tabs: new Set(snap.tabs.keys()), live: new Set(terminals().map((t) => t.address)) };
    try {
      for (const [name, args] of reopenSteps(entry, current)) run(name, args);
      say("Reopened", describe(entry));
    } catch (e) {
      setShared(UNDO, list);
      say("Undo close failed", String(e?.message ?? e), "error");
    }
  }

  markUnread() {
    const id = focused()?.tab;
    if (id) setShared(UNREAD, toggle(shared(UNREAD), id));
  }

  async fullscreen() {
    if (onWindows()) return globalThis.window.toggle_fullscreen();
    let have = {};
    try { have = parseProbe((await exec("sh", ["-c", PROBE])).stdout); } catch {}
    const plan = fullscreenPlan(have);
    if (!plan) return say("Full screen", "No supported window manager found: niri, Hyprland, sway or wmctrl", "warning");
    try {
      const r = await exec(plan.cmd, plan.args);
      if (r.code !== 0) say("Full screen failed", (r.stderr || r.stdout).trim().split("\n")[0], "error");
    } catch (e) {
      say("Full screen failed", String(e?.message ?? e), "error");
    }
  }

  async installUpdate() {
    let own;
    try { own = await checkUpdate(); } catch (e) { return say("Could not check for updates", String(e?.message ?? e), "error"); }
    if (own?.available) return confirm({ title: "Install update", body: `Updates Dactyl ${own.installed} to ${own.latest}. Terminals keep running.`, label: "Update", command: "dactyl-topbar.update_go" });
    if (own) return say("Up to date", `Dactyl ${own.installed} is the latest version`, "success");
    const app = updates()?.app;
    if (app?.ready) return confirm({ title: "Install update", body: `Dactyl restarts into ${app.ready}. Terminals keep running.`, label: "Restart", command: "app.update" });
    if (app?.available) {
      run("app.download_update");
      return say("Update", `Downloading ${app.available}`);
    }
    say("Check for updates", "This copy of Dactyl was built from source, so it has no updates to install");
  }

  async updateGo() {
    if (this.updating) return say("Update", "Already updating");
    this.updating = true;
    say("Updating Dactyl", "Downloading the new version");
    try {
      await installUpdate();
    } finally {
      this.updating = false;
    }
  }

  relaunchWhenIdle() {
    if (this.waiting) {
      this.waiting = false;
      return say("Relaunch", "Cancelled");
    }
    const app = updates()?.app;
    if (!app?.ready) return say("Relaunch", "No downloaded update is waiting");
    confirm({ title: "Relaunch when idle", body: `Dactyl restarts into ${app.ready} once no agent is working.`, label: "Wait and restart", command: "dactyl-topbar.relaunch_go" });
  }

  relaunchGo(cx) {
    this.waiting = true;
    cx.spawn(async (cx) => {
      let quiet = 0;
      while (this.waiting) {
        await cx.sleep(2000);
        quiet = readyToUpdate(agents()) ? quiet + 1 : 0;
        if (quiet >= 2 && this.waiting) {
          this.waiting = false;
          run("app.update");
        }
      }
    });
    say("Relaunch", "Waiting for agents to finish");
  }

  openFloat(terminal) {
    const id = openOverlay({ kind: "window", key: floatKey(terminal), keep: true, width: 680, height: 440, layout: layoutFor(terminal) });
    setShared(FLOATS, patch(shared(FLOATS), terminal, { overlay: id, minimized: false }));
  }

  float() {
    const f = focused();
    const list = shared(FLOATS) ?? [];
    if (f?.terminal && !f.pane && list.some((x) => x.terminal === f.terminal)) return this.dock(f.terminal);
    if (!f?.pane || !f.terminal) return say("Float pane", "Focus a terminal pane first", "warning");
    const terminal = f.terminal;
    run("terminal.park", { terminal });
    setShared(FLOATS, add(list, terminal));
    try {
      this.openFloat(terminal);
    } catch (e) {
      run("terminal.keep", { terminal, place: "right" });
      setShared(FLOATS, drop(shared(FLOATS), terminal));
      say("Float pane failed", String(e?.message ?? e), "error");
    }
  }

  dock(terminal) {
    const f = (shared(FLOATS) ?? []).find((x) => x.terminal === terminal);
    if (f?.overlay) closeOverlay(f.overlay);
    for (const [name, args] of keepSteps(terminal, spaces().length)) run(name, args);
    setShared(FLOATS, drop(shared(FLOATS), terminal));
  }

  hide(terminal) {
    const f = (shared(FLOATS) ?? []).find((x) => x.terminal === terminal);
    if (f?.overlay) closeOverlay(f.overlay);
    setShared(FLOATS, patch(shared(FLOATS), terminal, { minimized: true, overlay: null }));
  }

  kill(terminal) {
    if (askClose("terminal.kill", { terminal })) return;
    const f = (shared(FLOATS) ?? []).find((x) => x.terminal === terminal);
    if (f?.overlay) closeOverlay(f.overlay);
    setShared(FLOATS, drop(shared(FLOATS), terminal));
  }

  // herdr-app aims pane and tab commands at what is under a floating window, so a focused one closes itself instead
  close(command) {
    const f = focused();
    if (f?.terminal && !f.pane && layerOf(terminals().find((t) => t.address === f.terminal))) return void askClose("terminal.kill", { terminal: f.terminal });
    if (f?.terminal && !f.pane && (shared(FLOATS) ?? []).some((x) => x.terminal === f.terminal)) return this.kill(f.terminal);
    askClose(command);
  }

  // what has the keyboard, else the tab, else the window
  closeNearest() {
    const held = Date.now() - this.closed < REPEAT;
    this.closed = Date.now();
    if (held) return;
    const f = focused();
    if (f?.pane || f?.terminal || panes().some((p) => p.focused)) this.close("pane.close");
    else if (spaces().length) this.close("tab.close");
    else askClose("window.close", {}, true);
  }

  async refresh() {
    setShared("dactyl.groups.rev", Date.now());
    const lost = await refreshServers();
    const away = [...machines().filter((m) => m.name && m.layout === "unavailable").map((m) => m.name), ...lost];
    say("Sessions refreshed", away.length ? `Not connected: ${away.join(", ")}` : undefined);
  }

  // the sidebar's menus, for the keyboard and the palette
  menu(kind) {
    const space = spaces().find((s) => s.active);
    if (!space) return say("Menu", "No session is open", "warning");
    let target = { id: space.id };
    if (kind === "tab") target = { id: space.tabs.find((t) => t.active)?.id, space: space.id };
    if (kind === "group") return this.groupMenu(space);
    openOverlay({ mod: "dactyl-menu", kind: "popup", frame: "none", width: 230, height: 420, at: placeAt(60, 60), props: { kind, target } });
  }

  async groupMenu(space) {
    let id = null;
    try { id = JSON.parse((await readTextFile(`${appHome()}/dactyl/groups.json`)) ?? "{}").of?.[space.id] ?? null; } catch {}
    if (!id) return say("Group menu", "This session is in no group");
    openOverlay({ mod: "dactyl-menu", kind: "popup", frame: "none", width: 230, height: 420, at: placeAt(60, 60), props: { kind: "group", target: { id } } });
  }

  // its own floating panes, and the tab's layers of scripts
  minimize(choose, cx) {
    const at = focused();
    const list = [...(shared(FLOATS) ?? []), ...asFloats(terminals(), at?.tab, at?.terminal)];
    if (!list.length) return say("Floating panes", "No floating pane");
    const layer = (t) => list.find((f) => f.terminal === t)?.layer;
    const plan = choose(list, at?.terminal);
    for (const t of plan.minimize) layer(t) ? setLayer(layer(t), "minimized", cx) : this.hide(t);
    for (const t of plan.restore) layer(t) ? setLayer(layer(t), "normal", cx) : this.openFloat(t);
  }

  worktrees(verb) {
    setShared(START, verb ? { verb, at: Date.now() } : null);
    run("mod.open", { name: "dactyl-worktrees" });
  }

  async worktreeGo(cx) {
    const job = shared(JOB);
    setShared(JOB, null);
    if (!job || Date.now() - job.at > 60000) return;
    let error = "";
    try { await (job.verb === "rename" ? renameWorktree : removeWorktree)(job, cx); } catch (e) { error = String(e?.message ?? e); }
    setShared(DONE, { at: job.at, error });
    if (error && shared(WATCHED) !== job.at) say(job.verb === "rename" ? `${job.branch} not renamed` : `Deleting ${job.title}`, error, "error");
  }

  leader(command) {
    const chord = command.slice("leader".length).replace(/^_/, "");
    setShared("dactyl.leader.start", { prefix: chord ? chord.replace(/-/g, "+") : "", at: Date.now() });
    run("mod.open", { name: "dactyl-leader" });
  }

  run(command, cx) {
    const guard = (p) => Promise.resolve(p).catch((e) => say("Dactyl", String(e?.message ?? e), "error"));
    if (command === "undo_close") this.undoClose();
    else if (command === "unread") this.markUnread();
    else if (command === "fullscreen") guard(this.fullscreen());
    else if (command === "close_window") askClose("window.close", {}, true);
    else if (command === "install_update") guard(this.installUpdate());
    else if (command === "update_go") guard(this.updateGo());
    else if (command === "relaunch_idle") this.relaunchWhenIdle();
    else if (command === "relaunch_go") this.relaunchGo(cx);
    else if (command === "close") this.closeNearest();
    else if (command === "close_pane") this.close("pane.close");
    else if (command === "close_tab") this.close("tab.close");
    else if (command === "refresh") guard(this.refresh());
    else if (command === "reveal_bar") reveal("bar");
    else if (command === "reveal_headers") reveal("headers");
    else if (command === "worktrees") this.worktrees();
    else if (command === "worktree_new") this.worktrees("new");
    else if (command === "worktree_rename") this.worktrees("rename");
    else if (command === "worktree_delete") this.worktrees("delete");
    else if (command === "worktree_go") cx.spawn((cx) => this.worktreeGo(cx));
    else if (command === "float") this.float();
    else if (command === "float_min") this.minimize(onePlan, cx);
    else if (command === "float_min_all") this.minimize(allPlan, cx);
    else if (command === "session_menu") this.menu("space");
    else if (command === "tab_menu") this.menu("tab");
    else if (command === "group_menu") this.menu("group");
    else if (command === "diagnostics") run("mod.open", { name: "dactyl-diagnostics" });
    else if (/^page_(reload|address|outside)$/.test(command)) cx.spawn((cx) => pageCommand(command.slice(5), cx));
    else if (command === "page_pick") guard(pageTool("pick"));
    else if (command === "page_screenshot") guard(pageTool("screenshot"));
    else if (command === "page_screenshot_full") guard(pageTool("screenshot", ["--full"]));
    else if (/^page_devtools(:|$)/.test(command)) guard(pageDevtools(command.slice(14) || undefined));
    else if (command.startsWith("page_tool:")) guard(pageTool("tool", [command.slice(10)]));
    else if (command === "quick_look") run("mod.open", { name: "dactyl-quicklook" });
    else if (command === "leader" || command.startsWith("leader_")) this.leader(command);
    else return false;
    return true;
  }
}
