import { View, div, image, svg } from "gpui-kit";
import { v_flex, h_flex, ScrollHandle } from "gpui-base";
import { props, closeOverlay, exec, theme, themes, run, spaces, panes, agents, settings, shared, setShared, layoutOptions, machines, nextCommand, checking, appHome, home, readTextFile } from "herdr";
import { findSetups, bringOver, amountOf, settled, CARD as COPY_CARD } from "./dactyl-bring.js";
import { changeSettings, matchSidebar, setOption, sidebarChoice } from "./dactyl-arrange.js";
import { paletteOf } from "./dactyl-look.js";
import { ADD_YOUR_OWN, addPicture, canAddTheme, openOwnTheme } from "./dactyl-own-theme.js";
import { reduced } from "./dactyl-motion.js";
import { scrollbar } from "./dactyl-scrollbar.js";
import { bindAgain, bindTabs, onTab } from "./dactyl-tabs.js";
import { behind } from "./dactyl-repeat.js";
import { questions } from "./dactyl-system.js";
import { indicator } from "./dactyl-status.js";
import { shownTheme, storedThemes, wear } from "./dactyl-wear.js";
import { WELCOME, FILM, LAND, LONGEST, filming, alone, playOpening, openWelcome, leaveWelcome } from "./dactyl-welcome.js";
import { sourcesOf, ready, away, summaryOf, planOf, progressOf, chosen, shellsOf } from "./bring.js";
import { cardsOf, nameOf, REX } from "./cards.js";

const SIDEBAR = [["hidden", "Hidden"], ["left", "Left"], ["right", "Right"]];
const BAR = [["top", "Top"], ["bottom", "Bottom"]];
const WINDOW = [["solid", "Solid"], ["glass", "Glass"]];
const WAYS = [["live", "Live"], ["copy", "New shells"]];

// the look comes first when the search for setups takes longer than this
const SEARCH = 1200;
const OUT = 50;
const IN = 100;
const TITLE_AT = 400;
const ROWS_AT = 440;
const EDGE = 24;
// the pane's header is empty over this page, so the middle is higher up
const HIGHER = 16;
// how long sessions that arrive on their own can take the page's place
const ARRIVE = 15000;
const CARD = { least: 116, gap: 12 };


