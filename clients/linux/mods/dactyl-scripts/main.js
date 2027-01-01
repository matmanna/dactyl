import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { props, closeOverlay, theme, exec, home, appHome, checking, nextCommand } from "herdr";
import { Appear } from "./dactyl-motion.js";
import { bindTabs, onTab } from "./dactyl-tabs.js";
import { onPopover, popupCard } from "./dactyl-look.js";
import { escButton } from "./dactyl-button.js";

const SHOWN = 8;
const NOTE = 300;

async function lua(args, timeout) {
  let last = null;
  for (const command of [`${appHome()}/dactyl/lua/dactyl-lua`, "dactyl-lua", `${home()}/.local/bin/dactyl-lua`]) {
    try {
      return await exec(command, args, { timeout });
    } catch (e) {
      last = e;
    }
  }
  throw last;
}

function said(result) {
  const text = (result.stderr || result.stdout || "").trim();
  return text.replace(/^Error: /, "");
}

export default class DactylScripts extends View {
  init(_props, cx) {
    this.appear = new Appear(cx);
    this.actions = [];
    this.query = "";
    this.at = 0;
    this.note = null;
    this.busy = false;
    this.handle = cx.focus_handle();
    this.handle.focus();
    bindTabs(cx);
    cx.spawn(async (cx) => {
      if (checking()) return;
      await this.load();
      cx.notify();
    });
    cx.spawn(async (cx) => {
      if (checking()) return;
      for (;;) {
        const command = await nextCommand();
        if (!command || command === "focus") continue;
        await this.perform(["do", "--key", command, "--window"]);
        cx.notify();
      }
    });
  }

  async load() {
    try {
      const r = await lua(["actions", "--json"], 10000);
      const list = r.code === 0 ? JSON.parse(r.stdout || "[]") : [];
      this.actions = Array.isArray(list) ? list : [];
      this.note = r.code === 0 ? null : said(r) || "The configuration file could not be read.";
    } catch {
      this.actions = [];
      this.note = "dactyl-lua was not found. Run the Dactyl installer again.";
    }
  }

  async perform(args) {
    this.busy = true;
    try {
      const r = await lua(args, 60000);
      this.note = r.code === 0 ? r.stdout.trim() || "Done" : said(r) || `Exited with ${r.code}`;
      return r.code === 0;
    } catch {
      this.note = "dactyl-lua was not found. Run the Dactyl installer again.";
      return false;
    } finally {
      this.busy = false;
    }
  }

  rows() {
    const q = this.query.toLowerCase();
    if (!q) return this.actions;
    return this.actions.filter((a) => `${a.title} ${a.name} ${a.keywords ?? ""} ${a.category ?? ""}`.toLowerCase().includes(q));
  }

  choose(action, cx) {
    if (!action || this.busy) return;
    cx.spawn(async (cx) => {
      await this.perform(["do", action.name, "--origin", "palette", "--window"]);
      cx.notify();
    });
  }

  close() {
    closeOverlay(props()?.overlay);
  }

  render(_cx) {
    const t = onPopover(theme());
    const rows = this.rows();
    this.at = Math.min(this.at, Math.max(0, rows.length - 1));
    const from = Math.max(0, Math.min(this.at - SHOWN + 1, rows.length - SHOWN));
    const on = t.accent_foreground ?? "#FFFFFF";
    const row = (a, i) => h_flex().id(`ds-${a.name}`).w_full().px(10).py(7).gap(10).items_center().rounded(8)
      .when(i === this.at, (e) => e.bg(t.select ?? t.accent))
      .hover((s) => s.bg(i === this.at ? t.select ?? t.accent : t.hover))
      .on_click((_e, cx) => { this.at = i; this.choose(a, cx); })
      .child(v_flex().flex_1().min_w(0).gap(2)
        .child(div().truncate().text_color(i === this.at ? on : t.foreground).child(a.title))
        .when(Boolean(a.description), (e) => e.child(div().truncate().text_size(12).text_color(i === this.at ? on : t.dim).child(a.description))))
      .child(div().flex_none().max_w(140).truncate().text_size(12).text_color(i === this.at ? on : t.muted).child(a.category ?? "Actions"));
    return onTab(this.appear.on(popupCard(t, v_flex().id("dactyl-scripts"))), (by) => { if (rows.length) this.at = (this.at + by + rows.length) % rows.length; }).track_focus(this.handle).w_full().min_h(0).p(16).gap(12).text_size(13)
      .on_key_down((e, cx) => {
        const k = e.key;
        if (k === "escape") this.close();
        else if (k === "down") this.at = Math.min(this.at + 1, Math.max(0, rows.length - 1));
        else if (k === "up") this.at = Math.max(this.at - 1, 0);
        else if (k === "enter") this.choose(rows[this.at], cx);
        else if (k === "backspace") this.query = this.query.slice(0, -1);
        else if (k === "space") this.query += " ";
        else if (typeof k === "string" && k.length === 1) this.query += k;
        else return;
        cx.stop_propagation();
        cx.notify();
      })
      .child(h_flex().items_center()
        .child(div().flex_1().text_size(15).font_medium().text_color(t.foreground).child("Scripts"))
        .child(escButton(t, "sc-close", () => this.close()).mr(-8)))
      .child(div().text_color(this.query ? t.foreground : t.muted).child(this.query || "Type to filter"))
      .when(rows.length === 0, (e) => e.child(div().text_color(t.muted).child(this.actions.length ? "No action matches." : "No actions are defined in init.lua.")))
      .child(v_flex().gap(2).children(rows.slice(from, from + SHOWN).map((a, i) => row(a, from + i))))
      .when(Boolean(this.note), (e) => e.child(div().pt(12).border_t_1().border_color(t.border).text_size(12).text_color(t.muted).child(this.note.length > NOTE ? `${this.note.slice(0, NOTE)}...` : this.note)));
  }
}
