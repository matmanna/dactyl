import { View, div, image, svg } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { props, closeOverlay, run, theme, window, exec, appHome, checking, nextCommand, spaces, panes, agents, shared } from "herdr";
import { reportOf, lineOf, stateOf, deckMark, holdNotice } from "./dactyl-status.js";
import { deck, paneProgram, tabLabel, watchUserPrograms } from "./dactyl-icons.js";
import { noticeOf, kindOf, wanted, MOVING } from "./dactyl-notice.js";
import { keepMissed, noDesktop, asksOutside, noticeKey } from "./dactyl-missed.js";
import { onPopover } from "./dactyl-look.js";
import { WELCOME } from "./dactyl-welcome.js";
import { onMac, noticeArgs, notifyOutside } from "./dactyl-desktop.js";

const DOT = { error: "failed", warning: "blocked", success: "done", info: "accent" };

// on the desktop; one that leads somewhere goes through notify.sh, which waits for the click.
// on macos a click goes to a terminal or only brings the window forward
function desktop(notice, action) {
  if (onMac()) return notifyOutside(notice, action?.name === "agent.focus" ? String(action.args?.terminal ?? "") : "");
  if (!action?.name) return notifyOutside(notice);
  const key = noticeKey(action.args?.terminal ?? action.name);
  return exec("sh", [`${appHome()}/mods/dactyl-toast/notify.sh`, key, action.name, JSON.stringify(action.args ?? {}), ...noticeArgs(notice)]);
}

// what the agent itself said, when the notification points at one
function said(p) {
  const address = p.action?.args?.terminal;
  const report = reportOf(address);
  if (!report) return "";
  const state = stateOf(report.state === "error" ? "failed" : report.state, report);
  return lineOf(state, report);
}

// the agent the notification points at, as it was when the toast appeared
function agentOf(p) {
  const address = p.action?.args?.terminal;
  const a = address ? agents().find((x) => x.address === address) : null;
  if (!a) return null;
  const report = reportOf(address);
  const state = stateOf(a.status, report);
  if (state !== "blocked" && state !== "failed" && state !== "done") return null;
  const tabs = spaces().find((s) => s.id === a.space)?.tabs ?? [];
  const tab = tabs.find((x) => x.id === a.tab);
  const lead = panes().find((x) => x.terminal === address);
  return {
    where: tab && tabs.length > 1 ? `${a.space_name} / ${tabLabel(tab, lead)}` : a.space_name,
    state,
    line: lineOf(state, report),
    program: paneProgram({ program: a.program, terminal: address }),
  };
}

export default class DactylToast extends View {
  init(_props, cx) {
    const p = props() ?? {};
    const kind = kindOf(p, reportOf(p.action?.args?.terminal));
    const w = window();
    // the window is not in front: hand the notification to the desktop and show nothing here
    this.away = Boolean(w) && !checking() && (!w.active || !w.visible);
    // Rex sessions arrive in a layout of their own while the welcome page is open
    const arriving = p.title === "Layout changed elsewhere" && panes().some((x) => x.mod === WELCOME);
    if (!checking() && (arriving || !wanted(shared("dactyl.notify"), kind, this.away) || (kind === "needs" && holdNotice(p)))) {
      this.hidden = true;
      closeOverlay(p.overlay);
      return;
    }
    if (!this.away) {
      if (checking()) return;
      watchUserPrograms(cx);
      cx.spawn(async () => {
        for (;;) if ((await nextCommand()) === "dismiss") closeOverlay(p.overlay);
      });
      return;
    }
    if (p.action?.name?.startsWith(MOVING)) {
      closeOverlay(p.overlay);
      return;
    }
    const about = p.action?.name === "agent.focus" ? p.action.args?.terminal : null;
    const asks = about && reportOf(about)?.state === "blocked" ? about : null;
    if (noDesktop()) {
      if (wanted(shared("dactyl.notify"), kind, false)) keepMissed({ ...p, asks });
      closeOverlay(p.overlay);
      return;
    }
    if (about) asksOutside(about, Boolean(asks));
    const body = [p.body, said(p)].filter(Boolean).join("\n");
    desktop({ title: p.title ?? "Dactyl", body, level: p.level ?? "" }, noticeOf(p, null).act ? null : p.action).catch(() => {});
    closeOverlay(p.overlay);
  }

  render(cx) {
    const t = onPopover(theme());
    const p = props() ?? {};
    if (this.away || this.hidden) return div();
    // once, and not in init: agents() does not list them yet there
    if (this.agent === undefined) this.agent = agentOf(p);
    const note = noticeOf(p, this.agent);
    const moving = p.action?.name?.startsWith(MOVING) && p.action.name.slice(MOVING.length);
    if ((note.act && p.action.name.endsWith(`:${shared("dactyl.move.undone")}`)) || (moving && shared("dactyl.move.waited")?.includes(Number(moving)))) {
      cx.timer.after(0, () => closeOverlay(p.overlay));
      return div();
    }
    const bg = this.hover ? t.hover : t.popover;
    const mark = this.agent
      ? deck([this.agent.program], 28, { id: "toast-deck", ring: bg, tooltip: false, ...deckMark(this.agent.state, t) })
      : p.icon ? image(p.icon).w(18).h(18).flex_none() : div().size(8).rounded(4).flex_none().bg(t[DOT[p.level] ?? "accent"] ?? t.accent);
    const button = (id, action) => div().id(id).flex_none().flex().items_center().justify_center().rounded(6)
      .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
      .on_click((e, cx) => { cx.stop_propagation(); action(e, cx); });
    return h_flex().id("dactyl-toast").size_full().pl(12).pr(8).py(8).gap(10).items_center().bg(bg)
      .on_hover((hover, cx) => { this.hover = hover; cx.notify(); })
      .on_click(() => {
        if (p.action?.name && !note.act) run(p.action.name, p.action.args ?? {});
        closeOverlay(p.overlay);
      })
      .child(mark)
      .child(v_flex().flex_1().min_w(0).h_full().justify_center().gap(2)
        .child(div().flex_none().truncate().line_height("18px").text_size(13).font_semibold().text_color(t.foreground).child(String(note.title).split("\n", 1)[0]))
        .when(Boolean(note.body), (e) => e.child(
          div().id("toast-body").w_full().max_h(30).overflow_y_scroll().line_height("15px").text_size(12).text_color(t.muted).child(String(note.body)))))
      .child(v_flex().flex_none().h_full().items_end().justify_between()
        .child(button("toast-close", () => closeOverlay(p.overlay)).size(18).text_color(t.dim).tooltip("Dismiss")
          .when(!this.hover, (e) => e.invisible())
          .hover((s) => s.bg(t.selected).text_color(t.foreground))
          .child(svg("mods/dactyl-toast/x.svg").size(11)))
        .when(Boolean(note.act), (e) => e.child(
          button("toast-act", () => { run(p.action.name, p.action.args ?? {}); closeOverlay(p.overlay); })
            .px(8).h(20).border(1).border_color(t.border).text_size(11.5).text_color(t.foreground)
            .hover((s) => s.bg(t.selected))
            .child(note.act)))
        .when(Boolean(note.copy), (e) => e.child(
          button("toast-copy", (_e, cx) => { cx.write_to_clipboard(note.copy); this.copied = true; cx.notify(); })
            .px(8).h(20).border(1).border_color(t.border).text_size(11.5).text_color(t.foreground)
            .hover((s) => s.bg(t.selected))
            .child(this.copied ? "Copied" : "Copy"))));
  }
}
