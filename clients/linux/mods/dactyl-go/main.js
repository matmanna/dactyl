import { View, div, svg } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { theme, run, closeOverlay, props, spaces, machines, panes, focused, shared, exec, hc, home, notify, checking } from "herdr";
import { newField, field } from "./dactyl-field.js";
import { scoreEntry } from "./dactyl-match.js";
import { uniq, order } from "./paths.js";
import { shellQuote, windowsQuote, windowsCd, notTyped, backslashed, isAbsolute, joinPath, splitTyped } from "./dactyl-paths.js";
import { onWindows, listFolder, filesBelow } from "./dactyl-host.js";
import { tilde } from "./dactyl-bar.js";
import { git } from "./dactyl-git.js";
import { titleWithHits } from "./dactyl-hits.js";
import { Appear } from "./dactyl-motion.js";
import { bindTabs, onTab } from "./dactyl-tabs.js";
import { onPopover, popupCard } from "./dactyl-look.js";
import { escButton } from "./dactyl-button.js";
import { fitWidth, fitRows } from "./dactyl-fit.js";

const WIDTH = 620;
const SHOWN = 10;
const ROW_H = 32;
const MAX_FILES = 5000;
// find prints its own folder first, so one more line than is kept
const FIND = `find . -maxdepth 4 '(' -name .git -o -name node_modules ')' -prune -o -print | head -n ${MAX_FILES + 1}`;
const PLACEHOLDER = { host: "New session on a machine", dir: "Go to directory", path: "Insert file path" };
// the clipboard tools keep a child running; without the redirects exec would wait for it
const CLIP = 'if [ "$(uname -s)" = Darwin ]; then printf %s "$1" | pbcopy; '
  + 'elif [ -n "$WAYLAND_DISPLAY" ] && command -v wl-copy >/dev/null 2>&1; then wl-copy -- "$1" </dev/null >/dev/null 2>&1; '
  + 'elif command -v xclip >/dev/null 2>&1; then printf %s "$1" | xclip -selection clipboard >/dev/null 2>&1; '
  + 'elif command -v xsel >/dev/null 2>&1; then printf %s "$1" | xsel --clipboard --input >/dev/null 2>&1; else exit 3; fi';

const lines = (text) => String(text ?? "").split("\n").filter(Boolean);

export default class DactylGo extends View {
  init(_props, cx) {
    this.appear = new Appear(cx);
    const want = shared("dactyl.go.mode");
    this.kind = PLACEHOLDER[want?.mode] && Date.now() - Number(want.at) < 3000 ? want.mode : "dir";
    const f = checking() ? null : focused();
    const all = spaces();
    const space = all.find((s) => s.id === f?.space) ?? all.find((s) => s.active) ?? null;
    const pane = panes().find((p) => p.pane === f?.pane) ?? null;
    this.machine = space?.machine ?? null;
    this.terminal = f?.shown ?? f?.terminal ?? null;
    this.shell = Boolean(pane?.program?.shell);
    this.windows = onWindows(this.machine);
    this.reader = this.shell ? pane.program.name : "";
    this.cwd = f?.cwd ?? pane?.cwd ?? space?.folder ?? "";
    this.home = this.machine ? "" : home();
    this.base = [];
    this.listed = new Map();
    this.asked = new Set();
    this.query = "";
    this.sel = 0;
    this.top = 0;
    this.seed(all, space);
    this.input = newField(cx, { placeholder: PLACEHOLDER[this.kind] });
    this.input.on("change", (_e, cx) => {
      this.query = this.input.value();
      this.sel = 0;
      this.top = 0;
      this.list(cx);
      cx.notify();
    });
    this.input.on("submit", (_e, cx) => this.runAt(this.sel, cx));
    this.input.focus();
    bindTabs(cx);
    this.handle = cx.focus_handle();
    if (checking()) return;
    cx.timer.after(300, () => this.input.focus());
    cx.spawn(async (cx) => {
      try { await this.load(); } catch {}
      cx.notify();
    });
  }

  place(path) {
    return { id: path, title: tilde(path, this.home), path, dir: true };
  }

