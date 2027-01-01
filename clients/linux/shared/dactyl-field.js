// text fields: every one is made and drawn here, with a right-click menu and undo that Ctrl+Shift+Z takes back
import { div } from "gpui-kit";
import { h_flex, v_flex, Input, InputState, Popup } from "gpui-base";
import { theme, window, checking, settings } from "herdr";
import { onPopover, popupCard } from "./dactyl-look.js";
import { formatChord } from "./dactyl-shortcut.js";

const CONTEXT = "DactylField";
const MENU = "DactylFieldMenu";
const UNDO = "dactyl-field-undo";
const REDO = "dactyl-field-redo";
const STEPS = { up: -1, down: 1, "shift-tab": -1, tab: 1 };
// letters typed, or taken back, within this long of each other are one undo step
const PAUSE = 1000;
const fields = new WeakMap();
const mac = () => window()?.platform === "macos";

// call from init or a handler
export function newField(cx, options, State = InputState) {
  bindKeys(cx);
  const state = State.new(options);
  fields.set(state, { menu: null, text: state.value(), past: [], future: [], at: 0, chosen: null });
  state.on("change", (_e, cx) => changed(state, cx));
  for (const way of ["focus", "blur"]) state.on(way, (_e, cx) => { fields.get(state).on = way === "focus"; cx.notify(); });
  return state;
}

// the window forgets these whenever it reads keys.json again, so they are bound each time a field comes into use
function bindKeys(cx) {
  if (checking()) return;
  const menu = [...Object.keys(STEPS), "enter", "escape"].map((key) => ({ keystroke: key, action: `${MENU}-${key}`, context: `${MENU} > Input` }));
  // the field's own redo can not be called from here, so its undo is not used either. macos has both keys already
  const undo = mac() ? [] : [["ctrl-z", UNDO], ["ctrl-shift-z", REDO], ["ctrl-y", REDO]].map(([keystroke, action]) => ({ keystroke, action, context: `${CONTEXT} > Input` }));
  cx.bind_keys([...undo, ...menu]);
}

function changed(state, cx) {
  const f = fields.get(state);
  const now = state.value();
  if (now === f.text) return;
  if (!f.past.length) bindKeys(cx);
  const by = now.length - f.text.length;
  const kind = Math.abs(by) > 2 || !by ? null : Math.sign(by);
  if (Date.now() - f.at > PAUSE || !f.past.length || !kind || kind !== f.kind) f.past.push(f.text);
  f.at = Date.now();
  f.kind = kind;
  f.future = [];
  f.text = now;
}

function travel(state, from, to) {
  const f = fields.get(state);
  if (!from.length) return;
  const was = f.text;
  to.push(was);
  f.text = from.pop();
  f.at = 0;
  state.set_selected_range({ start: 0, end: was.length });
  state.replace(f.text);
  let same = 0;
  while (same < Math.min(was.length, f.text.length) && was.at(-1 - same) === f.text.at(-1 - same)) same++;
  const at = f.text.length - same;
  state.set_selected_range({ start: at, end: at });
}

function items(state, range, cx) {
  const chosen = state.value().slice(range.start, range.end);
  const put = (text) => { state.set_selected_range(range); state.replace(text); };
  const clip = cx.read_from_clipboard() ?? "";
  return [
    { label: "Cut", key: "x", can: Boolean(chosen), go: (cx) => { cx.write_to_clipboard(chosen); put(""); } },
    { label: "Copy", key: "c", can: Boolean(chosen), go: (cx) => cx.write_to_clipboard(chosen) },
    { label: "Paste", key: "v", can: Boolean(clip), go: () => put(clip) },
    { label: "Select all", key: "a", can: Boolean(state.value()), go: () => state.set_selected_range({ start: 0, end: state.value().length }) },
  ];
}

function close(state, cx) {
  fields.get(state).menu = null;
  cx.notify();
}

