import { View, div, svg } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { theme, run, closeOverlay, props, spaces, panes, exec, home, appHome, readTextFile, notify, shared, setShared, terminals, checking, settings } from "herdr";
import { newField, field } from "./dactyl-field.js";
import { scoreEntry } from "./dactyl-match.js";
import { START, JOB, DONE, WATCHED, parseWorktrees, parseBranches, validBranch, nameProblem, folderFor, folderAfter, addArgs, worktreeAt, sessionsIn, sessionsByWorktree, renameRefusal, deleteRefusal, titleOf, changes, gitError, settingBase, usesWorktrunk } from "./dactyl-worktrees.js";
import { onlyHere, inUse, markAway, placeOf, shownPlace, realFolder } from "./dactyl-worktree-work.js";
import { Held } from "./dactyl-held.js";
import { worktrunkPath } from "./dactyl-worktrunk.js";
import { git, STATUS, readPrograms, checkoutPrograms, branchPrograms } from "./dactyl-git.js";
import { runningName, listed } from "./dactyl-close.js";
import { tilde, folderName } from "./dactyl-bar.js";
import { samePath } from "./dactyl-paths.js";
import { onWindows } from "./dactyl-host.js";
import { Appear } from "./dactyl-motion.js";
import { ListBar } from "./dactyl-scrollbar.js";
import { bindTabs, onTab } from "./dactyl-tabs.js";
import { onPopover, popupCard } from "./dactyl-look.js";
import { escButton } from "./dactyl-button.js";
import { fitWidth, fitRows } from "./dactyl-fit.js";

const WIDTH = 620;
const SHOWN = 10;
const ROW_H = 32;
const INNER = "DactylWorktree";
const FIND = "Find a worktree or name a branch";
const NAME = "Name the new branch";
const LOOKING = "Looking for work that is only here";
// an answer this soon after the question was not meant for it
const SOON = 500;
// how long after a click in the menu another one there can belong to it
const FROM_MENU = 1500;
const STILL = 6;

const typedName = (text) => text.trim().replace(/\s+/g, "-");
const commits = (n) => (n === 1 ? "1 commit" : `${n} commits`);

export default class DactylWorktrees extends View {
  init(_props, cx) {
    this.appear = new Appear(cx);
    const start = checking() ? null : shared(START);
    if (start) setShared(START, null);
    this.start = start && Date.now() - start.at < 3000 ? start.verb : "";
    this.asked = start?.space ?? null;
    this.keys = new Held(start?.key);
    this.opened = this.asked ? globalThis.window?.mouse_position?.() ?? null : null;
    this.openedAt = Date.now();
    this.clickedOpen = Boolean(this.asked && !start.key);
    const shown = checking() ? { id: null, machine: null, cwd: "" } : shownPlace();
    const space = this.asked ? spaces().find((s) => s.id === this.asked) : null;
    this.machine = (this.asked ? space?.machine : shown.machine) ?? null;
    this.cwd = !this.asked || (space && space.id === shown.id) ? shown.cwd : space ? placeOf(space, null).cwd : "";
    this.shownAt = shown.machine === this.machine ? shown.cwd : "";
    this.home = this.machine ? "" : home();
    this.worktrees = [];
    this.branches = [];
    this.remotes = [];
    this.dirty = new Map();
    this.asks = new Map();
    this.unread = new Set();
    this.state = "Reading worktrees";
    this.sel = 0;
    this.top = 0;
    this.wheeled = 0;
    this.bar = new ListBar();
    this.ask(cx, this.start === "new");
    this.handle = cx.focus_handle();
    bindTabs(cx);
    if (checking()) return;
    const type = () => (this.act?.input ?? this.input).focus();
    // after a click the menu's guard opens with the keyboard, and what is typed then is meant for the list
    if (this.clickedOpen) cx.timer.after(0, type);
    cx.timer.after(300, type);
    cx.spawn(async (cx) => {
      try { await this.load(cx); } catch (e) { this.state = String(e?.message ?? e); }
      cx.notify();
    });
  }

