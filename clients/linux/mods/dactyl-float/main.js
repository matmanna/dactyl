import { View, div, svg } from "gpui-kit";
import { h_flex } from "gpui-base";
import { theme, run, closeOverlay, props, shared, setShared, spaces, terminals, checking } from "herdr";
import { FLOATS, add, drop, patch, keepSteps } from "./dactyl-float.js";
import { tip } from "./dactyl-shortcut.js";
import { askClose } from "./dactyl-close.js";
import { blockTitle } from "./dactyl-bar.js";

function control(t, id, name, glyph, action) {
  return div().id(id).size(22).flex_none().flex().items_center().justify_center().rounded(6).text_color(t.dim)
    .hover((s) => s.bg(t.hover).text_color(t.foreground))
    .tooltip(name)
    .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
    .on_click(action)
    .child(svg(glyph).size(12));
}

export default class DactylFloat extends View {
  init() {
    if (checking()) return;
    const { terminal, overlay } = props() ?? {};
    if (!terminal) return;
    const list = shared(FLOATS) ?? [];
    const known = list.some((f) => f.terminal === terminal);
    setShared(FLOATS, patch(known ? list : add(list, terminal), terminal, { overlay: props()?.overlay ?? overlay ?? null, minimized: false }));
  }

  render() {
    const t = theme();
    const terminal = props()?.terminal;
    const info = terminals().find((x) => x.address === terminal);
    // info.cwd is where the terminal started and does not follow cd, so it is not used as a title
    const label = info?.name || blockTitle(info) || info?.program?.name || "terminal";
    const dock = () => {
      closeOverlay(props()?.overlay);
      for (const [name, args] of keepSteps(terminal, spaces().length)) run(name, args);
      setShared(FLOATS, drop(shared(FLOATS), terminal));
    };
    const hide = () => {
      closeOverlay(props()?.overlay);
      setShared(FLOATS, patch(shared(FLOATS), terminal, { minimized: true, overlay: null }));
    };
    // a window whose terminal ends closes itself, and the top bar drops it from the list
    const close = () => {
      if (askClose("terminal.kill", { terminal })) return;
      closeOverlay(props()?.overlay);
      setShared(FLOATS, drop(shared(FLOATS), terminal));
    };
    return h_flex().id("dactyl-float").size_full().px(10).gap(6).items_center().bg(t.chrome)
      .child(div().flex_1().min_w(0).truncate().text_size(12).text_color(t.muted).child(label))
      .child(control(t, "df-min", tip("Minimize", "dactyl-topbar.float_min"), "mods/dactyl-topbar/minus.svg", hide))
      .child(control(t, "df-dock", tip("Dock", "dactyl-topbar.float"), "mods/dactyl-topbar/square.svg", dock))
      .child(control(t, "df-close", tip("Close", "pane.close"), "mods/dactyl-topbar/x.svg", close));
  }
}
