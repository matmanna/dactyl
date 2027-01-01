import { View, div, image, PathBuilder, Background } from "gpui-kit";
import { props, closeOverlay, layout, setShared, shared, settings, theme } from "herdr";
import { areaOf } from "./dactyl-layers.js";
import { reduced } from "./dactyl-motion.js";
import { FILM, LAND, HEADER, filming } from "./dactyl-welcome.js";
import { T, ART, DEEP, TOP, PICTURES, lift, lid, square, pictureFor } from "./film.js";

const DIR = "mods/dactyl-opening";
const ICON = `icon-${PICTURES[0]}`;
const ALL = ["mascot", "sky", ...PICTURES.map((n) => `icon-${n}`)];
// the mascot does not wait longer than this for its picture
const LONGEST = 1000;
// the most the rise goes on between two pictures, so that a busy window slows it and does not make it jump
const STEP = 34;
// how long the mascot waits for the page to know what it shows
const PATIENCE = 900;
// a layout without a place for panes never says where the icon goes
const LIMIT = 6;
const FADE = 150;
const paint = (path, color) => globalThis.window.paint_path(path, color).absolute().left(0).top(0).size_full();

const zoomed = () => Number(settings()?.zoom) || 1;

// viewport_size is in window px and what a mod draws is scaled by zoom
function room() {
  const { width, height } = globalThis.window.viewport_size();
  return { width: width / zoomed(), height: height / zoomed() };
}

export default class DactylOpening extends View {
  init(_props, cx) {
    this.overlay = props()?.overlay;
    this.handle = cx.focus_handle();
    this.handle.focus();
    this.t = 0;
    this.there = new Set();
    this.renders = 0;
    cx.spawn(async (cx) => {
      const needed = reduced() ? ["mascot", "sky", ICON] : ["mascot"];
      for (let waited = 0; waited < LONGEST && !needed.every((n) => this.there.has(n)); waited += 10) await this.rest(cx, 10);
      if (reduced()) return this.fadeOut(cx);
      this.started = true;
      const from = Date.now();
      let last = from, began = null, rising = T.rise, risen = null;
      while (!this.over) {
        const now = Date.now();
        const waited = (now - from) / 1000;
        if (!this.icon) {
          rising = Math.min(T.shrink, rising + Math.min(now - last, STEP) / 1000);
          if (rising >= T.shrink) risen ??= now;
          const late = risen !== null && now - risen >= PATIENCE;
          if (risen !== null && (this.there.has(ICON) || late)) {
            this.icon = this.place(late);
            // held here until the page says where its icon is
            if (this.icon) {
              began = now - T.shrink * 1000;
              setShared(FILM, { at: now, shrink: now });
            }
          }
        }
        last = now;
        this.t = this.icon ? (now - began) / 1000 : rising;
        if (this.t >= T.end || waited > LIMIT) break;
        cx.notify();
        await this.rest(cx, 6);
      }
      this.end(cx);
    });
  }

  // the first terminal and the page take the keyboard as they open, and any key ends this
  rest(cx, ms) {
    if (!this.over && !this.handle.is_focused()) this.handle.focus();
    return cx.sleep(ms);
  }

  place(anyway) {
    const land = shared(LAND);
    const { width, height } = room();
    const area = areaOf(layout(), { x: 0, y: 0, w: width, h: height });
    if (!area || (!land && !anyway)) return null;
    const { top, size } = land ?? { top: area.h * 0.12, size: 112 };
    return { x: area.x + (area.w - size) / 2, y: area.y + HEADER + top, size };
  }

  fadeOut(cx) {
    setShared(FILM, null);
    this.fading = true;
    cx.notify();
    cx.timer.after(FADE + 20, (cx) => this.end(cx));
  }

  end(cx) {
    if (this.ended) return;
    this.ended = this.over = true;
    setShared(FILM, null);
    if (!this.icon) return this.gone();
    // the page draws its own icon under this one before this one goes
    this.t = T.end;
    cx.notify();
    cx.timer.after(50, () => this.gone());
  }

  gone() {
    // another one can have begun since this one ended
    if (!filming()) setShared(LAND, null);
    closeOverlay(this.overlay);
  }

