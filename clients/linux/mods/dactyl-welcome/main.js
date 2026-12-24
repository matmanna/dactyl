import { View, div, image, svg } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { props, closeOverlay, theme, themes, run, spaces, settings, shared, layoutOptions, notify } from "herdr";
import { changeSettings, setOption } from "./dactyl-arrange.js";
import { reduced } from "./dactyl-motion.js";
import { Elastic } from "./dactyl-scroll.js";

// with reduce motion the card and the mascot are simply where they end up
const ease = (el, prop, duration) => (reduced() ? el : el.transition(prop, { duration, easing: "ease-in-out" }));
const give = (el, prop, policy) => (reduced() ? el : el.spring(prop, policy));

const LOOKS = [
  { id: "auto", label: "Auto", theme: "dactyl", other: "dactyl-light" },
  { id: "dark", label: "Dark", theme: "dactyl", glass: "dactyl-glass", appearance: "dark" },
  { id: "charcoal", label: "Charcoal", theme: "dactyl-charcoal", glass: "dactyl-glass-charcoal", appearance: "dark" },
  { id: "night", label: "Night", theme: "dactyl-night", appearance: "dark" },
  { id: "mocha", label: "Mocha", theme: "dactyl-catppuccin-mocha", appearance: "dark" },
  { id: "light", label: "Light", theme: "dactyl-light", glass: "dactyl-glass-light", appearance: "light" },
];
const SIDEBAR = [["hidden", "Hidden"], ["left", "Left"], ["right", "Right"]];
const BAR = [["top", "Top"], ["bottom", "Bottom"]];
const WINDOW = [["solid", "Solid"], ["glass", "Glass"]];
const GAPS = [["off", "Together"], ["8", "Spaced"]];

const ICON = 72;
const STAGE = 104;
const EYE = 33 / 64;
const DIP = 110;
const DISSOLVE = 320;
// how much the app darkens itself behind a dialog
const SCRIM = 0.4;
const REST = { size: ICON, lift: 0, response: 420, damping: 0.42 };
// ms to wait, then the pose to spring to
const WAKE = [
  [420, { size: 76, lift: 0, response: 700, damping: 1 }],
  [560, { size: 65, lift: 0, response: 200, damping: 0.8 }],
  [190, { size: 78, lift: 22, response: 260, damping: 0.7, eye: "open" }],
  [210, { size: 67, lift: 0, response: 170, damping: 0.8 }],
  [120, REST],
];

// wing-N.png is the wing at 3 degree steps; 6 is at rest
const WINGS = 11;
const WING_REST = 6;
const WAVE = [5, 3, 1, 0, 1, 3, 5, 7, 9, 10, 9, 7, 5, 3, 1, 0, 1, 3, 5, 7, 9, 8, 7, 5, 4, 5, 6];
const WAVE_STEP = 36;

const glassOn = () => /^dactyl-(glass|frost)$/.test(shared("layout") ?? "");

export default class DactylWelcome extends View {
  init(_props, cx) {
    this.elastic = new Elastic();
    this.shown = false;
    this.eye = "asleep";
    this.pose = REST;
    this.kicked = -1;
    this.wing = WING_REST;
    if (reduced()) {
      this.shown = true;
      this.eye = "open";
    } else cx.spawn(async (cx) => {
      await cx.sleep(20);
      this.shown = true;
      cx.notify();
      for (const [ms, pose] of WAKE) {
        await cx.sleep(ms);
        this.pose = pose;
        if (pose.eye) this.eye = pose.eye;
        cx.notify();
      }
      for (let i = 0; i <= LOOKS.length; i++) {
        this.kicked = i < LOOKS.length ? i : -1;
        cx.notify();
        await cx.sleep(95);
      }
      for (const wing of WAVE) {
        this.wing = wing;
        cx.notify();
        await cx.sleep(WAVE_STEP);
      }
      await cx.sleep(200);
      this.eye = "shut";
      cx.notify();
      await cx.sleep(110);
      this.eye = "open";
      cx.notify();
    });
    this.handle = cx.focus_handle();
    this.handle.focus();
  }

