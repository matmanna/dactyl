import { View, div, image } from "gpui-kit";
import { v_flex, h_flex, ScrollHandle, VirtualListScrollHandle } from "gpui-base";
import { exec, props, theme, settings, panes, spaces, focused, run, notify, home, appHome, readTextFile, writeTextFile, nextCommand, checking } from "herdr";
import { dialogButton } from "./dactyl-button.js";
import { dactyl, dactylWith, lastLine } from "./dactyl-command.js";
import { newField } from "./dactyl-field.js";
import { behind, repeat } from "./dactyl-repeat.js";
import { scrollbar } from "./dactyl-scrollbar.js";
import { questions } from "./dactyl-system.js";
import { bindTabs, onTab } from "./dactyl-tabs.js";
import { draw, isLong } from "./parts.js";
import * as model from "./model.js";

const PICTURES = "dactyl/pictures";
const POLL = 500;
// a file that is being written is not wrong yet
const HALF = 350;
const SAVE = 250;
// until a check that could not run is tried again
const AGAIN = 5000;
const SAID = 5000;
const SAID_LONG = 30000;
// a picture that is missing or cut off may still be written
const WRITING = 12;
const GUARD = 300;
// how many pictures are drawn at a time: of those that take long, where a big one counts as two, and of the others
const AT_ONCE = [2, 40];
// one that could not be drawn never says so
const LATE = 60000;
// the note is taken away this long after the last picture came
const SETTLED = 2000;
// a window that draws says so this often. one that has not for GONE has ended
const BEAT = 1500;
const GONE = 6000;
const REDRAWS = 20;
// how long a pane that opened without the keyboard leaves it alone
const QUIET = 3000;
const PAD = 16;
const ARROWS = { up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] };
const TALL = 440;
const LOW = 210;
const UNREAD = "\0";
const RUN = `${Date.now()}-${Math.random()}`;

export default class DactylBlockFile extends View {
  init(_props, cx) {
    Object.assign(this, {
      file: props()?.file, quiet: Boolean(props()?.quiet), since: Date.now(), block: null, problems: null, text: undefined,
      answers: null, written: null, again: Infinity, looks: 0, saves: true, held: null, noted: 0, there: new Set(), asked: new Map(), coming: new Map(), drawing: false, redraws: 0, kept: model.keptFrom(null), ops: [], keys: new model.Keys(), handing: null, measured: { lines: new Map() },
      fields: new Map(), field: null, scrolls: new Map(), columns: new Map(), cursors: {}, filters: {}, stops: [], at: null, typing: null, size: null, said: null,
    });
    if (checking() || typeof this.file !== "string") return;
    this.handle = cx.focus_handle();
    bindTabs(cx);
    cx.spawn(async (cx) => {
      for (;;) {
        if (await nextCommand() === "focus") this.back();
        cx.notify();
      }
    });
    cx.spawn((cx) => this.guard(cx));
    repeat(cx, POLL, (cx) => this.look(cx));
  }

  close() {
    this.closed = true;
    this.save();
    this.note(false);
  }

  // a picture can take the window down while it is drawn, and the pane comes back at the next start. so a note says that
  // it is being drawn until it is there
  note(on) {
    if (on ? Date.now() - this.noted < BEAT : !this.noted) return this.noting;
    this.noted = on ? Date.now() : 0;
    const file = this.noteFile;
    const text = on ? `${RUN} ${Date.now()}` : "";
    this.noting = (this.noting ?? Promise.resolve()).then(async () => {
      const now = await readTextFile(file);
      if (on || now?.startsWith(RUN)) await writeTextFile(file, text, now);
    }).catch(() => {});
    return this.noting;
  }

  // false when another window that is gone left its note. one that is still drawing is waited for
  async mayDraw(cx, title) {
    for (;;) {
      const [run, at] = (await readTextFile(this.noteFile).catch(() => null))?.split(" ") ?? [];
      if (!run || run === RUN) return true;
      if (!(Date.now() - Number(at) < GONE)) return false;
      this.held = { title, waits: true };
      cx.notify();
      await cx.sleep(GUARD);
    }
  }

