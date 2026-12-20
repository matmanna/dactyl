// Dactyl command palette — Paper-style top/center panel with group headers and
// a blue selected-row box. Opened as a window overlay (`frame: "none"`), 620px wide.
import { View, div, svg } from "gpui-kit";
import { v_flex, h_flex, InputState, Input } from "gpui-base";
import { theme, run, closeOverlay, openOverlay, props, commands, keys, spaces, agents, machines, panes } from "herdr";
import { tile, paneProgram, watchUserPrograms } from "./dactyl-icons.js";

const GROUPS = ["Sessions", "Machines", "Extensions", "App"];

function shortcutFor(keysList, command) {
  const k = keysList.find((x) => x.action === command || x.action?.startsWith(command + ":") || x.action?.split(" ")[0] === command);
  if (!k?.keys) return "";
  return k.keys.split(" ")[0].split("-").map((w) => (w.length === 1 ? w.toUpperCase() : w[0].toUpperCase() + w.slice(1))).join("+");
}

export function openDactylPalette() {
  closeOverlay("dactyl-device-switcher");
  closeOverlay("dactyl-pane-menu");
  const w = globalThis.window?.viewport_size?.() ?? { width: 1440, height: 900 };
  const pw = 620, ph = 520;
  openOverlay({ mod: "dactyl-palette", kind: "popup", frame: "none", width: pw,
    at: { x: Math.max(12, Math.round((w.width - pw) / 2)), y: Math.max(24, Math.round((w.height - ph) / 2)) } });
}

export default class DactylPalette extends View {
  init(_props, cx) {
    this.query = "";
    this.sel = 0;
    this.input = InputState.new({ placeholder: "Type a command" });
    this.input.on("change", (_e, cx) => { this.query = this.input.value(); this.sel = 0; cx.notify(); });
    this.input.on("submit", () => this.runAt(this.sel));
    this.input.focus();
    this.handle = cx.focus_handle();
    cx.timer.after(300, () => this.input.focus());
    watchUserPrograms(cx);
  }

  runAt(i) {
    const all = this.filtered();
    const e = all[i];
    if (!e) return;
    closeOverlay(props()?.overlay);
    run(e.cmd, e.args ?? {});
  }

  filtered() {
    const q = (this.query ?? "").toLowerCase().trim();
    return this.entries().filter((e) => !q || e.title.toLowerCase().includes(q) || (e.words ?? "").includes(q));
  }

  entries() {
    const list = spaces();
    const active = list.find((s) => s.active);
    const tabItems = [];
    const allPanes = panes();
    for (const s of list.slice(0, 6)) {
      for (const t of s.tabs ?? []) {
        const mine = allPanes.filter((p) => p.tab === t.id && !p.mod);
        const leadPane = mine.find((p) => p.focused) ?? mine[0];
        const program = leadPane ? paneProgram(leadPane) : null;
        if (tabItems.length < 4) tabItems.push({ group: "Sessions", title: `${s.name ?? "session"} · ${t.name ?? "tab"}`, cmd: "space.select", args: { id: s.id }, words: "session tab switch", program, icon: true });
      }
    }
    const machinesList = machines();
    const remote = machinesList.filter((m) => m.name);
    const k = keys();
    const built = [
      { group: "Sessions", title: "New tab", cmd: "tab.new", args: {}, key: shortcutFor(k, "tab.new") },
      { group: "Sessions", title: "New session", cmd: "space.new", args: {}, key: shortcutFor(k, "space.new") },
      { group: "Sessions", title: "Split pane right", cmd: "pane.split", args: { direction: "right" }, key: shortcutFor(k, "pane.split:right") },
      { group: "Sessions", title: "Split pane down", cmd: "pane.split", args: { direction: "down" }, key: shortcutFor(k, "pane.split:down") },
      { group: "Machines", title: "Add remote host", cmd: "mod.open", args: { name: "machine-add" } },
      { group: "Extensions", title: "Git changes: open panel", cmd: "mod.open", args: { name: "changes" } },
      { group: "App", title: "Restart Dactyl", cmd: "app.restart", args: {}, key: shortcutFor(k, "app.restart"), words: "reload relaunch" },
      { group: "App", title: "Open settings", cmd: "app.settings", args: {}, key: shortcutFor(k, "app.settings"), words: "preferences" },
      { group: "App", title: "Switch core", cmd: "mod.open", args: { name: "dactyl-core-switch" }, words: "herdr-core dactyl-core hc backend server" },
      { group: "App", title: "All commands", cmd: "app.palette", args: {}, key: shortcutFor(k, "app.palette"), words: "command palette everything" },
    ];
    return [...tabItems, ...built];
  }

  render(cx) {
    const t = theme();
    const q = (this.query ?? "").toLowerCase().trim();
    const all = this.filtered();
    const rows = [];
    // search header
    rows.push(
      h_flex().id("dp-head").h(48).px(16).gap(10).items_center().flex_none()
        .child(svg("mods/dactyl-palette/search.svg").size(16).text_color(t.dim))
        .child(Input.new(this.input).flex_1().h_full().text_size(15).text_color(t.foreground))
        .child(div().text_size(11).text_color(t.dim).child("Esc"))
    );
    let idx = 0;
    for (const g of GROUPS) {
      const items = all.filter((e) => e.group === g);
      if (!items.length) continue;
      rows.push(
        h_flex().id(`dp-g-${g}`).h(26).px(16).items_center().flex_none()
          .child(div().text_size(12).text_color(t.dim).child(g))
      );
      for (const e of items) {
        const i = idx++;
        const selected = i === this.sel;
        rows.push(
          h_flex().id(`dp-row-${i}`).h(32).mx(8).px(10).gap(8).items_center().rounded(8)
            .when(selected, (x) => x.bg((t.select ?? t.accent)))
            .hover((h) => h.bg(selected ? (t.select ?? t.accent) : t.hover)).cursor_pointer()
            .on_click(() => this.runAt(i))
            .when(Boolean(e.icon), (x) => x.child(tile(e.program, 22)))
            .child(div().flex_1().text_size(13).text_color(selected ? (t.accent_foreground ?? "#FFFFFF") : t.foreground).child(e.title))
            .when(Boolean(e.key), (x) => x.child(div().text_size(12).text_color(selected ? (t.accent_foreground ?? "#FFFFFF") : t.dim).child(e.key)))
        );
      }
    }
    if (!all.length) rows.push(div().p(16).text_size(13).text_color(t.dim).child("No matching commands"));
    return v_flex().id("dactyl-palette").w(620).rounded(12).bg(t.popover).border(1).border_color(t.border).pb(10)
      .track_focus(this.handle)
      .on_key_down((e, cx) => {
        const k = e.key;
        if (k === "escape") {
          cx.stop_propagation();
          closeOverlay(props()?.overlay);
          return;
        }
        const n = all.length;
        if (!n) return;
        if (k === "down") this.sel = Math.min(this.sel + 1, n - 1);
        else if (k === "up") this.sel = Math.max(this.sel - 1, 0);
        else if (k === "pagedown") this.sel = Math.min(this.sel + 10, n - 1);
        else if (k === "pageup") this.sel = Math.max(this.sel - 10, 0);
        else return;
        cx.stop_propagation();
        cx.notify();
      })
      .children(rows);
  }
}
