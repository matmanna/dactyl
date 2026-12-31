import { View, div } from "gpui-kit";
import { v_flex, h_flex, InputState, Input } from "gpui-base";
import { theme, props, closeOverlay, pickFiles, appHome, readTextFile, settings, checking } from "herdr";
import { Appear } from "./dactyl-motion.js";
import { Elastic } from "./dactyl-scroll.js";
import { onPopover, paletteOf } from "./dactyl-look.js";
import { dialogButton } from "./dactyl-button.js";
import { themeTitle } from "./dactyl-themes.js";
import { openSettings } from "./dactyl-open-settings.js";
import { shownTheme } from "./dactyl-wear.js";
import { themePicture } from "./dactyl-own-theme.js";
import { ask, mine, onGlass, putOn, takeAway } from "./apply.js";
import { FIELDS, GAP, HUES, MAIN, MANY, colorName, colorsOf, gridIn, groupsOf, linesOf, moved, valuesOf } from "./model.js";

const WAIT_MS = 120;
const MORE = 60;
const NARROW = 600;
const CLEAR = "#00000000";
// an input moves on tab by itself and says nothing, so tab is bound here
const CONTEXT = "DactylOwnTheme";
const TABS = [["tab", "dactyl-own-theme-next"], ["shift-tab", "dactyl-own-theme-previous"]];

export default class DactylOwnTheme extends View {
  init(_props, cx) {
    this.appear = new Appear(cx);
    this.elastic = new Elastic();
    this.handle = cx.focus_handle();
    this.handle.focus();
    this.view = null;
    this.found = [];
    this.ghostty = false;
    this.query = "";
    this.at = "views";
    this.tile = 0;
    this.most = MORE;
    this.wide = 0;
    this.values = Object.fromEntries(FIELDS.map((f) => [f, ""]));
    this.kept = { background: "" };
    this.name = "";
    this.editing = null;
    this.draft = null;
    this.seen = null;
    this.wrong = {};
    this.error = "";
    this.busy = null;
    this.asking = null;
    this.turn = 0;
    this.inputs = {};
    this.input("filter", "Filter themes", (v, cx) => { this.query = v; this.tile = 0; this.most = MORE; this.elastic.handle.scroll_to_item(0); cx.notify(); });
    this.input("name", "", (v) => { this.name = v; delete this.wrong.name; });
    for (const f of FIELDS) this.input(f, "#", (v, cx) => { this.values[f] = v; this.edited(cx); });
    if (checking()) return;
    cx.bind_keys(TABS.flatMap(([keystroke, action]) => [{ keystroke, action, context: CONTEXT }, { keystroke, action, context: `${CONTEXT} > Input` }]));
    const { edit, view } = props() ?? {};
    cx.spawn(async (cx) => {
      try {
        const got = await ask({ do: "found" });
        this.found = got.themes;
        this.ghostty = got.ghostty && got.themes.length > 0;
      } catch (e) {
        this.error = String(e?.message ?? e);
      }
      if (edit) await this.edit(cx, edit);
      else await this.show(cx, view === "mine" && mine().length ? "mine" : this.ghostty ? "ghostty" : "colors");
    });
  }

  input(id, placeholder, changed) {
    const input = InputState.new({ placeholder });
    let was = "";
    input.on("change", (_e, cx) => {
      const now = input.value();
      if (now === was) return;
      was = now;
      this.dirty = true;
      this.error = "";
      changed(now, cx);
      cx.notify();
    });
    input.on("focus", (_e, cx) => { if (this.at !== id) { this.at = id; cx.notify(); } });
    input.on("submit", (_e, cx) => this.enter(cx));
    this.inputs[id] = input;
    this.inputs[id].put = (text) => { was = text; input.set_value(text); };
  }

  close() {
    closeOverlay(props()?.overlay);
    if (props()?.back) openSettings("appearance");
  }

  views() {
    return [["ghostty", this.ghostty ? "From Ghostty" : "From a file"], ["colors", "Your colors"], ...(mine().length ? [["mine", "Your themes"]] : [])];
  }