  // the window says nothing when a picture is there, but an image without a size of its own takes the picture's size then.
  // true when others are drawn now
  turns() {
    const now = Date.now();
    for (const [src, since] of this.coming) if (now - since > LATE) this.came(src);
    const before = this.coming.size;
    const room = [...AT_ONCE];
    for (const src of this.coming.keys()) {
      const slow = this.asked.get(src);
      room[slow ? 0 : 1] -= slow || 1;
    }
    for (const [src, slow] of this.asked) {
      if (this.there.has(src) || this.coming.has(src) || room[slow ? 0 : 1] < (slow || 1)) continue;
      room[slow ? 0 : 1] -= slow || 1;
      this.coming.set(src, now);
    }
    if (this.coming.size) this.note(true);
    else if (now - Math.max(this.noted, this.last ?? 0) > SETTLED) this.note(false);
    return this.coming.size > before;
  }

  came(src) {
    this.coming.delete(src);
    this.there.add(src);
    this.last = Date.now();
  }

  arrivals() {
    return div().absolute().top(0).left(0).size(1).overflow_hidden().children([...this.coming.keys()].map((src) => div().id(src).absolute().flex_none()
      .on_size_change((size, cx) => {
        if (!size.width || !size.height || !this.coming.has(src)) return;
        this.came(src);
        this.turns();
        cx.notify();
      }).child(image(`${PICTURES}/${src}`))));
  }

  // the header shows the title as the pane's name, unless the person gave it another one
  own(mine) {
    const all = panes().filter((p) => mine.includes(p.pane));
    this.pane = (all.find((p) => p.focused) ?? all[0])?.pane ?? this.pane;
    const pane = all.find((p) => p.pane === this.pane);
    const title = (this.held ?? this.block)?.title;
    if (pane && title && pane.name !== title && (!pane.name || pane.name === this.title)) run("pane.rename", { pane: pane.pane, name: title });
    if (title) this.title = title;
    return Boolean(pane?.focused);
  }

  // the keyboard goes to the field that was in use, or to the block
  back() { (this.fields.get(this.field) ?? this.handle).focus(); }

  // the window does not see that a press in a mod is a press in its pane
  front(cx) {
    const pane = panes().find((p) => p.pane === this.pane);
    if (pane && !pane.focused) {
      run("pane.focus", { pane: pane.pane });
      // that takes the keyboard too, a moment later
      cx.timer.after(40, () => this.back());
    }
    this.back();
  }

  // the pane has the focus and nothing in it has the keyboard
  lost() {
    if (!this.block || this.typing || this.handle.is_focused() || behind()) return false;
    if (this.quiet && Date.now() - this.since < QUIET) return false;
    return panes().some((p) => p.pane === this.pane && p.focused);
  }

  // a command that gives the pane the focus, or a popup that closes over it, leaves the keyboard elsewhere.
  // a field in a sidebar takes it too, and keeps it
  async guard(cx) {
    let due = true;
    let had = false;
    for (;;) {
      await cx.sleep(GUARD);
      if (this.closed) return;
      if (this.block && this.turns()) cx.notify();
      // the window ends a draw that takes too long, and leaves the pane empty. a busy computer has time later
      if (this.drawing && this.redraws < REDRAWS) {
        this.redraws++;
        await cx.sleep(GUARD * this.redraws);
        cx.notify();
      }
      try {
        const pane = panes().find((p) => p.pane === this.pane);
        if (pane && !pane.focused) {
          due = true;
          this.quiet = false;
        } else if (this.typing || this.handle.is_focused()) {
          due = false;
          had = true;
        } else if ((due || had) && this.lost()) {
          const over = !(await this.overlays())?.every((name) => name === "dactyl-toast");
          due = due || over;
          had = false;
          if (due && !over && this.lost()) this.back();
        }
      } catch {}
    }
  }

  async overlays() {
    const r = await exec(...questions(home(), appHome()).status, { timeout: 5000 });
    return r.code === 0 ? JSON.parse(r.stdout).overlays : null;
  }

  async look(cx) {
    if (this.closed) return;
    try {
      await this.read(cx);
    } catch (e) {
      this.problems = [String(e?.message ?? e)];
      cx.notify();
    }
  }