  eye(s) {
    const k = s.size / ART;
    const at = (x, y) => [s.x + x * k, s.y + (y + this.up) * k];
    const open = this.t >= T.eye + 0.01 ? lid(this.t) : 0;
    if (!open) {
      const path = PathBuilder.stroke(1.7 * k).move_to(...at(29.6, 33.2)).curve_to(...at(36.4, 33.2), ...at(33, 36.4)).build();
      const cap = (x) => div().absolute().size(1.7 * k).rounded_full().bg("#1A2478").left(at(x, 0)[0] - 0.85 * k).top(at(0, 33.2)[1] - 0.85 * k);
      return [paint(path, "#1A2478"), cap(29.6), cap(36.4)];
    }
    const [cx, cy] = at(33, 34.4 - 1.4 * open);
    const rx = 3.4 * k, ry = 4.2 * k * (0.12 + 0.88 * open);
    const path = PathBuilder.fill().move_to(cx - rx, cy).arc_to(rx, ry, 0, false, true, cx + rx, cy).arc_to(rx, ry, 0, false, true, cx - rx, cy).close().build();
    return [paint(path, Background.linear_gradient(180, Background.stop("#1A2478", 0), Background.stop("#4A5BD6", 1)))];
  }

  picture(name, s, tall = 1) {
    return image(`${DIR}/${name}.webp`).absolute().left(s.x).top(s.y).w(s.size).h(s.size * tall);
  }

  // small and under the sky. a picture has no width until it is there
  loaded(name) {
    return div().absolute().left(0).top(0).h(4).on_size_change((size, cx) => {
      if (size.width < 1 || this.there.has(name)) return;
      this.there.add(name);
      cx.notify();
    }).child(image(`${DIR}/${name}.webp`).h(4));
  }

  // a picture takes a few frames to be there and colors do not: the sky's own, from yellow to blue
  dawn(s) {
    const box = PathBuilder.fill().move_to(s.x, s.y).line_to(s.x + s.size, s.y).line_to(s.x + s.size, s.y + s.size).line_to(s.x, s.y + s.size).close().build();
    const half = (from, to) => paint(box, Background.linear_gradient(45, from, to));
    return [
      half(Background.stop("#FFDA8B", 0), Background.stop("#A1A2FF", 0.5)),
      half(Background.stop("#A1A2FF00", 0.5), Background.stop("#2E5CFF", 1)),
    ];
  }

  render() {
    this.renders++;
    const { width, height } = room();
    const s = square(this.t, width, height, this.icon ?? { x: 0, y: 0, size: 1 });
    const flat = this.t >= T.flat;
    const whole = this.t < T.shrink || !this.icon;
    const root = div().id("dactyl-opening").relative().size_full().overflow_hidden().track_focus(this.handle)
      .on_key_down((_e, cx) => { cx.stop_propagation(); this.end(cx); })
      .on_mouse_down("left", (_e, cx) => { cx.stop_propagation(); this.end(cx); })
      .on_mouse_down("right", (_e, cx) => { cx.stop_propagation(); this.end(cx); });
    if (!whole) return root.child(this.picture(`icon-${pictureFor(s.size * zoomed(), 1.4)}`, s).rounded(s.round));
    this.up = 0;
    const all = div().absolute().inset_0().bg(theme().chrome)
      // one picture at first: the others would hold up the one that moves
      .children((this.started || this.there.has("mascot") ? ALL : ["mascot"]).map((n) => this.loaded(n)));
    // the first shape that shows costs a tenth of a second, so one is drawn under the sky
    if (this.renders > 1) all.children(this.eye({ x: 0, y: 0, size: 16 }));
    this.up = flat ? 0 : lift(this.t);
    if (flat && this.there.has(ICON)) all.child(this.picture(ICON, s));
    else {
      if (this.there.has("sky")) all.child(this.picture("sky", s));
      else all.children(this.dawn(s));
      if (this.there.has("mascot")) {
        all.child(this.picture("mascot", { ...s, y: s.y + ((this.up + TOP) * s.size) / ART }, (DEEP - TOP) / ART))
          .children(this.eye(s));
      }
    }
    return root.child(this.fading ? all.opacity(0).transition("opacity", { duration: FADE, easing: "ease-out" }) : all);
  }
}
