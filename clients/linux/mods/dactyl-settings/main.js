import { View, div, svg } from "gpui-kit";
import { v_flex, h_flex, ScrollHandle } from "gpui-base";
import {
  theme, themes, run, closeOverlay, props, layout, layouts, layoutOptions, settings, fonts, machines,
  shared, setShared, appHome, readTextFile, exec, notify, playSound, updates, checking, window,
} from "herdr";
import { newField, field } from "./dactyl-field.js";
import { scrollbar } from "./dactyl-scrollbar.js";
import { editJson } from "./dactyl-save.js";
import { LAYOUTS } from "./dactyl-arrange.js";
import { switchControl } from "./dactyl-switch.js";
import { Appear } from "./dactyl-motion.js";
import { Elastic } from "./dactyl-scroll.js";
import { onPopover, seeThrough } from "./dactyl-look.js";
import { ADD_YOUR_OWN, addPicture, canAddTheme, openOwnTheme, themePicture } from "./dactyl-own-theme.js";
import { retryRender } from "./dactyl-retry.js";
import { wear, storedThemes } from "./dactyl-wear.js";
import { following, setFollowing } from "./dactyl-colors.js";
import { DETAILS_URL, readChoice, choose } from "./dactyl-telemetry.js";
import { KeysPanel } from "./keys-panel.js";
import { installedVersion, checkUpdate, installUpdate } from "./dactyl-update.js";
import { offering, setOffering } from "./dactyl-news.js";
import { terminalRows, loadTerminalRows } from "./rows-terminal.js";
import { behaviorRows } from "./rows-behavior.js";
import { blockListRows, blockSettingRows, showBlock } from "./rows-blocks.js";
import { pluginListRows, pluginPageRows, isPluginPage, loadPluginRows } from "./rows-plugins.js";
import { blocks, loadBlocks } from "./dactyl-blockopen.js";
import { plugins, unread } from "./dactyl-plugins.js";
import { TILE, SECTIONS, sectionId, filterRows, range, percent, stepped, turned, same, themeGroups, themeRows, fitted, navItems, withPath } from "./model.js";
import { loadSystem, systemRows } from "./rows-system.js";
import { bindTabs, onTab, tabKey, ringed, wrapped } from "./dactyl-tabs.js";
import { bringRows, loadBringRows } from "./rows-bring.js";
import { SHOW, showsCopied } from "./dactyl-copied.js";

const UNREAD_MS = 1000;
const SPEEDS = [0.1, 0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3, 4, 5];
const settingsFile = () => `${appHome()}/settings.json`;
const OPTION_WORDS = { auto: "When sidebar is hidden", system: "System" };

// null when this window has no dactyl command beside its updater
async function rexApps(verb) {
  const updater = ((await readTextFile(`${appHome()}/dactyl/updater`)) ?? "").trim();
  if (!updater) return null;
  const command = updater.replace(/clients\/linux\/setup\/update\.py$/, "compat/rex-cli/dactyl");
  const r = await exec("python3", ["-I", command, "rex-apps", verb, "--json"], { timeout: 15000 });
  if (r.code !== 0) throw new Error((r.stderr || r.stdout).trim().split("\n").pop().replace(/^rex: /, ""));
  return JSON.parse(r.stdout);
}

export default class DactylSettings extends View {
  init(_props, cx) {
    this.appear = new Appear(cx);
    this.overlay = props()?.overlay;
    this.section = sectionId(props()?.section);
    this.query = "";
    this.sel = -1;
    this.pick = null;
    this.block = null;
    this.narrow = false;
    this.person = {};
    this.themeNow = {};
    this.columns = 5;
    this.wide = 0;
    this.column = 0;
    this.choice = null;
    this.version = undefined;
    this.update = null;
    this.busy = null;
    this.rex = null;
    this.rexBusy = false;
    this.writing = Promise.resolve();
    this.scroller = ScrollHandle.new();
    this.elastic = new Elastic(this.scroller);
    this.handle = cx.focus_handle();
    bindTabs(cx);
    this.input = newField(cx, { placeholder: "Search settings" });
    this.input.on("change", (_e, cx) => this.typed(cx));
    this.input.on("submit", (_e, cx) => this.enter(cx));
    this.keys = new KeysPanel(this, cx);
    this.asked = props()?.row ?? null;
    if (this.section === "keyboard" && props()?.find) {
      this.keys.query = props().find;
      this.keys.input.set_value(props().find);
    }
    this.field().focus();
    cx.timer.after(300, () => { if (this.sel < 0 && this.keys.sel < 0) this.field().focus(); });
    if (checking()) return;
    retryRender(this, cx, () => { if (this.sel < 0 && this.keys.sel < 0) this.field().focus(); });
    setShared("dactyl.settings.open", this.overlay);
    cx.spawn(async (cx) => {
      await this.load(cx);
      this.showRow(cx);
      this.followThemes(cx);
      try { this.rex = await rexApps("status"); } catch {}
      this.showRow(cx);
      try { this.version = await installedVersion(); } catch { this.version = null; }
      this.showRow(cx);
      await loadSystem(this, cx);
      this.showRow(cx);
    });
    cx.spawn(async (cx) => {
      if (await loadBlocks()) cx.notify();
      this.showAsked(cx);
    });
    loadPluginRows(this, cx, props() ?? {});
    cx.spawn(async (cx) => {
      await loadBringRows(this, cx);
      this.showRow(cx);
    });
  }

