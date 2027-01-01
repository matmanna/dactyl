import { View, div } from "gpui-kit";
import { v_flex, h_flex, ScrollHandle, VirtualListScrollHandle } from "gpui-base";
import { props, theme, settings, panes, spaces, focused, run, notify, appHome, readTextFile, writeTextFile, nextCommand, checking } from "herdr";
import { dactyl, dactylWith, lastLine } from "./dactyl-command.js";
import { newField } from "./dactyl-field.js";
import { repeat } from "./dactyl-repeat.js";
import { scrollbar } from "./dactyl-scrollbar.js";
import { bindTabs, onTab } from "./dactyl-tabs.js";
import { draw } from "./parts.js";
import * as model from "./model.js";

const PICTURES = "dactyl/pictures";
const POLL = 500;
// a file that is being written is not wrong yet
const HALF = 350;
const SAVE = 250;
const SAID = 5000;
const PAD = 16;
const ARROWS = { up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] };
const TALL = 440;
const LOW = 210;
const UNREAD = "\0";

export default class DactylBlockFile extends View {
  init(_props, cx) {
    Object.assign(this, { file: props()?.file, block: null, problems: null, kept: {}, fields: new Map(), scrolls: new Map(), columns: new Map(), cursors: {}, filters: {}, stops: [], at: null, typing: null, size: null, said: null, text: undefined });
    if (checking() || typeof this.file !== "string") return;
    this.handle = cx.focus_handle();
    bindTabs(cx);
    cx.spawn(async (cx) => {
      for (;;) {
        if (await nextCommand() === "focus") this.handle.focus();
        cx.notify();
      }
    });
    repeat(cx, POLL, (cx) => this.look(cx));
  }

  // the header shows the title as the pane's name, unless the person gave it another one
  own(mine) {
    const all = panes().filter((p) => mine.includes(p.pane));
    this.pane = (all.find((p) => p.focused) ?? all[0])?.pane ?? this.pane;
    const pane = all.find((p) => p.pane === this.pane);
    const title = this.block?.title;
    if (pane && title && pane.name !== title && (!pane.name || pane.name === this.title)) run("pane.rename", { pane: pane.pane, name: title });
    if (title) this.title = title;
    return Boolean(pane?.focused);
  }

  // the window does not see that a press in a mod is a press in its pane
  front(cx, field) {
    const to = () => (field ?? this.handle).focus();
    const pane = panes().find((p) => p.pane === this.pane);
    if (pane && !pane.focused) {
      run("pane.focus", { pane: pane.pane });
      // that takes the keyboard too, a moment later
      cx.timer.after(40, to);
    }
    to();
  }

  async look(cx) {
    const text = await readTextFile(this.file).catch(() => UNREAD);
    if (text === this.text) return;
    this.text = text;
    let said;
    try {
      const r = await dactyl(["block", "check", this.file, "--json", "--panes", "--pictures", `${appHome()}/${PICTURES}`], { timeout: 20000 });
      if (r.code !== 0) throw new Error(lastLine(r));
      said = JSON.parse(r.stdout);
    } catch (e) {
      said = { block: null, problems: [String(e?.message ?? e)] };
    }
    if (said.problems.length && !this.problems) {
      await cx.sleep(HALF);
      if ((await readTextFile(this.file).catch(() => UNREAD)) !== text) { this.text = undefined; return; }
    }
    this.problems = said.problems.length ? said.problems : null;
    if (said.block) {
      const first = !this.block;
      if (first) await this.recall(said.answers);
      this.block = said.block;
      this.fit(cx);
      const focused = this.own(said.panes ?? []);
      // only what is drawn can have the keyboard
      if (first && focused) cx.timer.after(30, () => { if (!this.typing) this.handle.focus(); });
    }
    cx.notify();
  }

  async recall(path) {
    this.answers = path;
    this.written = await readTextFile(path).catch(() => null);
    try { this.kept = JSON.parse(this.written)?.kept ?? {}; } catch { this.kept = {}; }
  }

