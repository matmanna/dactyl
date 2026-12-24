import { View, div, svg } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { theme, exec, appHome, closeOverlay, props, updates, terminals, checking } from "herdr";
import { sections, tail } from "./report.js";
import { checkUpdate } from "./dactyl-update.js";
import { Appear } from "./dactyl-motion.js";
import { Elastic } from "./dactyl-scroll.js";
import { onPopover } from "./dactyl-look.js";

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
    this.data = null;
    if (checking()) return;
    cx.spawn(async (cx) => {
      const home = appHome();
      const [status, appVersion, coreVersion, machines, log, own] = await Promise.all([
        out("env", [`HERDR_APP_HOME=${home}`, "herdr-app", "status"]),
        out("herdr-app", ["--version"]),
        out("dcore", ["--version"]),
        out("dcore", ["machine", "ls"]),
        out("tail", ["-n", "200", `${home}/app.log`]),
        checkUpdate().catch(() => null),
      ]);
      const u = updates();
      this.data = sections({
        status,
        versions: [...(own ? [`dactyl ${own.installed}`] : []), appVersion, `dactyl-core ${coreVersion}`, own?.available ? `update available: ${own.latest}` : u?.app?.available ? `update available: ${u.app.available}` : "no update available"],
        core: [`${terminals().length} terminals`, ...machines.split("\n").slice(0, 8)],
        log: tail(log, 30),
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
    return this.appear.on(v_flex().id("dactyl-diagnostics")).size_full().p(18).gap(14).rounded(12).bg(t.popover).border(1).border_color(t.border)
      .track_focus(this.handle)
      .on_key_down((e, cx) => {
        cx.stop_propagation();
        if (e.key === "escape") this.close();
      })
      .child(h_flex().items_center()
        .child(div().flex_1().text_size(14).font_semibold().text_color(t.foreground).child("Diagnostics"))
        .child(div().id("dd-close").size(24).flex().items_center().justify_center().rounded(6).cursor_pointer().text_color(t.dim)
          .hover((s) => s.bg(t.hover).text_color(t.foreground)).on_click(() => this.close())
          .child(svg("mods/dactyl-topbar/x.svg").size(12))))
      .child(this.elastic.attach(v_flex().id("dd-body").flex_1().min_h(0).gap(14).overflow_y_scroll()).children(this.elastic.rows(body)));
  }
}