  // a menu's Options button opens settings at one block
  showAsked(cx) {
    const asked = blocks().find((b) => b.flavor === props()?.block);
    if (asked?.settings?.length) showBlock(this, cx, asked);
  }

  // a link in what's new opens settings at one row, and rows before it can come late
  showRow(cx) {
    const at = this.asked && !this.pick && !this.block ? this.shown().findIndex((r) => r.id === this.asked) : -1;
    if (at >= 0 && at !== this.sel) {
      this.sel = at;
      this.reveal = true;
      this.handle.focus();
    }
    cx.notify();
  }

  // a herdr-core window has no blocks
  sections() {
    return SECTIONS.filter(([id]) => id !== "blocks" || blocks().length || plugins() || unread());
  }

  // the Keyboard section has its own list and search
  keyboard() {
    return this.section === "keyboard" && !this.pick;
  }

  field() {
    return this.keyboard() ? this.keys.input : this.input;
  }

  async load(cx) {
    try { this.person = JSON.parse((await readTextFile(settingsFile())) ?? "{}") ?? {}; } catch { this.person = {}; }
    await this.readTheme();
    try { this.choice = await readChoice(); } catch {}
    await loadTerminalRows(this, cx);
  }

  async readTheme() {
    this.themeNow = await storedThemes(shared("layout"));
  }

  // a pick, a toggle or the system going dark changes the current one a moment later
  followThemes(cx) {
    cx.spawn(async (cx) => {
      for (;;) {
        await cx.sleep(500);
        const was = JSON.stringify(this.themeNow);
        await this.readTheme();
        if (JSON.stringify(this.themeNow) !== was) cx.notify();
      }
    });
  }

  // writes go one at a time, so quick presses do not overwrite each other
  save(cx, key, value) {
    this.person = withPath(this.person, key, value);
    this.writing = this.writing
      .then(() => editJson(settingsFile(), (data) => withPath(data, key, value)))
      .catch((e) => notify({ title: "Not saved", body: String(e?.message ?? e), level: "error" }));
    cx.notify();
  }

  setOption(cx, key, value) {
    const now = shared("layout");
    for (const name of LAYOUTS.includes(now) ? LAYOUTS : [now]) this.save(cx, `layouts.${name}.${key}`, value);
  }

  read(key, fallback) {
    let v = this.person;
    for (const part of key.split(".")) v = v?.[part];
    return v ?? fallback;
  }

  // settings() is what the window runs with, which the layout may set for itself
  live(key, fallback) {
    return settings()?.[key] ?? this.read(key, fallback);
  }

  dismiss() {
    closeOverlay(this.overlay);
  }

  close() {
    if (!checking() && shared("dactyl.settings.open") === this.overlay) setShared("dactyl.settings.open", null);
  }

  // leaving for something else: let the last write land first
  leave(cx, then) {
    cx.spawn(async () => {
      await this.writing;
      this.dismiss();
      then();
    });
  }

  command(cx, name, args) {
    this.leave(cx, () => run(name, args));
  }

  edit(cx, name, path) {
    this.command(cx, "terminal.open", { name, argv: ["sh", "-c", 'exec ${VISUAL:-${EDITOR:-vi}} "$1"', "sh", path] });
  }

