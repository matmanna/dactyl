// run: node clients/linux/tools/test-tabs.mjs
// tab stays inside what is open: it walks the controls, and escape, enter and typing go on working
import { readFileSync, readdirSync, existsSync } from "node:fs";
import { fakeHost, eq, check, finish } from "./harness.mjs";

const mods = new URL("../mods/", import.meta.url).pathname;
const had = { theme: { select: "#0055FF" }, closed: 0, ran: [], shared: {} };
globalThis.H = {
  theme: () => had.theme, checking: () => false, props: () => ({ overlay: "o1" }), closeOverlay: () => { had.closed++; },
  run: (...a) => had.ran.push(a), shared: (k) => had.shared[k], setShared() {}, layoutOptions: () => ({ reduce_motion: "on" }), window: () => ({ visible: true }), settings: () => ({}),
};
const load = fakeHost({ "confirm.js": "mods/dactyl-confirm/main.js" });
const { Stops, wrapped, onTab } = await load("dactyl-tabs.js");

let focused = "";
const bound = [];
const cx = { bind_keys: (b) => bound.push(...b), stop_propagation() {}, notify() {}, focus_handle: () => ({ focus() { focused = "dialog"; } }), timer: { after() {}, every() {} } };
const calls = (el, name) => el.calls.filter((c) => c[0] === name);
const act = (el, action) => calls(el, "on_action").find((c) => c[1] === action)[2]({}, cx);
const find = (el, id) => (el?.args && calls(el, "id").some((c) => c[1] === id) ? el : el?.kids?.map((k) => find(k, id)).find(Boolean));

const { default: Confirm } = await load("confirm.js");
const open = () => {
  Object.assign(had, { closed: 0, ran: [], shared: { "dactyl.confirm": { title: "Close pane?", label: "Close", command: "pane.close", at: Date.now() } } });
  const view = new Confirm();
  view.init({}, cx);
  return view;
};
let view = open();
const ring = () => ["dc-cancel", "dc-ok"].map((id) => calls(find(view.render(), id), "border_color")[0][1] === "#0055FF");
const press = (key) => calls(view.render(), "on_key_down")[0][1]({ key }, cx);
const [next, back] = [bound.find((b) => b.keystroke === "tab"), bound.find((b) => b.keystroke === "shift-tab")];
eq("tab is bound in the dialog and in its fields", bound.filter((b) => b.keystroke === "tab").map((b) => b.context), [next.context, `${next.context} > Input`]);
eq("the dialog has that context", calls(view.render(), "key_context")[0][1], next.context);
eq("no button has the ring at first", ring(), [false, false]);
act(view.render(), next.action);
eq("tab goes to the first button", ring(), [true, false]);
act(view.render(), next.action);
eq("then to the next", ring(), [false, true]);
act(view.render(), next.action);
eq("then round", ring(), [true, false]);
act(view.render(), back.action);
eq("shift and tab go back", ring(), [false, true]);
eq("the dialog keeps the keyboard", focused, "dialog");
press("space");
eq("space presses the button with the ring", had.ran, [["pane.close", {}]]);
view = open();
act(view.render(), next.action);
press("enter");
eq("enter on cancel cancels", [had.closed, had.ran], [1, []]);
view = open();
act(view.render(), next.action);
press("escape");
eq("escape closes after a tab", [had.closed, had.ran], [1, []]);
view = open();
press("enter");
eq("enter with no ring still confirms", had.ran, [["pane.close", {}]]);

Object.assign(had, { closed: 0, ran: [], shared: { "dactyl.confirm": { title: "Rename session", label: "Save", value: "web", command: "space.rename", args: { id: "s1" }, at: Date.now() } } });
view = new Confirm();
view.init({}, cx);
let stopped = 0;
const typed = (key) => calls(view.render(), "on_key_down")[0][1]({ key }, { ...cx, stop_propagation() { stopped++; } });
for (const key of ["a", "n", "y", "space"]) typed(key);
eq("a dialog with a field leaves typed keys to it", [stopped, had.closed, had.ran], [0, 0, []]);
typed("escape");
eq("and escape closes it", [had.closed, had.ran], [1, []]);

let bindings = [{ section: "global", keys: "ctrl-t", action: "tab.new" }];
globalThis.H.keys = () => bindings;
const looks = [];
const opens = { ...cx, timer: { after() {}, every: (_ms, f) => looks.push(f) } };
new Confirm().init({}, opens);
const look = () => { bound.length = 0; for (const f of looks) f(opens); return bound.map((b) => b.keystroke); };
eq("nothing is bound again while keys.json stays as it is", look(), []);
bindings = [{ section: "global", keys: "alt-1", action: "tab.new" }];
eq("once it was read again, tab and the step back are", look(), ["tab", "tab", "shift-tab", "shift-tab", "escape", "escape"]);
eq("for a while, as the window can forget a little later", Array.from({ length: 6 }, () => look().length), [6, 6, 6, 6, 0, 0]);

const field = { focus() { focused = "field"; } };
const stops = new Stops(cx, cx.focus_handle(), field);
stops.presses = [() => {}, () => {}];
const walk = (by, n) => Array.from({ length: n }, () => { stops.step(by); return `${stops.at} ${focused}`; });
eq("a text field is one of the stops", walk(1, 4), ["0 dialog", "1 dialog", "-1 field", "0 dialog"]);
eq("backwards too", walk(-1, 3), ["-1 field", "1 dialog", "0 dialog"]);
let typing = false;
stops.handle = { focus() { typing = false; }, is_focused: () => !typing };
stops.at = 0;
eq("space presses a button with the ring", stops.key({ key: "space" }, cx), true);
typing = true;
eq("one typed after a click back into the field does not, and the ring goes", [stops.key({ key: "space" }, cx), stops.at], [false, -1]);
eq("a list under a search field wraps through it", [wrapped(3, 3), wrapped(-2, 3), wrapped(1, 3)], [-1, 2, 1]);
eq("an element keeps the context it had", calls(onTab((await load("gpui.js")).div(), () => {}, "Mine"), "key_context")[0][1], `Mine ${next.context}`);

// one that reads keys and leaves tab to the app loses the keyboard on the first press. the top bar is no overlay
for (const mod of readdirSync(mods)) {
  const info = JSON.parse(readFileSync(`${mods}${mod}/mod.json`, "utf8"));
  if (!info.overlay || !existsSync(`${mods}${mod}/main.js`)) continue;
  for (const file of readdirSync(`${mods}${mod}`).filter((f) => f.endsWith(".js"))) {
    const source = readFileSync(`${mods}${mod}/${file}`, "utf8");
    if (source.includes(".on_key_down(")) check(`${mod}/${file} takes tab`, /onTab\(|stops\.on\(|"shift-tab", "dactyl-block-previous"/.test(source));
    if (source.includes(".on_key_down(")) check(`${mod}/${file} keeps back and forward from the window`, /onTab\(|stops\.on\(|covers\(/.test(source));
  }
}
finish();