  fit(cx) {
    for (const id of ["bf-top", "bf-end"]) this.scroll(id);
    const want = new Map();
    for (const p of model.partsOf(this.block)) {
      if (p.part === "grid" || p.part === "list") this.scroll(p.id, p.part === "grid");
      if (p.part === "field") want.set(p.id, { placeholder: p.hint ?? "", value: model.fieldText(p, this.kept) });
      if (p.part === "list" && p.add) want.set(`${p.id}+`, { placeholder: p.add });
    }
    for (const [id, state] of this.fields) if (!want.has(id)) { state.release(); this.fields.delete(id); }
    for (const [id, options] of want) {
      if (this.fields.has(id)) continue;
      const state = newField(cx, options);
      const own = !id.endsWith("+");
      state.on("focus", (_e, cx) => { this.typing = id; this.at = id; cx.notify(); });
      state.on("blur", (_e, cx) => { if (this.typing === id) this.typing = null; cx.notify(); });
      state.on("change", (_e, cx) => { if (own) this.keep({ ...this.kept, [id]: state.value() }, cx); });
      state.on("submit", (_e, cx) => {
        if (own) return;
        const list = model.named(this.block, id.slice(0, -1));
        this.keep(model.add(list, this.kept, state.value()), cx);
        state.set_value("");
        this.scroll(list.id).scroll_to_item(model.listItems(list, this.kept).length - 1);
      });
      this.fields.set(id, state);
    }
  }

  keep(kept, cx) {
    this.kept = kept;
    cx.notify();
    const turn = this.turn = (this.turn ?? 0) + 1;
    cx.timer.after(SAVE, (cx) => { if (turn === this.turn) cx.spawn(() => this.save()); });
  }

  async save() {
    const put = async () => {
      const text = `${JSON.stringify({ file: this.file, answers: model.answers(this.block, this.kept), kept: this.kept }, null, 2)}\n`;
      await writeTextFile(this.answers, text, this.written);
      this.written = text;
    };
    try {
      await put();
    } catch {
      // another pane of the same file wrote it
      this.written = await readTextFile(this.answers).catch(() => null);
      await put().catch((e) => notify({ title: "Your answers were not saved", body: String(e?.message ?? e), level: "error" }));
    }
  }

  // what parts.js asks of the view
  art(picture) { return `${PICTURES}/${picture.src}`; }

  ring(p) { return this.at !== null && this.at === (p.id ?? this.nth(p)) && !this.typing && this.keyed && this.handle.is_focused(); }

  nth(p) { return `#${this.order.indexOf(p)}`; }

  stop(p, el, go) {
    this.stops.push({ id: p.id ?? this.nth(p), go, turn: p.turn, area: this.area });
    return el;
  }

  scroll(id, virtual = false) {
    const key = virtual ? `${id}/v` : id;
    if (!this.scrolls.has(key)) this.scrolls.set(key, (virtual ? VirtualListScrollHandle : ScrollHandle).new());
    return this.scrolls.get(key);
  }

  filter(p) { return p.filter ? this.filters[p.id] ?? "" : ""; }

  setFilter(p, to, cx) {
    this.filters[p.id] = to;
    cx.notify();
  }

  shownIn(p) { return model.gridItems(p, this.kept, this.filter(p)); }

  cursor(p, items) {
    const c = this.cursors[p.id] ?? { id: null, index: 0 };
    const at = items.findIndex((i) => i.id === c.id);
    return at >= 0 ? at : Math.min(c.index, items.length - 1);
  }

  chosen(p) {
    const items = p.part === "grid" ? this.shownIn(p) : model.listItems(p, this.kept);
    return items[this.cursor(p, items)] ?? null;
  }

  move(p, index, cx) {
    const items = p.part === "grid" ? this.shownIn(p) : model.listItems(p, this.kept);
    const to = Math.max(0, Math.min(index, items.length - 1));
    this.cursors[p.id] = { id: items[to]?.id ?? null, index: to };
    if (p.part === "grid") this.scroll(p.id, true).scroll_to_item(Math.floor(to / (this.columns.get(p.id) ?? 1)), "center");
    else this.scroll(p.id).scroll_to_item(to);
    cx.notify();
  }

  take(id, cx) {
    this.at = id;
    this.keyed = false;
    this.front(cx);
    cx.notify();
  }

  type(id, cx) {
    this.at = id;
    this.front(cx, this.fields.get(id));
    cx.notify();
  }