const glassOn = () => /^dactyl-(glass|frost)$/.test(shared("layout") ?? "");
const wash = (t, alpha) => (/^#[0-9a-f]{6}/i.test(t.foreground ?? "") ? t.foreground.slice(0, 7) + alpha : t.selected);

// set when the page is asked for again: the dialog that asked had the keyboard
const ASKED = "dactyl.welcome.asked";

export default class DactylWelcome extends View {
  init(_props, cx) {
    if (checking()) return;
    const { overlay } = props() ?? {};
    if (overlay) {
      // a key, the palette or the window's own welcome asked for the page as a dialog
      if (!reduced() && machines()[0]?.layout === "ready") playOpening();
      cx.spawn(async (cx) => {
        await openWelcome(cx);
        closeOverlay(overlay);
        setShared(ASKED, Date.now());
      });
      this.asked = true;
      return;
    }
    this.handle = cx.focus_handle();
    this.asking = shared(ASKED);
    this.scroll = ScrollHandle.new();
    this.cardScroll = ScrollHandle.new();
    this.sources = [];
    this.lines = new Map();
    this.had = new Set(spaces().map((s) => s.id));
    this.came = [];
    this.size = null;
    this.handle.focus();
    bindTabs(cx);
    cx.spawn(async (cx) => {
      this.canAdd = canAddTheme() && (await readTextFile(`${appHome()}/mods/dactyl-own-theme/mod.json`).catch(() => null)) !== null;
      cx.notify();
    });
    // the opening has the keyboard until it is over
    this.behindFilm = Boolean(filming());
    if (!this.behindFilm) this.hold(cx);
    cx.spawn((cx) => this.keep(cx));
    cx.spawn((cx) => this.search(cx));
    cx.timer.after(SEARCH, (cx) => { if (!this.step) { this.enter("look"); cx.notify(); } });
    cx.spawn(async (cx) => {
      for (;;) {
        if (await nextCommand() === "focus") this.handle.focus();
        cx.notify();
      }
    });
  }

  async search(cx) {
    if (this.searching) return;
    this.searching = true;
    const found = await findSetups();
    this.searching = false;
    if (found) {
      this.sources = sourcesOf(found, this.sources);
      this.used = found.in_use;
      this.large = found.large;
    }
    if (!this.step) this.enter(ready(this.sources) ? "bring" : "look");
    else if (this.step === "look" && !this.touched && ready(this.sources)) this.go("bring", cx);
    cx.notify();
  }

  enter(step) {
    this.first ??= step;
    this.step = step;
    this.copying = false;
    this.at = null;
    if (step === "look") {
      this.dress();
      this.cards = null;
    }
  }

  // on a first start, someone who comes from Rex starts in the colors they know, unless they chose others before
  async dress() {
    const rex = this.sources.find((s) => s.id === "rex");
    if (this.dressed || !rex || !alone()) return;
    this.dressed = true;
    if (rex.rows.some((r) => r.kind === "look") || settings()?.appearance) return;
    const { dark, light } = await storedThemes(shared("layout"));
    if ((dark ?? "dactyl") === "dactyl" && (light ?? "dactyl-light") === "dactyl-light") this.wear(REX);
  }

  go(step, cx) {
    if (this.turning) return;
    // shortcuts that came over made the window read keys.json again, which forgets tab
    for (const ms of [0, 1000]) cx.timer.after(ms, bindAgain);
    if (reduced()) {
      this.enter(step);
      return cx.notify();
    }
    this.turning = "out";
    cx.notify();
    cx.timer.after(OUT, (cx) => {
      this.enter(step);
      this.turning = "in";
      cx.notify();
      cx.timer.after(16, (cx) => { this.turning = null; cx.notify(); });
    });
  }

  finish(cx) {
    if (this.ending) return;
    this.ending = true;
    cx.spawn(async (cx) => {
      await this.writing;
      this.count();
      const busy = this.came.find((id) => agents().some((a) => a.space === id));
      await leaveWelcome(cx, busy ?? this.came[0]);
      this.ending = false;
    });
  }

  // the sessions that came over, in the order they did
  count() {
    for (const s of spaces()) {
      if (this.had.has(s.id)) continue;
      this.had.add(s.id);
      this.came.push(s.id);
    }
  }

  // the window turns to sessions from Rex as soon as they are there, so the page comes back
  async stay(cx) {
    const before = new Set(spaces().map((s) => s.id));
    for (let end = Date.now() + ARRIVE, back = false; Date.now() < end && !this.ending;) {
      const pane = panes().find((p) => p.mod === WELCOME);
      if (!pane) return;
      this.count();
      const shown = spaces().find((s) => s.active);
      if (shown && !before.has(shown.id)) {
        run("pane.focus", { pane: pane.pane });
        if (!back) end = Date.now() + 1500;
        back = true;
      }
      await cx.sleep(40);
    }
  }

  save(work) {
    this.writing = (this.writing ?? Promise.resolve()).then(work);
    return this.writing;
  }

  // ---- bring your setup

  toCopy() {
    return planOf(this.sources).filter(({ id }) => !["done", "already"].includes(this.lines.get(id)?.state));
  }

  bring(cx, sure = false) {
    if (this.copying) return;
    const plan = this.toCopy();
    this.touched = true;
    if (!plan.length) return this.go("look", cx);
    // many shells at once are asked about first
    this.confirm = !sure && shellsOf(plan).terminals > (this.large ?? 0);
    if (this.confirm) {
      this.at = null;
      this.sure = settled();
      return cx.notify();
    }
    const copy = String(Date.now());
    this.copying = true;
    for (const { id } of plan) this.lines.delete(id);
    cx.notify();
    cx.spawn(async (cx) => {
      for (const { id } of plan) {
        this.now = id;
        cx.notify();
        if (id === "rex.sessions") cx.spawn((cx) => this.stay(cx));
        const [line] = await bringOver([id], undefined, copy);
        this.lines.set(id, line);
        this.count();
        if (line.state === "stopped") break;
      }
      const stopped = plan.some(({ id }) => this.lines.get(id)?.state === "stopped");
      // what was stopped is still there to copy
      if (stopped) for (const { id } of plan) if (this.lines.get(id)?.state === "stopped") this.lines.delete(id);
      this.now = null;
      this.wrong = plan.some(({ id }) => ["failed", "partly"].includes(this.lines.get(id)?.state));
      const pane = panes().find((p) => p.mod === WELCOME);
      if (pane && !pane.focused) run("pane.focus", { pane: pane.pane });
      if (this.wrong || stopped) this.copying = false;
      cx.notify();
      if (stopped) return this.search(cx);
      if (this.wrong) return;
      await cx.sleep(400);
      this.go("look", cx);
    });
  }

  // Rex may have been started since, when the page has the keyboard again
  watchAway(cx) {
    const here = !behind() && panes().some((p) => p.mod === WELCOME && p.focused);
    if (here && this.here === false && !this.copying && away(this.sources)) cx.spawn((cx) => this.search(cx));
    this.here = here;
  }

  // ---- make it yours

  wear(name) {
    const found = themes().find((x) => x.name === name);
    if (!found) return;
    this.pick = { name, at: Date.now() };
    wear({ pick: name });
    this.save(() => changeSettings((s) => ({ ...s, appearance: found.light ? "light" : "dark" })));
  }

  choose(key, value, cx) {
    this.touched = true;
    if (key === "window") {
      this.hold(cx);
      if ((value === "glass") !== glassOn()) wear({ look: value === "solid" ? "dactyl" : shared("dactyl.glass.blur") === false ? "dactyl-frost" : "dactyl-glass" });
    } else {
      if (key === "sidebar") matchSidebar(value);
      this.save(() => setOption(key, value));
    }
    cx.notify();
  }

  // the cards keep their order while one after the other is tried, and take in a theme that came from elsewhere
  themesNow() {
    const now = paletteOf(shownTheme() ?? "dactyl");
    if (this.pick && (now === this.pick.name || Date.now() - this.pick.at > 4000)) {
      this.pick = null;
      this.seen = now;
    }
    if (!this.cards || (!this.pick && now !== this.seen)) {
      const rex = this.sources.some((s) => s.id === "rex") && !this.sources.some((s) => s.rows.some((r) => r.kind === "look"));
      this.cards = cardsOf(themes(), this.pick?.name ?? now, rex);
      this.cardScroll.scroll_to_item(0);
    }
    if (!this.pick) this.seen = now;
    return this.pick?.name ?? now;
  }

  // ---- keys

  // the keyboard goes elsewhere when the layout changes under the page, or the palette closes over it
  hold(cx) {
    for (const ms of [50, 100, 200, 700, 1500]) cx.timer.after(ms, () => { if (panes().some((p) => p.mod === WELCOME && p.focused)) this.handle.focus(); });
  }

  // nothing tells the page that a popup over it has closed, or that sessions from Rex took the keyboard as they came
  async keep(cx) {
    const lost = () => !behind() && !filming() && !this.handle.is_focused() && panes().some((p) => p.mod === WELCOME && p.focused);
    for (;;) {
      await cx.sleep(300);
      if (lost() && (await this.overlays())?.every((name) => name === "dactyl-toast" || name === COPY_CARD.mod) && lost()) this.handle.focus();
    }
  }

  async overlays() {
    try {
      const r = await exec(...questions(home(), appHome()).status, { timeout: 5000 });
      return r.code === 0 ? JSON.parse(r.stdout).overlays : null;
    } catch {
      return null;
    }
  }

  // what the keyboard can be on, in order. act is Enter and Space, turn the left and right arrows.
  // Enter on one without act is the page's main button
  control(id, act, turn, row) {
    this.controls.push({ id, act, turn, row });
    return this.keyed && this.at === id;
  }

  ring(t, on, el, round, above = 4) {
    return on ? el.relative().child(div().absolute().left(-4).right(-4).top(-above).bottom(-above).rounded(round + 4).border(2).border_color(t.accent)) : el;
  }

  // nothing tells the page that the panel has closed
  async add(cx) {
    this.touched = true;
    openOwnTheme();
    for (let open = true; open;) {
      await cx.sleep(400);
      open = Boolean((await this.overlays())?.includes("dactyl-own-theme"));
    }
    this.cards = null;
    cx.notify();
    this.hold(cx);
  }

  move(by) {
    const list = this.controls ?? [];
    const at = list.findIndex((c) => c.id === this.at);
    // back comes first, but the page starts after it
    const start = list[0]?.id === "back" ? 1 : 0;
    const next = list[at < 0 ? (by > 0 ? start : list.length - 1) : (at + by + list.length) % list.length];
    this.keyed = true;
    this.at = next?.id ?? null;
    if (next?.row !== undefined) this.scroll.scroll_to_item(next.row);
  }

  key(e, cx) {
    const list = this.controls ?? [];
    const at = list.findIndex((c) => c.id === this.at);
    const move = (by) => this.move(by);
    if (e.modifiers?.control || e.modifiers?.alt || e.modifiers?.platform) return;
    if (e.key === "down") move(1);
    else if (e.key === "up") move(-1);
    else if (e.key === "left" || e.key === "right") {
      const turn = list[at]?.turn;
      this.keyed = true;
      if (turn) turn(e.key === "left" ? -1 : 1, cx);
      else move(e.key === "left" ? -1 : 1);
    } else if (e.key === "enter" || e.key === "space") {
      if (e.is_held) return cx.stop_propagation();
      if (this.keyed && list[at]?.act) list[at].act(cx);
      else if (e.key === "enter") this.main?.(cx);
    } else if (e.key === "escape") this.back(cx);
    else return;
    cx.stop_propagation();
    cx.notify();
  }

  back(cx) {
    if (this.copying) return;
    if (this.confirm) this.confirm = false;
    else if (this.step === "look" && ready(this.sources)) this.go("bring", cx);
    else if (this.step?.startsWith("from-")) this.go("bring", cx);
    else this.finish(cx);
  }

  // ---- parts

  tick(t, on) {
    const el = div().size(22).flex_none().rounded(7).flex().items_center().justify_center();
    return on ? el.bg(t.accent).child(svg("mods/dactyl-welcome/check.svg").size(13).text_color(t.accent_foreground ?? "#FFFFFF")) : el.border(1.5).border_color(t.dim);
  }

  swatch(t, c) {
    return h_flex().w(30).h(18).flex_none().items_center().justify_center().rounded(5).bg(c.background).border(1).border_color(t.hairline ?? t.border)
      .child(div().text_size(10).line_height("12px").text_color(c.foreground).child("Aa"));
  }

  mark(t, progress, otherwise) {
    if (!progress) return otherwise;
    const el = div().size(22).flex_none().flex().items_center().justify_center();
    if (progress.state === "working") return el.child(indicator("working", t));
    if (progress.state === "done") return el.child(svg("mods/dactyl-welcome/check.svg").size(15).text_color(t.done));
    return el.child(div().size(8).rounded(4).bg(t.failed));
  }

  segments(t, id, list, now, set, row, small) {
    const values = list.map(([v]) => v);
    const at = values.indexOf(now);
    const on = this.control(id, null, (by, cx) => set(values[Math.min(values.length - 1, Math.max(0, at + by))], cx), row);
    return this.ring(t, on, h_flex().id(`welcome-${id}`).flex_none().h(34).p(3).rounded(10).bg(wash(t, "0F")).children(list.map(([value, label]) =>
      div().id(`welcome-${id}-${value}`).h(28).flex().items_center().justify_center().rounded(8).text_size(13)
        .when(Boolean(small), (e) => e.px(12)).when(!small, (e) => e.w(78))
        .text_color(value === now ? t.foreground : t.muted)
        .when(value === now, (e) => e.bg(wash(t, "1F")).font_medium())
        .hover((h) => h.text_color(t.foreground))
        .on_click((_e, cx) => { cx.stop_propagation(); set(value, cx); cx.notify(); }).child(label))), 10);
  }

  // without act it only keeps its place. enter: what Enter does with nothing picked by key, for the strong one
  button(t, id, label, act, row, strong, enter = act) {
    if (strong) this.main = enter;
    const el = div().id(`welcome-${id}`).flex_none().h(44).flex().items_center().text_size(15).rounded(12).child(label);
    if (!act) return strong ? el.px(22).bg(t.accent).text_color(t.accent_foreground ?? "#FFFFFF").font_semibold().opacity(0.4) : el.px(6).text_color(t.muted).font_medium().opacity(0.4);
    const on = this.control(id, act, undefined, row);
    el.on_click((_e, cx) => act(cx));
    return this.ring(t, on, strong
      ? el.px(22).bg(t.accent).text_color(t.accent_foreground ?? "#FFFFFF").font_semibold().hover((s) => s.opacity(0.9))
      : el.px(6).text_color(t.muted).font_medium().hover((s) => s.text_color(t.foreground)), strong ? 12 : 8);
  }

  title(t, text) {
    return div().flex_none().text_size(32).line_height("40px").font_semibold().text_color(t.foreground).child(text);
  }

  // ---- pages. each gives its blocks, top to bottom, with their heights: [height, element]

  bringPage(t, width) {
    const rows = this.sources.map((source, i) => {
      const mine = chosen(source);
      const working = mine.find((r) => progressOf(r, this.lines, this.now)?.state === "working");
      const all = mine.map((r) => ({ label: r.label, ...progressOf(r, this.lines, this.now) })).filter((p) => p.state);
      const wrong = all.filter((p) => p.state === "failed").map((p) => `${p.label}: ${p.text.replace(/^(Could|The|It) /, (w) => w.toLowerCase())}`);
      const progress = working ? { state: "working" } : wrong.length ? { state: "failed" } : all.length === mine.length && all.length ? { state: "done" } : null;
      const some = mine.length > 0;
      const can = source.rows.some((r) => r.state === "ready");
      const flip = (cx) => {
        if (this.copying || !can) return;
        this.touched = true;
        const next = some ? [] : source.off ?? source.rows.filter((r) => r.usual).map((r) => r.id);
        // plugins and machines are only ticked one by one
        if (!some && !next.length) return open(cx);
        if (some) source.off = mine.map((r) => r.id);
        for (const r of source.rows) if (r.state === "ready") r.on = next.includes(r.id);
      };
      const open = (cx) => { this.touched = true; this.go(`from-${source.id}`, cx); };
      const row = 2 + i;
      const on = can && !this.copying && this.control(`source-${source.id}`, flip, undefined, row);
      const text = working ? `Copying ${working.label.toLowerCase()}` : wrong.length ? wrong.join(". ") : summaryOf(source);
      const choose = this.copying ? null : this.ring(t, this.control(`open-${source.id}`, open, undefined, row),
        div().id(`welcome-open-${source.id}`).flex_none().h(32).px(8).flex().items_center().rounded(8).text_size(14).font_medium().text_color(t.accent)
          .hover((s) => s.bg(wash(t, "0F"))).on_click((_e, cx) => { cx.stop_propagation(); open(cx); }).child("Choose"), 8);
      return [76, this.ring(t, on, h_flex().id(`welcome-source-${source.id}`).w(Math.min(560, width)).h(76).flex_none().px(4).items_center()
        .when(i > 0, (e) => e.border_t(1).border_color(t.hairline ?? t.border))
        .when(can && !this.copying, (e) => e.on_click((_e, cx) => { flip(cx); cx.notify(); }))
        .child(this.mark(t, progress ?? (can || away([source]) ? null : { state: "done" }), can ? this.tick(t, some) : div().size(22).flex_none()))
        .child(v_flex().flex_1().min_w(0).pl(18).pr(12).gap(3)
          .child(div().text_size(16).line_height("21px").font_semibold().text_color(t.foreground).child(source.name))
          .child(div().text_size(14).line_height("19px").truncate().text_color(wrong.length && !working ? t.failed : t.muted).child(text)))
        .children(choose ? [choose] : []), 8, 0)];
    });
    const at = 2 + rows.length;
    const shells = shellsOf(this.toCopy());
    const label = shells.sessions ? `Copy ${amountOf(shells.sessions, shells.terminals)}` : "Bring over";
    const cancel = (cx) => { this.confirm = false; cx.notify(); };
    // in a window that is being used, Enter alone copies nothing
    const buttons = this.copying ? [this.button(t, "fresh", "Start fresh", null, at), this.button(t, "bring", "Bring over", null, at, true)]
      : this.confirm && shells.sessions ? [this.button(t, "sure", label, (cx) => { if (this.sure()) this.bring(cx, true); }, at), this.button(t, "cancel", "Cancel", cancel, at, true)]
      : this.wrong ? [this.button(t, "again", "Try again", (cx) => this.bring(cx), at), this.button(t, "on", "Continue", (cx) => this.go("look", cx), at, true)]
      : [this.button(t, "fresh", "Start fresh", (cx) => { this.touched = true; this.go("look", cx); }, at),
        this.button(t, "bring", label, (cx) => this.bring(cx), at, true, this.used ? null : (cx) => this.bring(cx))];
    const names = this.sources.map((s) => s.name);
    const from = names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : names[0];
    const lead = div().text_size(16).line_height("22px").text_color(t.muted).child(this.confirm && shells.sessions ? `This opens ${shells.terminals} terminals, and each starts a shell` : `Your ${from} setup comes with you`);
    return { icon: true, title: "Bring your setup", gap: 10, blocks: [[22, lead], ...rows], between: 24, foot: 28, buttons };
  }

  fromPage(t, width, source) {
    const back = this.backButton(t, 0);
    const w = Math.min(640, width);
    const narrow = w < 560;
    const rows = source.rows.map((r, i) => {
      const progress = progressOf(r, this.lines, this.now);
      const can = r.state === "ready" && progress?.state !== "done";
      const flip = () => { if (can) { r.on = !r.on; this.touched = true; } };
      const on = can && this.control(`item-${r.id}`, flip, undefined, 1 + i);
      const both = r.ways?.live && r.ways?.copy && r.on;
      const lead = r.state === "ready" ? this.mark(t, progress, this.tick(t, r.on))
        : div().size(22).flex_none().flex().items_center().justify_center().children(r.state === "used" ? [svg("mods/dactyl-welcome/check.svg").size(15).text_color(t.done)] : []);
      const more = progress?.state === "failed" ? progress.text : both && r.way === "live" ? "Closing one in Dactyl also ends it in Rex" : !r.on ? null
        : r.kind === "plugins" ? "Plugins run with your full access" : r.kind === "machines" ? "Dactyl connects to each over SSH" : null;
      const tall = more || narrow ? 72 : 60;
      return [tall, this.ring(t, on, h_flex().id(`welcome-item-${r.id}`).w(w).h(tall).flex_none().px(4).items_center()
        .when(i > 0, (e) => e.border_t(1).border_color(t.hairline ?? t.border))
        .when(can, (e) => e.on_click((_e, cx) => { flip(); cx.notify(); }))
        .child(lead)
        .child((narrow ? v_flex().gap(2) : h_flex().items_center()).flex_1().min_w(0).pl(18).pr(12)
          .child(div().when(!narrow, (e) => e.w(168)).flex_none().text_size(15).font_medium().text_color(r.state === "away" ? t.muted : t.foreground).child(r.label))
          .child(v_flex().flex_1().min_w(0).gap(1).text_size(14).text_color(t.muted)
            .child(h_flex().items_center().gap(8).children(r.colors ? [this.swatch(t, r.colors)] : []).child(div().min_w(0).truncate().child(r.detail)))
            .children(more ? [div().truncate().text_size(13).text_color(progress?.state === "failed" ? t.failed : t.dim).child(more)] : [])))
        .children(both && !progress ? [this.segments(t, `way-${r.id}`, WAYS, r.way, (v) => { r.way = v; this.touched = true; }, 1 + i, true)] : []), 8, 0)];
    });
    return { back, title: `From ${source.name}`, gap: 28, blocks: rows, foot: 32, buttons: [this.button(t, "chosen", "Done", (cx) => this.go("bring", cx), 1 + rows.length, true)] };
  }

  card(t, i, picked, w) {
    const { name, colors: c } = this.cards[i];
    const on = name === picked;
    return v_flex().id(`welcome-theme-${name}`).w(w).flex_none().items_center().gap(10)
      .on_click((_e, cx) => { this.touched = true; this.wear(name); cx.notify(); })
      .child(v_flex().w(w).h(96).rounded(12).p(on ? 13 : 14).border(on ? 2 : 1).border_color(on ? c.accent : t.hairline ?? t.border).bg(c.background).justify_between()
        .child(h_flex().items_center().justify_between()
          .child(div().text_size(20).line_height("24px").font_semibold().text_color(c.foreground).child("Aa"))
          .child(div().w(9).h(20).rounded(2).bg(c.cursor ?? c.accent)))
        .child(h_flex().gap(5).children([1, 3, 2, 6, 4, 5].map((n) => div().size(12).flex_none().rounded(6).bg(c[`ansi${n}`] ?? c.foreground)))))
      .child(div().w_full().text_center().truncate().text_size(13).line_height("18px").text_color(on ? t.foreground : t.muted).when(on, (e) => e.font_semibold()).child(nameOf(name)));
  }

  lookPage(t, width) {
    const back = ready(this.sources) ? this.backButton(t, 0) : null;
    const w = Math.min(716, width);
    const picked = this.themesNow();
    const at = this.cards.findIndex((c) => c.name === picked);
    const onCards = this.control("themes", null, (by, cx) => {
      const next = Math.min(this.cards.length - 1, Math.max(0, at + by));
      this.touched = true;
      this.wear(this.cards[next].name);
      this.cardScroll.scroll_to_item(next);
      cx.notify();
    }, 1);
    // whole cards, the last place for adding one
    const many = Math.min(5, Math.floor((w + CARD.gap) / (CARD.least + CARD.gap)));
    const cardW = Math.floor((w - (many - 1) * CARD.gap) / many);
    const cardsW = this.canAdd ? w - cardW - CARD.gap : w;
    const cards = h_flex().id("welcome-themes").w(cardsW).h(124).flex_none().gap(CARD.gap).overflow_x_scroll().track_scroll(this.cardScroll)
      .children(this.cards.map((_c, i) => this.card(t, i, picked, cardW)));
    const strip = h_flex().w(w).flex_none().gap(CARD.gap).items_start().child(this.ring(t, onCards, div().w(cardsW).flex_none().child(cards), 12));
    if (this.canAdd) {
      const add = (cx) => cx.spawn((cx) => this.add(cx));
      const on = this.control("add", add, undefined, 1);
      strip.child(v_flex().id("welcome-add").w(cardW).flex_none().gap(10).items_center().on_click((_e, cx) => add(cx))
        .child(this.ring(t, on, div().w_full().child(addPicture(t).h(96).rounded(12).hover((h) => h.bg(wash(t, "0A")))), 12))
        .child(div().text_size(13).line_height("18px").text_color(t.muted).child(ADD_YOUR_OWN)));
    }
    const opts = layoutOptions();
    const settingsRows = [
      ["Sidebar", "sidebar", SIDEBAR, sidebarChoice(opts)], ["Tab bar", "bar", BAR, opts.bar ?? "top"], ["Window", "window", WINDOW, glassOn() ? "glass" : "solid"],
    ].map(([label, key, list, now], i) => [56, h_flex().w(w).h(56).flex_none().items_center().justify_between().border_t(1).border_color(t.hairline ?? t.border)
      .child(div().text_size(15).font_medium().text_color(t.foreground).child(label))
      .child(this.segments(t, key, list, now, (v, cx) => this.choose(key, v, cx), 2 + i))]);
    const buttons = [this.button(t, "done", "Done", (cx) => this.finish(cx), 5, true)];
    return { back, icon: this.first === "look", title: "Make it yours", gap: 36, blocks: [[124, strip], ...settingsRows], between: 32, foot: 28, buttons };
  }

  // in the corner of every page after the first
  backButton(t, row) {
    const back = (cx) => this.back(cx);
    return this.ring(t, this.control("back", back, undefined, row), h_flex().id("welcome-back").h(32).pl(6).pr(10).gap(4).items_center().rounded(8).text_size(14).font_medium().text_color(t.muted)
      .hover((s) => s.bg(wash(t, "0F")).text_color(t.foreground)).on_click((_e, cx) => { cx.stop_propagation(); back(cx); })
      .child(svg("mods/dactyl-welcome/back.svg").size(16).text_color(t.muted)).child("Back"), 8);
  }

  page(t, width) {
    if (this.step === "look") return this.lookPage(t, width);
    const source = this.sources.find((s) => this.step === `from-${s.id}`);
    return source ? this.fromPage(t, width, source) : this.bringPage(t, width);
  }

  // on_size_change tells window px, and zoom scales what is drawn
  room() {
    const zoom = Number(settings()?.zoom) || 1;
    return { width: this.size.width / zoom, height: this.size.height / zoom };
  }

  // where everything goes for the room there is: the icon is smaller, then the page scrolls
  measure(page) {
    const { height } = this.room();
    const rest = 40 + page.gap + page.blocks.reduce((n, [h]) => n + h, 0) + (page.between ?? 0) + page.foot + 44;
    const large = height - rest - 28 - 112 >= EDGE * 2;
    const icon = page.icon ? (large ? 112 : 48) : 0;
    const under = icon ? (large ? 28 : 12) : 0;
    return { icon, under, top: Math.max(EDGE, Math.round((height - rest - icon - under) / 2) - HIGHER) };
  }

  // fades in and rises a little once the opening's icon has landed
  come(el, shown) {
    if (reduced()) return el;
    return el.relative().opacity(shown ? 1 : 0).transition("opacity", { duration: 160, easing: "ease-out" })
      .top(shown ? 0 : 10).spring("top", { response: 320, damping: 0.8 });
  }

  // the opening waits to hear where the icon goes, and the page for it to land there
  followFilm(cx, at) {
    const film = filming();
    if (!film) {
      if (shared(FILM)) cx.timer.after(0, () => setShared(FILM, null));
      if (this.behindFilm) this.hold(cx);
      this.behindFilm = this.told = false;
      return { icon: true, title: true, rows: true };
    }
    this.behindFilm = true;
    if (at.icon && this.told !== film.at) {
      this.told = film.at;
      cx.timer.after(0, () => setShared(LAND, { top: at.top, size: at.icon }));
    }
    const since = film.shrink ? Date.now() - film.shrink : -1;
    const stage = since < 0 ? 0 : since < TITLE_AT ? 1 : since < ROWS_AT ? 2 : 3;
    if (this.stage !== `${film.at} ${stage}`) {
      this.stage = `${film.at} ${stage}`;
      // an opening that stopped half way is over after a while
      const wait = stage === 1 ? TITLE_AT - since : stage === 2 ? ROWS_AT - since : film.at + LONGEST - Date.now();
      cx.timer.after(wait + 1, (cx) => cx.notify());
    }
    return { icon: false, title: since >= TITLE_AT, rows: since >= ROWS_AT };
  }

  render(cx) {
    if (this.asked || checking()) return div();
    if (shared(ASKED) !== this.asking) {
      this.asking = shared(ASKED);
      this.hold(cx);
      this.returns = true;
    }
    // the opening lands on the icon, which only the top of the first step has
    if (this.returns && !(this.copying || this.turning)) {
      this.returns = false;
      if (filming() && !filming().shrink && this.first) {
        if (this.step !== this.first) this.enter(this.first);
        this.scroll.scroll_to_item(0);
      }
    }
    const t = theme();
    const root = onTab(div().id("welcome"), (by) => this.move(by)).relative().size_full().bg(t.background).track_focus(this.handle)
      .on_size_change((size, cx) => { this.size = size; cx.notify(); })
      .on_mouse_down("left", (_e, cx) => { this.keyed = false; this.handle.focus(); cx.notify(); })
      .on_key_down((e, cx) => this.key(e, cx));
    if (!this.size || !this.step) return root;
    this.watchAway(cx);
    this.controls = [];
    const page = this.page(t, this.room().width - 2 * EDGE);
    const at = this.measure(page);
    const shown = this.followFilm(cx, at);
    const head = v_flex().relative().w_full().flex_none().items_center().pt(at.top)
      .when(at.icon > 0, (e) => e.child(div().size(at.icon).flex_none().mb(at.under)
        .children(shown.icon ? [image("mods/dactyl-opening/icon-224.webp").size(at.icon).rounded((at.icon * 15) / 64)] : [])))
      .child(this.come(this.title(t, page.title), shown.title))
      .children(page.back ? [div().absolute().left(16).top(16).child(this.come(page.back, shown.rows))] : []);
    const row = (el, above) => this.come(h_flex().w_full().flex_none().justify_center().pt(above).child(el), shown.rows);
    const body = page.blocks.map(([, el], i) => row(el, i === 0 ? page.gap : i === 1 ? page.between ?? 0 : 0));
    body.push(row(h_flex().h(44).gap(28).items_center().children(page.buttons), page.foot).pb(EDGE));
    const away = Boolean(this.turning);
    const list = v_flex().id("welcome-page").size_full().overflow_y_scroll().track_scroll(this.scroll).items_center()
      .child(head).children(body);
    const still = reduced() || !this.first;
    return root.child(scrollbar("welcome-page", still ? list
      : list.opacity(away ? 0 : 1).transition("opacity", { duration: this.turning === "out" ? OUT : IN, easing: "ease-out" })).size_full());
  }
}