  close() {
    closeOverlay(props()?.overlay);
  }

  // closing drops whatever a choice was still waiting on, so finish those first
  leave(cx, then = () => {}) {
    cx.spawn(async () => {
      const waiting = this.waiting;
      this.waiting = null;
      try {
        await waiting?.();
        await this.writing;
      } catch (e) {
        notify({ title: "Not saved", body: String(e?.message ?? e), level: "error" });
      }
      this.close();
      then();
    });
  }

  start(cx) {
    this.leave(cx, () => { if (spaces().length === 0) run("space.new", {}); });
  }

  // eyes shut on the way up, open on landing
  hop(cx) {
    if (reduced()) return;
    const turn = (this.turn = (this.turn ?? 0) + 1);
    this.eye = "shut";
    this.pose = { size: 75, lift: 12, response: 220, damping: 0.7 };
    cx.spawn(async (cx) => {
      await cx.sleep(190);
      if (turn !== this.turn) return;
      this.pose = REST;
      this.eye = "open";
      cx.notify();
    });
  }

  // colors cannot be eased, so the card in its old colors is drawn on top and fades away
  dissolve(cx, change) {
    if (reduced()) return cx.spawn(change);
    const turn = (this.fade = (this.fade ?? 0) + 1);
    this.old = { t: theme(), view: this.view(), gone: false };
    this.veil = true;
    this.waiting = change;
    cx.notify();
    cx.spawn(async (cx) => {
      await cx.sleep(DIP);
      if (this.waiting === change) {
        this.waiting = null;
        this.writing = change();
        await this.writing;
      }
      await cx.sleep(90);
      if (turn !== this.fade) return;
      this.old = { ...this.old, gone: true };
      this.veil = false;
      cx.notify();
      await cx.sleep(DISSOLVE + 40);
      if (turn !== this.fade) return;
      this.old = null;
      cx.notify();
    });
  }

  mascot() {
    const { size, lift, response, damping } = this.pose;
    const bounce = { response, damping };
    const top = STAGE - 8 - size - lift;
    const left = (STAGE - size) / 2;
    const eyeW = 9;
    const eyeH = this.eye === "open" ? 11 : 1.5;
    const blink = { response: 150, damping: 0.55 };
    const layer = (name) => ["top", "left", "width", "height"].reduce((el, prop) => give(el, prop, bounce),
      image(`mods/dactyl-welcome/${name}.png`).absolute().top(top).left(left).w(size).h(size));
    // every angle stays mounted, so none has to load mid-wave
    const wings = Array.from({ length: WINGS }, (_, i) => layer(`wing-${i}`).opacity(i === this.wing ? 1 : 0));
    return div().relative().size(STAGE).flex_none()
      .child(layer("face"))
      .children(wings)
      .child(give(give(div().absolute().size(24).top(top + size * EYE - 12).left(left + size * EYE - 12), "top", bounce), "left", bounce)
        .child(give(give(div().absolute().left((24 - eyeW) / 2).w(eyeW).rounded_full().bg("#28349A")
          .top((24 - eyeH) / 2).h(eyeH).opacity(this.eye === "asleep" ? 0 : 1), "top", blink), "height", blink))
        .child(svg("mods/dactyl-welcome/lid.svg").absolute().top(6).left(6).size(12).text_color("#1A2478")
          .opacity(this.eye === "asleep" ? 1 : 0)));
  }

  wear(i, cx) {
    const look = LOOKS[i];
    this.look = look.id;
    this.hop(cx);
    this.dissolve(cx, async () => {
      const glass = glassOn();
      if (glass && look.appearance && !look.glass) run("layout.switch", { name: "dactyl" });
      if (look.appearance) run("app.theme", { name: glass && look.glass ? look.glass : look.theme });
      await changeSettings(({ appearance, ...s }) => (look.appearance ? { ...s, appearance: look.appearance } : s));
    });
  }

