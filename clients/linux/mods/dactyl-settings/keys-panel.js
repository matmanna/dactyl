// the Keyboard section: every action with its keys, changed in place
import { div } from "gpui-kit";
import { v_flex, h_flex, ScrollHandle } from "gpui-base";
import { keys, shared, appHome, readTextFile, writeTextFile, notify, checking } from "herdr";
import { newField } from "./dactyl-field.js";
import { scrollbar } from "./dactyl-scrollbar.js";
import { editJson } from "./dactyl-save.js";
import { Elastic } from "./dactyl-scroll.js";
import { listed, loadList } from "./dactyl-rexkeys.js";
import * as model from "./keys-model.js";
import { bindAgain, wrapped } from "./dactyl-tabs.js";
import { outlineButton, segment } from "./dactyl-button.js";
import { loadPreset } from "./dactyl-shortcut.js";
import * as preset from "./keys-presets.js";

const CONTEXT = "DactylRecord";
// the window closes a dialog on escape before the dialog hears of it
const ASKING = "DactylAsk";
// pressed keys the window would act on, which a recording has to get first
const ALWAYS = ["tab", "shift-tab", "enter", "escape", "space", "up", "down", "left", "right"];

const keysFile = () => `${appHome()}/keys.json`;
const defaultsFile = () => `${appHome()}/dactyl/keys-default.json`;
const sequencesFile = () => `${appHome()}/dactyl/sequences.json`;
const presetsFile = () => `${appHome()}/dactyl/key-presets.json`;
const baseFile = () => `${appHome()}/dactyl/keys-base.json`;
const stateFile = () => `${appHome()}/dactyl/keys-preset.json`;
const backupFile = () => `${appHome()}/dactyl/keys-before-presets.json`;

// read again first, since writeTextFile refuses a stale snapshot
async function put(path, data) {
  await writeTextFile(path, JSON.stringify(data, null, 2) + "\n", await readTextFile(path));
}

export class KeysPanel {
  constructor(screen, cx) {
    this.screen = screen;
    this.file = null;
    this.defaults = null;
    this.error = null;
    this.presets = null;
    this.base = null;
    this.state = null;
    this.query = "";
    this.clearState();
    this.scroller = ScrollHandle.new();
    this.elastic = new Elastic(this.scroller);
    this.input = newField(cx, { placeholder: "Search shortcuts" });
    this.input.on("change", (_e, cx) => {
      this.query = this.input.value();
      this.clearState();
      this.reveal = true;
      this.bindEscape(cx);
      cx.notify();
    });
    this.input.on("submit", (_e, cx) => this.select(cx, 1));
    if (checking()) return;
    cx.spawn(async (cx) => { await this.load(); cx.notify(); });
  }

  clearState() {
    this.sel = -1;
    this.cell = 0;
    this.record = null;
    this.clash = null;
    this.confirm = false;
    this.choosing = null;
    this.unmapped = false;
    this.hover = null;
    this.chords = [];
  }

  // the window forgets these whenever it reads keys.json again, so they are bound each time they are wanted
  bindEscape(cx) {
    cx.bind_keys([{ keystroke: "escape", action: "dactyl-back", context: ASKING }]);
  }

  async load() {
    const read = async (path) => JSON.parse((await readTextFile(path)) ?? "null");
    try {
      this.file = (await read(keysFile())) ?? {};
      this.error = null;
    } catch {
      this.file = null;
      this.error = "keys.json has errors. Open the file to fix it.";
    }
    await loadList();
    try { this.defaults = await read(defaultsFile()); } catch { this.defaults = null; }
    try { [this.presets, this.base] = [await read(presetsFile()), await read(baseFile())]; } catch { this.presets = this.base = null; }
    try {
      this.state = preset.parseState(await readTextFile(stateFile()));
    } catch {
      this.state = null;
    }
  }

  platform() {
    return preset.platformOf(globalThis.window?.platform);
  }

  choose(cx, to) {
    this.choosing = null;
    this.screen.writing = this.screen.writing
      .then(() => this.switchPreset(to))
      .catch((e) => notify({ title: "Preset not changed", body: String(e?.message ?? e), level: "error" }))
      .then(() => this.load());
    this.settle(cx);
  }

