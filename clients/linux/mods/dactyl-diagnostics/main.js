import { View, div, svg } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { theme, exec, home, appHome, closeOverlay, props, updates, terminals, checking } from "herdr";
import { sections, tail } from "./report.js";
import { questions } from "./dactyl-system.js";
import { scrollbar } from "./dactyl-scrollbar.js";
import { checkUpdate } from "./dactyl-update.js";
import { Appear } from "./dactyl-motion.js";
import { Elastic } from "./dactyl-scroll.js";
import { onPopover } from "./dactyl-look.js";
import { fitDialog } from "./dactyl-fit.js";
import { Stops, ringed } from "./dactyl-tabs.js";

const out = async (cmd, args) => {
  try {
    const r = await exec(cmd, args, { timeout: 8000 });
    return (r.stdout || r.stderr || "").trim();
  } catch (e) {
    return String(e?.message ?? e);
  }
};

export default class DactylDiagnostics extends View {
  init(_props, cx) {
    this.appear = new Appear(cx);
    this.elastic = new Elastic();
    this.handle = cx.focus_handle();
    this.handle.focus();
    this.stops = new Stops(cx, this.handle);
    this.data = null;
    if (checking()) return;
    cx.spawn(async (cx) => {
      const ask = questions(home(), appHome());
      const [status, appVersion, coreVersion, machines, log, own] = await Promise.all([
        out(...ask.status),
        out(...ask.version),
        out("dcore", ["--version"]),
        out("dcore", ["machine", "ls"]),
        out(...ask.log),
        checkUpdate().catch(() => null),
      ]);
      const u = updates();
      this.data = sections({
        status,
        versions: [...(own ? [`dactyl ${own.installed}`] : []), appVersion, `dactyl-core ${coreVersion}`, own?.available ? `update available: ${own.latest}` : u?.app?.available ? `update available: ${u.app.available}` : "no update available"],
        core: [`${terminals().length} terminals`, ...machines.split(/\r?\n/).slice(0, 8)],
        log: tail(log, 30),
        cuts: globalThis.dactylCuts,
      });
      cx.notify();
    });
  }

  close() {
    closeOverlay(props()?.overlay);
  }

  render() {
    const t = onPopover(theme());
    const body = this.data
      ? this.data.map((s, i) => v_flex().id(`dd-${i}`).gap(4)
        .child(div().text_size(13).font_semibold().text_color(t.foreground).child(s.title))
        .child(v_flex().gap(1).children(s.lines.map((l) => div().text_size(12).text_color(t.muted).child(l)))))
      : [div().text_size(13).text_color(t.dim).child("Reading status")];
    return fitDialog(this.stops.on(this.appear.on(v_flex().id("dactyl-diagnostics")), [() => this.close()]).p(18).gap(14).rounded(12).bg(t.popover).border(1).border_color(t.border)
      .track_focus(this.handle)
      .on_key_down((e, cx) => {
        cx.stop_propagation();
        if (!this.stops.key(e, cx) && e.key === "escape") this.close();
      })
      .child(h_flex().items_center()
        .child(div().flex_1().text_size(14).font_semibold().text_color(t.foreground).child("Diagnostics"))
        .child(ringed(div().id("dd-close"), this.stops.at === 0, t).size(24).flex().items_center().justify_center().rounded(6).text_color(t.dim)
          .hover((s) => s.bg(t.hover).text_color(t.foreground)).tooltip("Close (Esc)").on_click(() => this.close())
          .child(svg("mods/dactyl-topbar/x.svg").size(12))))
      .child(scrollbar("dd-body", this.elastic.attach(v_flex().id("dd-body").flex_1().min_h(0).gap(14).overflow_y_scroll()).children(this.elastic.rows(body)), true)), 640, 480);
  }
}