  // what was typed for a new theme waits here while another tab or theme is shown
  putAside() {
    if (this.view === "colors" && !this.editing && this.dirty) this.draft = { values: this.values, kept: this.kept, name: this.name };
    this.dirty = false;
  }

  async show(cx, view) {
    this.putAside();
    this.view = view;
    this.error = "";
    this.asking = null;
    this.editing = null;
    if (view === "colors") {
      this.name = this.draft?.name ?? "";
      this.inputs.name.put(this.name);
      if (this.draft) {
        Object.assign(this, this.draft, { wrong: {}, dirty: true });
        for (const f of FIELDS) this.inputs[f].put(this.values[f]);
        await this.look(cx);
      } else await this.start(cx, paletteOf(shownTheme() ?? ""));
      this.focus("name");
    } else this.focus(view === "ghostty" && this.many() ? "filter" : view === "ghostty" && this.found.length ? "grid" : view === "ghostty" ? "file" : "row-0-0");
    cx.notify();
  }

  async edit(cx, name) {
    this.putAside();
    this.view = "colors";
    this.error = "";
    this.editing = name;
    await this.start(cx, name);
    this.name = themeTitle(name);
    this.inputs.name.put(this.name);
    this.focus("background");
    cx.notify();
  }

  async start(cx, name) {
    let file = null;
    try { file = JSON.parse(await readTextFile(`${appHome()}/themes/${name}.json`)); } catch {}
    const { fields, kept } = valuesOf(file, theme());
    this.values = fields;
    this.kept = kept;
    this.wrong = {};
    await this.look(cx);
    // a theme can start with a color this panel would make easier to read
    const { background, ...changed } = this.seen?.changed ?? {};
    Object.assign(this.values, changed);
    if (this.seen) this.seen.changed = background ? { background } : {};
    for (const f of FIELDS) this.inputs[f].put(fields[f]);
  }

  edited(cx) {
    const turn = ++this.turn;
    cx.timer.after(WAIT_MS, (cx) => { if (turn === this.turn) cx.spawn((cx) => this.look(cx)); });
  }

  // the tool works out the window's colors, so the preview is what a save writes
  async look(cx) {
    const turn = ++this.turn;
    const { name } = this.wrong;
    try {
      const got = await ask({ do: "preview", colors: colorsOf(this.values, this.kept) });
      if (turn !== this.turn) return;
      this.seen = got;
      this.wrong = name ? { name } : {};
    } catch (e) {
      if (turn !== this.turn) return;
      if (e.wrong) this.wrong = { ...e.wrong, ...(name ? { name } : {}) };
      else this.error = String(e?.message ?? e);
    }
    cx.notify();
  }

  work(cx, busy, job) {
    if (this.busy) return;
    this.busy = busy;
    this.error = "";
    cx.notify();
    cx.spawn(async (cx) => {
      try {
        await job(cx);
      } catch (e) {
        if (e.wrong) { this.wrong = e.wrong; this.focus(FIELDS.find((f) => e.wrong[f])); }
        else if (e.field) { this.wrong = { ...this.wrong, [e.field]: e.message }; this.focus(e.field); }
        else this.error = String(e?.message ?? e);
      }
      this.busy = null;
      cx.notify();
    });
  }

  add(cx, what) {
    this.work(cx, what.from ?? "file", async (cx) => {
      await putOn(cx, await ask({ do: "add", ...what, glass: onGlass() }));
      this.close();
    });
  }

  choose(cx) {
    cx.spawn(async (cx) => {
      let picked = null;
      try { picked = await pickFiles({ prompt: "Add" }); } catch (e) { this.error = String(e?.message ?? e); }
      if (picked?.length) this.add(cx, { file: picked[0] });
      cx.notify();
    });
  }

  save(cx) {
    this.work(cx, "save", async (cx) => {
      const was = this.editing;
      const made = await ask({ do: "save", colors: colorsOf(this.values, this.kept), name: this.name, was, glass: onGlass() });
      if (was) this.editing = made.name;
      await putOn(cx, made);
      if (was && was !== made.name) await takeAway(cx, was, made);
      this.close();
    });
  }