  async switchPreset(to) {
    const platform = this.platform();
    const raw = await readTextFile(keysFile());
    const recorded = await readTextFile(stateFile());
    let state;
    try {
      state = preset.parseState(recorded);
    } catch {
      throw new Error("keys-preset.json has errors, so nothing was changed");
    }
    if (state.preset !== "dactyl" && !this.presets[state.preset]) throw new Error(`keys-preset.json names a preset this version does not have, so nothing was changed`);
    if (raw !== null) {
      try { preset.checked(JSON.parse(raw)); } catch (e) { throw e instanceof SyntaxError ? new Error("keys.json has errors, so nothing was changed") : e; }
      if ((await readTextFile(backupFile())) === null) await writeTextFile(backupFile(), raw, null);
    }
    let shipped = null;
    try { shipped = JSON.parse((await readTextFile(`${appHome()}/dactyl/keys-shipped.json`)) ?? "null"); } catch {}
    let made;
    await editJson(keysFile(), (file) => {
      made = preset.switchTo({ file, state, base: this.base, presets: this.presets, platform, to, shipped });
      return made.keys;
    });
    await put(defaultsFile(), made.defaults);
    await put(`${appHome()}/dactyl/keys-shipped.json`, made.shipped);
    await put(stateFile(), made.state);
    await loadPreset();
    if (made.blocked) {
      notify({ title: this.presets[to].title, body: `${made.blocked} of its shortcuts stay as you set them`, level: "info" });
    }
  }

  // the window takes a moment to read keys.json again, and then forgets what was bound here
  settle(cx) {
    cx.spawn(async (cx) => {
      await this.screen.writing;
      cx.notify();
      await cx.sleep(600);
      bindAgain(cx);
      this.bindEscape(cx);
      cx.notify();
    });
  }

  // reset all also forgets the changes kept for other presets
  resetEverything(cx) {
    this.save(cx, (data) => model.resetAll(data, this.defaults, this.layout()));
    if (!this.state) return;
    this.screen.writing = this.screen.writing
      .then(() => put(stateFile(), { ...this.state, own: { set: {}, removed: {} } }))
      .catch((e) => notify({ title: "Not saved", body: String(e?.message ?? e), level: "error" }));
  }

  save(cx, change) {
    this.screen.writing = this.screen.writing
      .then(() => editJson(keysFile(), (data) => change(data ?? {})))
      .catch((e) => notify({ title: "Not saved", body: String(e?.message ?? e), level: "error" }))
      .then(() => this.load());
    this.settle(cx);
  }

  layout() {
    return shared("layout");
  }

  rows() {
    if (!this.file) return [];
    const layout = this.layout();
    const { file, defaults } = this.built ?? {};
    const plugins = listed().bindings;
    const asked = JSON.stringify(plugins);
    if (file !== this.file || defaults !== this.defaults || this.built.layout !== layout || this.built.asked !== asked) {
      this.built = { file: this.file, defaults: this.defaults, layout, asked, rows: model.rows(this.file, this.defaults, layout, plugins) };
    }
    return this.built.rows;
  }

  // what the arrows move through: the buttons above the list, each action, the sequences line
  items() {
    const all = this.rows();
    const tools = { kind: "tools", id: "tools", changed: all.filter((r) => r.changed).length };
    const list = model.filterRows(all, this.query.trim()).map((row) => ({ kind: "action", id: row.id, row }));
    const words = this.query.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const hay = `key preset shortcut ${Object.values(this.presets ?? {}).map((p) => p.title).join(" ")}`.toLowerCase();
    const picker = this.state && this.base && this.presets && this.file && words.every((w) => hay.includes(w)) ? [{ kind: "preset", id: "preset" }] : [];
    return [...picker, tools, ...list, { kind: "sequences", id: "sequences" }];
  }

