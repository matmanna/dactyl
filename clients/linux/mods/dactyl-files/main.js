import { View, div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { theme, closeOverlay, props, checking } from "herdr";
import { aboveBar } from "./dactyl-status.js";
import { popupOpened, popupClosed } from "./dactyl-popup.js";
import { Elastic } from "./dactyl-scroll.js";
import { Appear, MENU } from "./dactyl-motion.js";
import { onPopover } from "./dactyl-look.js";
import { onTab, ringed, Stops } from "./dactyl-tabs.js";
import { openOutside } from "./dactyl-desktop.js";
import { newField, field } from "./dactyl-field.js";
import { scrollbar } from "./dactyl-scrollbar.js";
import { fitWidth, fitHeight } from "./dactyl-fit.js";
import { ask, transfers, remotePane, wantedPath, nameOf, percent, size, stateLine } from "./dactyl-transfers.js";

const WIDTH = 380;

export default class DactylFiles extends View {
  init(_props, cx) {
    this.appear = new Appear(cx, MENU);
    this.elastic = new Elastic();
    this.copied = null;
    this.ids = [];
    this.lines = [];
    this.target = remotePane(props()?.pane);
    this.to = newField(cx, { placeholder: "~" });
    this.to.set_value(this.target?.folder ?? "");
    this.path = newField(cx, { placeholder: "dist/build.tar.gz" });
    this.path.on("submit", (_e, cx) => this.get(cx));
    // each field is a stop as well
    this.to.on("focus", () => { this.stops.at = -1; });
    this.path.on("focus", () => { this.stops.at = this.ids.indexOf("fl-path"); });
    const handle = cx.focus_handle();
    handle.focus();
    this.stops = new Stops(cx, handle, this.target ? this.to : null);
    if (this.target) this.to.focus();
    this.overlay = props()?.overlay;
    if (checking()) return;
    popupOpened("dactyl-files", this.overlay);
    ask({ kind: "list" });
  }

  close() {
    popupClosed("dactyl-files", this.overlay);
  }

  send(folder) {
    const { machine, terminal, folder: here } = this.target;
    ask({ kind: "pick", folder, machine, terminal, to: wantedPath(this.to.value(), here) || here });
  }

  get(cx) {
    const { machine, folder } = this.target;
    const path = wantedPath(this.path.value(), folder);
    if (!path) return;
    ask({ kind: "get", machine, path });
    this.path.set_value("");
    cx.notify();
  }

  copy(t, cx) {
    cx.write_to_clipboard(t.paths.join("\n"));
    this.copied = t.id;
    cx.notify();
    cx.spawn(async (cx) => {
      await cx.sleep(1500);
      if (this.copied === t.id) this.copied = null;
      cx.notify();
    });
  }

  stop(id, action) {
    this.stops.presses.push(action);
    this.ids.push(id);
    return id === this.on;
  }

  tab(by) {
    this.stops.step(by);
    if (this.ids[this.stops.at] === "fl-path") this.path.focus();
    this.elastic.handle.scroll_to_item(this.lines[this.stops.at] ?? 0);
  }

  button(t, id, label, action) {
    return ringed(div().id(id), this.stop(id, action), t).h(24).px(8).flex().flex_none().items_center().rounded(6).text_size(12).text_color(t.muted)
      .hover((s) => s.bg(t.raised).text_color(t.foreground))
      .active((s) => s.opacity(0.8))
      .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
      .on_click((_e, cx) => { cx.stop_propagation(); action(cx); })
      .child(label);
  }

  label(t, id, text) {
    return h_flex().id(id).w_full().h(26).px(10).items_center().flex_none()
      .child(div().truncate().text_size(12).text_color(t.muted).child(text));
  }

  field(t, id, input, ...buttons) {
    return h_flex().id(id).w_full().px(10).pb(6).gap(4).items_center().flex_none()
      .child(h_flex().flex_1().min_w(0).h(30).px(10).items_center().rounded(8).bg(t.background).border(1).border_color(t.border)
        .child(field(t, input)))
      .children(buttons);
  }

  row(t, r) {
    const id = `fl-${r.id}`;
    const running = r.state === "running";
    const bytes = r.size ?? null;
    const what = running ? (r.total ? `${percent(r)}%${bytes === null ? "" : ` of ${size(bytes)}`}` : "") : r.state === "done" ? (bytes === null ? "" : size(bytes)) : r.state === "stopped" ? "Stopped" : "Failed";
    const line = stateLine(r);
    return [
      h_flex().id(id).w_full().h(34).px(10).gap(6).items_center().flex_none().rounded(8)
        .hover((s) => s.bg(t.hover))
        .child(div().flex_1().min_w(0).truncate().text_size(13).text_color(running ? t.foreground : t.muted).child(nameOf(r)))
        .when(Boolean(what), (e) => e.child(div().flex_none().text_size(12).text_color(t.dim).child(what)))
        .when(r.state === "done" && r.kind === "send", (e) => e.child(this.button(t, `${id}-copy`, this.copied === r.id ? "Copied" : "Copy path", (cx) => this.copy(r, cx))))
        .when(r.state === "done" && r.kind === "get", (e) => e.child(this.button(t, `${id}-show`, "Show", () => { openOutside(r.to).catch(() => {}); closeOverlay(this.overlay); })))
        .child(this.button(t, `${id}-stop`, running ? "Stop" : "Dismiss", () => ask({ kind: "stop", id: r.id }))),
      ...(running && r.total ? [div().w_full().px(10).pb(6).flex_none().child(div().relative().w_full().h(3).rounded(2).bg(t.border)
        .child(div().absolute().left(0).top(0).h(3).rounded(2).bg(t.accent).w(Math.round(((fitWidth(WIDTH) - 38) * percent(r)) / 100))))] : []),
      ...(line ? [div().id(`${id}-note`).w_full().px(10).pb(6).flex_none().text_size(12).text_color(r.error ? t.failed ?? t.blocked : t.muted).child(line)] : []),
    ];
  }

  render() {
    // rows come and go above the button tab is on
    this.on = this.ids[this.stops.at];
    this.ids = [];
    this.stops.presses = [];
    const panel = this.panel();
    this.stops.at = this.ids.indexOf(this.on);
    return onTab(aboveBar(panel), (by) => this.tab(by)).track_focus(this.stops.handle).on_key_down((e, cx) => {
      if ((this.on !== "fl-path" && this.stops.key(e, cx)) || e.key !== "escape") return;
      cx.stop_propagation();
      closeOverlay(this.overlay);
    });
  }

  panel() {
    const t = onPopover(theme());
    const machine = this.target?.machine;
    const list = [...transfers()].reverse();
    const rows = machine ? [
      this.label(t, "fl-send-label", `Send to this folder on ${machine}`),
      this.field(t, "fl-send", this.to,
        this.button(t, "fl-files", "Files", () => this.send(false)), this.button(t, "fl-folder", "Folder", () => this.send(true))),
      this.label(t, "fl-get-label", `Download a file or folder from ${machine}`),
      (this.stop("fl-path", () => {}), this.field(t, "fl-get", this.path, this.button(t, "fl-go", "Download", (cx) => this.get(cx)))),
    ] : [div().px(10).py(8).text_size(12).text_color(t.dim).child("The focused pane is on this computer")];
    this.lines = this.ids.map((_id, i) => (i < 2 ? 0 : 2));
    for (const [kind, text] of [["send", (at) => `Sent to ${at}`], ["get", (at) => `Downloaded from ${at}`]]) {
      for (const at of new Set(list.filter((r) => r.kind === kind).map((r) => r.machine))) {
        if (!rows.divided) { rows.push(div().id("fl-div").h(1).my(8).mx(2).bg(t.border).flex_none()); rows.divided = true; }
        rows.push(this.label(t, `fl-${kind}-${at}`, text(at)));
        for (const r of list.filter((r) => r.kind === kind && r.machine === at)) {
          const drawn = this.row(t, r);
          while (this.lines.length < this.ids.length) this.lines.push(rows.length);
          rows.push(...drawn);
        }
      }
    }
    return this.appear.on(v_flex().id("dactyl-files")).w(fitWidth(WIDTH)).max_h(fitHeight(560)).p(8).rounded(12).bg(t.popover ?? t.chrome).border(1).border_color(t.border).overflow_hidden()
      .child(h_flex().id("fl-head").w_full().h(30).px(10).gap(8).items_center().flex_none()
        .child(div().flex_1().text_size(13).font_semibold().text_color(t.foreground).child("Files"))
        .child(div().flex_none().truncate().max_w(200).text_size(12).text_color(t.muted).child(machine ?? "This computer")))
      .child(scrollbar("fl-list", this.elastic.attach(v_flex().id("fl-list").w_full().max_h(fitHeight(510, 50)).overflow_y_scroll()).children(this.elastic.rows(rows)), false, 8));
  }
}