  async read(cx) {
    const text = await readTextFile(this.file).catch(() => UNREAD);
    if (text === this.text && !(Date.now() > this.again)) return this.sync(cx);
    if (text !== this.text) this.looks = 0;
    this.text = text;
    this.again = Infinity;
    let said;
    try {
      const r = await dactyl(["block", "check", this.file, "--json", "--panes", "--pictures", `${appHome()}/${PICTURES}`], { timeout: 20000 });
      if (r.code !== 0) throw new Error(lastLine(r));
      said = JSON.parse(r.stdout);
    } catch (e) {
      said = { block: null, problems: [String(e?.message ?? e)] };
      this.again = Date.now() + AGAIN;
    }
    if (said.problems.length && !this.problems) {
      await cx.sleep(HALF);
      if ((await readTextFile(this.file).catch(() => UNREAD)) !== text) { this.text = undefined; return; }
    }
    this.problems = said.problems.length ? said.problems : null;
    if (said.block) {
      const pictures = model.partsOf(said.block).flatMap((p) => [p, ...(p.part === "grid" ? p.items : [])]).filter((p) => p.picture);
      if (pictures.some((p) => p.picture.again) && this.looks++ < WRITING) this.again = Date.now() + AGAIN;
      const first = !this.block;
      this.answers = said.answers;
      if (first) this.load(await readTextFile(this.answers).catch(() => null));
      if (!said.saves && this.saves && model.asks(said.block)) this.tell("Your answers cannot be saved", cx, SAID_LONG);
      this.saves = said.saves !== false;
      const drawn = JSON.stringify(pictures.map((p) => p.picture.src ?? null));
      if (pictures.length && drawn !== this.drawn && !(await this.begin(said.block, first && !this.held, cx))) {
        this.own(said.panes ?? []);
        return cx.notify();
      }
      this.drawn = drawn;
      this.show(said, cx);
    }
    cx.notify();
  }

  show(said, cx) {
    const first = !this.block;
    const gone = first ? 0 : model.cleared(this.block, said.block, this.kept);
    if (gone) this.tell(gone === 1 ? "1 answer cleared, its words changed" : `${gone} answers cleared, their words changed`, cx, SAID_LONG);
    if (this.held) this.note(true);
    this.held = null;
    this.block = said.block;
    this.asked = new Map();
    this.measured = { lines: new Map() };
    const focused = this.own(said.panes ?? []);
    this.fit(cx);
    // only what is drawn can have the keyboard
    if (first && focused && !this.quiet) cx.timer.after(30, () => { if (!this.typing) this.back(); });
  }

  async begin(block, first, cx) {
    this.noteFile = this.answers.replace(/\.json$/, ".drawing");
    if (first && !(await this.mayDraw(cx, block.title))) {
      this.held = { title: block.title };
      this.again = Infinity;
      return false;
    }
    if (!first && this.held && !this.agreed) {
      this.held = { title: block.title };
      return false;
    }
    this.agreed = false;
    await this.note(true);
    return true;
  }

  agree(cx) {
    this.agreed = true;
    this.text = undefined;
    cx.spawn((cx) => this.look(cx));
  }

  load(text) {
    this.written = text;
    this.kept = this.ops.reduce((kept, op) => op(kept), model.keptFrom(text));
  }

  // another pane of the same file may have written answers
  async sync(cx) {
    if (!this.answers || this.saving) return;
    const text = await readTextFile(this.answers).catch(() => null);
    if (this.saving || text === this.written) return;
    this.load(text);
    this.fit(cx);
    cx.notify();
  }

  fit(cx) {
    for (const id of ["bf-top", "bf-end"]) this.scroll(id);
    const want = new Map();
    for (const p of model.partsOf(this.block)) {
      if (["grid", "list", "numbers"].includes(p.part)) for (const virtual of [true, false]) this.scroll(p.id ?? this.nth(p), virtual);
      if (p.part === "field") want.set(p.id, { placeholder: p.hint ?? "", value: model.fieldText(p, this.kept) });
      if (p.part === "list" && p.add) want.set(`${p.id}+`, { placeholder: p.add });
    }
    for (const [id, state] of this.fields) {
      const options = want.get(id);
      if (options && this.typing === id) {
        // what is being typed stays, and it is the answer
        const p = model.named(this.block, id);
        const text = state.value();
        if (p && text !== model.fieldText(p, this.kept)) this.change((kept) => model.setText(p, kept, text), cx, SAVE);
        continue;
      }
      if (options && options.placeholder === state.hint) {
        if (options.value !== undefined && options.value !== state.value()) state.set_value(options.value);
        continue;
      }
      state.release();
      this.fields.delete(id);
      if (this.typing === id) this.typing = null;
    }
    for (const [id, options] of want) if (!this.fields.has(id)) this.fields.set(id, this.make(id, options, cx));
  }