  seed(all, space) {
    if (this.kind === "host") {
      const count = (name) => {
        const n = all.filter((s) => (s.machine ?? null) === name).length;
        return n === 1 ? "1 session" : `${n} sessions`;
      };
      this.base = [
        { id: "host:", title: "This computer", machine: "", where: count(null) },
        ...machines().filter((m) => m.name && m.layout !== "unavailable").map((m) => ({ id: `host:${m.name}`, title: m.name, machine: m.name, where: count(m.name) })),
      ];
    } else if (this.kind === "dir") {
      const mine = all.filter((s) => (s.machine ?? null) === this.machine);
      const tabs = new Set(mine.flatMap((s) => (s.tabs ?? []).map((t) => t.id)));
      const open = panes().filter((p) => tabs.has(p.tab)).map((p) => p.cwd);
      this.base = uniq([this.cwd, ...open, ...mine.map((s) => s.folder), space?.folder]).map((p) => this.place(p));
    }
  }

  async load() {
    const on = this.machine;
    if (on) {
      this.home = (await exec("sh", ["-c", 'printf %s "$HOME"'], { on, timeout: 5000 })).stdout.trim();
      this.base = this.base.map((e) => (e.path ? this.place(e.path) : e));
    }
    if (this.kind === "dir") {
      let below = [];
      let known = [];
      if (this.cwd) {
        try { below = (await listFolder(this.cwd, on)).filter((x) => x.dir && !x.name.startsWith(".")).map((x) => joinPath(this.cwd, x.name)); } catch {}
      }
      try { known = lines((await exec("zoxide", ["query", "-l"], { on, timeout: 5000 })).stdout).slice(0, 300); } catch {}
      this.base = uniq([...this.base.map((e) => e.path), ...below, ...known]).map((p) => this.place(p));
    } else if (this.kind === "path" && this.cwd) {
      const opts = { cwd: this.cwd, on, timeout: 8000 };
      let found = [];
      try {
        const r = await git(["ls-files", "--cached", "--others", "--exclude-standard", "-z"], opts);
        if (r.code === 0) found = r.stdout.split("\0").filter(Boolean);
      } catch {}
      if (!found.length) {
        try {
          found = this.windows ? await filesBelow(this.cwd, MAX_FILES)
            : lines((await exec("sh", ["-c", FIND], opts)).stdout).map((p) => p.replace(/^\.\//, "")).filter((p) => p !== ".");
        } catch {}
      }
      this.base = found.slice(0, MAX_FILES).map((p) => (this.windows ? backslashed(p) : p)).map((p) => ({ id: p, title: p.replace(/[\x00-\x1f\x7f-\x9f]/g, "?"), path: p }));
    }
  }

  sep() {
    return this.windows ? "\\" : "/";
  }

  typed() {
    return this.kind === "host" ? null : splitTyped(this.query, this.home, this.cwd);
  }

  list(cx) {
    const dir = this.typed()?.dir;
    if (!dir || this.asked.has(dir) || checking()) return;
    this.asked.add(dir);
    cx.spawn(async (cx) => {
      let found = [];
      try { found = await listFolder(dir, this.machine); } catch {}
      this.listed.set(dir, found);
      cx.notify();
    });
  }

  rows() {
    const typed = this.typed();
    const inside = typed ? this.listed.get(typed.dir) : null;
    if (this.rowsFor && this.rowsFor[0] === this.query && this.rowsFor[1] === this.base && this.rowsFor[2] === inside) return this.cached;
    this.rowsFor = [this.query, this.base, inside];
    this.cached = this.find(typed, inside ?? []);
    return this.cached;
  }

  find(typed, inside) {
    if (!typed) return order(this.windows ? backslashed(this.query) : this.query, this.base, scoreEntry);
    const where = tilde(typed.dir, this.home);
    const entries = inside.filter((x) => x.dir || this.kind === "path")
      .map((x) => ({ id: joinPath(typed.dir, x.name), title: x.dir ? x.name + this.sep() : x.name, path: joinPath(typed.dir, x.name), dir: x.dir, where }));
    const self = typed.rest ? [] : [{ e: { id: typed.dir, title: where, path: typed.dir, dir: true }, hits: [] }];
    return [...self, ...order(typed.rest, entries, scoreEntry)];
  }

  close() {
    closeOverlay(props()?.overlay);
  }

  runAt(i, cx) {
    const e = this.rows()[i]?.e;
    if (!e) return;
    if (this.kind === "host") {
      this.close();
      run("space.new", { machine: e.machine });
      return;
    }
    const no = this.kind === "dir" && !(this.shell && this.terminal) ? "" : notTyped(e.path, this.windows, this.reader);
    if (no) {
      notify({ title: "Path not typed", body: no, level: "error" });
      return;
    }
    if (this.kind === "dir") {
      if (this.shell && this.terminal) {
        cx.spawn(async () => {
          try { await hc(["send", this.terminal, this.windows ? windowsCd(e.path, this.reader) : `cd -- ${shellQuote(e.path)}`]); } catch (err) { notify({ title: "Could not change directory", body: String(err?.message ?? err), level: "error" }); }
          this.close();
        });
      } else {
        this.close();
        run("tab.new", { folder: e.path });
      }
      return;
    }
    cx.spawn(async (cx) => {
      if (this.windows) {
        cx.write_to_clipboard(windowsQuote(e.path, this.reader));
        this.close();
        run("terminal.paste");
        return;
      }
      let code = 1;
      try { code = (await exec("sh", ["-c", CLIP, "sh", shellQuote(e.path)], { timeout: 5000 })).code; } catch {}
      if (code !== 0) {
        notify({ title: "No clipboard tool found", body: "Insert file path needs wl-copy, xclip or xsel.", level: "error" });
        return;
      }
      this.close();
      run("terminal.paste");
    });
  }

  descend(cx) {
    const e = this.rows()[this.sel]?.e;
    if (!e?.path || this.kind === "host") return;
    const next = tilde(isAbsolute(e.path, this.windows) ? e.path : joinPath(this.cwd, e.path), this.home) + (e.dir && !e.path.endsWith(this.sep()) ? this.sep() : "");
    this.input.set_value(next);
    this.query = next;
    this.sel = 0;
    this.top = 0;
    this.list(cx);
  }

  render() {
    const t = onPopover(theme());
    const rows = this.rows();
    const shown = fitRows(SHOWN, ROW_H, 84);
    const n = rows.length;
    this.sel = Math.min(this.sel, Math.max(0, n - 1));
    if (this.sel < this.top) this.top = this.sel;
    if (this.sel >= this.top + shown) this.top = this.sel - shown + 1;
    this.top = Math.max(0, Math.min(this.top, Math.max(0, n - shown)));
    const selectedBg = t.select ?? t.accent;
    const onSelected = t.accent_foreground ?? "#FFFFFF";
    const list = rows.slice(this.top, this.top + shown).map((r, k) => {
      const i = this.top + k;
      const selected = i === this.sel;
      return h_flex().id(`dg-row-${k}`).h(ROW_H).flex_none().mx(8).px(10).gap(8).items_center().rounded(8)
        .when(selected, (x) => x.bg(selectedBg))
        .hover((h) => h.bg(selected ? selectedBg : t.hover))
        .on_click((_e, cx) => this.runAt(i, cx))
        .child(h_flex().flex_1().min_w(0).items_center().overflow_hidden().whitespace_nowrap().text_size(13)
          .child(titleWithHits(t, r.e.title, r.hits, selected)))
        .when(Boolean(r.e.where), (x) => x.child(div().flex_none().text_size(12).text_color(selected ? onSelected : t.dim).child(r.e.where)));
    });
    const typed = this.typed();
    const waiting = Boolean(typed) && !this.listed.has(typed.dir);
    const under = this.kind === "host" ? null : (this.machine ? `${this.machine}: ` : "") + (tilde(this.cwd, this.home) || "no folder");
    return onTab(this.appear.on(popupCard(t, v_flex().id("dactyl-go"))), (by, cx) => { if (by > 0 && this.kind !== "host") this.descend(cx); else if (n) this.sel = (this.sel + by + n) % n; }).w(fitWidth(WIDTH)).pb(10)
      .track_focus(this.handle)
      .on_key_down((e, cx) => {
        const k = e.key;
        if (k === "escape") {
          cx.stop_propagation();
          return this.close();
        }
        if (!n) return;
        else if (k === "down") this.sel = Math.min(this.sel + 1, n - 1);
        else if (k === "up") this.sel = Math.max(this.sel - 1, 0);
        else if (k === "pagedown") this.sel = Math.min(this.sel + shown, n - 1);
        else if (k === "pageup") this.sel = Math.max(this.sel - shown, 0);
        else return;
        cx.stop_propagation();
        cx.notify();
      })
      .child(
        h_flex().id("dg-head").h(48).px(16).gap(10).items_center().flex_none()
          .child(svg("mods/dactyl-go/search.svg").size(16).text_color(t.dim))
          .child(field(t, this.input, 15))
          .child(escButton(t, "dg-close", () => this.close()).mr(-8))
      )
      .when(Boolean(under), (x) => x.child(
        h_flex().id("dg-under").h(22).px(16).items_center().flex_none()
          .child(div().text_size(12).text_color(t.dim).truncate().child(under))
      ))
      .child(
        n ? v_flex().id("dg-rows").children(list)
          : div().px(16).py(12).text_size(13).text_color(t.dim).child(waiting ? "Listing" : "No matches")
      );
  }
}
