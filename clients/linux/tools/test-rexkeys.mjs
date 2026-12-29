// run: node clients/linux/tools/test-rexkeys.mjs
// what the window does with the keys and actions of init.lua
import { eq, fakeHost, finish } from "./harness.mjs";

const load = fakeHost({ "sequences.js": "mods/dactyl-leader/sequences.js" });
const ran = [], started = [], notes = [], shares = {};
let answer = { code: 0, stdout: "", stderr: "" };
globalThis.H = {
  run: (...a) => ran.push(a), focused: () => ({ terminal: "t3" }), appHome: () => "/app", home: () => "/home/x", checking: () => false,
  shared: (k) => shares[k], setShared: (k, v) => { shares[k] = v; }, notify: (n) => notes.push(n), closeOverlay: (id) => ran.push(["close", id]),
  exec: async (_command, args) => { started.push(args); return answer; }, window: () => ({ visible: true, active: true }), openOverlay: () => {},
  readTextFile: async () => null,
};
const { RexActions, parseList, placeOf, LISTED } = await load("dactyl-rexkeys.js");
const { pluginModes, Leader, tokenKeys } = await load("sequences.js");
const { formatChord } = await load("dactyl-shortcut.js");

const list = {
  config: "/c", actions: [{ name: "pick", title: "Pick a project" }],
  bindings: [
    { id: "key-a", action: "pick", title: "Pick a project", command: "dactyl-topbar.rex_key-key-a", keys: "ctrl-space f" },
    { id: "key-left", action: "pane.focus", command: "dactyl-topbar.rex_key-key-left", keys: "ctrl-h", run: ["pane.go", { direction: "left" }] },
    { id: "key-m", action: "client.mode.enter", args: { name: "size" }, command: "dactyl-topbar.rex_key-key-m", keys: "alt-m" },
    { id: "key-size-h", action: "pane.resize", mode: "size", command: "dactyl-topbar.rex_key-key-size-h", keys: "h" },
    { id: "key-size-q", action: "client.mode.exit", mode: "size", command: "dactyl-topbar.rex_key-key-size-q", keys: "q" },
  ],
  modes: [{ name: "size", exclusive: false }, { name: "locked", exclusive: true }],
};
eq("a list that is not there or not json is empty", [parseList(null).actions, parseList("{").bindings], [[], []]);
shares[LISTED] = parseList(JSON.stringify(list));
eq("the palette says where an action is once", [{ category: "Actions" }, {}, { category: "Git" }].map(placeOf), ["actions", "actions", "actions / Git"]);
eq("a sequence is written as two presses", formatChord("ctrl-space f"), "Ctrl+Space then F");

const waits = [];
const cx = { spawn: (f) => waits.push(f(cx)), notify() {} };
const rex = new RexActions();
eq("a key runs its binding on the focused pane", [rex.run("rex_key-key-a", cx), started.pop()], [true, ["do", "--key", "key-a", "--window", "--block", "block:t3"]]);
rex.run("rex_key-key-a", cx);
eq("a held key does not start it twice", started.length, 0);
await Promise.all(waits);
rex.run("rex_key-key-left", cx);
eq("a window action runs without lua", [ran.pop(), started.length], [["pane.go", { direction: "left" }], 0]);
eq("the palette names itself as the origin", [rex.run("rex_do-pick", cx), started.pop()], [true, ["do", "pick", "--origin", "palette", "--window", "--block", "block:t3"]]);
await Promise.all(waits);
answer = { code: 1, stdout: "", stderr: "Error: no session\nmore\n" };
rex.run("rex_do-pick", cx);
await Promise.all(waits);
eq("a failure is shown under the action's title", [notes[0].title, notes[0].body], ["Pick a project", "no session"]);
eq("other commands are left alone", rex.run("float", cx), false);

const closing = (command, args = {}) => ({ id: "key-close", action: "x", command: "dactyl-topbar.rex_key-key-close", keys: "ctrl-9", run: [command, args] });
const pressed = (binding) => { shares[LISTED] = parseList(JSON.stringify({ bindings: [binding] })); ran.length = 0; rex.run("rex_key-key-close", cx); return ran.map(([name]) => name); };
eq("a key that closes asks as dactyl's own keys do", ["pane.close", "tab.close", "window.close"].map((c) => pressed(closing(c))),
  [["dactyl-topbar.close_pane"], ["dactyl-topbar.close_tab"], ["dactyl-topbar.close_window"]]);