  remove(cx, name) {
    this.work(cx, name, async (cx) => {
      this.asking = null;
      await takeAway(cx, name);
      if (mine().some((t) => t.name !== name)) this.focus("row-0-0");
      else await this.show(cx, this.ghostty ? "ghostty" : "colors");
    });
  }

  many() {
    return this.found.length > MANY;
  }

  groups() {
    return groupsOf(this.found, this.query);
  }

  grid() {
    return gridIn((this.wide || 760) - 34);
  }

  columns() {
    return this.grid().columns;
  }

  lines() {
    return linesOf(this.groups(), this.columns(), this.most);
  }

  own() {
    return [...mine()].sort((a, b) => a.name.localeCompare(b.name));
  }

  // what tab goes through, in the order it is drawn
  stops() {
    const views = this.editing ? [] : ["views"];
    if (this.view === "ghostty") return [...views, ...(this.many() ? ["filter"] : []), "file", ...(this.groups().length ? ["grid"] : [])];
    if (this.view === "colors") return [...views, "name", ...FIELDS, "cancel", "save"];
    return [...views, ...this.own().flatMap((_t, i) => [`row-${i}-0`, `row-${i}-1`])];
  }

  focus(id) {
    this.at = id;
    if (this.inputs[id]) this.inputs[id].focus();
    else this.handle.focus();
    const at = this.view === "colors" ? this.fieldLine(id) : this.view === "mine" ? Number(id.split("-")[1]) : -1;
    if (at >= 0) this.elastic.handle.scroll_to_item(at);
  }

  fieldLine(id) {
    if (id === "name") return 0;
    const main = MAIN.findIndex(([f]) => f === id);
    if (main >= 0) return main + 1;
    return id.startsWith("ansi") ? MAIN.length + 2 + (Number(id.slice(4)) % 8) : -1;
  }

  step(by) {
    const stops = this.stops();
    const at = stops.indexOf(this.at);
    this.focus(stops[(Math.max(0, at) + by + stops.length) % stops.length]);
  }

  goTile(at) {
    if (at < 0) return this.focus(this.many() ? "filter" : "file");
    this.at = "grid";
    this.handle.focus();
    this.tile = at;
    if (at >= this.most - this.columns() * 2) this.most += MORE;
    const line = this.lines().findIndex((l) => l.items && at >= l.from && at < l.from + l.items.length);
    this.elastic.handle.scroll_to_item(at < this.columns() ? 0 : line);
  }

  enter(cx) {
    if (this.busy || !this.view) return;
    if (this.at === "views") return this.step(1);
    if (this.at === "file") return this.choose(cx);
    if (this.at === "cancel") return this.leave(cx);
    if (this.view === "ghostty") {
      const pick = this.groups().flatMap((g) => g.items)[this.tile];
      if (pick && (this.at === "grid" || this.query.trim())) this.add(cx, { from: pick.id });
      return;
    }
    if (this.view === "colors") return this.save(cx);
    const [, row, part] = this.at.split("-").map(Number);
    this.press(cx, this.own()[row]?.name, part);
  }

  press(cx, name, part) {
    if (!name || this.busy) return;
    if (this.asking === name) {
      if (part) return this.remove(cx, name);
      this.asking = null;
    } else if (part) {
      this.asking = name;
      this.at = this.at.replace(/1$/, "0");
    } else cx.spawn((cx) => this.edit(cx, name));
    cx.notify();
  }

  leave(cx) {
    if (this.asking) this.asking = null;
    else if (this.editing && !props()?.edit) return cx.spawn((cx) => this.show(cx, "mine"));
    else return this.close();
    cx.notify();
  }