  make(id, options, cx) {
    const state = newField(cx, options);
    state.hint = options.placeholder;
    const own = !id.endsWith("+");
    const part = () => model.named(this.block, own ? id : id.slice(0, -1));
    state.on("focus", (_e, cx) => { this.typing = this.field = this.at = id; cx.notify(); });
    state.on("blur", (_e, cx) => { if (this.typing === id) this.typing = null; cx.timer.after(0, (cx) => { if (this.block) this.fit(cx); }); cx.notify(); });
    state.on("change", (_e, cx) => {
      const p = part();
      const text = state.value().slice(0, model.FIELD);
      if (own && text !== state.value()) {
        state.set_value(text);
        this.tell("No more text fits here", cx);
      }
      if (own && p?.part === "field" && text !== model.fieldText(p, this.kept)) this.change((kept) => model.setText(p, kept, text), cx, SAVE);
    });
    state.on("submit", (_e, cx) => {
      const p = part();
      if (own || p?.part !== "list") return;
      const text = state.value();
      this.change((kept) => model.add(p, kept, text), cx);
      state.set_value("");
      this.reveal(p, model.listItems(p, this.kept).length - 1);
    });
    return state;
  }

  // op: kept => kept. it sets a value, so it can be done again on answers that another pane wrote
  change(op, cx, later = 0) {
    this.ops.push(op);
    this.kept = op(this.kept);
    cx.notify();
    const turn = this.turn = (this.turn ?? 0) + 1;
    if (!later) this.save();
    else cx.timer.after(later, () => { if (turn === this.turn) this.save(); });
  }

  save() {
    if (this.saving || !this.ops.length || !this.answers) return;
    this.saving = this.write().then(() => { this.saving = null; this.saves = true; this.save(); }, (e) => {
      this.saving = null;
      if (!this.saves) return;
      this.saves = false;
      notify({ title: "Your answers were not saved", body: String(e?.message ?? e), level: "error" });
    });
  }

  async write() {
    for (let left = 5; ; left--) {
      const count = this.ops.length;
      const text = model.written(this.file, this.block, this.kept);
      try {
        if (text !== this.written) await writeTextFile(this.answers, text, this.written);
        this.ops.splice(0, count);
        this.load(text);
        return;
      } catch (e) {
        if (!left) throw e;
        this.load(await readTextFile(this.answers).catch(() => null));
      }
    }
  }

  // what parts.js asks of the view
  // null for a picture that takes long and is not there yet
  art(picture) {
    this.asked.set(picture.src, picture.slow ?? 0);
    return !picture.slow || this.there.has(picture.src) ? `${PICTURES}/${picture.src}` : null;
  }

  ring(p) { return this.at !== null && this.at === (p.id ?? this.nth(p)) && !this.typing && this.keyed && this.handle.is_focused(); }

  nth(p) { return `#${model.partsOf(this.block).indexOf(p)}`; }

  lines(text, width) {
    const m = this.measured;
    if (m.width !== width) Object.assign(m, { width, lines: new Map() });
    if (!m.lines.has(text)) m.lines.set(text, model.linesFor(text, width));
    return m.lines.get(text);
  }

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

  move(p, index, cx, show = true) {
    const items = p.part === "grid" ? this.shownIn(p) : model.listItems(p, this.kept);
    const to = Math.max(0, Math.min(index, items.length - 1));
    this.cursors[p.id] = { id: items[to]?.id ?? null, index: to };
    if (show) this.reveal(p, to);
    cx.notify();
  }

  reveal(p, index) {
    if (p.part === "grid") this.scroll(p.id, true).scroll_to_item(Math.floor(index / (this.columns.get(p.id) ?? 1)), "center");
    else if (isLong(model.listItems(p, this.kept))) this.scroll(p.id, true).scroll_to_item(index, "center");
    else this.scroll(p.id).scroll_to_item(index);
  }

  take(id, cx) {
    this.at = id;
    this.field = null;
    this.keyed = false;
    this.front(cx);
    cx.notify();
  }

  type(id, cx) {
    this.at = this.field = id;
    this.front(cx);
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
    this.field = null;
    this.handle.focus();
    cx.notify();
  }

