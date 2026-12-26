import { View, div, svg } from "gpui-kit";
import { v_flex, h_flex, InputState, Input } from "gpui-base";
import { theme, run, closeOverlay, props, spaces, panes, focused, exec, home, appHome, readTextFile, notify, setShared, checking } from "herdr";
import { scoreEntry } from "./dactyl-match.js";
import { REMOVE, parseWorktrees, parseBranches, validBranch, folderFor, addArgs, worktreeAt, sessionsIn, titleOf, changes, gitError, settingBase } from "./dactyl-worktrees.js";
import { git, STATUS, readPrograms, checkoutPrograms } from "./dactyl-git.js";
import { Appear } from "./dactyl-motion.js";
import { onPopover } from "./dactyl-look.js";

const WIDTH = 620;
const SHOWN = 10;
const ROW_H = 32;

export default class DactylWorktrees extends View {
  init(_props, cx) {
    this.appear = new Appear(cx);
    const f = checking() ? null : focused();
    const space = spaces().find((s) => s.id === f?.space) ?? spaces().find((s) => s.active) ?? null;
    this.machine = space?.machine ?? null;
    this.cwd = f?.cwd ?? panes().find((p) => p.pane === f?.pane)?.cwd ?? space?.folder ?? "";
    this.home = this.machine ? "" : home();
    this.worktrees = [];
    this.branches = [];
    this.dirty = new Map();
    this.unread = new Set();
    this.state = "Reading worktrees";
    this.sel = 0;
    this.top = 0;
    this.input = InputState.new({ placeholder: "Find a worktree or name a branch" });
    this.input.on("change", (_e, cx) => {
      this.sel = 0;
      this.top = 0;
      this.problem = "";
      cx.notify();
    });
    this.input.on("submit", (_e, cx) => this.runAt(this.sel, cx));
    this.input.focus();
    this.handle = cx.focus_handle();
    if (checking()) return;
    cx.timer.after(300, () => this.input.focus());
    cx.spawn(async (cx) => {
      try { await this.load(cx); } catch (e) { this.state = String(e?.message ?? e); }
      cx.notify();
    });
  }

  git(args, options = {}) {
    return git(args, { cwd: this.cwd, on: this.machine, timeout: 8000, ...options });
  }

  async load(cx) {
    if (!this.cwd) { this.state = "No folder is open"; return; }
    if (this.machine) this.home = (await exec("sh", ["-c", 'printf %s "$HOME"'], { on: this.machine, timeout: 5000 })).stdout.trim();
    const [trees, refs, base] = await Promise.all([
      this.git(["worktree", "list", "--porcelain"]),
      this.git(["for-each-ref", "--sort=-committerdate", "--format=%(refname)", "refs/heads", "refs/remotes"]),
      this.git(["config", "--type=path", "--get", "dactyl.worktrees"]),
    ]);
    if (trees.code !== 0) {
      this.state = /not a git repository/.test(trees.stderr) ? "Not a git repository" : gitError(trees);
      return;
    }
    this.worktrees = parseWorktrees(trees.stdout);
    this.branches = parseBranches(refs.stdout);
    this.base = base.stdout.trim() || settingBase(await readTextFile(`${appHome()}/settings.json`).catch(() => null), this.home);
    this.state = "";
    cx.notify();
    await Promise.all(this.worktrees.filter((w) => !w.bare && !w.missing).slice(0, 30).map(async (w) => {
      const at = { cwd: w.path, on: this.machine, timeout: 8000 };
      const r = (await readPrograms(at)).length ? null : await git(STATUS, at);
      if (r?.code === 0) this.dirty.set(w.path, changes(r.stdout));
      else this.unread.add(w.path);
    }));
  }

  rows() {
    const typed = this.input.value().trim();
    const q = typed.toLowerCase();
    const here = worktreeAt(this.worktrees, this.cwd)?.path;
    const open = this.worktrees.filter((w) => !w.bare).map((w) => ({
      kind: "open", w, title: titleOf(w), here: w.path === here, session: sessionsIn(this.worktrees, w.path, spaces(), this.machine)[0],
    }));
    if (!q) return open;
    const taken = new Set(this.worktrees.map((w) => w.branch));
    const free = this.branches.filter((b) => !taken.has(b.name)).map((b) => ({ kind: "add", branch: b, title: b.name }));
    const found = [...open, ...free]
      .map((r, i) => ({ r, i, s: scoreEntry(q, { id: r.title, title: r.title }) }))
      .filter((x) => x.s)
      .sort((a, b) => b.s.score - a.s.score || a.i - b.i).slice(0, 50).map((x) => x.r);
    const name = typed.replace(/\s+/g, "-");
    const known = taken.has(name) || this.branches.some((b) => b.name === name);
    if (!this.state && !known && validBranch(name)) found.push({ kind: "add", branch: { name, fresh: true }, title: name });
    return found;
  }

  close() {
    closeOverlay(props()?.overlay);
  }

  show(path, name) {
    const session = sessionsIn(this.worktrees, path, spaces(), this.machine)[0];
    if (session) run("space.select", { id: session.id });
    else run("space.new", { name, folder: path, machine: this.machine ?? "" });
  }

