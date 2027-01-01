// run: node clients/linux/tools/test-blockfile-view.mjs
// opens the pane of a block file against stand-ins for herdr-app: its keys, its answers file and the keyboard
import { eq, fakeClock, fakeHost, finish } from "./harness.mjs";

const load = fakeHost({ "main.js": "mods/dactyl-block-file/main.js", "model.js": "mods/dactyl-block-file/model.js", "parts.js": "mods/dactyl-block-file/parts.js" });
const clock = fakeClock();
const FILE = "/w/a.block.json";
const SAVED = "/s/a.json";
const list = { part: "list", id: "l", ticks: true, items: [{ id: "one", text: "one" }, { id: "two", text: "two" }] };
const send = { part: "button", label: "Send", key: "s", send: { text: "GO" } };

let w;
const said = (block, problems = []) => JSON.stringify({ block, problems, answers: SAVED, saves: w.saves, panes: ["P", "P2"] });
const views = [];
const fresh = (parts) => {
  for (const v of views.splice(0)) v.closed = true;
  w = { files: { [FILE]: "1" }, block: { title: "T", parts }, panes: [{ pane: "P", tab: "t", focused: true }, { pane: "A", tab: "t", terminal: "TA", program: { key: "claude", name: "Claude" } }], ran: [], sent: [], overlays: [], told: [], saves: true };
};
const exec = async (command, args) => {
  const all = [command, ...args];
  if (all.includes("check")) return { code: 0, stdout: said(w.block), stderr: "" };
  if (all.includes("send-to-agent")) return { code: w.sent.push(all.slice(all.indexOf("send-to-agent"))) * 0, stdout: "", stderr: "" };
  if (all.includes("status")) return { code: 0, stdout: JSON.stringify({ overlays: w.overlays }), stderr: "" };
  return { code: 0, stdout: "/run/x\n", stderr: "" };
};
globalThis.H = {
  exec, theme: () => ({}), settings: () => ({}), window: () => ({ visible: true, active: true }), checking: () => false, home: () => "/h", appHome: () => "/a", keys: () => [],
  panes: () => w.panes, spaces: () => [{ id: "s", tabs: [{ id: "t" }] }], focused: () => null, nextCommand: () => new Promise(() => {}), notify: (n) => w.told.push(n.title),
  run: (name, args) => { w.ran.push([name, args?.pane]); if (name === "pane.focus") for (const p of w.panes) p.focused = p.pane === args.pane; },
  readTextFile: async (path) => w.files[path] ?? null,
  writeTextFile: async (path, text, expected) => {
    if (path.startsWith("/run")) return;
    if ((w.files[path] ?? null) !== (expected ?? null)) throw new Error("the file has changed");
    w.files[path] = text;
  },
};
const cx = {
  notify() {}, stop_propagation() {}, bind_keys() {}, spawn: (work) => { work(cx); }, sleep: (ms) => new Promise((done) => clock.after(ms, done)), timer: { after: clock.after },
  focus_handle: () => { const h = { on: false, focus() { h.on = true; }, is_focused: () => h.on }; return h; },
};
const pass = async (ms) => {
  for (let at = 0; at <= ms; at += 50) {
    clock.pass(at ? 50 : 0, cx);
    for (let i = 0; i < 4; i++) await new Promise(setImmediate);
  }
};
const { default: View } = await load("main.js");
const model = await load("model.js");
const open = async (more = {}) => {
  globalThis.H.props = () => ({ file: FILE, ...more });
  const v = new View();
  views.push(v);
  v.init({}, cx);
  await pass(700);
  v.render(cx);
  return v;
};
const key = (v, name, is_held = false) => v.key({ key: name, modifiers: {}, is_held }, cx);
const ticked = (v) => model.answers(v.block, v.kept).l?.ticked;
const onDisk = () => model.answers(w.block, model.keptFrom(w.files[SAVED])).l?.ticked;
const to = (pane) => w.ran.filter(([name, p]) => name === "pane.focus" && p === pane).length;