  key(e, cx) {
    const m = e.modifiers ?? {};
    this.keys.down(e.key, Date.now());
    if (!this.handle.is_focused()) {
      if (e.key !== "escape" || !this.typing) return;
      cx.stop_propagation();
      this.keyed = true;
      this.field = null;
      return this.handle.focus();
    }
    if (m.control || m.alt || m.platform || m.function || m.ctrl || m.cmd) return;
    if (this.handing) {
      // the same key again is a second press of the button. another one is work here, so the keyboard stays
      if (e.key === this.handing.key) return cx.stop_propagation();
      this.handing = null;
    }
    const own = model.partsOf(this.block).find((p) => p.part === "button" && p.key === e.key && !m.shift);
    if (own) {
      cx.stop_propagation();
      if (!e.is_held) this.press(own, cx, e.key);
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
      if (e.is_held) return;
      this.keyed = true;
      (at ?? this.stops.find((s) => s.id === part?.id))?.go(cx, e.key);
    }
  }

  press(p, cx, key = null) {
    if (p.send) return cx.spawn((cx) => this.send(p, cx, key));
    const grid = model.named(this.block, p.mark.in);
    const item = this.chosen(grid);
    if (!item) return;
    const before = this.shownIn(grid);
    const index = before.indexOf(item);
    const was = model.stateOf(grid, this.kept, item);
    const as = was === p.mark.as ? null : p.mark.as;
    this.change((kept) => model.setMark(grid, kept, item, as), cx);
    // on to the next one that waits, unless the mark was taken back
    const after = this.shownIn(grid);
    const from = after.indexOf(item);
    const next = as === null ? -1 : after.findIndex((i, n) => n > (from < 0 ? index - 1 : from) && model.stateOf(grid, this.kept, i) === null);
    this.move(grid, next >= 0 ? next : from >= 0 ? from : index, cx);
  }

  tell(text, cx, ms = SAID) {
    const said = this.said = { text };
    cx.notify();
    cx.timer.after(ms, (cx) => { if (this.said === said) { this.said = null; cx.notify(); } });
  }

  async send(p, cx, key) {
    if (this.sending) return;
    const text = model.textToSend(this.block, this.kept, p.send.text);
    if (text === null) return this.tell("There is nothing to send yet", cx);
    const agent = model.agentFor(panes(), spaces(), panes().find((x) => x.pane === this.pane)?.tab ?? focused()?.tab, p.send.to);
    if (!agent) return this.tell(p.send.to ? `No ${p.send.to} runs in this session` : "No agent runs in this session", cx);
    const mine = this.handing = this.sending = { key };
    try {
      const r = await dactylWith(text, ["send-to-agent", "-b", `block:${agent.terminal}`, "--agents-only", "--focus=false"], { timeout: 20000 });
      if (r.code !== 0) throw new Error(lastLine(r));
      this.tell(`Sent to ${agent.program?.name ?? "the agent"}`, cx);
      this.sending = null;
      while (this.handing === mine && !this.keys.quiet(Date.now())) await cx.sleep(50);
      if (this.handing === mine && panes().some((x) => x.pane === this.pane && x.focused)) run("pane.focus", { pane: agent.pane });
    } catch (e) {
      notify({ title: "Not sent", body: String(e?.message ?? e), level: "error" });
    }
    if (this.sending === mine) this.sending = null;
    if (this.handing === mine) this.handing = null;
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
    this.drawing = true;
    const el = this.page();
    this.drawing = false;
    this.redraws = 0;
    return el;
  }

  page() {
    const t = theme();
    if (typeof this.file !== "string") return this.wrong(t, "No block file was named");
    if (this.held && !this.block) {
      if (this.held.waits) return this.wrong(t, this.held.title);
      return this.wrong(t, this.held.title, ["The window closed the last time this was drawn."])
        .child(h_flex().pt(6).child(dialogButton(t, "bf-draw", "Draw it", { strong: true }).on_click((_e, cx) => this.agree(cx))));
    }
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
    return onTab(v_flex().id("block-file"), (by, cx) => this.step(by, cx)).size_full().relative().bg(t.background).track_focus(this.handle)
      .on_size_change((size, cx) => { this.size = size; cx.notify(); })
      .on_mouse_down("left", (_e, cx) => this.take(null, cx))
      .on_key_down((e, cx) => this.key(e, cx))
      .on_key_up((e) => this.keys.up(e.key, Date.now()))
      .when(Boolean(this.problems), (e) => e.child(v_flex().flex_none().px(PAD).py(7).gap(2).text_size(12).border_b(1).border_color(t.border).text_color(t.failed)
        .child(div().font_medium().child("The file has a mistake. This is what it said before.")).child(div().truncate().text_color(t.muted).child(this.problems?.[0] ?? ""))))
      .children(body).when(Boolean(hints), (e) => e.child(hints)).when(this.coming.size > 0, (e) => e.child(this.arrivals()));
  }
}