const busy = { address: "t3", state: "live", program: {}, foreground: { name: "make", argv: ["make"] } };
Object.assign(globalThis.H, { spaces: () => [{ id: "s", active: true, tabs: [{ id: "t", active: true }] }], panes: () => [{ pane: "p", tab: "t", terminal: "t3" }], terminals: () => [busy], layoutOptions: () => ({}) });
eq("closing a session with a program running asks", [pressed(closing("space.close")), shares["dactyl.confirm"]?.command], [["mod.open"], "space.close"]);
shares[LISTED] = parseList(JSON.stringify(list));

rex.run("rex_key-key-m", cx);
eq("a mode key opens the panel in that mode", [ran.pop(), shares["dactyl.leader.start"].mode], [["mod.open", { name: "dactyl-leader" }], "size"]);
rex.run("rex_mode-once-big-size", cx);
eq("a mode name may hold a dash", [shares["dactyl.leader.start"].mode, shares["dactyl.leader.start"].once], ["big-size", true]);

const parsed = { tree: {}, modes: pluginModes(list) };
let lead = new Leader(parsed, null, { mode: "size" });
eq("a mode's key runs and the mode stays", lead.feed("h"), { done: false, run: { command: "dactyl-topbar.rex_key-key-size-h" } });
eq("other keys go to the terminal", [lead.feed("G"), lead.feed(" ")], [{ done: false, pass: "shift-g" }, { done: false, pass: "space" }]);
eq("escape and the exit action leave", [lead.feed("escape").done, lead.feed("q").done], [true, true]);
eq("once leaves after the first action", new Leader(parsed, null, { mode: "size", once: true }).feed("h").done, true);
eq("an exclusive mode keeps the keys it does not know", new Leader(parsed, null, { mode: "locked" }).feed("x"), { done: false });
eq("a control key is spelled as it is", tokenKeys("ctrl-x"), "ctrl-x");

const lack = (id, keys, action, more) => ({ id, keys, action, mode: null, ...more });
let config = [], turn = null;
globalThis.H.exec = async () => ({ code: 0, stdout: "/run", stderr: "" });
globalThis.H.readTextFile = async (path) => (path.endsWith("rex-actions.json") ? JSON.stringify({ ...list, lacking: config }) : path.endsWith("reload.json") ? JSON.stringify(config) : null);
const loops = [];
const held = { notify() {}, spawn: (f) => loops.push(f(held)), sleep: () => new Promise((done) => { turn = done; }) };
const settle = async () => { for (let i = 0; i < 40; i++) await null; };
const reload = async (next) => { notes.length = 0; config = next; turn?.(); await settle(); return notes.map((n) => [n.title, n.body]); };
const missing = lack("key-w", "ctrl-a w", "client.window.new");
config = [missing];
new RexActions().watch(held);
await settle();
eq("a key for an action dactyl lacks is told", notes.slice(-1).map((n) => [n.title, n.body]), [["Ctrl+A then W does nothing", "Your Lua configuration binds it to client.window.new, which Dactyl does not have."]]);
eq("and not again when the file is read again", await reload([{ ...missing }]), []);
notes.length = 0;
new RexActions().watch(held);
await settle();
eq("nor when the window starts again", notes.length, 0);
eq("a plugin's key names the plugin", await reload([missing, lack("key-z", "ctrl-a z", "pane.no_such", { managed: "ada/keys" })]),
  [["Ctrl+A then Z does nothing", "The plugin ada/keys binds it to pane.no_such, which Dactyl does not have."]]);
const three = ["b", "c", "d"].map((k) => lack(`key-${k}`, `ctrl-a ${k}`, `pane.no_${k}`));
eq("several are one notice", await reload(three),
  [["3 keys do nothing", "Dactyl does not have pane.no_b (Ctrl+A then B), pane.no_c (Ctrl+A then C) and 1 more. \"rex config check\" lists them."]]);

finish();
