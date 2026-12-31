import { View, div, image, svg } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { props, closeOverlay, run, theme, window, exec, appHome, checking, nextCommand, spaces, panes, agents, shared } from "herdr";
import { reportOf, lineOf, stateOf, wordOf, messageOf } from "./dactyl-status.js";
import { tile, paneProgram, tabLabel, watchUserPrograms } from "./dactyl-icons.js";
import { noticeOf, kindOf, wanted, makesRoom } from "./dactyl-notice.js";
import { keepMissed, noDesktop } from "./dactyl-missed.js";
import { onPopover } from "./dactyl-look.js";
import { onMac, noticeArgs, notifyOutside } from "./dactyl-desktop.js";

// each mark has its own shape, so its color is not the only thing that tells it apart
const MARKS = { blocked: ["needs", "blocked"], failed: ["failed", "failed"], done: ["done", "accent"], warning: ["needs", "blocked"] };

// the window stacks every notice it gets, up to its top edge. each one is a copy of this mod, and they share this list
let shown = [];

function show(entry) {
  shown.push(entry);
  const gone = makesRoom(shown);
  shown = shown.filter((n) => !gone.includes(n));
  for (const n of gone) closeOverlay(n.overlay);
}

// on the desktop; one that leads somewhere goes through notify.sh, which waits for the click.
// on macos a click goes to a terminal or only brings the window forward
function desktop(notice, action) {
  if (onMac()) return notifyOutside(notice, action?.name === "agent.focus" ? String(action.args?.terminal ?? "") : "");
  if (!action?.name) return notifyOutside(notice);
  const key = String(action.args?.terminal ?? action.name).replace(/[^\w.-]/g, "_");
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
    name: (tab && tabLabel(tab, lead)) || a.space_name,
    project: a.space_name,
    state,
    word: wordOf(state, report),
    // the desktop never gets what an agent says when it is done: a lock screen can show it
    message: messageOf(report),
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
    if (!checking() && !wanted(shared("dactyl.notify"), kind, this.away)) {
      this.hidden = true;
      closeOverlay(p.overlay);
      return;
    }
    if (!this.away) {
      if (checking()) return;
      this.entry = { overlay: p.overlay, terminal: p.action?.args?.terminal ?? null, keep: kind === "needs" || p.level === "error" };
      show(this.entry);
      watchUserPrograms(cx);
      cx.spawn(async () => {
        for (;;) if ((await nextCommand()) === "dismiss") closeOverlay(p.overlay);
      });
      return;
    }
    if (noDesktop()) {
      if (wanted(shared("dactyl.notify"), kind, false)) keepMissed(p);
      closeOverlay(p.overlay);
      return;
    }
    const body = [p.body, said(p)].filter(Boolean).join("\n");
    desktop({ title: p.title ?? "Dactyl", body, level: p.level ?? "" }, p.action).catch(() => {});
    closeOverlay(p.overlay);
  }

  // also when its time is over
  async close() {
    shown = shown.filter((n) => n !== this.entry);
  }

  render(cx) {
    const t = onPopover(theme());
    const p = props() ?? {};
    if (this.away || this.hidden) return div();
    // once, and not in init: agents() does not list them yet there
    if (this.agent === undefined) this.agent = agentOf(p);
    const note = noticeOf(p, this.agent);
    const bg = this.hover ? t.hover : t.popover;
    const [color, fallback] = MARKS[note.mark] ?? [];
    const mark = (size) => svg(`mods/dactyl-toast/${note.mark}.svg`).size(size).flex_none().text_color(t[color] ?? t[fallback]);
    const button = (id, action) => div().id(id).flex_none().flex().items_center().justify_center().rounded(6).cursor_pointer()
      .hover((s) => s.bg(t.selected).text_color(t.foreground))
      .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
      .on_click((e, cx) => { cx.stop_propagation(); action(e, cx); });
    // the place for one button beside the message
    const textButton = (id, label, action) => button(id, action).px(8).h(24).border(1).border_color(t.border).text_size(12).text_color(t.foreground).child(label);
    const lead = this.agent ? tile(this.agent.program, 28, { wide: true })
      : p.icon ? image(p.icon).w(18).h(18).flex_none()
        : note.mark ? mark(16) : null;
    const about = v_flex().flex_1().min_w(0).gap(2)
      .when(Boolean(note.state), (e) => e
        .child(h_flex().w_full().flex_none().h(16).gap(5).items_center().text_size(12)
          .child(mark(12))
          .child(note.mark === "done" ? div().flex_none().text_color(t.muted).child(note.state)
            : div().flex_none().font_medium().text_color(t.foreground).child(note.state))
          .when(Boolean(note.project), (e) => e.child(div().flex_1().min_w(0).pl(3).truncate().text_color(t.muted).child(note.project))))
        .when(Boolean(note.body), (e) => e.child(
          div().w_full().flex_none().truncate().line_height("16px").text_size(12).text_color(t.foreground).child(note.body))))
      .when(!note.state && Boolean(note.body), (e) => e.child(
        div().id("toast-body").w_full().max_h(32).overflow_y_scroll().line_height("16px").text_size(12).text_color(t.muted).child(String(note.body))));
    return h_flex().id("dactyl-toast").size_full().pl(12).gap(10).items_center().bg(bg).cursor_pointer()
      .on_hover((hover, cx) => { this.hover = hover; cx.notify(); })
      .on_click(() => {
        if (p.action?.name) run(p.action.name, p.action.args ?? {});
        closeOverlay(p.overlay);
      })
      .when(Boolean(lead), (e) => e.child(lead))
      .child(v_flex().flex_1().min_w(0).h_full().justify_center().gap(2)
        .child(h_flex().w_full().flex_none().pr(8).gap(8).items_center()
          .child(div().flex_1().min_w(0).truncate().line_height("20px").text_size(13).font_semibold().text_color(t.foreground).child(String(note.title).split("\n", 1)[0]))
          .child(button("toast-close", () => closeOverlay(p.overlay)).size(20).text_color(t.dim)
            .accessibility_label("Dismiss")
            .child(svg("mods/dactyl-toast/x.svg").size(12))))
        .when(Boolean(note.state || note.body || note.copy), (e) => e.child(h_flex().w_full().flex_none().pr(12).gap(8).items_center()
          .child(about)
          .when(Boolean(note.copy), (e) => e.child(
            textButton("toast-copy", this.copied ? "Copied" : "Copy", (_e, cx) => { cx.write_to_clipboard(note.copy); this.copied = true; cx.notify(); }))))));
  }
}