  rows() {
    const rows = [];
    const add = (section, id, title, control, more = {}) => rows.push({ section, id, title, ...control, ...more });
    const toggle = (on, set) => ({ type: "switch", value: Boolean(on), set });
    const seg = (value, options, set) => ({ type: "seg", value, options, set });
    const step = (value, values, set, label = String) => ({ type: "step", value, values, set, label });
    const pick = (value, shown, options, set) => ({ type: "pick", value, shown, options, set });
    const button = (label, press) => ({ type: "button", label, press });
    const key = (name, fallback, k = name) => (cx, v) => this.save(cx, k, v === fallback ? undefined : v);

    const name = shared("layout");
    const options = layout()?.options ?? {};
    const active = layoutOptions() ?? {};
    const option = (section, id, words) => {
      const spec = options[id];
      if (spec?.kind !== "choice") return;
      const list = spec.choices.map((c) => ({ value: c.value, label: OPTION_WORDS[c.value] ?? c.label }));
      add(section, id, spec.label, seg(active[id], list, (cx, v) => this.setOption(cx, id, v)), { words });
    };

    add("appearance", "appearance", "Light or dark", seg(this.read("appearance", "system"),
      [{ value: "system", label: "System" }, { value: "light", label: "Light" }, { value: "dark", label: "Dark" }],
      (cx, v) => this.save(cx, "appearance", v === "system" ? undefined : v)), { words: "follow system appearance mode" });
    const have = layouts();
    if (LAYOUTS.every((n) => have.includes(n))) {
      const glass = (name === "dactyl-glass" || name === "dactyl-frost") && seeThrough(theme());
      const blur = glass ? name === "dactyl-glass" : shared("dactyl.glass.blur") !== false;
      if (LAYOUTS.includes(name)) add("appearance", "glass", "Glass window", toggle(glass, (cx, on) => wear({ look: on ? (blur ? "dactyl-glass" : "dactyl-frost") : "dactyl" })), { words: "translucent transparent see through" });
      if (glass) add("appearance", "blur", "Blur behind the glass", toggle(blur, (cx, on) => {
        setShared("dactyl.glass.blur", on);
        wear({ look: on ? "dactyl-glass" : "dactyl-frost" });
      }), { words: "frost" });
    }
    rows.push(...themeRows(themeGroups(themes(), name, this.read("appearance", "system"), this.themeNow), this.query.trim(), this.columns, canAddTheme() ? ADD_YOUR_OWN : null));
    if (canAddTheme() && themes().some((x) => x.name.startsWith("dactyl-my-"))) {
      add("appearance", "own_themes", "Your themes", button("Edit", (cx) => this.leave(cx, () => openOwnTheme({ view: "mine", back: true }))), { words: "custom imported ghostty rename remove delete colors" });
    }
    add("appearance", "terminal_colors", "Terminals use the theme's colors", toggle(following(), (cx, on) => {
      setFollowing(on);
      cx.notify();
    }), { note: "Off keeps colors set by your shell's startup files", words: "terminal theme sync follow match pywal palette background ansi" });
    add("appearance", "zoom", "Zoom", step(Number(this.live("zoom", 1)), range(0.5, 3, 0.1), (cx, v) => this.save(cx, "zoom", v), percent), { words: "size scale bigger smaller" });
    const families = () => fonts().map((f) => ({ value: f, label: f }));
    const font = (id, title, fallback) => add("appearance", id, title, pick(this.live(id, fallback), this.live(id, fallback),
      () => [{ value: undefined, label: `Default (${fallback})` }, ...families()], (cx, v) => this.save(cx, id, v)), { words: "font typeface family" });
    font("font", "Terminal font", "JetBrains Mono");
    add("appearance", "font_size", "Terminal font size", step(Number(this.live("font_size", 14)), range(8, 32, 1), (cx, v) => this.save(cx, "font_size", v)), { words: "text bigger smaller" });
    font("ui_font", "Interface font", "Geist");
    option("appearance", "pane_gaps", "spacing split");
    option("appearance", "reduce_motion", "animation");

    option("layout", "sidebar", "side panel position hide");
    option("layout", "bar", "tabs top bottom");
    option("layout", "bar_tabs", "tabs sidebar");
    behaviorRows(add, options, active, (cx, id, v) => this.setOption(cx, id, v), { buttons: Boolean(window()?.buttons) && window()?.platform !== "macos" });

    add("terminal", "line_height", "Line height", step(Number(this.live("terminal_line_height", 1)), range(0.8, 2, 0.1), (cx, v) => this.save(cx, "terminal_line_height", v), percent), { words: "spacing row" });
    add("terminal", "cell_width", "Letter spacing", step(Number(this.live("terminal_cell_width", 1)), range(0.8, 2, 0.05), (cx, v) => this.save(cx, "terminal_cell_width", v), percent), { words: "cell width column" });
    add("terminal", "weight", "Font weight", step(Number(this.live("font_weight", 500)), range(100, 900, 100), (cx, v) => this.save(cx, "font_weight", v)), { note: "The default font has one weight", words: "bold thin" });
    add("terminal", "ligatures", "Font ligatures", toggle(this.live("font_ligatures", false), key("font_ligatures", false)));
    add("terminal", "contrast", "Minimum text contrast", seg(Number(this.live("minimum_contrast", 1)),
      [{ value: 1, label: "Off" }, ...[1.6, 3, 4.5, 7].map((v) => ({ value: v, label: String(v) }))], key("minimum_contrast", 1)), { words: "readability accessibility" });
    add("terminal", "scroll_speed", "Scroll speed", step(Number(this.live("terminal_scroll_speed", 1)), SPEEDS, (cx, v) => this.save(cx, "terminal_scroll_speed", v), percent), { words: "wheel trackpad" });
    add("terminal", "scrollbars", "Scrollbar", toggle(this.live("pane_scrollbars", true), key("pane_scrollbars", true)), { words: "scrollback position" });
    add("terminal", "copy_on_select", "Copy when you select", toggle(this.read("copy_on_select", true), key("copy_on_select", true)), { words: "clipboard mouse" });
    add("terminal", "copied", "Show when something is copied", toggle(showsCopied(), (cx, on) => { setShared(SHOW, on); cx.notify(); }), { words: "clipboard toast notice copy" });
    add("terminal", "clipboard_write", "Programs can set the clipboard", toggle(this.read("clipboard_write", true), key("clipboard_write", true)), { words: "osc 52 copy permission" });
    option("terminal", "padding", "inside space margin");

    add("notifications", "sounds", "Sounds", toggle(this.read("sounds.enabled", true), key("sounds.enabled", true)),
      { note: "When an agent needs you, or finishes while you are away", words: "alert mute audio bell" });
    add("notifications", "test_sound", "Test the sound", button("Play", () => playSound("blocked")), { words: "alert audio" });
    terminalRows(this, add, { toggle, step, pick, button });
    blockListRows(this, add, button);
    pluginListRows(this, add);

    add("keyboard", "keys", "Keyboard shortcuts", button("Change", (cx) => this.go(cx, "keyboard")), { words: "keys bindings keybindings rebind hotkeys help" });
    add("keyboard", "sequences", "Key sequences", button("Edit file", (cx) => this.edit(cx, "key sequences", `${appHome()}/dactyl/sequences.json`)), { words: "leader chord prefix" });

    for (const m of machines()) {
      add("machines", `machine-${m.name ?? ""}`, m.name ?? "This computer", {
        type: "info", shown: { ready: "Connected", loading: "Connecting", unavailable: "Offline" }[m.layout] ?? "",
      }, { words: "host remote ssh device" });
    }
    add("machines", "add_machine", "Add a machine", button("Add", (cx) => this.command(cx, "mod.open", { name: "machine-add" })), { words: "host remote ssh" });
    add("machines", "rex", "Connect to a Rex server", button("Connect", (cx) => this.command(cx, "mod.open", { name: "dactyl-rex" })), { words: "host remote" });
    if (this.rex) add("machines", "rex_apps", "Let Rex's apps connect", toggle(this.rex.on, (cx, on) => this.setRexApps(cx, on)), {
      note: this.rex.problem ?? "Experimental. Open these terminals from Rex's apps over SSH",
      words: "phone mobile iphone remote ssh",
    });
    add("machines", "edit_machines", "Rename, update or remove", button("Open", (cx) => this.command(cx, "app.settings", { section: "machines" })),
      { note: "In More settings", words: "manage machine delete" });

    const info = this.update;
    const newer = info?.available;
    const version = this.version === undefined ? "" : this.version ? `Dactyl ${this.version}` : "Dactyl, built from source";
    if (this.version) {
      add("about", "version", version, button(this.busy ?? (newer ? `Install ${info.latest}` : "Check for updates"), (cx) => this.updateNow(cx)),
        { note: info && !newer ? "Up to date" : undefined, words: "version upgrade" });
      add("about", "auto_update", "Check for updates daily", toggle(this.read("updates", "auto") !== "off", (cx, on) => this.save(cx, "updates", on ? undefined : "off")), { words: "automatic" });
    } else {
      add("about", "version", version || "Dactyl", { type: "info", shown: updates()?.app?.version ? `herdr-app ${updates().app.version}` : "" }, { words: "version" });
    }
    add("about", "whats_new", "What's new", button("Open", (cx) => this.command(cx, "mod.open", { name: "dactyl-whats-new" })), { words: "release notes changes changelog" });
    add("about", "whats_new_offer", "Offer what's new after an update", toggle(offering(), (cx, on) => {
      setOffering(on);
      cx.notify();
    }), { words: "release notes changes changelog card popup" });
    bringRows(this, add);
    if (this.choice) add("about", "telemetry", "Share anonymous usage data", toggle(this.choice.share, (cx, on) => {
      this.choice = { ...this.choice, share: on };
      cx.spawn(async (cx) => {
        if (!(await choose(on))) {
          this.choice = await readChoice();
          notify({ title: "Not saved", level: "error" });
          cx.notify();
        }
      });
      cx.notify();
    }), { words: "telemetry privacy analytics tracking" });
    add("about", "shared_what", "What is shared", button("Open page", (cx) => cx.open_url(DETAILS_URL)), { words: "telemetry privacy" });
    add("about", "diagnostics", "Diagnostics", button("Open", (cx) => this.command(cx, "mod.open", { name: "dactyl-diagnostics" })), { words: "logs errors troubleshooting" });
    add("about", "herdr", "More settings", button("Open", (cx) => this.command(cx, "app.settings")), { note: "Other layouts and everything not listed here", words: "advanced" });
    return systemRows(this, rows, add);
  }