  key(e, cx) {
    const k = e.key;
    const m = e.modifiers ?? {};
    if (m.control || m.alt || m.platform) return;
    const typing = Boolean(this.inputs[this.at]);
    const arrow = ["up", "down", "left", "right"].includes(k);
    if (k === "escape") {
      if (this.at === "filter" && this.query) { this.inputs.filter.put(""); this.query = ""; this.tile = 0; } else this.leave(cx);
    } else if ((k === "enter" || k === "space") && !typing) this.enter(cx);
    else if (!arrow || (typing && (k === "left" || k === "right"))) {
      if (this.at !== "grid" || !this.many() || !(e.key_char || k === "backspace")) return;
      const next = k === "backspace" ? this.query.slice(0, -1) : this.query + e.key_char;
      this.query = next;
      this.tile = 0;
      this.inputs.filter.put(next);
      this.inputs.filter.set_selected_range({ start: next.length, end: next.length });
      this.focus("filter");
    } else if (this.at === "views") {
      if (k === "down") this.step(1);
      else if (k !== "up") {
        const ids = this.views().map(([id]) => id);
        const to = ids[ids.indexOf(this.view) + (k === "right" ? 1 : -1)];
        if (to) cx.spawn(async (cx) => { await this.show(cx, to); this.focus("views"); cx.notify(); });
      }
    } else if (this.view === "ghostty") {
      if (this.at === "grid") this.goTile(moved(this.lines(), this.tile, k));
      else if (k === "down" && this.groups().length) this.goTile(this.tile);
      else if (k === "up") this.focus("views");
      else if (k === "left" && this.at === "file" && this.many()) this.focus("filter");
    } else if (this.view === "colors") {
      const bright = /^ansi(\d+)$/.exec(this.at)?.[1];
      const i = Number(bright);
      if (bright === undefined) this.step(k === "up" || k === "left" ? -1 : 1);
      else if (k === "down") this.focus(i % 8 === 7 ? "save" : `ansi${i + 1}`);
      else this.focus(i % 8 === 0 ? "accent" : `ansi${i - 1}`);
    } else {
      const [, row, part] = this.at.split("-").map(Number);
      const to = k === "up" ? row - 1 : k === "down" ? Math.min(row + 1, this.own().length - 1) : row;
      if (to < 0) this.focus("views");
      else this.focus(`row-${to}-${k === "left" ? 0 : k === "right" ? 1 : part}`);
    }
    cx.stop_propagation();
    cx.notify();
  }

  segments(t) {
    const on = this.at === "views";
    return h_flex().id("ot-views").flex_none().px(16).gap(2).children(this.views().map(([id, label]) => {
      const now = id === this.view;
      return div().id(`ot-view-${id}`).h(30).px(10).flex().items_center().rounded(7).cursor_pointer().text_size(13)
        .border(1).border_color(on && now ? t.accent : CLEAR)
        .text_color(now ? t.foreground : t.muted).when(now, (e) => e.bg(t.selected).font_medium())
        .hover((s) => s.bg(now ? t.selected : t.hover).text_color(t.foreground))
        .on_click((_e, cx) => { if (!this.busy) cx.spawn((cx) => this.show(cx, id)); })
        .child(label);
    }));
  }

  button(t, id, label, press, bad = false) {
    return div().id(`ot-${id}`).h(30).px(10).flex().flex_none().items_center().rounded(7).cursor_pointer().text_size(13)
      .text_color(bad ? t.failed ?? t.blocked : t.foreground).border(1).border_color(this.at === id ? t.accent : t.border)
      .hover((s) => s.bg(t.hover)).on_click((_e, cx) => press(cx)).child(label);
  }

  box(t, id, wide, wrong) {
    return h_flex().h(30).px(8).items_center().rounded(7).border(1).border_color(wrong ? t.failed ?? t.blocked : this.at === id ? t.accent : t.input ?? t.border)
      .when(Boolean(wide), (e) => e.w(wide).flex_none()).when(!wide, (e) => e.flex_1().min_w(0))
      .child(Input.new(this.inputs[id]).flex_1().h_full().text_size(13).text_color(t.foreground));
  }