function choose(state, item, cx) {
  if (!item?.can) return;
  close(state, cx);
  item.go(cx);
  state.focus();
}

function step(menu, by) {
  const { list } = menu;
  for (let n = 1; n <= list.length; n++) {
    const at = (Math.max(menu.at, by < 0 ? 0 : -1) + by * n + list.length * n) % list.length;
    if (list[at].can) { menu.at = at; return; }
  }
}

function card(state, menu) {
  const t = onPopover(theme());
  const on = t.accent_foreground ?? "#FFFFFF";
  return popupCard(t, v_flex().id("field-menu")).w(180).p(5).text_size(12.8)
    .on_mouse_down_out((_e, cx) => close(state, cx))
    .children(menu.list.map((item, i) => {
      const lit = i === menu.at && item.can;
      return h_flex().id(`field-menu-${item.key}`).h(31).px(10).gap(8).items_center().rounded(7).text_color(lit ? on : item.can ? t.foreground : t.dim)
        .when(lit, (e) => e.bg(t.select ?? t.accent))
        .on_hover((h, cx) => { const at = h ? i : -1; if (menu.at !== at) { menu.at = at; cx.notify(); } })
        .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
        .on_click((_e, cx) => { cx.stop_propagation(); choose(state, item, cx); })
        .child(div().flex_1().child(item.label))
        .child(div().flex_none().text_size(11).text_color(lit ? on : t.dim).child(formatChord(`${mac() ? "cmd" : "ctrl"}-${item.key}`)));
    }));
}

// a field in its box, with the accent on the edge while it has the keyboard
export const fieldBox = (t, state, { wrong = false } = {}) => h_flex().h(30).px(10).items_center().rounded(8).bg(t.background)
  .border(1).border_color(wrong ? t.failed ?? t.blocked : fields.get(state).on ? t.select ?? t.accent : t.border).child(field(t, state));

// draw(state) is the bare field, for one that is not a line of text
export function field(t, state, size = 13, { color = t.foreground, draw = (s) => Input.new(s).h_full() } = {}) {
  const f = fields.get(state);
  const { menu } = f;
  // text set by the program is not a step to undo
  if (state.value() !== f.text) Object.assign(f, { text: state.value(), past: [], future: [] });
  const el = div().relative().flex_1().min_w(0).h_full().key_context(menu ? `${CONTEXT} ${MENU}` : CONTEXT)
    .on_action(UNDO, () => travel(state, f.past, f.future))
    .on_action(REDO, () => travel(state, f.future, f.past))
    // the field drops its selection on a right press, and only a press outside an element is heard before that
    .child(div().absolute().size(0).on_mouse_down_out(() => { f.chosen = state.selected_range(); }))
    .on_mouse_down("right", (e, cx) => {
      cx.stop_propagation();
      bindKeys(cx);
      state.focus();
      const range = f.chosen?.end > f.chosen?.start ? f.chosen : state.selected_range();
      cx.timer.after(0, () => state.set_selected_range(range));
      const zoom = Number(settings()?.zoom) || 1;
      f.menu = { at: -1, list: items(state, range, cx), x: e.local_position.x / zoom, y: e.local_position.y / zoom };
      cx.notify();
    })
    .child(draw(state).w_full().text_size(size).text_color(color));
  if (!menu) return el;
  for (const [key, by] of Object.entries(STEPS)) el.on_action(`${MENU}-${key}`, (_e, cx) => { step(menu, by); cx.notify(); });
  return el.on_action(`${MENU}-escape`, (_e, cx) => close(state, cx))
    .on_action(`${MENU}-enter`, (_e, cx) => (menu.at < 0 ? close(state, cx) : choose(state, menu.list[menu.at], cx)))
    // a key that types ends the menu, as anywhere else
    .on_key_down((_e, cx) => close(state, cx))
    .child(div().absolute().left(menu.x).top(menu.y).size(1).child(Popup.new("field-menu-at", div().size(1)).anchor("top_left").content(card(state, menu))));
}