  setRexApps(cx, on) {
    if (this.rexBusy) return;
    this.rexBusy = true;
    this.rex = { ...this.rex, on };
    cx.notify();
    cx.spawn(async (cx) => {
      try {
        this.rex = await rexApps(on ? "on" : "off");
      } catch (e) {
        notify({ title: on ? "Not turned on" : "Not turned off", body: String(e?.message ?? e), level: "error" });
        this.rex = await rexApps("status").catch(() => null);
      }
      this.rexBusy = false;
      cx.notify();
    });
  }

  updateNow(cx) {
    if (this.busy) return;
    const install = this.update?.available;
    this.busy = install ? "Installing" : "Checking";
    cx.notify();
    cx.spawn(async (cx) => {
      try {
        if (install) {
          await installUpdate();
          this.update = null;
          this.version = await installedVersion();
        } else this.update = await checkUpdate();
      } catch (e) {
        notify({ title: install ? "Not updated" : "Could not check", body: String(e?.message ?? e), level: "error" });
      }
      this.busy = null;
      cx.notify();
    });
  }

  typed(cx) {
    this.asked = null;
    this.query = this.input.value();
    this.sel = this.query ? 0 : -1;
    this.reveal = true;
    cx.notify();
  }

  // the rows on screen: a setting's choices while one is being picked
  shown() {
    if (this.pick) {
      const q = this.query.toLowerCase();
      const { row, options } = this.pick;
      return (row.typed ? row.typed(this.query.trim()) : options.filter((o) => o.label.toLowerCase().includes(q)))
        .map((o, i) => ({ id: `choice-${i}`, type: "choice", title: o.label, option: o, current: !row.confirm && o.value === row.value }));
    }
    const all = isPluginPage(this.block) ? pluginPageRows(this) : this.block ? blockSettingRows(this) : this.rows();
    return [...filterRows(all.filter((r) => !r.pinned), this.query.trim(), this.section), ...all.filter((r) => r.pinned)];
  }