  cells(item) {
    if (item.kind === "preset") {
      if (this.choosing) return [{ type: "keep" }, { type: "use" }];
      const choices = preset.offered(this.presets, this.platform()).map((id) => ({ type: "preset", id }));
      return [...choices, ...(preset.unmappedOf(this.presets, this.state.preset, this.platform()).length ? [{ type: "unmapped" }] : [])];
    }
    if (item.kind === "sequences") return [{ type: "sequences" }];
    if (item.kind === "tools") {
      if (this.confirm) return [{ type: "keep" }, { type: "reset-all-now" }];
      return [...(item.changed ? [{ type: "reset-all" }] : []), { type: "file" }];
    }
    const { row } = item;
    if (this.clash?.id === row.id) return [{ type: "keep" }, { type: "move" }];
    if (model.clashes(row).length) return [...row.keys.map((chord) => ({ type: "key", chord })), { type: "grant" }, { type: "add" }];
    return [...row.keys.map((chord) => ({ type: "key", chord })), { type: "add" }, ...(row.changed ? [{ type: "reset" }] : [])];
  }

  act(cx, item, cell) {
    const row = item.row;
    this.screen.handle.focus();
    if (cell.type === "key") this.listen(cx, row, cell.chord);
    else if (cell.type === "add") this.listen(cx, row, null);
    else if (cell.type === "reset") this.reset(cx, row);
    else if (cell.type === "grant") this.save(cx, (data) => model.grant(data, this.layout(), row));
    else if (cell.type === "move") this.move(cx);
    else if (cell.type === "keep") { this.clash = null; this.confirm = false; this.choosing = null; this.cell = 0; }
    else if (cell.type === "unmapped") this.unmapped = !this.unmapped;
    else if (cell.type === "use") {
      this.cell = preset.offered(this.presets, this.platform()).indexOf(this.choosing);
      this.choose(cx, this.choosing);
    }
    else if (cell.type === "preset") {
      if (cell.id === this.state.preset) return;
      if (preset.warningOf(this.presets, cell.id, this.platform())) {
        this.choosing = cell.id;
        this.cell = 1;
        this.bindEscape(cx);
      } else this.choose(cx, cell.id);
    }
    else if (cell.type === "reset-all") {
      this.confirm = true;
      this.cell = 1;
      this.bindEscape(cx);
    }
    else if (cell.type === "reset-all-now") {
      this.confirm = false;
      this.resetEverything(cx);
    } else if (cell.type === "file") this.screen.edit(cx, "keys", keysFile());
    else if (cell.type === "sequences") this.screen.edit(cx, "key sequences", sequencesFile());
    cx.notify();
  }

  // bound keys never reach the window's mods, so while listening each is bound here too, where it wins
  listen(cx, row, replace) {
    this.clash = null;
    this.record = { id: row.id, replace, refused: null };
    const wanted = new Set(ALWAYS);
    for (const file of [this.file, this.defaults]) {
      for (const binds of Object.values(file ?? {})) for (const key of Object.keys(binds ?? {})) wanted.add(key.split(" ")[0]);
    }
    for (const b of keys()) wanted.add(b.keys.split(" ")[0]);
    for (const chord of [...wanted]) wanted.add(model.spell(chord));
    const bind = (chord) => ({ keystroke: chord, action: `dactyl-key:${chord}`, context: CONTEXT });
    this.chords = [...wanted];
    try {
      cx.bind_keys(this.chords.map(bind));
    } catch {
      // one spelling the window cannot read refuses the whole list
      this.chords = this.chords.filter((chord) => {
        try { cx.bind_keys([bind(chord)]); return true; } catch { return false; }
      });
    }
    cx.notify();
  }

  // the screen's outer element: listening takes every key, a question or a search takes escape
  capture(element, cx) {
    if (this.record) {
      let out = element.key_context(CONTEXT);
      for (const chord of this.chords) {
        out = out.on_action(`dactyl-key:${chord}`, (_e, cx) => { cx.stop_propagation(); this.press(cx, chord); });
      }
      return out;
    }
    if (!this.screen.keyboard() || !(this.clash || this.confirm || this.choosing || this.query)) return element;
    return element.key_context(ASKING).on_action("dactyl-back", (_e, cx) => { cx.stop_propagation(); this.back(cx); });
  }

  escape(cx) {
    if (this.record) { this.record = null; cx.notify(); }
    else if (this.clash || this.confirm || this.choosing || this.query) this.back(cx);
    else this.screen.dismiss();
  }