  fromGhostty(t) {
    const tools = h_flex().id("ot-tools").flex_none().px(20).gap(8).items_center()
      .when(this.many(), (e) => e.child(this.box(t, "filter")))
      .child(this.button(t, "file", this.busy === "file" ? "Adding" : "Choose a theme file", (cx) => this.choose(cx)));
    if (!this.found.length) {
      return [v_flex().flex_1().min_h(0).gap(10)
        .child(div().px(20).text_size(13).text_color(t.muted).child("A Ghostty theme file has a background, a foreground and palette colors."))
        .child(tools)];
    }
    const { tile } = this.grid();
    const lines = this.lines().map((line) => {
      if (line.title) return div().id(`ot-head-${line.title}`).flex_none().px(20).pt(14).pb(4).text_size(13).text_color(t.muted).child(line.title);
      return h_flex().id(`ot-line-${line.from}`).flex_none().px(16).gap(GAP).children(line.items.map((item, n) => {
        const at = line.from + n;
        const chosen = at === this.tile && (this.at === "grid" || (this.at === "filter" && Boolean(this.query.trim())));
        return v_flex().id(`ot-tile-${item.id}`).w(tile).flex_none().p(3).gap(4).items_center().rounded(8).cursor_pointer()
          .border(1).border_color(chosen ? t.accent : CLEAR).when(chosen, (e) => e.bg(t.hover)).hover((s) => s.bg(t.hover))
          .on_click((_e, cx) => this.add(cx, { from: item.id }))
          .child(themePicture(item.colors, t.border))
          .child(div().w_full().truncate().text_center().text_size(11).text_color(chosen ? t.foreground : t.muted).child(this.busy === item.id ? "Adding" : item.name));
      }));
    });
    const list = this.elastic.attach(v_flex().id("ot-ghostty").flex_1().min_h(0).w_full().pb(16).overflow_y_scroll())
      .children(lines.length ? this.elastic.rows(lines) : [div().px(24).py(8).text_size(13).text_color(t.muted).child("No matching themes")]);
    return [tools, v_flex().id("ot-list").flex_1().min_h(0).w_full().on_scroll_wheel((_e, cx) => this.grow(cx)).child(list)];
  }

  // more tiles are drawn as the end comes near
  grow(cx) {
    const h = this.elastic.handle;
    if (this.most >= this.found.length || h.offset().y + h.viewport_size().height * 2 < h.content_size().height) return;
    this.most += MORE;
    cx.notify();
  }

  field(t, id, label) {
    const bad = this.wrong[id];
    const used = !bad && this.seen?.changed?.[id];
    const why = id === "background" ? "Hard to read on, so the window uses" : "Hard to see on this background, so";
    return v_flex().id(`ot-field-${id}`).flex_none().gap(3)
      .child(h_flex().gap(8).items_center()
        .child(div().w(84).flex_none().text_size(13).text_color(t.foreground).child(label))
        .child(this.swatch(t, id)).child(this.box(t, id, 92, bad)))
      .when(Boolean(bad), (e) => e.child(div().id(`ot-bad-${id}`).pl(92).text_size(12).text_color(t.failed ?? t.blocked).child(bad)))
      .when(Boolean(used), (e) => e.child(div().pl(92).text_size(12).whitespace_nowrap().text_color(t.muted).child(`${why} ${used}${id === "background" ? "" : " is used"}`)));
  }

  swatch(t, id) {
    const typed = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(this.values[id].trim())?.[1];
    const hex = typed?.length === 3 ? typed.replace(/./g, "$&$&") : typed;
    const shown = hex && (this.seen?.changed?.[id] ?? `#${hex}`);
    return div().size(18).flex_none().rounded(5).border(1).border_color(t.border).when(Boolean(shown), (e) => e.bg(shown));
  }