  step(by, cx) {
    const all = this.stops;
    if (!all.length) return;
    const from = all.findIndex((s) => s.id === this.at);
    const next = all[from < 0 ? (by > 0 ? 0 : all.length - 1) : (from + by + all.length) % all.length];
    this.keyed = true;
    if (next.area?.area) this.scroll(next.area.area).scroll_to_item(next.area.index);
    if (this.fields.has(next.id)) return this.type(next.id, cx);
    this.at = next.id;
    this.handle.focus();
    cx.notify();
  }

  key(e, cx) {
    const m = e.modifiers ?? {};
    if (!this.handle.is_focused()) {
      if (e.key !== "escape" || !this.typing) return;
      cx.stop_propagation();
      this.keyed = true;
      return this.handle.focus();
    }
    if (m.control || m.alt || m.platform || m.function || m.ctrl || m.cmd) return;
    const own = model.partsOf(this.block).find((p) => p.part === "button" && p.key === e.key && !m.shift);
    if (own) {
      cx.stop_propagation();
      if (!e.is_held) this.press(own, cx);
      return;
    }
    const at = this.stops.find((s) => s.id === this.at);
    const lists = model.partsOf(this.block).filter((p) => p.part === "grid" || p.part === "list");
    const part = lists.find((p) => p.id === this.at) ?? (at ? null : lists[0]);
    const way = ARROWS[e.key];
    if (way) {
      cx.stop_propagation();
      this.keyed = true;
      if (at?.turn) return way[0] ? at.turn(cx, way[0]) : this.step(way[1], cx);
      if (!part) return this.step(way[0] + way[1], cx);
      this.at = part.id;
      const items = part.part === "grid" ? this.shownIn(part) : model.listItems(part, this.kept);
      const columns = part.part === "grid" ? this.columns.get(part.id) ?? 1 : 1;
      const to = this.cursor(part, items) + way[1] * columns + (columns > 1 ? way[0] : 0);
      if (to >= 0 && to < items.length) this.move(part, to, cx);
      return;
    }
    if (e.key === "enter" || e.key === "space") {
      cx.stop_propagation();
      this.keyed = true;
      (at ?? this.stops.find((s) => s.id === part?.id))?.go(cx);
    }
  }

  press(p, cx) {
    if (p.send) return cx.spawn((cx) => this.send(p, cx));
    const grid = model.named(this.block, p.mark.in);
    const item = this.chosen(grid);
    if (!item) return;
    const before = this.shownIn(grid);
    const index = before.indexOf(item);
    const was = model.stateOf(grid, this.kept, item);
    this.keep(model.mark(grid, this.kept, item, p.mark.as), cx);
    // on to the next one that waits, unless the mark was taken back
    const after = this.shownIn(grid);
    const from = after.indexOf(item);
    const next = was === p.mark.as ? -1 : after.findIndex((i, n) => n > (from < 0 ? index - 1 : from) && model.stateOf(grid, this.kept, i) === null);
    this.move(grid, next >= 0 ? next : from >= 0 ? from : index, cx);
  }

  tell(text, cx) {
    const said = this.said = { text };
    cx.notify();
    cx.timer.after(SAID, (cx) => { if (this.said === said) { this.said = null; cx.notify(); } });
  }

  async send(p, cx) {
    if (this.sending) return;
    const text = model.textToSend(this.block, this.kept, p.send.text);
    if (text === null) return this.tell("There is nothing to send yet", cx);
    const agent = model.agentFor(panes(), spaces(), panes().find((x) => x.pane === this.pane)?.tab ?? focused()?.tab, p.send.to);
    if (!agent) return this.tell(p.send.to ? `No ${p.send.to} runs in this session` : "No agent runs in this session", cx);
    this.sending = true;
    try {
      const r = await dactylWith(text, ["send-to-agent", "-b", `block:${agent.terminal}`, "--agents-only"], { timeout: 20000 });
      if (r.code !== 0) throw new Error(lastLine(r));
    } catch (e) {
      notify({ title: "Not sent", body: String(e?.message ?? e), level: "error" });
    }
    this.sending = false;
    cx.notify();
  }

  wrong(t, text, more = []) {
    return v_flex().size_full().bg(t.background).p(PAD).gap(6).text_size(13).text_color(t.foreground)
      .child(div().font_semibold().child(text)).children(more.slice(0, 12).map((line) => div().text_color(t.muted).child(line)))
      .when(more.length > 12, (e) => e.child(div().text_color(t.muted).child(`and ${more.length - 12} more`)));
  }