  // naming: every name typed is a new worktree's, and nothing is searched
  ask(cx, naming) {
    this.naming = naming;
    this.act = null;
    this.problem = "";
    this.input = newField(cx, { placeholder: naming ? NAME : FIND });
    this.input.on("change", (_e, cx) => {
      this.sel = 0;
      this.top = 0;
      this.act = null;
      this.problem = "";
      this.opened = null;
      this.keys.free("enter");
      cx.notify();
    });
    this.input.on("submit", (_e, cx) => this.enter(cx));
    this.input.focus();
  }

  // a key can be down since before the list had the keyboard, and a stall makes its repeats as late as any press
  repeats(key, held) {
    const unsure = this.clickedOpen && this.act && !this.act.input && !this.keys.knows(key);
    return this.keys.repeats(key, held) || unsure;
  }

  enter(cx) {
    if (this.repeats("enter")) return;
    if (this.act) this.remove(this.sel, cx);
    else this.runAt(this.sel, cx);
  }

  // false for a click where the menu was clicked, and for one more on the answer that emptied the row under it
  clicked() {
    const now = this.opened && Date.now() - this.openedAt < FROM_MENU && globalThis.window.mouse_position();
    if (now && Math.hypot(now.x - this.opened.x, now.y - this.opened.y) < STILL) return false;
    this.opened = null;
    return Date.now() - (this.deletedAt ?? 0) >= SOON;
  }

  git(args, options = {}) {
    return git(args, { cwd: this.cwd, on: this.machine, timeout: 8000, ...options });
  }

  parse(listed) {
    return parseWorktrees(listed.stdout, onWindows(this.machine));
  }

  async load(cx) {
    if (!this.cwd) { this.state = "No folder is open"; return; }
    if (this.machine) this.home = (await exec("sh", ["-c", 'printf %s "$HOME"'], { on: this.machine, timeout: 5000 })).stdout.trim();
    if (!this.begun) [this.cwd, this.shownAt] = await Promise.all([this.cwd, this.shownAt].map((at) => realFolder(at, this.machine)));
    const [trees, refs, base] = await Promise.all([
      this.git(["worktree", "list", "--porcelain"]),
      this.git(["for-each-ref", "--sort=-committerdate", "--format=%(refname)", "refs/heads", "refs/remotes"]),
      this.git(["config", "--type=path", "--get", "dactyl.worktrees"]),
    ]);
    if (trees.code !== 0) {
      this.state = /not a git repository/.test(trees.stderr) ? "Not a git repository" : gitError(trees);
      return;
    }
    this.worktrees = await markAway(this.parse(trees), this.machine);
    this.branches = parseBranches(refs.stdout);
    this.remotes = refs.stdout.split("\n").filter((l) => l.startsWith("refs/remotes/")).map((l) => l.slice(13));
    const own = base.stdout.trim();
    const kept = await readTextFile(`${appHome()}/settings.json`).catch(() => null);
    this.base = own || settingBase(kept, this.home);
    this.worktrunk = !own && usesWorktrunk(kept);
    this.state = "";
    this.begin(cx);
    cx.notify();
    const read = async (w) => {
      const at = { cwd: w.path, on: this.machine, timeout: 8000 };
      const r = (await readPrograms(at)).length ? null : await git(STATUS, at);
      if (r?.code === 0) this.dirty.set(w.path, changes(r.stdout));
      else this.unread.add(w.path);
    };
    const first = this.deleting;
    if (first) {
      try { if (!first.missing) await read(first); } finally { this.deleting = this.busyAt = null; this.busy = ""; }
      const at = this.input.value() ? -1 : this.rows().findIndex((r) => r.w.path === first.path);
      if (at >= 0) this.remove(at, cx);
    }
    await Promise.all(this.worktrees.filter((w) => !w.bare && !w.missing && !w.away && w !== first).slice(0, 30).map(read));
  }