  runAt(i, cx) {
    const r = this.rows()[i];
    if (!r || this.busy) return;
    if (r.kind === "open") {
      if (r.w.missing) { this.problem = "Its folder is gone"; cx.notify(); return; }
      this.close();
      this.show(r.w.path, r.title);
      return;
    }
    const path = folderFor(this.worktrees[0].path, r.branch.name, this.base);
    const answered = this.problem;
    this.busy = `Creating ${r.title}`;
    cx.notify();
    cx.spawn(async (cx) => {
      try {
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
        const made = done.code === 0 || parseWorktrees((await this.git(["worktree", "list", "--porcelain"])).stdout).some((w) => w.path === path);
        if (!made) throw new Error(gitError(done));
        if (done.code !== 0) notify({ title: "Worktree created, its checkout hook failed", body: gitError(done), level: "warning" });
        this.worktrees = [...this.worktrees, { path, branch: r.title }];
        this.close();
        this.show(path, r.title);
      } catch (e) {
        this.busy = "";
        this.problem = String(e?.message ?? e).replace(path, path.split("/").pop());
        cx.notify();
      }
    });
  }

  remove(i, cx) {
    const r = this.rows()[i];
    if (this.busy || r?.kind !== "open" || r.w.main) return;
    const n = this.dirty.get(r.w.path) ?? 0;
    this.problem = r.here ? "This session is in that worktree. Switch to another one first." : r.w.locked ? "This worktree is locked" : n ? `Commit or discard its ${n === 1 ? "change" : `${n} changes`} first` : "";
    if (this.problem) { cx.notify(); return; }
    setShared(REMOVE, { path: r.w.path, main: this.worktrees[0].path, machine: this.machine, title: r.title, missing: r.w.missing, open: Boolean(r.session), at: Date.now() });
    this.close();
    run("dactyl-topbar.worktree_remove");
  }

  detail(r) {
    if (r.kind === "add") return r.branch.fresh ? "New branch" : r.branch.from ? `From ${r.branch.from}` : "New worktree";
    if (r.w.missing) return "Folder is gone";
    const n = this.dirty.get(r.w.path) ?? 0;
    return [this.unread.has(r.w.path) ? "Changes not read" : n && (n === 1 ? "1 change" : `${n} changes`), r.here ? "Here" : r.session && "Open"].filter(Boolean).join(", ");
  }

  render() {
    const t = onPopover(theme());
    const rows = this.rows();
    const n = rows.length;
    this.sel = Math.min(this.sel, Math.max(0, n - 1));
    if (this.sel < this.top) this.top = this.sel;
    if (this.sel >= this.top + SHOWN) this.top = this.sel - SHOWN + 1;
    this.top = Math.max(0, Math.min(this.top, Math.max(0, n - SHOWN)));
    const selectedBg = t.select ?? t.accent;
    const onSelected = t.accent_foreground ?? "#FFFFFF";
    const list = rows.slice(this.top, this.top + SHOWN).map((r, k) => {
      const i = this.top + k;
      const selected = i === this.sel;
      const quiet = selected ? onSelected : t.dim;
      return h_flex().id(`dw-row-${k}`).h(ROW_H).flex_none().mx(8).px(10).gap(8).items_center().rounded(8)
        .when(selected, (x) => x.bg(selectedBg))
        .hover((h) => h.bg(selected ? selectedBg : t.hover)).cursor_pointer()
        .on_click((_e, cx) => this.runAt(i, cx))
        .child(div().flex_1().min_w(0).truncate().text_size(13).text_color(selected ? onSelected : t.foreground).child(r.title))
        .child(div().flex_none().text_size(12).text_color(quiet).child(this.detail(r)))
        .when(selected && r.kind === "open" && !r.w.main && !r.here, (x) => x.child(
          div().id("dw-remove").flex_none().px(8).py(2).rounded(6).text_size(12).text_color(onSelected)
            .hover((h) => h.bg("#00000033")).on_click((e, cx) => { cx.stop_propagation(); this.remove(i, cx); }).child("Remove")));
    });
    const picked = rows[this.sel];
    const path = !picked ? "" : picked.kind === "open" ? picked.w.path : folderFor(this.worktrees[0].path, picked.branch.name, this.base);
    const short = this.home && path.startsWith(`${this.home}/`) ? `~${path.slice(this.home.length)}` : path;
    const under = this.busy || this.problem || (path ? (this.machine ? `${this.machine}: ` : "") + short : "");
    return this.appear.on(v_flex().id("dactyl-worktrees")).w(WIDTH).rounded(12).bg(t.popover).border(1).border_color(t.border).pb(10)
      .track_focus(this.handle)
      .on_key_down((e, cx) => {
        const k = e.key;
        if (k === "escape") {
          cx.stop_propagation();
          return this.close();
        }
        if (!n) return;
        if (k === "down") this.sel = Math.min(this.sel + 1, n - 1);
        else if (k === "up") this.sel = Math.max(this.sel - 1, 0);
        else if (k === "pagedown") this.sel = Math.min(this.sel + SHOWN, n - 1);
        else if (k === "pageup") this.sel = Math.max(this.sel - SHOWN, 0);
        else return;
        this.problem = "";
        cx.stop_propagation();
        cx.notify();
      })
      .child(
        h_flex().id("dw-head").h(48).px(16).gap(10).items_center().flex_none()
          .child(svg("mods/dactyl-worktrees/search.svg").size(16).text_color(t.dim))
          .child(Input.new(this.input).flex_1().h_full().text_size(15).text_color(t.foreground))
          .child(div().text_size(11).text_color(t.dim).child("Esc"))
      )
      .when(Boolean(under), (x) => x.child(
        h_flex().id("dw-under").h(22).px(16).items_center().flex_none()
          .child(div().text_size(12).text_color(!this.busy && this.problem ? (t.needs ?? t.blocked) : t.dim).truncate().child(under))
      ))
      .child(
        n ? v_flex().id("dw-rows").children(list)
          : div().px(16).py(12).text_size(13).text_color(t.dim).child(this.state || "No matches")
      );
  }
}