  hints(t) {
    const grid = model.partsOf(this.block).some((p) => p.part === "grid");
    const ticks = model.partsOf(this.block).some((p) => p.part === "list" && p.ticks);
    const rows = this.said ? [] : [["Arrows", grid || ticks ? "move" : ""], ["Space", ticks ? "ticks" : ""], ["Tab", this.stops.length > 1 ? "next" : ""]].filter(([, does]) => does);
    if (!rows.length && !this.said) return null;
    return h_flex().flex_none().h(26).px(PAD).gap(14).items_center().overflow_hidden().border_t(1).border_color(t.border).text_size(11.5).text_color(t.muted)
      .when(Boolean(this.said), (e) => e.child(div().truncate().text_color(t.foreground).child(this.said?.text ?? "")))
      .children(rows.map(([key, does]) => h_flex().flex_none().gap(5).child(div().text_color(t.foreground).child(key)).child(does)));
  }

  body(t) {
    const { parts, foot = [] } = this.block;
    this.order = model.partsOf(this.block);
    this.stops = [];
    const last = parts.findLastIndex((p) => p.part === "grid" || p.part === "list");
    // the list takes the room that is left, and a pane without such room is one page that scrolls
    const short = last >= 0 && this.high < (last > 0 ? TALL : LOW);
    const own = this.high >= LOW ? foot : [];
    const some = (area, list) => list.map((p, index) => {
      this.area = { area, index };
      return draw(t, p, this);
    });
    const page = (id, list, share) => scrollbar(id, v_flex().id(id).w_full().min_h(0).overflow_y_scroll().track_scroll(this.scroll(id)).px(PAD).gap(12).when(share > 0, (e) => e.max_h(share)).when(!share, (e) => e.h_full())
      .children(some(id, list)), !share);
    const out = [];
    if (last < 0 || short) out.push(page("bf-top", own.length ? parts : [...parts, ...(foot.length ? [{ part: "row", parts: foot }] : [])], 0));
    else {
      if (last > 0) out.push(page("bf-top", parts.slice(0, last), Math.round(this.high * 0.55)).flex_none());
      this.area = null;
      out.push(v_flex().flex_1().min_h(0).px(PAD).child(draw(t, parts[last], this, true)));
      if (last < parts.length - 1) out.push(page("bf-end", parts.slice(last + 1), Math.round(this.high * 0.3)).flex_none());
    }
    return [v_flex().flex_1().min_h(0).overflow_hidden().gap(12).pt(12).pb(8).children(out),
      ...(own.length ? [h_flex().flex_none().flex_wrap().gap(6).px(PAD).py(8).items_center().border_t(1).border_color(t.border).children(some(null, own))] : [])];
  }

  render(cx) {
    const t = theme();
    if (typeof this.file !== "string") return this.wrong(t, "No block file was named");
    if (!this.block) return this.problems ? this.wrong(t, this.file.split("/").pop(), this.problems) : div().size_full().bg(t.background);
    this.zoom = Number(settings()?.zoom) || 1;
    this.high = (this.size?.height ?? 600) / this.zoom;
    this.inner = Math.max(80, (this.size?.width ?? 600) / this.zoom - PAD * 2);
    let body;
    try {
      body = this.body(t);
    } catch (e) {
      body = [this.wrong(t, "This block could not be drawn", [String(e?.message ?? e)])];
    }
    const hints = this.high >= 300 || this.said ? this.hints(t) : null;
    return onTab(v_flex().id("block-file"), (by, cx) => this.step(by, cx)).size_full().bg(t.background).track_focus(this.handle)
      .on_size_change((size, cx) => { this.size = size; cx.notify(); })
      .on_mouse_down("left", (_e, cx) => { this.keyed = false; this.front(cx); cx.notify(); })
      .on_key_down((e, cx) => this.key(e, cx))
      .when(Boolean(this.problems), (e) => e.child(v_flex().flex_none().px(PAD).py(7).gap(2).text_size(12).border_b(1).border_color(t.border).text_color(t.failed)
        .child(div().font_medium().child("The file has a mistake. This is what it said before.")).child(div().truncate().text_color(t.muted).child(this.problems?.[0] ?? ""))))
      .children(body).when(Boolean(hints), (e) => e.child(hints));
  }
}
