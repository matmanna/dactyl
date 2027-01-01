import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { theme, exec, home, settings, focused, panes, terminalRows, spaces, readTextFile, closeOverlay, props, checking } from "herdr";
import { screenText, candidates, resolve, selectedText, isBinary } from "./scan.js";
import { Appear } from "./dactyl-motion.js";
import { scrollbar } from "./dactyl-scrollbar.js";
import { bindTabs, onTab } from "./dactyl-tabs.js";
import { Elastic } from "./dactyl-scroll.js";
import { onPopover, popupCard } from "./dactyl-look.js";
import { serverIdOf } from "./dactyl-rexhost.js";
import { openInBrowser } from "./dactyl-web.js";
import { openOutside } from "./dactyl-desktop.js";
import { onWindows, listFolder, kindOf } from "./dactyl-host.js";
import { fitDialog, fitWidth } from "./dactyl-fit.js";

const CHECK = 'for p in "$@"; do if [ -d "$p" ]; then echo d; elif [ -f "$p" ]; then echo f; else echo n; fi; done';
const PREVIEW_LINES = 40;

export default class DactylQuickLook extends View {
  init(_props, cx) {
    this.appear = new Appear(cx);
    this.listElastic = new Elastic();
    this.previewElastic = new Elastic();
    this.handle = cx.focus_handle();
    this.handle.focus();
    bindTabs(cx);
    this.items = null;
    this.at = 0;
    this.preview = "";
    this.machine = null;
    this.problem = null;
    if (checking()) return;
    const f = focused();
    const terminal = f?.shown ?? f?.terminal ?? null;
    if (!terminal) {
      cx.timer.after(0, () => this.close());
      return;
    }
    const space = spaces().find((s) => s.id === f.space);
    this.machine = space?.machine ?? null;
    cx.spawn(async (cx) => {
      const pane = panes().find((p) => p.pane === f.pane);
      const total = terminalRows(terminal, 0, 1)?.total ?? 0;
      const len = Math.min(pane?.scroll?.len ?? total, 120);
      const top = pane?.scroll ? pane.scroll.offset : Math.max(0, total - len);
      const rows = terminalRows(terminal, top, Math.max(1, Math.min(len, 128)))?.rows ?? [];
      const picked = f.selection ? selectedText(new Map(rows.map((r, i) => [top + i, r])), f.selection) : "";
      const lines = picked ? [...picked.split("\n"), ...screenText(rows)] : screenText(rows);
      const on = this.machine;
      const windows = onWindows(on);
      const found = candidates(lines, windows);
      let kinds = [];
      let paths = [];
      const hasPaths = found.some((c) => c.kind === "path");
      if (hasPaths && serverIdOf(space)) this.problem = "Files on a Rex server cannot be previewed";
      else if (hasPaths) {
        try {
          const own = on ? (await exec("sh", ["-c", 'printf %s "$HOME"'], { on, timeout: 5000 })).stdout.trim() : home();
          const cwd = f.cwd ?? pane?.cwd ?? own;
          paths = found.filter((c) => c.kind === "path").map((c) => resolve(c.value, cwd, own));
          kinds = windows ? await Promise.all(paths.map((p) => kindOf(p).then((kind) => ({ file: "f", folder: "d" })[kind] ?? "n")))
            : (await exec("sh", ["-c", CHECK, "sh", ...paths], { cwd, on, timeout: 8000 })).stdout.trim().split("\n");
        } catch {
          if (on) this.problem = `Could not reach ${on}`;
        }
      }
      let n = 0;
      this.items = found.flatMap((c) => {
        if (c.kind === "url") return [{ kind: "url", label: c.value, target: c.value }];
        const kind = kinds[n];
        const target = paths[n++];
        return kind === "f" || kind === "d" ? [{ kind: kind === "d" ? "folder" : "file", label: c.value, target }] : [];
      });
      await this.load(cx);
    });
  }