  pick(key, value, cx) {
    this.hop(cx);
    cx.notify();
    if (key !== "window") {
      this.writing = setOption(key, value);
      cx.spawn(async () => this.writing);
      return;
    }
    if ((value === "glass") === glassOn()) return;
    this.dissolve(cx, async () => {
      if (value === "glass" && (this.look === "night" || this.look === "mocha")) this.look = "dark";
      run("layout.switch", { name: value === "solid" ? "dactyl" : shared("dactyl.glass.blur") === false ? "dactyl-frost" : "dactyl-glass" });
    });
  }

  current(all) {
    if (this.look) return LOOKS.findIndex((l) => l.id === this.look);
    if (!settings()?.appearance) return 0;
    const now = theme();
    return LOOKS.findIndex((l) => {
      const c = l.appearance && all.find((x) => x.name === l.theme)?.colors;
      return c && c.background === now.background && c.accent === now.accent;
    });
  }

  view() {
    const all = themes();
    const opts = layoutOptions();
    return { all, at: this.current(all), glass: glassOn(), side: opts.sidebar ?? "hidden", bar: opts.bar ?? "top", gaps: opts.pane_gaps ?? "8" };
  }

  tile(t, id, label, on, picture, choose, i) {
    return give(v_flex().id(`welcome-${id}`).flex_1().min_w(0).gap(6).items_center().cursor_pointer().on_click((_e, cx) => choose(cx))
      .relative().top(this.kicked === i ? -8 : 0), "top", { response: 300, damping: 0.45 })
      .child(div().w_full().h(56).rounded(8).border(2).border_color(on ? t.accent : t.border).overflow_hidden().child(picture))
      .child(div().text_size(12).text_color(on ? t.foreground : t.muted).child(label));
  }

  // a small window: sidebar, bar and two panes in the colors given
  picture(c, { side = "left", bar = "top", gap = 0, clear = false } = {}) {
    const line = (w, color) => div().h(3).w(w).rounded(2).flex_none().bg(color);
    const strip = v_flex().w(20).h_full().flex_none().pt(3).gap(4).child(line(16, c.foreground)).child(line(11, c.muted)).child(line(14, c.muted));
    const tabs = h_flex().h(6).flex_none().px(2).gap(3).items_center().child(line(12, c.accent)).when(side === "hidden", (e) => e.child(line(9, c.muted)).child(line(9, c.muted)));
    const pane = (w) => div().flex_1().h_full().p(4).rounded(gap ? 3 : 0).bg(c.well ?? c.background).opacity(clear ? 0.55 : 1).child(line(w, c.muted));
    const panes = h_flex().flex_1().min_h(0).w_full().gap(gap || 1).rounded(3).overflow_hidden().child(pane(16)).child(pane(10));
    const body = v_flex().flex_1().min_w(0).h_full().gap(3).children(bar === "bottom" ? [panes, tabs] : [tabs, panes]);
    const parts = side === "hidden" ? [body] : side === "right" ? [body, strip] : [strip, body];
    return h_flex().size_full().p(4).gap(5).rounded(6).bg(c.chrome ?? c.background).children(parts);
  }

  group(t, title, wide, tiles) {
    return v_flex().flex_grow(wide).flex_basis(0).min_w(0).gap(8)
      .child(div().text_size(12).text_color(t.muted).child(title))
      .child(h_flex().w_full().gap(10).children(tiles));
  }