  terminalColors(t) {
    return HUES.map((hue, i) => {
      const pair = [`ansi${i}`, `ansi${i + 8}`];
      const bad = pair.map((id) => this.wrong[id]).find(Boolean);
      return v_flex().id(`ot-hue-${i}`).flex_none().gap(3)
        .child(h_flex().gap(8).items_center()
          .child(div().w(84).flex_none().text_size(13).text_color(t.foreground).child(hue))
          .children(pair.flatMap((id) => [this.swatch(t, id), this.box(t, id, 92, this.wrong[id])])))
        .when(Boolean(bad), (e) => e.child(div().pl(92).text_size(12).text_color(t.failed ?? t.blocked).child(bad)));
    });
  }

  sample(narrow) {
    const s = this.seen;
    if (!s) return div();
    const c = s.colors;
    const font = settings()?.font ?? "JetBrains Mono";
    const line = (...parts) => h_flex().gap(8).children(parts.map(([text, color]) => div().text_size(12).font_family(font).whitespace_nowrap().text_color(color).child(text)));
    return v_flex().id("ot-sample").w_full().rounded(9).overflow_hidden().border(1).border_color(c.border).bg(c.background)
      .child(h_flex().h(32).flex_none().px(8).gap(4).items_center().bg(c.chrome)
        .child(div().h(22).px(8).flex().items_center().rounded(6).bg(c.selected).text_size(12).text_color(c.foreground).child("storefront"))
        .child(div().h(22).px(8).flex().items_center().text_size(12).text_color(c.muted).child("docs"))
        .child(div().flex_1())
        .child(div().h(20).px(8).flex().items_center().rounded(6).bg(c.accent).text_size(11).text_color(c.accent_foreground).child("Open")))
      .child(v_flex().px(12).py(10).gap(5).overflow_hidden()
        .child(line(["~/storefront", s.ansi[4]], ["main", s.ansi[5]]))
        .child(line(["$", s.ansi[8]], ["git status --short", s.foreground]))
        .when(!narrow, (e) => e.child(line(["A", s.ansi[2]], ["src/checkout.js", s.foreground]))
          .child(line(["M", s.ansi[3]], ["src/cart.js", s.foreground]))
          .child(line(["D", s.ansi[1]], ["src/old-cart.js", s.foreground]))
          .child(line(["2 tests passed", s.ansi[10]], ["in 1.2s", s.ansi[6]])))
        .child(v_flex().pt(4).gap(4).children([0, 8].map((from) => h_flex().gap(4).children(s.ansi.slice(from, from + 8).map((a) => div().size(14).rounded(4).bg(a)))))));
  }

  colors(t, narrow) {
    const faint = this.seen?.faint ?? [];
    const rows = [
      v_flex().id("ot-field-name").flex_none().gap(3)
        .child(h_flex().gap(8).items_center().child(div().w(84).flex_none().text_size(13).text_color(t.foreground).child("Name")).child(this.box(t, "name", 220, this.wrong.name)))
        .when(Boolean(this.wrong.name), (e) => e.child(div().id("ot-bad-name").pl(92).text_size(12).text_color(t.failed ?? t.blocked).child(this.wrong.name))),
      ...MAIN.map(([id, label]) => this.field(t, id, label)),
      h_flex().flex_none().pt(8).gap(8).text_size(12).text_color(t.muted).child(div().w(84).flex_none().child("Terminal"))
        .child(div().w(118).flex_none().child("Normal")).child(div().child("Bright")),
      ...this.terminalColors(t),
    ];
    const notes = faint.length ? `Hard to read on this background: ${faint.map(colorName).join(", ")}` : "";
    const fields = this.elastic.attach(v_flex().id("ot-colors").min_h(0).pl(20).pr(12).pb(12).gap(6).overflow_y_scroll()).children(this.elastic.rows(rows));
    const side = v_flex().flex_none().gap(8).child(this.sample(narrow)).when(Boolean(notes), (e) => e.child(div().id("ot-faint").text_size(12).text_color(t.muted).child(notes)));
    const body = narrow
      ? v_flex().flex_1().min_h(0).gap(12).child(side.px(20)).child(fields.flex_1())
      : h_flex().flex_1().min_h(0).items_start().child(fields.w(400).flex_none().h_full()).child(side.flex_1().min_w(0).pl(8).pr(20));
    const foot = h_flex().id("ot-foot").flex_none().px(20).py(12).gap(4).justify_end().border_t(1).border_color(t.border)
      .child(dialogButton(t, "ot-cancel", "Cancel", { key: "Esc" }).border(1).border_color(this.at === "cancel" ? t.accent : CLEAR).on_click((_e, cx) => this.leave(cx)))
      .child(dialogButton(t, "ot-save", this.busy === "save" ? "Saving" : "Save", { key: "Enter", strong: true }).border(1).border_color(this.at === "save" ? t.accent : CLEAR)
        .on_click((_e, cx) => this.save(cx)));
    return [body, foot];
  }