  // escape, one step at a time
  back(cx) {
    if (this.clash || this.confirm || this.choosing) {
      this.choosing = null;
      this.clash = null;
      this.confirm = false;
      this.cell = 0;
    } else {
      this.input.set_value("");
      this.query = "";
      this.select(cx, -1);
    }
    cx.notify();
  }

  press(cx, chord) {
    const rec = this.record;
    if (!rec) return;
    if (model.norm(chord) === "escape") {
      this.record = null;
      return cx.notify();
    }
    const layout = this.layout();
    const already = model.bound(this.file, layout, chord) || model.bound(this.defaults, layout, chord);
    const why = already && model.norm(chord) !== "ctrl-alt-shift-escape" ? null : model.refusal(chord);
    if (why) {
      rec.refused = `${model.chordText(chord)}: ${why}`;
      this.reveal = true;
      return cx.notify();
    }
    this.record = null;
    const row = this.rows().find((r) => r.id === rec.id);
    if (!row || (row.keys.includes(model.norm(chord)) && model.norm(chord) !== model.norm(rec.replace ?? ""))) return cx.notify();
    const title = model.owner(this.file, layout, chord, row.id);
    if (title) {
      this.clash = { id: row.id, chord, replace: rec.replace, title };
      this.cell = 1;
      this.reveal = true;
      this.bindEscape(cx);
    } else this.save(cx, (data) => model.assign(data, this.defaults, this.layout(), row, chord, rec.replace));
    cx.notify();
  }

  move(cx) {
    const clash = this.clash;
    this.clash = null;
    this.cell = 0;
    const row = this.rows().find((r) => r.id === clash?.id);
    if (!row) return;
    this.save(cx, (data) => (clash.reset
      ? model.reset(data, this.defaults, this.layout(), row)
      : model.assign(data, this.defaults, this.layout(), row, clash.chord, clash.replace)));
  }

  reset(cx, row) {
    const held = model.taken(this.file, this.layout(), row);
    this.record = null;
    if (held.length) {
      this.clash = { id: row.id, chord: held[0].chord, title: held.map((h) => h.title).join(", "), reset: true };
      this.cell = 1;
      this.bindEscape(cx);
    } else this.save(cx, (data) => model.reset(data, this.defaults, this.layout(), row));
  }

  remove(cx, row, chord) {
    this.record = null;
    this.clash = null;
    this.save(cx, (data) => model.remove(data, this.layout(), row.id, chord));
    cx.notify();
  }

  select(cx, at) {
    const count = this.items().length;
    this.sel = Math.max(-1, Math.min(count - 1, at));
    this.cell = 0;
    this.record = null;
    this.clash = null;
    this.confirm = false;
    this.choosing = null;
    if (this.sel < 0) this.input.focus();
    else this.screen.handle.focus();
    this.reveal = true;
    cx.notify();
  }

  // true when the key press was the list's
  key(e, cx) {
    const k = e.key;
    const mods = e.modifiers ?? {};
    if (this.record) {
      if (!e.is_held) this.press(cx, e.keystroke);
      return true;
    }
    if (mods.control || mods.alt || mods.platform) return false;
    const item = this.sel >= 0 && this.screen.handle.is_focused() ? this.items()[this.sel] : null;
    const cells = item ? this.cells(item) : [];
    const cell = cells[Math.min(this.cell, cells.length - 1)];
    if (k === "escape") {
      this.escape(cx);
    } else if (k === "down") this.select(cx, this.sel + 1);
    else if (k === "up") this.select(cx, this.sel - 1);
    else if (k === "tab") this.select(cx, wrapped(this.sel + (mods.shift ? -1 : 1), this.items().length));
    else if (item && (k === "left" || k === "right")) this.cell = Math.max(0, Math.min(cells.length - 1, this.cell + (k === "right" ? 1 : -1)));
    else if (item && (k === "enter" || k === "space")) this.act(cx, item, cell);
    else if (item && (k === "delete" || k === "backspace")) {
      if (cell?.type === "key") this.remove(cx, item.row, cell.chord);
    } else if (this.screen.handle.is_focused() && e.key_char) {
      const next = this.query + e.key_char;
      this.input.set_value(next);
      this.input.set_selected_range({ start: next.length, end: next.length });
      this.input.focus();
      this.query = next;
      this.sel = -1;
    } else return false;
    cx.notify();
    return true;
  }

