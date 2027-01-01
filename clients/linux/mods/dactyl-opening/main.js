import { View, div, image, PathBuilder, Background } from "gpui-kit";
import { props, closeOverlay, layout, setShared, shared, settings, theme } from "herdr";
import { areaOf } from "./dactyl-layers.js";
import { reduced } from "./dactyl-motion.js";
import { FILM, LAND, HEADER, filming } from "./dactyl-welcome.js";
import { T, ART, DEEP, TOP, PICTURES, lift, lid, square, pictureFor } from "./film.js";

const DIR = "mods/dactyl-opening";
// nothing moves before these are there, or this long has passed
const NEEDED = ["sky", "mascot", `icon-${PICTURES[0]}`];
const LONGEST = 1000;
const BUSY = 1000;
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
    this.drawn = [];
    cx.spawn(async (cx) => {
      for (let waited = 0; waited < LONGEST && !NEEDED.every((n) => this.there.has(n)); waited += 10) await this.rest(cx, 10);
      if (reduced()) return this.fadeOut(cx);
      // the start still keeps the window busy, and the mascot would rise in jumps
      for (const from = Date.now(); Date.now() - from < BUSY && !this.calm() && !this.over;) {
        cx.notify();
        await this.rest(cx, 6);
      }
      let began = Date.now();
      while (!this.over) {
        const t = (Date.now() - began) / 1000;
        if (t >= T.shrink && !this.icon) {
          this.icon = this.place(t >= T.shrink + PATIENCE / 1000);
          // held here until the page says where its icon is
          if (this.icon) {
            began = Date.now() - T.shrink * 1000;
            setShared(FILM, { at: Date.now(), shrink: Date.now() });
          }
        }
        this.t = this.icon ? (Date.now() - began) / 1000 : Math.min(t, T.shrink);
        if (this.t >= T.end || t > LIMIT) break;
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

  // the last pictures came at an even pace, however long each takes to draw
  calm() {
    if (this.drawn.length < 5) return false;
    const gaps = this.drawn.slice(1).map((at, i) => at - this.drawn[i]);
    const most = Math.max(...gaps);
    return most < 100 && most <= Math.max(26, Math.min(...gaps) * 1.5 + 4);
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

  render() {
    this.drawn = [...this.drawn.slice(-4), Date.now()];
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
      .children([...NEEDED, ...PICTURES.slice(1).map((n) => `icon-${n}`)].map((n) => this.loaded(n)))
      // the first shape that shows costs a tenth of a second, so one is drawn under the sky
      .children(this.eye({ x: 0, y: 0, size: 16 }));
    this.up = flat ? 0 : lift(this.t);
    if (this.there.has("sky")) {
      if (flat) all.child(this.picture(`icon-${PICTURES[0]}`, s));
      else {
        all.child(this.picture("sky", s))
          .child(this.picture("mascot", { ...s, y: s.y + ((this.up + TOP) * s.size) / ART }, (DEEP - TOP) / ART))
          .children(this.eye(s));
      }
    }
    return root.child(this.fading ? all.opacity(0).transition("opacity", { duration: FADE, easing: "ease-out" }) : all);
  }
}
