import { View, div, image } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { props, closeOverlay, run, theme, window, exec, appHome, checking, nextCommand } from "herdr";
import { reportOf, lineOf, stateOf } from "./dactyl-status.js";

const DOT = { error: "failed", warning: "blocked", success: "done", info: "accent" };
const URGENCY = { error: "critical", warning: "normal", success: "low", info: "low" };

// what the agent itself said, when the notification points at one
function said(p) {
  const address = p.action?.args?.terminal;
  const report = reportOf(address);
  if (!report) return "";
  const state = stateOf(report.state === "error" ? "failed" : report.state, report);
  return lineOf(state, report);
}

export default class DactylToast extends View {
  init(_props, cx) {
    const p = props() ?? {};
    const w = window();
    // the window is not in front: hand the notification to the desktop and show nothing here
    this.away = Boolean(w) && !checking() && (!w.active || !w.visible);
    if (!this.away) {
      if (checking()) return;
      cx.spawn(async () => {
        for (;;) if ((await nextCommand()) === "dismiss") closeOverlay(p.overlay);
      });
      return;
    }
    const body = [p.body, said(p)].filter(Boolean).join("\n");
    exec("notify-send", [
      "--app-name=Dactyl",
      `--icon=${appHome()}/dactyl/icons/app.png`,
      `--urgency=${URGENCY[p.level] ?? "normal"}`,
      "--",
      p.title ?? "Dactyl",
      body,
    ]).catch(() => {});
    closeOverlay(p.overlay);
  }

  render(cx) {
    const t = theme();
    const p = props() ?? {};
    if (this.away) return div();
    const extra = said(p);
    const text = (value) => div().truncate().child(String(value ?? "").split("\n", 1)[0]);
    return h_flex().id("dactyl-toast").size_full().px(16).gap(12).items_center().bg(t.popover).cursor_pointer()
      .hover((s) => s.bg(t.hover))
      .on_click(() => {
        if (p.action?.name) run(p.action.name, p.action.args ?? {});
        closeOverlay(p.overlay);
      })
      .child(p.icon ? image(p.icon).w(18).h(18).flex_none() : div().size(8).rounded(4).flex_none().bg(t[DOT[p.level] ?? "accent"] ?? t.accent))
      .child(v_flex().flex_1().overflow_hidden()
        .child(text(p.title).font_semibold().text_size(13).text_color(t.foreground))
        .when(Boolean(p.body) || Boolean(extra), (el) => el.child(text(extra || p.body).text_size(12).text_color(t.muted))));
  }
}