  go(cx, section) {
    this.asked = null;
    this.section = section;
    this.sel = -1;
    this.pick = null;
    this.block = null;
    this.clear();
    this.keys.clearState();
    this.field().focus();
    cx.notify();
  }

  clear() {
    this.query = "";
    this.input.set_value("");
    this.keys.query = "";
    this.keys.input.set_value("");
    this.reveal = true;
  }

  openBlock(cx, block) {
    this.block = { ...block, back: { query: this.query, sel: this.sel } };
    this.clear();
    this.sel = -1;
    this.input.focus();
    cx.notify();
  }

  back(cx) {
    if (this.pick) return this.closePick(cx);
    const { back } = this.block;
    this.block = null;
    this.restore(cx, back);
  }

  openPick(cx, row) {
    const text = row.text ?? "";
    const options = row.typed ? row.typed(text) : typeof row.options === "function" ? row.options() : row.options;
    this.pick = { row, options, back: this.pick?.back ?? { query: this.query, sel: this.sel } };
    this.clear();
    if (text) {
      this.query = text;
      this.input.set_value(text);
      this.input.set_selected_range({ start: text.length, end: text.length });
    }
    this.sel = Math.max(0, options.findIndex((o) => o.value === row.value));
    this.reveal = true;
    this.input.focus();
    cx.notify();
  }

  closePick(cx) {
    const { back } = this.pick;
    this.pick = null;
    this.restore(cx, back);
  }

  restore(cx, back) {
    this.query = back.query;
    this.input.set_value(back.query);
    this.sel = back.sel;
    this.reveal = true;
    this.input.focus();
    cx.notify();
  }

  // where the keyboard is along a row of previews
  at(row) {
    return Math.min(this.column, row.items.length - 1);
  }

  act(cx, row) {
    if (!row) return;
    if (row.type === "themes") return this.pickTheme(cx, row.items[this.at(row)]);
    if (row.enter) return row.enter(cx);
    if (row.type === "switch") row.set(cx, !row.value);
    else if (row.type === "seg") row.set(cx, turned(row.options.map((o) => o.value), row.value, 1, true));
    else if (row.type === "button") row.press(cx);
    else if (row.type === "pick") this.openPick(cx, row);
    else if (row.type === "choice") {
      const pick = this.pick;
      pick.row.set(cx, row.option.value);
      // a choice may lead to the next question
      if (this.pick === pick) this.closePick(cx);
    }
  }

  pickTheme(cx, item) {
    if (item.add) this.leave(cx, () => openOwnTheme({ back: true }));
    else wear({ pick: item.name });
  }

  nudge(cx, row, by) {
    if (row.type === "themes") {
      this.column = Math.max(0, Math.min(row.items.length - 1, this.at(row) + by));
      cx.notify();
    } else if (row.type === "switch") { if (row.value !== by > 0) row.set(cx, by > 0); }
    else if (row.type === "seg") {
      const next = turned(row.options.map((o) => o.value), row.value, by);
      if (!same(next, row.value)) row.set(cx, next);
    } else if (row.type === "step") {
      const next = stepped(row.values, row.value, by);
      if (next !== row.value) row.set(cx, next);
    } else if (row.type === "pick" && by > 0) this.openPick(cx, row);
  }

  enter(cx) {
    const row = this.shown()[Math.max(0, this.sel)];
    if (!row?.pinned) this.act(cx, row);
  }