  // the folder a new branch's worktree gets. what worktrunk said once is what gets made
  async pathFor(name) {
    const main = this.worktrees[0].path;
    if (!this.worktrunk) return folderFor(main, name, this.base);
    if (onWindows(this.machine)) throw new Error("Worktrunk's folder is not offered on Windows. Pick another in Settings");
    const known = this.asks.get(name);
    if (known?.path) return known.path;
    const path = await worktrunkPath(name, { cwd: this.cwd, on: this.machine, main });
    this.asks.set(name, { path });
    return path;
  }

  // the same for the line under the search field, asked once the selection has rested on the name
  preview(name, cx) {
    if (!this.worktrunk) return { path: folderFor(this.worktrees[0].path, name, this.base) };
    const known = this.asks.get(name);
    if (known) return known;
    if (this.asking !== name) {
      this.asking = name;
      cx.spawn(async (cx) => {
        await cx.sleep(150);
        if (this.asking !== name) return;
        try { await this.pathFor(name); } catch (e) { this.asks.set(name, { error: String(e?.message ?? e) }); }
        if (this.asking === name) this.asking = null;
        cx.notify();
      });
    }
    return { waiting: true };
  }

  // what the list opens on: the worktree you are in, or what the palette asked for
  begin(cx) {
    if (this.begun) return;
    this.begun = true;
    if (this.input.value()) return;
    const rows = this.rows();
    const first = (test) => rows.findIndex(test);
    const mine = worktreeAt(this.worktrees, this.cwd);
    const here = first((r) => r.w === mine);
    if (this.asked) {
      this.sel = Math.max(0, here);
      if (here < 0 && ["rename", "delete"].includes(this.start)) this.problem = "This session is in none of these worktrees";
      if (here >= 0 && this.start === "rename") this.rename(here, cx);
      if (here >= 0 && this.start === "delete") { this.deleting = mine; this.busy = LOOKING; this.busyAt = mine.path; }
      return;
    }
    const other = first((r) => !r.w.main && !r.here);
    if (this.start === "rename" && here >= 0 && !rows[here].w.main) this.rename(here, cx);
    this.sel = Math.max(0, this.start === "delete" || (this.start === "rename" && !this.act) ? other : here);
  }

  // the worktree of the shown session
  here() {
    return worktreeAt(this.worktrees, this.shownAt)?.path;
  }

  sessions(path) {
    return sessionsIn(this.worktrees, path, spaces(), this.machine, panes());
  }

  // the programs with a terminal in the worktree
  running(path) {
    const tabs = new Set(spaces().filter((s) => (s.machine ?? null) === this.machine).flatMap((s) => s.tabs ?? []).map((t) => t.id));
    const inside = new Set(panes().filter((p) => p.terminal && tabs.has(p.tab) && worktreeAt(this.worktrees, p.cwd)?.path === path).map((p) => p.terminal));
    return terminals().filter((t) => inside.has(t.address)).map(runningName).filter(Boolean);
  }

  // the row for exactly this name
  named(name) {
    if (this.state || !name) return null;
    const w = this.worktrees.find((x) => x.branch === name);
    if (w) return { kind: "open", w, title: name, here: this.here() === w.path };
    const branch = this.branches.find((b) => b.name === name) ?? (validBranch(name) ? { name, fresh: true } : null);
    return branch && { kind: "add", branch, title: name };
  }