  sheet(t, v) {
    const colors = (name) => v.all.find((x) => x.name === name)?.colors ?? t;
    const plain = v.glass ? colors(LOOKS[Math.max(0, v.at)]?.theme) : t;
    const half = (name, opts) => div().flex_1().h_full().overflow_hidden().child(this.picture(colors(name), opts));
    const looks = LOOKS.map((l, i) => this.tile(t, `look-${l.id}`, l.label, i === v.at,
      l.other ? h_flex().size_full().child(half(l.theme)).child(half(l.other, { side: "right" })) : this.picture(colors(l.theme)),
      (cx) => this.wear(i, cx), i));
    const row = (key, list, now, draw) => list.map(([value, label]) => this.tile(t, `${key}-${value}`, label, value === now, this.picture(plain, draw(value)), (cx) => this.pick(key, value, cx)));
    const start = h_flex().id("welcome-start").h(36).px(20).items_center().rounded(8).bg(t.solid).text_color(t.solid_foreground)
      .font_medium().cursor_pointer().hover((s) => s.opacity(0.9)).on_click((_e, cx) => this.start(cx))
      .child(spaces().length === 0 ? "Open a terminal" : "Done");
    const rows = v_flex().w_full().gap(16)
      .child(this.group(t, "Look", 1, looks))
      .child(h_flex().w_full().gap(24).items_start()
        .child(this.group(t, "Sidebar", 3, row("sidebar", SIDEBAR, v.side, (x) => ({ side: x, bar: v.bar }))))
        .child(this.group(t, "Tab bar", 2, row("bar", BAR, v.bar, (x) => ({ side: "hidden", bar: x })))))
      .child(h_flex().w_full().gap(24).items_start()
        .child(this.group(t, "Window", 1, row("window", WINDOW, v.glass ? "glass" : "solid", (x) => ({ side: v.side, bar: v.bar, clear: x === "glass" }))))
        .child(this.group(t, "Panes", 1, row("pane_gaps", GAPS, v.gaps === "off" ? "off" : "8", (x) => ({ side: "hidden", bar: v.bar, gap: x === "off" ? 0 : 5 })))));
    return v_flex().w_full().max_h_full().px(28).pt(8).pb(24).gap(20).rounded(12).bg(t.popover).text_size(13).border(1).border_color(t.border)
      .child(v_flex().items_center().gap(6).flex_none()
        .child(div().size(STAGE).flex_none())
        .child(div().text_size(17).font_semibold().text_color(t.foreground).child("Make yourself at home"))
        .child(div().text_color(t.muted).child("Close this window any time. Your terminals keep running.")))
      .child(this.elastic.attach(div().id("welcome-rows").flex_1().min_h(0).w_full().overflow_y_scroll()).pt(10).children(this.elastic.rows([rows])))
      .child(h_flex().justify_center().flex_none().child(start));
  }

  render() {
    const v = this.view();
    const at = v.at;
    const chrome = this.old?.t.chrome ?? "#000000";
    const old = ease(div().id("welcome-old").absolute().inset_0().opacity(this.old && !this.old.gone ? 1 : 0), "opacity", this.old?.gone ? DISSOLVE : 1)
      .children(this.old ? [this.sheet(this.old.t, this.old.view)] : []);
    const card = ease(give(v_flex().id("dactyl-welcome").w(640).max_w_full().max_h_full().rounded(12).shadow_xl()
      .relative().top(this.shown ? 0 : 28), "top", { response: 420, damping: 0.6 })
      .opacity(this.shown ? 1 : 0), "opacity", 180)
      .child(this.sheet(theme(), v))
      .child(old)
      .child(h_flex().id("welcome-mascot").absolute().top(9).left(0).right(0).justify_center().child(this.mascot()));
    const veil = ease(div().id("welcome-veil").absolute().inset_0().bg(chrome.length > 7 ? "#00000000" : chrome)
      .opacity(this.veil ? 1 : 0), "opacity", this.veil ? DIP : DISSOLVE)
      .child(div().absolute().inset_0().bg("#000000").opacity(chrome.length > 7 ? 0 : SCRIM));
    return div().id("welcome-window").relative().size_full().track_focus(this.handle)
      .on_key_down((e, cx) => {
        const from = Math.max(0, at);
        if (e.key === "right" || e.key === "tab") this.wear((from + 1) % LOOKS.length, cx);
        else if (e.key === "left") this.wear((from + LOOKS.length - 1) % LOOKS.length, cx);
        else if (e.key === "enter") this.start(cx);
        else if (e.key === "escape") this.leave(cx);
        else return;
        cx.stop_propagation();
      })
      .child(veil)
      .child(v_flex().size_full().p(24).items_center().justify_center().child(card));
  }
}
