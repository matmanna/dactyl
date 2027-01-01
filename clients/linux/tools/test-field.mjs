// run: node clients/linux/tools/test-field.mjs
// text fields: undo and its two redo keys, the right-click menu, and that every field is made by the shared helper
import { readFileSync, readdirSync } from "node:fs";
import { eq, finish } from "./harness.mjs";
import { world, load, clock, cx, walk, calls, byId, fire, last, said } from "./drawn.mjs";

const bound = [];
let clip;
const at = { ...cx, bind_keys: (b) => bound.push(...b), read_from_clipboard: () => clip, write_to_clipboard: (text) => { clip = text; } };
Object.assign(cx, at);
const State = { new: ({ value = "" } = {}) => {
  let text = value, range = { start: value.length, end: value.length };
  const heard = [];
  return {
    on: (_e, f) => heard.push(f), value: () => text, focus() {}, selected_range: () => range, set_selected_range: (r) => { range = r; }, set_value: (v) => { text = v; },
    replace(v) { text = text.slice(0, range.start) + v + text.slice(range.end); range = { start: range.start + v.length, end: range.start + v.length }; heard.forEach((f) => f({}, cx)); },
  };
} };
const { newField, field } = await load("dactyl-field.js");
const t = H.theme();
H.settings ??= () => ({});
const f = newField(cx, { value: "" }, State);
const draw = () => field(t, f);
const type = (text) => { for (const c of text) { clock.now += 50; f.replace(c); } };
const act = (key) => fire(draw(), "on_action", bound.find((b) => b.keystroke === key).action);

draw();
type("theme"); clock.now += 2000; type(" dark");
act("ctrl-z");
eq("undo takes back what was typed in one go", f.value(), "theme");
act("ctrl-z");
eq("then what came before", f.value(), "");
act("ctrl-shift-z");
eq("ctrl-shift-z puts it back", f.value(), "theme");
act("ctrl-y");
eq("and so does ctrl-y", f.value(), "theme dark");
act("ctrl-y");
eq("with nothing taken back it does nothing", f.value(), "theme dark");
act("ctrl-z"); type("s"); act("ctrl-shift-z");
eq("typing after an undo leaves nothing to redo", f.value(), "themes");
f.set_value("hello"); draw(); f.set_selected_range({ start: 5, end: 5 }); type(" you");
f.set_selected_range({ start: 0, end: 9 }); f.replace("");
act("ctrl-z");
eq("text deleted right after typing it comes back", f.value(), "hello you");
f.set_selected_range({ start: 9, end: 9 }); f.replace(" and the rest"); act("ctrl-z");
eq("a paste is a step of its own", f.value(), "hello you");
f.set_value("other"); draw(); act("ctrl-z");
eq("text the program set is not undone", f.value(), "other");
eq("the keys work in these fields only", bound.every((b) => /^DactylField(Menu)? > Input$/.test(b.context)), true);

bound.length = 0;
const press = () => {
  walk(draw()).forEach((n) => fire(n, "on_mouse_down_out"));
  // as the field does by itself
  f.set_selected_range({ start: f.value().length, end: f.value().length });
  fire(draw(), "on_mouse_down", "right", { local_position: { x: 5, y: 6 } });
  clock.pass(1, cx);
};
const popup = () => { const p = walk(draw()).find((n) => n.kind === "popup"); return p ? calls(p, "content")[0][0] : null; };
const colors = () => ["x", "c", "v", "a"].map((k) => last(byId(popup(), `field-menu-${k}`), "text_color") === t.foreground);
clip = undefined;
press();
eq("the keys are bound again for the menu", bound.some((b) => b.keystroke === "ctrl-z") && bound.some((b) => b.keystroke === "escape"), true);
eq("the menu", said(popup()), ["Cut", "Ctrl+X", "Copy", "Ctrl+C", "Paste", "Ctrl+V", "Select all", "Ctrl+A"]);
eq("nothing chosen, nothing copied: only select all can be used", colors(), [false, false, false, true]);
fire(byId(popup(), "field-menu-x"), "on_click");
eq("one that can not be used does nothing", [f.value(), Boolean(popup())], ["other", true]);
act("down"); act("enter");
eq("the arrows pass over those", [f.selected_range(), popup()], [{ start: 0, end: 5 }, null]);
press();
eq("a right press keeps what was chosen", [f.selected_range(), colors()], [{ start: 0, end: 5 }, [true, true, false, true]]);
fire(byId(popup(), "field-menu-x"), "on_click");
eq("cut", [f.value(), clip, popup()], ["", "other", null]);
press(); fire(byId(popup(), "field-menu-v"), "on_click");
eq("paste", f.value(), "other");
press(); act("tab"); act("tab"); act("shift-tab"); act("tab"); act("enter");
eq("tab moves along the menu as the arrows do", [f.selected_range(), popup()], [{ start: 0, end: 5 }, null]);
press(); act("escape");
eq("escape closes the menu", popup(), null);
press(); fire(popup(), "on_mouse_down_out");
eq("a press beside it too", popup(), null);

// the press is told in window px and the menu is placed in the px before zoom
{
  const was = H.settings;
  H.settings = () => ({ zoom: 0.5 });
  press();
  const spot = walk(draw()).find((n) => calls(n, "left").length && calls(n, "top").length);
  eq("the menu opens under the pointer at any zoom", [calls(spot, "left")[0][0], calls(spot, "top")[0][0]], [10, 12]);
  fire(popup(), "on_mouse_down_out");
  H.settings = was;
}

const root = new URL("..", import.meta.url).pathname;
const files = ["mods", "shared"].flatMap((d) => readdirSync(root + d, { recursive: true }).filter((n) => n.endsWith(".js")).map((n) => `${d}/${n}`));
eq("no field is made or drawn without it", files.filter((n) => n !== "shared/dactyl-field.js" && /\b(Input\.new|(Input|Textarea)State\.new)\(/.test(readFileSync(root + n, "utf8"))), []);

finish();