  // the arrows leave the search box for the rows, where left, right and space change them
  select(cx, at, count) {
    this.asked = null;
    // from a pinned row, down goes on to the first row and so through the page
    this.sel = this.block?.sheet && !this.pick ? (at + count) % count : Math.max(-1, Math.min(count - 1, at));
    if (this.sel < 0) this.input.focus();
    else this.handle.focus();
    this.reveal = true;
    cx.notify();
  }

  key(e, cx) {
    if (this.keyboard()) {
      if (this.keys.key(e, cx)) return cx.stop_propagation();
      if (e.key !== "pageup" && e.key !== "pagedown") return;
    }
    const rows = this.shown();
    const k = e.key;
    const mods = e.modifiers ?? {};
    if (mods.control || mods.alt || mods.platform) return;
    if (k === "escape") {
      if (this.pick) this.closePick(cx);
      else if (this.query) { this.clear(); this.sel = -1; this.input.focus(); cx.notify(); }
      else if (this.block) this.back(cx);
      else this.dismiss();
    } else if (k === "down") this.select(cx, this.sel + 1, rows.length);
    else if (k === "up") this.select(cx, this.sel - 1, rows.length);
    else if (k === "tab") {
      const to = this.sel + (mods.shift ? -1 : 1);
      this.select(cx, this.block?.sheet && !this.pick ? to : wrapped(to, rows.length), rows.length);
    }
    else if ((k === "pageup" || k === "pagedown") && !this.pick) {
      this.go(cx, turned(this.sections().map(([id]) => id), this.section, k === "pageup" ? -1 : 1, true));
    } else if (this.sel >= 0 && this.handle.is_focused() && (k === "left" || k === "right")) {
      if (rows[this.sel]) this.nudge(cx, rows[this.sel], k === "right" ? 1 : -1);
    } else if (this.sel >= 0 && this.handle.is_focused() && (k === "enter" || k === "space")) {
      if (!rows[this.sel]?.pinned || this.fresh(e)) this.act(cx, rows[this.sel]);
    } else if (this.handle.is_focused() && (e.key_char || k === "backspace")) {
      const next = k === "backspace" ? this.query.slice(0, -1) : this.query + e.key_char;
      this.input.set_value(next);
      this.input.set_selected_range({ start: next.length, end: next.length });
      this.input.focus();
      this.query = next;
      this.sel = next ? 0 : -1;
      cx.notify();
    } else return;
    cx.stop_propagation();
  }

  // the press that opened the page can still be down, and x11 sends a held key as new presses:
  // one counts after a second with the page drawn and no other press
  fresh(e) {
    const { quiet = Infinity } = this.block;
    this.block.quiet = Date.now();
    return !e.is_held && Date.now() - quiet >= UNREAD_MS;
  }

  control(t, row) {
    const id = `set-${row.id}`;
    if (row.type === "switch") return switchControl({ id, on: row.value, label: row.title, onChange: (next, cx) => {
      row.set(cx, next);
      // the switch keeps the keyboard after a click, and typing should still search
      (this.sel < 0 ? this.input : this.handle).focus();
      cx.notify();
    } });
    if (row.type === "seg") {
      return h_flex().flex_none().flex_wrap().justify_end().gap(2).children(row.options.map((o, i) => {
        const on = same(o.value, row.value);
        return div().id(`${id}-${i}`).h(28).px(10).flex().items_center().rounded(7).text_size(13)
          .text_color(on ? t.foreground : t.muted).when(on, (e) => e.bg(t.selected).font_medium())
          .hover((s) => s.bg(on ? t.selected : t.hover).text_color(t.foreground))
          .on_click((_e, cx) => { if (!on) row.set(cx, o.value); })
          .child(o.label);
      }));
    }
    const small = (bid, text, press) => div().id(bid).h(28).min_w(28).px(10).flex().flex_none().items_center().justify_center().rounded(7)
      .text_size(13).text_color(t.foreground).border(1).border_color(t.border)
      .hover((s) => s.bg(t.hover)).active((s) => s.opacity(0.8)).on_click(press).child(text);
    if (row.type === "step") {
      return h_flex().flex_none().gap(4).items_center()
        .child(small(`${id}-less`, "-", (_e, cx) => this.nudge(cx, row, -1)))
        .child(div().w(54).flex().justify_center().text_size(13).text_color(t.foreground).child(row.label(row.value)))
        .child(small(`${id}-more`, "+", (_e, cx) => this.nudge(cx, row, 1)));
    }
    if (row.type === "button") return small(id, row.label, (_e, cx) => row.press(cx));
    if (row.type === "pick") {
      return div().id(id).h(28).max_w(220).px(10).flex().flex_none().items_center().rounded(7).text_size(13)
        .text_color(t.foreground).border(1).border_color(t.border).hover((s) => s.bg(t.hover))
        .on_click((_e, cx) => this.openPick(cx, row)).child(div().truncate().child(String(row.shown ?? "")));
    }
    if (row.type === "choice") return div().flex_none().text_size(12).text_color(t.muted).child(row.current ? "Current" : "");
    return div().flex_none().text_size(13).text_color(t.muted).child(row.shown ?? "");
  }