  rows() {
    if (this.naming) return [this.named(typedName(this.input.value()))].filter(Boolean);
    const typed = this.input.value().trim();
    const q = typed.toLowerCase();
    const here = this.here();
    const open = this.worktrees.filter((w) => !w.bare).map((w) => ({
      kind: "open", w, title: titleOf(w), here: w.path === here,
    }));
    if (!q) return open;
    const taken = new Set(this.worktrees.map((w) => w.branch));
    const free = this.branches.filter((b) => !taken.has(b.name)).map((b) => ({ kind: "add", branch: b, title: b.name }));
    const found = [...open, ...free]
      .map((r, i) => ({ r, i, s: scoreEntry(q, { id: r.title, title: r.title }) }))
      .filter((x) => x.s)
      .sort((a, b) => b.s.score - a.s.score || a.i - b.i).slice(0, 50).map((x) => x.r);
    const fresh = this.named(typedName(typed));
    if (fresh?.branch?.fresh) found.push(fresh);
    return found;
  }

  close() {
    setShared(WATCHED, null);
    closeOverlay(props()?.overlay);
  }

  show(path, name) {
    const session = this.sessions(path)[0];
    if (session) run("space.select", { id: session.id });
    else run("space.new", { name, folder: path, machine: this.machine ?? "" });
  }

  runAt(i, cx) {
    this.go(this.rows()[i], cx);
  }

  // whatever else the typed name matches
  create(cx) {
    const name = typedName(this.input.value());
    if (this.busy || this.act?.input) return;
    if (!name) { this.bindEscape(cx); this.ask(cx, true); }
    else if (!this.named(name)) this.problem = this.state || "Git does not take that as a branch name";
    else {
      const at = this.rows().findIndex((r) => r.title === name);
      if (at >= 0) this.sel = at;
      this.act = null;
      this.go(this.named(name), cx);
    }
    cx.notify();
  }

  go(r, cx) {
    if (!r || this.busy) return;
    if (r.kind === "open") {
      if (r.w.missing) { this.problem = "Its folder is gone"; cx.notify(); return; }
      this.close();
      this.show(r.w.path, r.title);
      return;
    }
    const wrong = r.branch.fresh && nameProblem(r.title, this.branches.filter((b) => !b.from).map((b) => b.name));
    if (wrong) { this.problem = wrong; cx.notify(); return; }
    const answered = this.problem;
    this.busy = `Creating ${r.title}`;
    cx.notify();
    cx.spawn(async (cx) => {
      let path = "";
      try {
        path = await this.pathFor(r.branch.name);
        const programs = await checkoutPrograms({ cwd: this.cwd, on: this.machine, timeout: 8000 });
        const ask = programs.length ? `Press Enter again to create ${r.title} and run this repository's ${programs.join(", ")}` : "";
        if (ask && answered !== ask) {
          this.busy = "";
          this.problem = ask;
          cx.notify();
          return;
        }
        const done = await this.git(addArgs(r.branch, path), { timeout: 600000, fetch: true });
        // a failing post-checkout hook also exits with an error, after the worktree is made
        const made = done.code === 0 || this.parse(await this.git(["worktree", "list", "--porcelain"])).some((w) => samePath(w.path, path));
        if (!made) throw new Error(gitError(done));
        if (done.code !== 0) notify({ title: "Worktree created, its checkout hook failed", body: gitError(done), level: "warning" });
        this.worktrees = [...this.worktrees, { path, branch: r.title }];
        this.close();
        this.show(path, r.title);
      } catch (e) {
        this.busy = "";
        // git writes a windows path with /
        const said = String(e?.message ?? e);
        this.problem = path ? [path, path.replace(/\\/g, "/")].reduce((s, p) => s.replace(p, folderName(path)), said) : said;
        cx.notify();
      }
    });
  }

  // the top bar does the work, so closing the list cannot leave it half done
  async work(verb, job, cx) {
    const at = Date.now();
    setShared(WATCHED, at);
    setShared(JOB, { ...job, verb, machine: this.machine, main: this.worktrees[0].path, at });
    run("dactyl-topbar.worktree_go");
    while (shared(DONE)?.at !== at) await cx.sleep(40);
    return shared(DONE).error;
  }

  // escape closes the popup before a key handler hears it, and the window forgets bindings when it reads keys.json again
  bindEscape(cx) {
    cx.bind_keys([INNER, `${INNER} > Input`].map((context) => ({ keystroke: "escape", action: "dactyl-back", context })));
  }