fresh([list, send]);
let v = await open();
v.step(1, cx);
v.step(1, cx);
key(v, "enter");
await pass(300);
for (let i = 0; i < 40; i++) { key(v, "enter", true); await pass(50); }
eq("a held enter sends once and the keyboard stays", [w.sent.length, to("A")], [1, 0]);
v.keys.up("enter", Date.now());
await pass(200);
key(v, "enter");
v.keys.up("enter", Date.now());
await pass(400);
eq("so it does for a second press right after", [w.sent.length, to("A")], [1, 0]);
await pass(600);
eq("the agent has the keyboard once the key is up", [w.sent.length, to("A")], [1, 1]);
eq("the command leaves the focus alone", w.sent[0].includes("--focus=false"), true);

fresh([list, send]);
v = await open();
v.step(1, cx);
key(v, "space");
key(v, "space", true);
key(v, "space", true);
eq("a held space ticks once", ticked(v), ["one"]);
await pass(0);
eq("a tick is saved at once", onDisk(), ["one"]);
key(v, "s");
v.keys.up("s", Date.now());
await pass(100);
key(v, "down");
v.keys.up("down", Date.now());
await pass(3000);
eq("work in the block after a send keeps the keyboard", [w.sent.length, to("A")], [1, 0]);

fresh([list, send]);
v = await open();
v.step(1, cx);
v.step(1, cx);
v.render(cx).calls.find(([name]) => name === "on_mouse_down")[2]({}, cx);
key(v, "space");
await pass(300);
eq("a click beside everything leaves no button to press", [w.sent.length, ticked(v)], [0, ["one"]]);

fresh([list]);
v = await open();
const other = await open();
v.change((kept) => model.setTick(list, kept, list.items[0], true), cx);
other.change((kept) => model.setTick(list, kept, list.items[1], true), cx);
await pass(100);
eq("two panes that answer at once keep both", onDisk(), ["one", "two"]);
await pass(700);
eq("and both show them", [ticked(v), ticked(other)], [["one", "two"], ["one", "two"]]);

fresh([list]);
v = await open();
key(v, "space");
v.change((kept) => model.setTick(list, kept, list.items[0], true), cx);
v.close();
await pass(0);
eq("a tick just before the pane closes is saved", onDisk(), ["one"]);

fresh([list]);
v = await open();
w.block = { title: "T", parts: [{ part: "field", id: "l", text: "old" }] };
w.files[FILE] = "2";
await pass(700);
eq("an id that changes its kind is a new question", v.fields.get("l")?.value?.(), "old");
w.block = { title: "T", parts: [{ part: "field", id: "l", text: "new" }] };
w.files[FILE] = "3";
await pass(700);
eq("a field shows the text that it would send", [v.fields.get("l").value(), model.fieldText(v.block.parts[0], v.kept)], ["new", "new"]);
w.block = { title: "T", parts: [null] };
w.files[FILE] = "4";
await pass(1200);
eq("an error is shown in the pane", v.problems?.length, 1);
w.block = { title: "T", parts: [list] };
w.files[FILE] = "5";
await pass(1200);
eq("and the file is read again after it", [v.problems, v.block.parts.length], [null, 1]);

const focus = (pane) => { for (const p of w.panes) p.focused = p.pane === pane; };
fresh([list]);
v = await open({ quiet: true });
await pass(600);
eq("a pane opened beside an agent does not take the keyboard", v.handle.on, false);
focus("A");
await pass(600);
focus("P");
await pass(600);
eq("it has the keyboard once it gets the focus", v.handle.on, true);
v.handle.on = false;
w.overlays = ["dactyl-palette"];
await pass(900);
eq("a popup keeps the keyboard", v.handle.on, false);
w.overlays = ["dactyl-toast"];
await pass(600);
eq("the block has it when the popup closes", v.handle.on, true);
v.handle.on = false;
w.overlays = [];
await pass(1500);
eq("a field in a sidebar keeps it", v.handle.on, false);