  render(t, cx) {
    // keys.json can change under the screen, from the file or another window
    const seen = JSON.stringify(keys());
    if (this.seen !== seen && !checking()) {
      this.seen = seen;
      cx.spawn(async (cx) => {
        await this.load();
        this.bindEscape(cx);
        cx.notify();
      });
    }
    const items = this.items();
    this.sel = Math.min(this.sel, items.length - 1);
    const children = [];
    let at = 0;
    let group = null;
    for (const [i, item] of items.entries()) {
      if (item.kind === "action" && item.row.group !== group) {
        group = item.row.group;
        children.push(div().id(`kg-${group}`).flex_none().px(24).pt(14).pb(4).text_size(12).font_medium().text_color(t.dim).child(group));
      }
      if (this.sel === i) at = children.length;
      children.push(this.item(t, item, i));
      if (item.kind === "preset" && this.unmapped) children.push(...this.unmappedRows(t));
      const said = this.error ?? (this.state === null && this.presets ? "keys-preset.json has errors, so the preset cannot be changed." : null);
      if (item.kind === "tools" && (said || !items.some((x) => x.kind === "action"))) {
        children.push(div().id("kg-none").px(24).py(12).text_size(13).text_color(t.muted).child(said ?? "No matching shortcuts"));
      }
    }
    if (this.reveal) {
      this.reveal = false;
      this.scroller.scroll_to_item(Math.max(0, at));
    }
    return scrollbar("set-list-keys", this.elastic.attach(div().id("set-list-keys").flex_1().min_h(0).w_full().overflow_y_scroll())
      .children(this.elastic.rows([...children, div().h(12).flex_none()])), true);
  }

  unmappedRows(t) {
    return preset.unmappedOf(this.presets, this.state.preset, this.platform()).map(([keys, why], i) =>
      h_flex().id(`ku-${i}`).flex_none().mx(12).px(12).py(2).when(!i, (e) => e.pt(8)).gap(12).items_start().text_size(12).text_color(t.muted)
        .child(div().w(190).flex_none().text_color(t.foreground).child(keys))
        .child(div().flex_1().min_w(0).child(why)));
  }

  button(t, id, text, ring, press, strong = false) {
    return outlineButton(t, id, text, { ring, strong }).on_click((_e, cx) => { cx.stop_propagation(); press(cx); });
  }