  inner() {
    return !this.busy && Boolean(this.act || (this.naming && this.start !== "new"));
  }

  back(cx) {
    if (this.act) return this.stop(cx);
    this.ask(cx, false);
    cx.notify();
  }

  stop(cx) {
    this.act = null;
    this.problem = "";
    this.input.focus();
    cx.notify();
  }

  refuse(text, cx) {
    this.act = null;
    this.problem = text;
    cx.notify();
  }

  rename(i, cx) {
    const r = this.rows()[i];
    if (this.busy || this.act?.input || r?.kind !== "open") return;
    this.sel = i;
    const no = renameRefusal(r.w, this.worktrees);
    if (no) return this.refuse(no, cx);
    const input = newField(cx, { value: r.w.branch });
    input.set_selected_range({ start: 0, end: r.w.branch.length });
    input.on("change", (_e, cx) => { this.problem = ""; this.opened = null; this.keys.free("enter"); cx.notify(); });
    input.on("submit", (_e, cx) => { if (!this.keys.repeats("enter")) this.finishRename(cx); });
    this.problem = "";
    this.act = { path: r.w.path, input };
    this.bindEscape(cx);
    input.focus();
    cx.notify();
  }

  finishRename(cx) {
    const { path, input } = this.act;
    const old = this.worktrees.find((w) => w.path === path)?.branch;
    const name = typedName(input.value());
    if (this.busy) return;
    if (!name || name === old) return this.stop(cx);
    const wrong = nameProblem(name, this.branches.filter((b) => !b.from).map((b) => b.name), old);
    if (wrong) { this.problem = wrong; cx.notify(); return; }
    const answered = this.problem;
    this.busy = `Renaming to ${name}`;
    cx.notify();
    cx.spawn(async (cx) => {
      let error = "";
      try {
        const at = { cwd: this.worktrees[0].path, on: this.machine, timeout: 8000 };
        const programs = await branchPrograms(at);
        const names = this.running(path);
        const pushed = this.remotes.find((r) => r.slice(r.indexOf("/") + 1) === old);
        const to = folderAfter(path, old, name);
        const facts = [
          names.length && to !== path && `${listed(names)} may still look in the old folder.`,
          pushed && `${pushed.slice(0, pushed.indexOf("/"))} keeps the name ${old}.`,
          programs.length && `Git runs this repository's ${programs.join(", ")}.`,
        ].filter(Boolean);
        const ask = facts.length ? `${facts.join(" ")} Press Enter again to rename.` : "";
        if (ask && answered !== ask) error = ask;
        else error = await this.work("rename", { path, to, branch: old, name }, cx);
        if (!error) {
          for (const at of ["cwd", "shownAt"]) if (worktreeAt(this.worktrees, this[at])?.path === path) this[at] = to + this[at].slice(path.length);
          this.act = null;
          this.input.focus();
          await this.load(cx);
          this.sel = Math.max(0, this.rows().findIndex((r) => r.w?.path === to));
        }
      } catch (e) {
        error = String(e?.message ?? e);
      }
      this.busy = "";
      this.problem = error;
      cx.notify();
    });
  }

  // the first press says what goes, the second does it
  // clicks: which click in a row it is, 0 for a key
  remove(i, cx, withBranch = false, clicks = 0) {
    const r = this.rows()[i];
    if (this.busy || this.act?.input || r?.kind !== "open") return;
    const armed = this.act?.path === r.w.path;
    if (withBranch && !(armed && this.act.branch)) return;
    // the second and third click of a triple one answer nothing
    if (armed && (Date.now() - this.act.at < SOON || [1, 2].includes(this.act.clicks && clicks - this.act.clicks))) return;
    const no = deleteRefusal(r.w, this.worktrees, r.here, this.dirty.get(r.w.path));
    if (no) return this.refuse(no, cx);
    this.sel = i;
    this.problem = "";
    this.busy = armed ? `Deleting ${r.title}` : LOOKING;
    this.busyAt = r.w.path;
    cx.notify();
    cx.spawn(async (cx) => {
      try {
        if (armed) await this.finishRemove(r, withBranch, cx);
        else await this.arm(r, cx, clicks);
      } catch (e) {
        this.act = null;
        this.problem = String(e?.message ?? e);
      }
      this.busy = "";
      this.busyAt = null;
      cx.notify();
    });
  }