  // a small window in the theme's own colors, with its name under it
  preview(t, item, cursor) {
    return ringed(v_flex().id(`theme-${item.name}`), cursor, t).w(TILE).flex_none().p(4).gap(4).items_center().rounded(8)
      .when(cursor, (e) => e.bg(t.hover)).hover((s) => s.bg(t.hover))
      .on_click((_e, cx) => this.pickTheme(cx, item))
      .child(item.add ? addPicture(t) : themePicture(item.colors, item.current ? t.accent : t.border))
      .child(div().w_full().truncate().text_center().text_size(11)
        .text_color(item.current ? t.foreground : t.muted).when(item.current, (e) => e.font_medium()).child(item.label));
  }

  // previews that follow each other sit together, with one rule under the last line of them
  previews(t, row, i, ruled) {
    const chosen = this.sel === i;
    return v_flex().id(`row-${row.id}`).flex_none().w_full().px(20)
      .when(Boolean(row.title), (e) => e.child(div().px(4).pt(10).pb(4).text_size(14).text_color(t.foreground).child(row.title)))
      .child(h_flex().w_full().gap(4).children(row.items.map((item, n) => this.preview(t, item, chosen && n === this.at(row)))))
      .when(ruled, (e) => e.child(div().mx(4).mt(6).h(1).flex_none().bg(t.border)));
  }

  line(t, row, i, last) {
    const choice = row.type === "choice";
    const chosen = this.sel === i;
    // the rule is inside the row, so each setting is one child for scroll_to_item
    const small = row.aside && div().id(`aside-${row.id}`).h(28).px(10).flex().flex_none().items_center().rounded(7).text_size(13)
      .text_color(t.muted).hover((s) => s.bg(t.hover).text_color(t.foreground)).on_click((_e, cx) => row.aside.press(cx)).child(row.aside.label);
    return v_flex().id(`row-${row.id}`).flex_none().w_full().px(12)
      .when(Boolean(row.head), (e) => e.child(div().px(12).pt(i ? 18 : 6).pb(4).text_size(13).font_medium().text_color(t.muted).child(row.head)))
      .when(Boolean(row.about), (e) => e.child(div().px(12).pb(4).text_size(12).text_color(t.muted).child(row.about)))
      .child(ringed(h_flex().id(`hit-${row.id}`), chosen, t).w_full().min_h(choice ? 34 : 52).py(choice ? 4 : 10).px(12).gap(16).items_center().flex_wrap().rounded(8)
        .when(chosen, (e) => e.bg(t.hover))
        .when(choice, (e) => e.hover((s) => s.bg(t.hover)).on_click((_e, cx) => this.act(cx, row)))
        .child(v_flex().flex_1().min_w(150).gap(2)
          .child(div().text_size(14).text_color(t.foreground).child(row.title))
          .when(Boolean(row.note), (e) => e.child(div().text_size(12).text_color(row.bad ? (t.failed ?? t.blocked) : t.muted).child(row.note))))
        .child(row.aside ? h_flex().flex_none().gap(8).items_center().child(small).child(this.control(t, row)) : this.control(t, row)))
      .when(!last && !choice, (e) => e.child(div().mx(12).h(1).flex_none().bg(t.border)));
  }

  // zoom can change while the card keeps its size in the window
  fit() {
    if (!this.wide) return false;
    const now = fitted(this.wide, Number(settings()?.zoom) || 1, this.tall);
    const changed = Object.keys(now).some((k) => now[k] !== this[k]);
    Object.assign(this, now);
    return changed;
  }