  item(t, item, i) {
    const cells = this.cells(item);
    const selected = this.sel === i;
    const focused = (n) => selected && Math.min(this.cell, cells.length - 1) === n;
    const clicked = (n) => (cx) => { this.sel = i; this.cell = n; this.act(cx, item, cells[n]); };
    const button = (n, text, strong) => this.button(t, `kb-${i}-${n}`, text, focused(n), clicked(n), strong);
    const line = (name, note, right) => h_flex().id(`key-${item.id}`).mx(12).px(12).py(4).min_h(36).flex_none().gap(12).items_center().flex_wrap().rounded(8)
      .when(selected, (e) => e.bg(t.hover))
      .on_hover((on, cx) => { this.hover = on ? item.id : this.hover === item.id ? null : this.hover; cx.notify(); })
      .child(v_flex().flex_1().min_w(150).gap(2).child(name).when(Boolean(note), (e) => e.child(div().text_size(12).text_color(t.muted).child(note))))
      .child(right);
    const right = () => h_flex().flex_wrap().justify_end().items_center().gap(10);
    const name = (text) => div().text_size(13.5).text_color(t.foreground).child(text);

    if (item.kind === "preset") {
      const { title } = this.presets[this.choosing ?? this.state.preset] ?? {};
      if (this.choosing) {
        return line(name(`Use ${title}?`), preset.warningOf(this.presets, this.choosing, this.platform()),
          right().gap(6).child(button(0, "Cancel")).child(button(1, `Use ${title}`, true))).bg(t.selected);
      }
      const count = preset.unmappedOf(this.presets, this.state.preset, this.platform()).length;
      return line(name("Key preset"), null, right().gap(2).children(cells.map((c, n) => {
        if (c.type === "unmapped") return button(n, this.unmapped ? "Hide unmapped" : `${count} unmapped`).ml(8);
        return segment(t, `kb-${i}-${n}`, this.presets[c.id].title, c.id === this.state.preset, { ring: focused(n) })
          .on_click((_e, cx) => { cx.stop_propagation(); clicked(n)(cx); });
      })));
    }
    if (item.kind === "tools") {
      const note = this.confirm ? "Reset every shortcut to its default?"
        : item.changed ? `${item.changed} changed from the default` : "Choose a key to change it";
      return line(div().text_size(12.5).text_color(this.confirm ? t.foreground : t.muted).child(note), null,
        right().gap(6).children(cells.map((c, n) => button(n, { "reset-all": "Reset all", "reset-all-now": "Reset all", keep: "Cancel", file: "Open file" }[c.type], c.type === "reset-all-now"))));
    }
    if (item.kind === "sequences") {
      return line(name("Key sequences"), "Keys pressed one after another, and modes, are set in their own file", right().child(button(0, "Edit file")));
    }

    const { row } = item;
    const title = h_flex().gap(7).items_center().child(name(row.title))
      .when(row.changed, (e) => e.child(div().size(6).flex_none().rounded(3).bg(t.accent)));
    if (this.record?.id === row.id) {
      return line(title, this.record.refused, right().gap(8)
        .child(div().text_size(12.5).text_color(t.accent).child("Press a key, Esc cancels"))
        .child(this.button(t, `kb-${i}-stop`, "Cancel", false, (cx) => { this.record = null; cx.notify(); }))).bg(t.selected);
    }
    if (this.clash?.id === row.id) {
      return line(title, `${model.chordText(this.clash.chord)} is used by ${this.clash.title}`,
        right().gap(6).child(button(0, "Cancel")).child(button(1, "Move it here", true))).bg(t.selected);
    }
    const near = selected || this.hover === item.id;
    const cap = (text, own) => div().h(21).min_w(21).px(6).flex().flex_none().items_center().justify_center().rounded(5)
      .border(1).border_color(own ? t.accent : t.border).bg(t.background).text_size(11.5).text_color(t.foreground).child(text);
    const wants = model.clashes(row).map((c) => `${model.chordText(c.chord)} is used by ${c.title}`).join(". ") || null;
    return line(title, wants, right().children(cells.map((c, n) => {
      if (c.type === "reset") return button(n, "Reset");
      if (c.type === "grant") return button(n, "Use it here");
      if (c.type === "add") {
        return div().id(`kb-${i}-add`).h(21).min_w(21).px(5).flex().flex_none().items_center().justify_center().rounded(5)
          .text_size(12).text_color(t.muted).border(1).border_color(focused(n) ? t.accent : "#00000000").when(focused(n), (e) => e.bg(t.selected))
          .opacity(near || !row.keys.length ? 1 : 0)
          .when(!row.keys.length, (e) => e.mr(44))
          .hover((s) => s.bg(t.selected).text_color(t.foreground))
          .tooltip("Add a key")
          .on_click((_e, cx) => clicked(n)(cx))
          .child(row.keys.length ? "+" : "Add key");
      }
      const own = Boolean(this.defaults) && !row.defaults.includes(c.chord);
      return h_flex().flex_none().items_center().gap(2)
        .child(h_flex().id(`kb-${i}-${n}`).gap(3).p(2).rounded(7).items_center()
          .border(1).border_color(focused(n) ? t.accent : "#00000000").when(focused(n), (e) => e.bg(t.selected))
          .hover((s) => s.bg(t.selected))
          .on_click((_e, cx) => clicked(n)(cx))
          .children(model.caps(c.chord).flatMap((stroke, at) => [
            ...(at ? [div().px(2).text_size(11).text_color(t.muted).child("then")] : []),
            ...stroke.map((w) => cap(w, own)),
          ])))
        .child(div().id(`kb-${i}-${n}-x`).size(16).flex().flex_none().items_center().justify_center().rounded(4)
          .text_size(11).text_color(t.dim).opacity(near ? 1 : 0)
          .hover((s) => s.bg(t.selected).text_color(t.foreground))
          .tooltip("Remove this key")
          .on_click((_e, cx) => { cx.stop_propagation(); this.remove(cx, row, c.chord); })
          .child("x"));
    })));
  }
}