  // what deleting a worktree closes. a session of another name than the one that was asked about is named
  closing(r) {
    const all = this.sessions(r.w.path);
    if (!all.length) return "";
    if (all.length === 1 && (!this.asked || all[0].id === this.asked)) return ", and closes its session";
    return `, and closes the ${all.length > 1 ? "sessions" : "session"} ${listed(all.map((s) => s.name))}`;
  }

  async arm(r, cx, clicks) {
    const typed = this.input.value();
    const main = { cwd: this.worktrees[0].path, on: this.machine, timeout: 8000 };
    const [alone, status, branch, used] = await Promise.all([
      onlyHere(r.w, main),
      r.w.missing ? [] : readPrograms({ ...main, cwd: r.w.path }),
      r.w.branch ? branchPrograms(main) : [],
      r.w.branch ? inUse(r.w, this.worktrees, main).catch(() => null) : null,
    ]);
    if (this.input.value() !== typed) return;
    if (!r.w.branch && alone !== 0) {
      this.problem = alone ? `It has ${commits(alone)} on no branch. Make a branch there first.` : "Git could not tell if its commits are on a branch";
      return;
    }
    this.bindEscape(cx);
    const names = this.running(r.w.path);
    const programs = [...new Set([...status, ...branch])];
    const free = alone === 0 && used === false;
    const stays = alone ? `: it has ${commits(alone)} found nowhere else` : used ? ": another worktree uses it" : free ? " unless you delete it too" : "";
    this.act = {
      path: r.w.path, at: Date.now(), clicks, branch: free,
      note: [
        `Deletes its folder, with any files git ignores${this.closing(r)}.`,
        names.length && `${listed(names)} ${names.length > 1 ? "are" : "is"} still running there.`,
        r.w.branch && `The branch stays${stays}.`,
        programs.length && `Git runs this repository's ${programs.join(", ")}.`,
      ].filter(Boolean).join(" "),
    };
  }

  async finishRemove(r, withBranch, cx) {
    const error = await this.work("delete", { path: r.w.path, branch: r.w.branch, title: r.title, withBranch }, cx);
    this.act = null;
    this.deletedAt = Date.now();
    // git cannot be started in a folder that is gone
    const inside = worktreeAt(this.worktrees, this.cwd)?.path === r.w.path && this.cwd;
    if (inside) this.cwd = this.worktrees[0].path;
    await this.load(cx);
    if (inside && this.worktrees.some((w) => w.path === r.w.path)) this.cwd = inside;
    this.problem = error;
  }

  fresh() {
    const from = worktreeAt(this.worktrees, this.cwd);
    return from ? `New branch from ${from.branch ?? from.head}` : "New branch";
  }

  // what a new name takes with it
  follows(r) {
    const parts = [folderAfter(r.w.path, r.w.branch, "") !== r.w.path && "folder", this.sessions(r.w.path).some((s) => s.named && s.name === r.w.branch) && "session"].filter(Boolean);
    return parts.length ? `Its ${parts.join(" and ")} ${parts.length > 1 ? "get" : "gets"} the same name.` : "";
  }

  // the sessions of every worktree, by its path
  occupied() {
    return sessionsByWorktree(this.worktrees, spaces(), this.machine, panes());
  }