const field = { part: "field", id: "n", label: "Note" };
fresh([field, list]);
v = await open();
const input = v.fields.get("n");
input.emit("focus", cx);
input.type("my wor", cx);
w.block = { title: "Now another", parts: [{ ...field, label: "For the agent", text: "a start" }, { ...list, items: [{ id: "one", text: "uno" }] }] };
w.files[FILE] = "2";
const set = input.sets;
await pass(600);
input.type("my words", cx);
await pass(600);
eq("a field that is being typed in is left alone", [v.fields.get("n") === input, input.sets - set, model.answers(v.block, v.kept).n, model.keptFrom(w.files[SAVED]).text.n], [true, 0, "my words", "my words"]);
input.emit("blur", cx);
await pass(600);
eq("and keeps the words after", v.fields.get("n").value(), "my words");

fresh([list]);
v = await open();
v.change((kept) => model.setTick(list, kept, list.items[0], true), cx);
await pass(100);
w.block = { title: "T", parts: [{ ...list, items: [{ id: "one", text: "uno" }] }] };
w.files[FILE] = "2";
await pass(1000);
eq("an answer that is cleared is told once", v.said?.text, "1 answer cleared, its words changed");
await pass(31000);
eq("and not for long", v.said, null);
w.block = { title: "T", parts: [list] };
w.files[FILE] = "3";
await pass(1000);
eq("the answer is back with its words", [ticked(v), v.said], [["one"], null]);

fresh([list]);
w.saves = false;
v = await open();
eq("a folder that cannot be written is told", v.said?.text, "Your answers cannot be saved");
globalThis.H.writeTextFile = ((was) => async (path, ...more) => { if (path === SAVED) throw new Error("no"); return was(path, ...more); })(globalThis.H.writeTextFile);
key(v, "space");
await pass(300);
key(v, "down");
key(v, "space");
await pass(300);
eq("and the block works without a word for each answer", [ticked(v), w.told], [["one", "two"], []]);

fresh([{ part: "field", id: "f" }]);
v = await open();
v.fields.get("f").type("x".repeat(model.FIELD + 5), cx);
eq("a text that is too long is cut and told", [v.fields.get("f").value().length, v.said?.text], [model.FIELD, "No more text fits here"]);

const NOTE = "/s/a.drawing";
const art = (src, more) => ({ part: "picture", file: "a.png", picture: src ? { src, size: [9, 9], ...more } : { missing: "Could not be read", again: true } });
const drawnNow = (v) => v.arrivals().kids.map((k) => k.calls.find(([name]) => name === "id")[1]);
const arrive = (v, name, size = { width: 9, height: 9 }) => v.arrivals().kids.find((k) => k.calls.some(([n, id]) => n === "id" && id === name)).calls.find(([n]) => n === "on_size_change")[1](size, cx);
const pictures = (node) => (node?.kids ? [...(node.kind === "image" ? [node.args[0].split("/").pop()] : []), ...node.kids.flatMap(pictures)] : []);
fresh([art("1.png")]);
v = await open();
await pass(30000);
const before = w.files[NOTE];
await pass(3000);
eq("a picture is noted for as long as it is drawn", [Boolean(before), Boolean(w.files[NOTE]), before !== w.files[NOTE]], [true, true, true]);
arrive(v, "1.png", { width: 0, height: 0 });
await pass(3000);
eq("nothing came yet", Boolean(w.files[NOTE]), true);
arrive(v, "1.png");
await pass(3000);
eq("the note goes once the picture is there", [w.files[NOTE], drawnNow(v)], ["", []]);
v.close();
fresh([art("1.png")]);
v = await open();
await pass(70000);
eq("and some time after one that never comes", w.files[NOTE], "");
fresh([art("1.png")]);
v = await open();
v.close();
await pass(3000);
eq("the note goes with the pane", w.files[NOTE], "");
await pass(0);