  async load(cx) {
    const it = this.items?.[this.at];
    let preview = "";
    if (it?.kind === "file") {
      const text = await readTextFile(it.target, { on: this.machine }).catch(() => null);
      preview = text == null ? "Too large to preview" : isBinary(text) ? "Binary file" : text.split("\n").slice(0, PREVIEW_LINES).join("\n");
    } else if (it?.kind === "folder") {
      try {
        const names = onWindows(this.machine) ? (await listFolder(it.target)).map((x) => (x.dir ? `${x.name}\\` : x.name))
          : (await exec("ls", ["-1p", it.target], { on: this.machine, timeout: 5000 })).stdout.split("\n");
        preview = names.slice(0, PREVIEW_LINES).join("\n");
      } catch {}
    } else if (it) preview = "Enter opens the link in the browser";
    if (it !== this.items?.[this.at]) return;
    this.preview = preview;
    cx.notify();
  }

  close() {
    closeOverlay(props()?.overlay);
  }

  show(at, cx) {
    this.at = at;
    this.preview = "";
    this.listElastic.handle.scroll_to_item(at);
    cx.notify();
    // the handler's cx is gone by the time a file has been read
    cx.spawn((cx) => this.load(cx));
  }

  move(by, cx) {
    if (this.items?.length) this.show((this.at + by + this.items.length) % this.items.length, cx);
  }

  open() {
    const it = this.items?.[this.at];
    if (!it || (this.machine && it.kind !== "url")) return;
    const system = () => openOutside(it.target).catch(() => {});
    if (it.kind !== "url" || !/^https?:/i.test(it.target)) {
      system();
      return this.close();
    }
    openInBrowser(it.target).then((shown) => shown || system(), system).finally(() => this.close());
  }

  render(cx) {
    const t = onPopover(theme());
    const list = this.items ?? [];
    const on = t.accent_foreground ?? "#FFFFFF";
    const rows = list.map((it, i) => h_flex().id(`ql-${i}`).h(30).px(10).gap(8).items_center().rounded(8).flex_none()
      .when(i === this.at, (e) => e.bg(t.select ?? t.accent))
      .hover((s) => s.bg(i === this.at ? t.select ?? t.accent : t.hover))
      .on_click((_e, cx) => this.show(i, cx))
      .child(div().flex_1().min_w(0).truncate().text_size(13).text_color(i === this.at ? on : t.muted).child(it.label))
      .child(div().text_size(11).text_color(i === this.at ? on : t.dim).child(it.kind)));
    const empty = this.items ? this.problem ?? "No files or links on screen" : "Looking at the screen";
    return fitDialog(onTab(this.appear.on(popupCard(t, h_flex().id("dactyl-quicklook"))), (by, cx) => this.move(by, cx)).overflow_hidden()
      .track_focus(this.handle)
      .on_key_down((e, cx2) => {
        cx2.stop_propagation();
        if (e.key === "escape" || e.key === "q") this.close();
        else if (e.key === "down" || e.key === "j") this.move(1, cx2);
        else if (e.key === "up" || e.key === "k") this.move(-1, cx2);
        else if (e.key === "enter" || e.key === "o") this.open();
      })
      .child(scrollbar("ql-list", this.listElastic.attach(v_flex().id("ql-list").w_full().h_full().min_h(0).px(8).gap(2).overflow_y_scroll()).border_r(1).border_color(t.border)
        .children(this.listElastic.rows(rows.length ? rows : [div().p(10).text_size(13).text_color(t.dim).child(empty)]))).w(Math.min(260, Math.round(fitWidth(720) * 0.4))).h_full().py(8).flex_none())
      .child(scrollbar("ql-preview", this.previewElastic.attach(v_flex().id("ql-preview").w_full().h_full().min_h(0).min_w(0).px(14).overflow_y_scroll()).text_size(12).text_color(t.muted).font_family(settings()?.font_family ?? "monospace")
        .children(this.previewElastic.rows([v_flex().flex_none().py(14).children(this.preview.split("\n").map((l) => div().whitespace_nowrap().child(l || " ")))])), true).min_w(0).h_full()), 720, 460);
  }
}