  render(cx) {
    this.fit();
    if (this.cut) this.lost = true;
    this.cut = true;
    const t = onPopover(theme());
    // the keyboard list is long, so the other sections' rows are not built with it
    const rows = this.keyboard() ? [] : this.shown();
    if (!this.keyboard()) this.sel = Math.min(this.sel, rows.length - 1);
    const searching = Boolean(this.query.trim()) && !this.pick && !this.block;
    const heading = this.pick ? this.pick.row.title : this.block ? this.block.title : searching ? "Results" : SECTIONS.find(([id]) => id === this.section)[1];
    // a wash of the text color, so the tile reads on every theme, see-through ones too
    const tile = `${t.foreground.slice(0, 7)}12`;
    const nav = navItems(this.sections()).map(({ id, label, icon, gap, beta }) => {
      const on = id === this.section && !searching;
      return h_flex().id(`nav-${id}`).h(32).pl(4).pr(10).gap(10).flex_none().items_center().rounded(8).text_size(14)
        .when(gap && !this.narrow, (e) => e.mt(10))
        .text_color(on ? t.foreground : t.muted).when(on, (e) => e.bg(t.selected).font_medium())
        .hover((s) => s.bg(on ? t.selected : t.hover).text_color(t.foreground))
        .on_click((_e, cx) => this.go(cx, id))
        .child(div().size(24).flex_none().flex().items_center().justify_center().rounded(6).bg(tile)
          .child(svg(`mods/dactyl-settings/${icon}.svg`).size(14).text_color(on ? t.foreground : t.muted)))
        .when(this.icons && !on, (e) => e.pr(4).tooltip(label))
        .when(!this.icons || on, (e) => e.child(label))
        .when(beta && !this.icons, (e) => e.child(div().id(`nav-${id}-beta`).h(16).px(5).flex().flex_none().items_center().rounded(4).bg(tile)
          .text_size(10).font_medium().text_color(t.muted).child("Beta")));
    });
    if (this.reveal && rows.length && !this.keyboard()) {
      if (this.reveal === "top") this.scroller.scroll_to_item(0);
      else if (!rows[this.sel]?.pinned) this.scroller.scroll_to_item(Math.max(0, this.sel));
      this.reveal = false;
    }
    const search = h_flex().id("set-search").flex_none().h(48).mx(12).px(12).gap(10).items_center()
      .child(svg("mods/dactyl-settings/search.svg").size(16).flex_none().text_color(t.dim))
      .child(field(t, this.field(), 14))
      .child(div().id("set-close").flex_none().h(28).px(8).flex().items_center().rounded(7).text_size(12).text_color(t.muted)
        .hover((s) => s.bg(t.hover).text_color(t.foreground)).on_click(() => this.dismiss()).child("Esc"));
    const nested = Boolean(this.pick ?? this.block);
    const title = h_flex().id("set-title").flex_none().px(24).pt(16).pb(6).gap(12).items_center()
      .child(div().flex_1().text_size(20).font_semibold().text_color(t.foreground).child(heading))
      .when(nested, (e) => e.child(div().id("set-back").text_size(13).text_color(t.muted)
        .hover((s) => s.text_color(t.foreground)).on_click((_e, cx) => this.back(cx)).child("Back")));
    const said = this.pick ? this.pick.row.message : this.block?.about;
    const inList = rows.filter((r) => !r.pinned);
    if (inList.length < rows.length) this.block.quiet ??= Date.now();
    const foot = rows.slice(inList.length).map((r, i) => this.line(t, r, inList.length + i, true));
    const id = `set-list-${this.pick ? "pick" : this.block ? "block" : searching ? "search" : this.section}`;
    const list = this.keyboard() ? this.keys.render(t, cx) : scrollbar(id, this.elastic.attach(div().id(id).flex_1().min_h(0).w_full()
      .overflow_y_scroll())
      .children(inList.length ? this.elastic.rows(inList.map((r, i) => (r.type === "themes"
        ? this.previews(t, r, i, i < rows.length - 1 && !(rows[i + 1].type === "themes" && !rows[i + 1].title))
        : this.line(t, r, i, i === inList.length - 1))))
        : [div().px(24).py(12).text_size(13).text_color(t.muted).child(this.pick?.row.typed ? "" : "No matching settings")])
      .child(div().h(12).flex_none()), true);
    const body = v_flex().flex_1().min_w(0).min_h(0).h_full().child(search).child(div().flex_none().h(1).bg(t.border)).when(!this.short || nested || searching, (e) => e.child(title))
      .when(Boolean(said), (e) => e.child(div().flex_none().px(24).pb(8).text_size(13).text_color(t.muted).child(said))).child(list)
      .when(foot.length > 0, (e) => e.child(v_flex().id("set-foot").flex_none().w_full().py(8).border_t(1).border_color(t.border).children(foot)));
    const side = this.narrow
      ? h_flex().id("set-nav").flex_none().w_full().px(10).pt(10).pb(2).gap(2).flex_wrap().children(nav)
      : scrollbar("set-nav", v_flex().id("set-nav").size_full().overflow_y_scroll().child(v_flex().w_full().flex_none().p(10).gap(2).children(nav))).flex_none().w(172).h_full().border_r(1).border_color(t.border);
    // the mod covers the window and draws its own card, which shrinks to fit at any size or zoom
    const card = this.appear.on((this.narrow ? v_flex() : h_flex()).id("set-card")).w(760).h(580).max_w_full().max_h_full().bg(t.popover).rounded(12)
      .border(1).border_color(t.border).shadow_xl().overflow_hidden()
      .on_mouse_down_out(() => this.dismiss())
      .on_size_change((size, cx) => {
        this.wide = size.width;
        this.tall = size.height;
        if (this.fit()) cx.notify();
      })
      .child(side)
      .child(body);
    this.cut = false;
    return onTab(div().size_full(), (by, cx) => this.key(tabKey(by), cx)).child(this.keys.capture(div().id("dactyl-settings").size_full().flex().items_center().justify_center().p(16).track_focus(this.handle), cx)
      .on_key_down((e, cx) => this.key(e, cx))
      .child(card));
  }
}