const slow = { slow: 1 };
fresh([art("1.svg", slow), art("2.svg", slow), art("3.svg", slow), art("4.png")]);
v = await open();
await pass(600);
eq("two that take long are drawn at a time", drawnNow(v).sort(), ["1.svg", "2.svg", "4.png"]);
eq("and take their place once they are there", pictures(v.render(cx)).filter((n, i, all) => all.indexOf(n) !== i || n === "4.png").sort(), ["4.png", "4.png"]);
arrive(v, "2.svg");
eq("then it is the turn of the next", [drawnNow(v).sort(), pictures(v.render(cx)).includes("2.svg")], [["1.svg", "3.svg", "4.png"], true]);
v.close();
fresh([art("1.svg", { slow: 2 }), art("2.svg", slow)]);
v = await open();
await pass(600);
eq("a big one is drawn alone", drawnNow(v), ["1.svg"]);
v.close();

fresh([art("1.png")]);
const gone = `another-window ${Date.now() - 60000}`;
w.files[NOTE] = gone;
v = await open();
eq("a block that a window ended with is not drawn by itself", [v.block, v.held, w.files[NOTE]], [null, { title: "T" }, gone]);
w.block = { title: "New", parts: [art("1.png")] };
w.files[FILE] = "2";
await pass(1500);
eq("and has the title that the file has now", v.held, { title: "New" });
v.render(cx);
v.agree(cx);
await pass(600);
eq("it is drawn when the person says so", [v.block?.title, v.held, w.files[NOTE] !== gone], ["New", null, true]);
v.render(cx);
await pass(600);
arrive(v, "1.png");
await pass(3000);
eq("and after that as always", w.files[NOTE], "");
v.close();
fresh([art("1.png")]);
w.files[NOTE] = gone;
v = await open();
w.block = { title: "T", parts: [list] };
w.files[FILE] = "2";
await pass(4000);
eq("without its pictures it is drawn, and the note goes", [v.block?.title, w.files[NOTE]], ["T", ""]);
v.close();

fresh([art("1.png")]);
w.files[NOTE] = `another-window ${Date.now()}`;
v = await open();
for (let i = 0; i < 10; i++) { w.files[NOTE] = `another-window ${Date.now()}`; await pass(1500); }
eq("a window that still draws it has not closed", [v.block, v.held?.waits], [null, true]);
w.files[NOTE] = "";
await pass(600);
eq("the block is shown when that one is done", [v.block?.title, v.held], ["T", null]);
v.close();

fresh([art(null)]);
v = await open();
w.block = { title: "T", parts: [art("2.png")] };
await pass(6000);
eq("a picture that was still being written is looked at again", v.block.parts[0].picture.src, "2.png");
w.block = { title: "T", parts: [art(null)] };
w.files[FILE] = "2";
await pass(1000);
await pass(120000);
eq("and not for ever", v.again, Infinity);

let drawn = 0;
const quietly = { ...cx, notify: () => { drawn++; } };
fresh([list]);
v = await open();
v.drawing = true;
v.guard(quietly);
await pass(3000);
eq("a draw that was ended is asked for again", drawn > 1 && drawn < 6, true);
v.render(cx);
await pass(3000);
drawn = 0;
await pass(3000);
eq("and no more once it is there", drawn, 0);

const rows = (n) => Array.from({ length: n }, (_, i) => ({ id: `i${i}`, text: `item ${i}`, label: "n", value: i }));
const count = (node) => (node?.kids ? 1 + node.kids.reduce((n, k) => n + count(k), 0) : 0);
fresh([1, 2, 3].map((n) => ({ ...list, id: `l${n}`, items: rows(500) })));
v = await open();
eq("only the rows in view are drawn", count(v.render(cx)) < 400, true);
finish();