  yours(t) {
    const rows = this.own().map((item, i) => {
      const asking = this.asking === item.name;
      const title = themeTitle(item.name);
      return h_flex().id(`ot-own-${item.name}`).flex_none().mx(12).px(8).py(6).gap(12).items_center().rounded(8)
        .child(div().w(92).flex_none().child(themePicture(item.colors, t.border)))
        .child(div().flex_1().min_w(0).truncate().text_size(14).text_color(t.foreground).child(asking ? `Remove ${title}?` : title))
        .child(this.button(t, `row-${i}-0`, asking ? "Keep" : "Edit", (cx) => { this.at = `row-${i}-0`; this.press(cx, item.name, 0); }))
        .child(this.button(t, `row-${i}-1`, this.busy === item.name ? "Removing" : "Remove", (cx) => { this.at = `row-${i}-1`; this.press(cx, item.name, 1); }, asking));
    });
    return [this.elastic.attach(v_flex().id("ot-mine").flex_1().min_h(0).w_full().pb(12).gap(2).overflow_y_scroll()).children(this.elastic.rows(rows))];
  }

  render() {
    const t = onPopover(theme());
    const narrow = Boolean(this.wide) && this.wide < NARROW;
    const body = this.view === "ghostty" ? this.fromGhostty(t) : this.view === "colors" ? this.colors(t, narrow) : this.view === "mine" ? this.yours(t) : [];
    const turn = (by) => (_e, cx) => { if (this.view) { this.step(by); cx.notify(); } };
    const card = this.appear.on(v_flex().id("ot-card")).w(760).h(580).max_w_full().max_h_full().bg(t.popover).rounded(12).border(1).border_color(t.border).shadow_xl().overflow_hidden()
      .on_mouse_down_out(() => { if (!this.busy && !(this.view === "colors" && this.dirty)) this.close(); })
      .on_size_change((size, cx) => {
        const wide = Math.round(size.width / (Number(settings()?.zoom) || 1));
        if (wide !== this.wide) { this.wide = wide; cx.notify(); }
      })
      .child(h_flex().flex_none().pl(20).pr(12).pt(12).pb(8).items_center()
        .child(div().flex_1().min_w(0).truncate().text_size(16).font_semibold().text_color(t.foreground).child(this.editing ? `Edit ${themeTitle(this.editing)}` : "Add a theme"))
        .child(div().id("ot-close").flex_none().h(28).px(8).flex().items_center().rounded(7).cursor_pointer().text_size(12).text_color(t.muted)
          .hover((s) => s.bg(t.hover).text_color(t.foreground)).on_click(() => this.close()).child("Esc")))
      .when(!this.editing && Boolean(this.view), (e) => e.child(this.segments(t)))
      .child(div().h(12).flex_none())
      .children(body)
      .when(Boolean(this.error), (e) => e.child(div().id("ot-error").flex_none().px(20).py(10).text_size(12).text_color(t.failed ?? t.blocked).child(this.error)));
    return div().id("dactyl-own-theme").size_full().flex().items_center().justify_center().p(16).track_focus(this.handle)
      .key_context(CONTEXT).on_action(TABS[0][1], turn(1)).on_action(TABS[1][1], turn(-1))
      .on_key_down((e, cx) => this.key(e, cx))
      .child(card);
  }
}