  detail(r, open) {
    if (r.kind === "add") return r.branch.fresh ? this.fresh() : r.branch.from ? `From ${r.branch.from}` : "New worktree";
    if (r.w.missing) return "Folder is gone";
    const n = this.dirty.get(r.w.path) ?? 0;
    return [this.unread.has(r.w.path) ? "Changes not read" : n && (n === 1 ? "1 change" : `${n} changes`), r.here ? "Here" : open?.has(r.w.path) && "Open"].filter(Boolean).join(", ");
  }

  render(cx) {
    const t = onPopover(theme());
    const rows = this.rows();
    const shown = fitRows(SHOWN, ROW_H, 114);
    const n = rows.length;
    this.sel = Math.min(this.sel, Math.max(0, n - 1));
    if (this.sel < this.top) this.top = this.sel;
    if (this.sel >= this.top + shown) this.top = this.sel - shown + 1;
    this.top = Math.max(0, Math.min(this.top, Math.max(0, n - shown)));
    const selectedBg = t.select ?? t.accent;
    const onSelected = t.accent_foreground ?? "#FFFFFF";
    const open = this.occupied();
    // the selection stays in view, and a question goes with the row it was on
    const moveTo = (top) => {
      if (this.busy || this.act?.input) return;
      this.top = Math.max(0, Math.min(Math.round(top), n - shown));
      const sel = Math.max(this.top, Math.min(this.sel, this.top + shown - 1));
      if (sel === this.sel) return;
      this.sel = sel;
      this.act = null;
      this.problem = "";
    };
    const list = rows.slice(this.top, this.top + shown).map((r, k) => {
      const i = this.top + k;
      const selected = i === this.sel;
      const act = selected && r.kind === "open" && this.act?.path === r.w.path ? this.act : null;
      const lit = selected && !act?.input;
      const ink = lit ? onSelected : t.foreground;
      const doing = this.busyAt && this.busyAt !== r.w?.path ? "" : this.busy;
      const note = selected ? doing || this.problem || act?.note || (act && this.follows(r)) : "";
      const verb = (id, label, key, go) => h_flex().id(id).flex_none().h(22).px(8).gap(6).items_center().rounded(6).text_size(12).text_color(onSelected)
        .hover((h) => h.bg("#00000033")).on_click((e, cx) => { cx.stop_propagation(); if (this.clicked()) go(cx, e?.click_count || 1); })
        .child(label).child(div().text_size(11).opacity(0.75).child(key));
      const verbs = !selected || this.busy || r.kind !== "open" || act?.input ? []
        : act ? [act.branch && verb("dw-both", "Delete with branch", "Ctrl+B", (cx, clicks) => this.remove(i, cx, true, clicks)),
          verb("dw-delete", "Delete", "Ctrl+D", (cx, clicks) => this.remove(i, cx, false, clicks))]
          : [!r.w.main && r.w.branch && verb("dw-rename", "Rename", "Ctrl+R", (cx) => this.rename(i, cx)),
            !r.w.main && !r.here && verb("dw-remove", "Delete", "Ctrl+D", (cx, clicks) => this.remove(i, cx, false, clicks))];
      return v_flex().id(`dw-row-${k}`).flex_none().mx(8).px(10).rounded(8)
        .when(selected, (x) => x.bg(lit ? selectedBg : t.selected))
        .hover((h) => h.bg(lit ? selectedBg : selected ? t.selected : t.hover))
        .on_click((_e, cx) => { if (!act && this.clicked()) this.runAt(i, cx); })
        .child(h_flex().h(ROW_H).gap(8).items_center()
          .child(act?.input ? field(t, act.input, 13, { color: ink })
            : div().flex_1().min_w(0).truncate().text_size(13).text_color(ink).child(act ? `Delete ${r.title}?` : r.title))
          .when(!act, (x) => x.child(div().flex_none().text_size(12).text_color(selected ? onSelected : t.dim).child(this.detail(r, open))))
          .when(r.branch?.fresh && !this.naming && !selected, (x) => x.child(div().flex_none().text_size(11).text_color(t.dim).child("Ctrl+N")))
          .children(verbs.filter(Boolean)))
        .when(Boolean(note), (x) => x.child(div().mt(-4).pb(8).text_size(12).line_height("17px").text_color(lit ? onSelected : this.problem && !this.busy ? (t.needs ?? t.blocked) : t.muted).child(note)));
    });
    const picked = rows[this.sel];
    const ahead = !picked ? null : picked.kind === "open" ? { path: picked.w.path } : this.preview(picked.branch.name, cx);
    const short = ahead?.waiting ? "Asking Worktrunk" : tilde(ahead?.path, this.home);
    const under = !picked ? this.busy || this.problem : ahead.error ?? (this.machine ? `${this.machine}: ` : "") + short;
    return onTab(this.appear.on(popupCard(t, v_flex().id("dactyl-worktrees"))), (by) => { if (!n || this.busy || this.act?.input) return; this.sel = (this.sel + by + n) % n; this.act = null; this.problem = ""; }, this.inner() ? INNER : "").w(fitWidth(WIDTH)).pb(10)
      .track_focus(this.handle)
      .on_key_up((e) => this.keys.up(e))
      .when(this.inner(), (x) => x.on_action("dactyl-back", (_e, cx) => { cx.stop_propagation(); this.back(cx); }))
      .on_key_down((e, cx) => {
        const k = e.key;
        this.opened = null;
        if (k === "escape") {
          cx.stop_propagation();
          return this.inner() ? this.back(cx) : this.close();
        }
        const mods = e.modifiers ?? {};
        if (mods.control && !mods.alt && !mods.shift && "nrdb".includes(k)) {
          cx.stop_propagation();
          if (this.repeats(k, e.is_held)) return;
          if (k === "n") this.create(cx);
          else if (k === "r") this.rename(this.sel, cx);
          else this.remove(this.sel, cx, k === "b");
          return;
        }
        if (!n || this.busy || this.act?.input) return;
        if (k === "down") this.sel = Math.min(this.sel + 1, n - 1);
        else if (k === "up") this.sel = Math.max(this.sel - 1, 0);
        else if (k === "pagedown") this.sel = Math.min(this.sel + shown, n - 1);
        else if (k === "pageup") this.sel = Math.max(this.sel - shown, 0);
        else return;
        this.act = null;
        this.problem = "";
        cx.stop_propagation();
        cx.notify();
      })
      .child(
        h_flex().id("dw-head").h(48).px(16).gap(10).items_center().flex_none()
          .child(svg("mods/dactyl-worktrees/search.svg").size(16).text_color(t.dim))
          .child(field(t, this.input, 15))
          .child(escButton(t, "dw-close", (cx) => (this.inner() ? this.back(cx) : this.close())).mr(-8))
      )
      .when(Boolean(under), (x) => x.child(
        h_flex().id("dw-under").h(22).px(16).items_center().flex_none()
          .child(div().text_size(12).text_color(under === this.problem || ahead?.error ? (t.needs ?? t.blocked) : t.dim).truncate().child(under))
      ))
      .child(
        n ? v_flex().id("dw-rows").relative().children(list)
          .on_scroll_wheel((e, cx) => {
            this.wheeled -= e.delta.y / (Number(settings()?.zoom) || 1);
            const by = Math.trunc(this.wheeled / ROW_H);
            if (!by) return;
            this.wheeled -= by * ROW_H;
            moveTo(this.top + by);
            this.bar.wake(cx);
            cx.notify();
          })
          .when(n > shown, (x) => x.child(this.bar.draw("dw-bar", t, { top: this.top * ROW_H, view: shown * ROW_H, content: n * ROW_H }, (px) => moveTo(px / ROW_H))))
          : div().px(16).py(12).text_size(13).text_color(t.dim).child(this.state || (this.naming ? (this.input.value().trim() ? "Git does not take that as a branch name" : this.fresh()) : "No matches"))
      );
  }
}
