import { View, div, svg } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { theme, closeOverlay, props, checking } from "herdr";
import { newField, fieldBox } from "./dactyl-field.js";
import { scrollbar } from "./dactyl-scrollbar.js";
import { aboveBar, workingDots } from "./dactyl-status.js";
import { rex, servers, loadServers, STATE_WORDS } from "./dactyl-rexhost.js";
import { Appear } from "./dactyl-motion.js";
import { Elastic } from "./dactyl-scroll.js";
import { onPopover, popupCard } from "./dactyl-look.js";
import { outlineButton, rowButton } from "./dactyl-button.js";
import { Stops } from "./dactyl-tabs.js";
import { fitWidth, fitHeight } from "./dactyl-fit.js";

const WIDTH = 420;
const SUGGESTED = 5;
const BUSY = new Set(["connecting", "reconnecting"]);

const lastLine = (text) => String(text ?? "").trim().split("\n").pop().replace(/^dactyl-rex: /, "");

export default class DactylRex extends View {
  init(_props, cx) {
    this.appear = new Appear(cx);
    this.elastic = new Elastic();
    this.hosts = [];
    this.query = "";
    this.error = "";
    this.waiting = null;
    this.input = newField(cx, { placeholder: "ssh host, or user@host" });
    this.input.on("change", (_e, cx) => {
      this.query = this.input.value().trim();
      this.error = "";
      cx.notify();
    });
    this.input.on("submit", (_e, cx) => this.connect(this.query, cx));
    const handle = cx.focus_handle();
    this.stops = new Stops(cx, handle, this.input);
    this.input.focus();
    if (checking()) return;
    cx.timer.after(300, () => { if (this.stops.at < 0) this.input.focus(); });
    cx.spawn(async (cx) => {
      try { this.hosts = JSON.parse((await rex("hosts", "--json")).stdout); } catch {}
      cx.notify();
    });
    cx.spawn(async (cx) => {
      for (;;) {
        const changed = await loadServers();
        const mine = servers().find((s) => s.id === this.waiting);
        if (mine?.state === "connected") {
          this.waiting = null;
          closeOverlay(props()?.overlay);
        }
        if (changed) cx.notify();
        await cx.sleep(300);
      }
    });
  }

  // the popup runs one command at a time and shows what it printed when it fails
  run(cx, args, then) {
    this.error = "";
    cx.spawn(async (cx) => {
      try {
        const r = await rex(...args);
        if (r.code !== 0) this.error = lastLine(r.stderr) || "That did not work.";
        else then?.(r.stdout.trim());
      } catch (e) {
        this.error = String(e?.message ?? e);
      }
      await loadServers();
      cx.notify();
    });
    cx.notify();
  }

  connect(target, cx) {
    if (!target) return;
    this.input.set_value("");
    this.query = "";
    this.run(cx, ["connect", "--", target], (id) => { this.waiting = id; });
  }

  button(t, id, label, action) {
    return rowButton(t, id, label).on_click((_e, cx) => action(cx));
  }

  serverRow(t, s) {
    const id = `rx-${s.id}`;
    const bad = s.state === "failed";
    const off = s.state === "failed" || s.state === "disconnected";
    const line = bad || s.state === "reconnecting" ? s.reason || STATE_WORDS[s.state] : STATE_WORDS[s.state] ?? s.state;
    return v_flex().id(id).w_full().px(10).py(6).gap(2).flex_none().rounded(8).hover((h) => h.bg(t.hover))
      .child(h_flex().w_full().h(26).gap(8).items_center()
        .child(svg("mods/dactyl-rex/server.svg").size(14).flex_none().text_color(t.muted))
        .child(div().flex_1().min_w(0).truncate().text_size(13).text_color(t.foreground).child(s.name))
        .when(BUSY.has(s.state), (e) => e.child(div().flex_none().child(workingDots(t))))
        .when(off, (e) => e.child(this.button(t, `${id}-re`, "Reconnect", (cx) => {
          this.waiting = s.id;
          this.run(cx, ["reconnect", s.id]);
        })))
        .when(!off, (e) => e.child(this.button(t, `${id}-off`, "Disconnect", (cx) => this.run(cx, ["disconnect", s.id]))))
        .when(s.state === "reconnecting", (e) => e.child(this.button(t, `${id}-now`, "Retry now", (cx) => this.run(cx, ["reconnect", s.id]))))
        .when(off, (e) => e.child(this.button(t, `${id}-forget`, "Forget", (cx) => this.run(cx, ["forget", s.id])))))
      .child(div().pl(22).text_size(12).text_color(bad ? (t.failed ?? t.blocked) : t.dim).child(line));
  }

  hostRow(t, name) {
    return h_flex().id(`rx-host-${name}`).w_full().h(30).px(10).flex_none().items_center().rounded(8)
      .hover((h) => h.bg(t.hover))
      .on_click((_e, cx) => this.connect(name, cx))
      .child(div().truncate().text_size(13).text_color(t.foreground).child(name));
  }

  label(t, id, text) {
    return h_flex().id(id).w_full().h(26).px(10).items_center().flex_none()
      .child(div().text_size(12).text_color(t.muted).child(text));
  }

  render() {
    return this.stops.on(aboveBar(this.panel()), [(cx) => this.connect(this.query, cx)]).track_focus(this.stops.handle)
      .on_key_down((e, cx) => this.stops.key(e, cx));
  }

  panel() {
    const t = onPopover(theme());
    const known = servers();
    const taken = new Set(known.map((s) => s.target));
    const q = this.query.toLowerCase();
    const suggested = this.hosts.filter((h) => !taken.has(h) && h.toLowerCase().includes(q)).slice(0, SUGGESTED);
    const rows = [];
    if (known.length) rows.push(...known.map((s) => this.serverRow(t, s)));
    if (known.length && suggested.length) rows.push(div().id("rx-div").h(1).my(8).mx(2).bg(t.border).flex_none());
    if (suggested.length) rows.push(this.label(t, "rx-ssh", "From your ssh config"), ...suggested.map((h) => this.hostRow(t, h)));
    return this.appear.on(popupCard(t, v_flex().id("dactyl-rex"))).w(fitWidth(WIDTH)).max_h(fitHeight(560)).p(8).overflow_hidden()
      .child(h_flex().id("rx-head").w_full().h(30).px(10).items_center().flex_none()
        .child(div().text_size(13).font_semibold().text_color(t.foreground).child("Connect to a Rex server")))
      .child(h_flex().id("rx-add").w_full().px(10).gap(6).pb(6).items_center().flex_none()
        .child(fieldBox(t, this.input).flex_1().min_w(0))
        .child(outlineButton(t, "rx-go", "Connect", { strong: true, ring: this.stops.at === 0 }).on_click((_e, cx) => this.connect(this.query, cx))))
      .when(Boolean(this.error), (e) => e.child(div().w_full().px(10).pb(6).text_size(12).text_color(t.failed ?? t.blocked).child(this.error)))
      .when(rows.length > 0, (e) => e.child(scrollbar("rx-list", this.elastic.attach(v_flex().id("rx-list").w_full().max_h(fitHeight(440, 90)).overflow_y_scroll()).children(this.elastic.rows(rows)), false, 8)));
  }
}
