import { View, div, svg } from "gpui-kit";
import { h_flex } from "gpui-base";
import { theme, props, terminals, run, checking } from "herdr";
import { layersOf, layerOverlayClosed } from "./dactyl-layers.js";
import { setLayer } from "./dactyl-rexkeys.js";
import { askClose } from "./dactyl-close.js";
import { blockTitle, endedText, endedWith } from "./dactyl-bar.js";

function control(t, id, name, glyph, action) {
  return div().id(id).size(20).flex_none().flex().items_center().justify_center().rounded(6).text_color(t.dim)
    .hover((s) => s.bg(t.hover).text_color(t.foreground))
    .tooltip(name)
    .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
    .on_click(action)
    .child(svg(glyph).size(12));
}

export default class DactylLayer extends View {
  close() {
    if (!checking()) layerOverlayClosed(props()?.overlay);
  }

  render() {
    const t = theme();
    const layer = layersOf(terminals()).find((l) => l.id === props()?.layer);
    const first = layer?.terminals[0];
    const infos = (layer?.terminals ?? []).map((address) => terminals().find((x) => x.address === address));
    const named = (info) => info?.labels?.["rex.label"] || info?.name || blockTitle(info) || info?.program?.name || "terminal";
    // panes of a layer have no header of their own
    const ended = infos.map((info) => [named(info), endedWith(info)]).filter(([, code]) => code !== null);
    const end = () => { if (first && !askClose("terminal.kill", { terminal: first })) for (const terminal of layer.terminals.slice(1)) run("terminal.kill", { terminal }); };
    return h_flex().id("dactyl-layer").size_full().px(10).gap(4).items_center().bg(t.chrome)
      .child(div().flex_1().min_w(0).truncate().text_size(12).text_color(t.muted).child(named(infos[0])))
      .children(ended.map(([name, code]) => div().flex_none().px(4).text_size(11.5).text_color(code ? t.failed : t.muted)
        .child(infos.length > 1 ? `${name}: ${endedText(code).toLowerCase()}` : endedText(code))))
      .when(Boolean(layer), (x) => x
        .child(control(t, "dl-min", "Minimize", "mods/dactyl-topbar/minus.svg", (_e, cx) => setLayer(layer, "minimized", cx)))
        .child(control(t, "dl-close", "Close", "mods/dactyl-topbar/x.svg", end)));
  }
}
