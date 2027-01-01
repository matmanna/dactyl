// run: node clients/linux/tools/test-files.mjs
// files for another machine: which pane takes a drop, what the dactyl command is asked, what is said at the end
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { check, eq, fakeHost, finish } from "./harness.mjs";

const load = fakeHost({ "files.js": "mods/dactyl-files/main.js", "drop.js": "mods/dactyl-drop/main.js" });

const kept = {};
const ran = [];
const said = [];
const opened = [];
const closed = [];
const files = { "/app/dactyl/updater": "/share/clients/linux/setup/update.py" };
let picked = null;
let answer = () => ({ code: 0, stdout: "{}", stderr: "" });
const pane = (id, terminal, more = {}) => ({ pane: id, terminal, tab: "t", cwd: "/srv/app", ...more });
let list = [pane("a", "box/t1"), pane("b", "box/t2"), pane("c", "t3")];
let tab = { id: "t", active: true, panes: 3, zoomed: false };
const node = { type: "column", children: [{ type: "block", size: { px: 50 }, content: { mod: "bar" } }, { type: "block", content: { tab: "active", pane: { gap: 8 } } }] };
globalThis.window = { viewport_size: () => ({ width: 1000, height: 850 }) };
globalThis.H = {
  shared: (k) => kept[k] ?? null, setShared: (k, v) => { kept[k] = v; }, checking: () => false, settings: () => ({ zoom: 1 }),
  layoutOptions: () => ({ reduce_motion: "on" }), layout: () => node, theme: () => ({}), props: () => ({}),
  spaces: () => [{ id: "s", active: true, tabs: [tab] }], panes: () => list, terminals: () => [], focused: () => ({ pane: "a", tab: "t" }),
  appHome: () => "/app", home: () => "/home/me", readTextFile: async (path) => files[path] ?? null,
  pickFiles: async () => picked, pickFolder: async () => picked, notify: (n) => said.push(n), run: (...a) => opened.push(a),
  openOverlay: (o) => { opened.push(o); return `o${opened.length}`; }, closeOverlay: (id) => closed.push(id),
  exec: async (command, args) => { ran.push([command, ...args]); return answer(args); },
};
const cli = ["python3", "/share/compat/rex-cli/dactyl"];

const T = await load("dactyl-transfers.js");
eq("a pane of another machine", T.remotePane("b"), { pane: "b", tab: "t", terminal: "box/t2", machine: "box", folder: "/srv/app" });
eq("one of this computer is none", T.remotePane("c"), null);
eq("a path is seen from the pane's folder", ["dist/a b", "'my file'", "/etc/x", "~/x", " ", "-x"].map((p) => T.wantedPath(p, "/srv/app/")),
  ["/srv/app/dist/a b", "/srv/app/my file", "/etc/x", "~/x", "", "/srv/app/-x"]);
eq("sizes", [0, 999, 1000, 8388608, 209715200, 3e9].map(T.size), ["0 B", "999 B", "1.0 KB", "8.0 MB", "200 MB", "2.8 GB"]);

const record = { id: "1", file: "/r/1.json", kind: "send", machine: "box", terminal: "box/t1", names: ["a"], count: 1, state: "running", done: 0, total: 0, paths: [] };
answer = () => ({ code: 0, stdout: JSON.stringify(record), stderr: "" });
await T.transfer({ kind: "drop", machine: "box", terminal: "box/t1", to: "/srv/app", paths: ["/home/me/a b", "/home/me/c"] });
eq("a drop goes to the command as it is", ran[0], [...cli, "-S", "box", "transfers", "send", "--json", "--type", "box/t1", "--to", "/srv/app", "--drop", "/home/me/a b", "/home/me/c"]);
eq("and is listed", T.transfers(), [record]);
ran.length = 0;
await T.transfer({ kind: "pick", folder: true, machine: "box", terminal: "box/t1", to: "/srv/app" });
eq("a closed picker sends nothing", ran, []);
picked = "/home/me/site";
await T.transfer({ kind: "pick", folder: true, machine: "box", terminal: "box/t1", to: "/srv/app" });
eq("a picked folder goes to the folder named", ran[0].slice(2), ["-S", "box", "transfers", "send", "--json", "--type", "box/t1", "--to", "/srv/app", "/home/me/site"]);
ran.length = 0;
files["/app/dactyl/core"] = "herdr";
files["/app/settings.json"] = '{"core":"~/core"}';
await T.transfer({ kind: "get", machine: "box", path: "/srv/app/x" });
eq("the other core is asked when the window runs on it", ran[0], ["env", "REX_DCORE=/home/me/core", ...cli, "-S", "box", "transfers", "get", "--json", "/srv/app/x"]);
delete files["/app/dactyl/core"];
answer = () => ({ code: 1, stdout: "", stderr: "rex: /home/me/x: no such file\n" });
await T.transfer({ kind: "drop", machine: "box", terminal: "box/t1", to: "~", paths: ["/home/me/x"] });
eq("a refusal is said", said.pop(), { title: "Could not send it", body: "/home/me/x: no such file", level: "error" });
answer = () => ({ code: 0, stdout: "", stderr: "" });
await T.transfer({ kind: "stop", id: "1" });
eq("a stopped one leaves the list", T.transfers(), []);

const done = { ...record, state: "done", typed: true, paths: ["/srv/app/a"] };
eq("a path typed in view needs no notice", T.noticeFor(done, true), null);
eq("elsewhere it does", T.noticeFor(done, false).title, "Sent a to box");
eq("and so does one that could not be typed", T.noticeFor({ ...done, typed: false }, true).body, "/srv/app/a");
eq("a download says where it is", T.noticeFor({ ...done, kind: "get", typed: false, paths: ["/home/me/Downloads/a"] }, true).body, "~/Downloads/a");
eq("a failure says why", T.noticeFor({ ...record, state: "failed", error: "No space left on device" }, true), { title: "Could not send a", body: "No space left on device", level: "error" });
eq("what is left on the machine is said", [{ state: "stopped" }, { state: "lost", error: "gone" }, { state: "running" }].map((x) => T.stateLine({ ...record, stage: "/srv/.rex-cp.0", ...x })),
  ["Unfinished copy still on box", "gone. Unfinished copy still on box", ""]);
eq("a stopped one needs no notice", T.noticeFor({ ...record, state: "stopped" }, false), null);
kept["dactyl.transfers"] = [record];
files["/r/1.json"] = JSON.stringify({ ...record, state: "stopped", stage: "/srv/.rex-cp.0" });
await T.transfer({ kind: "stop", id: "1" });
eq("a stopped one stays while something is left there", T.transfers().map((t) => t.state), ["stopped"]);
files["/r/1.json"] = JSON.stringify({ ...record, state: "stopped", stage: "/srv/.rex-cp.0", dismissed: true });
await T.transfer({ kind: "stop", id: "1" });
eq("until it is dismissed", T.transfers(), []);
kept["dactyl.transfers"] = [record];
delete files["/r/1.json"];
await T.transfer({ kind: "stop", id: "1" });
eq("and goes with it", T.transfers(), []);
eq("the pane's header", [T.headLine({ ...record, done: 42, total: 100 }), T.headLine({ ...record, waits: "x" })], ["Sending a 42%", "Connection to box lost, trying again"]);

const folder = mkdtempSync(`${tmpdir()}/dactyl-files-`);
const keep = (t) => { files[`${folder}/${t.id}.json`] = JSON.stringify(t); writeFileSync(`${folder}/${t.id}.json`, ""); };
const own = { ...record, id: "own" };
keep(own);
answer = () => ({ code: 0, stdout: JSON.stringify({ folder, transfers: [own] }), stderr: "" });
await T.transfer({ kind: "list" });
ran.length = 0;
await T.lookAround();
eq("a folder with nothing new changes nothing", T.transfers(), [own]);
keep({ ...record, id: "other" });
writeFileSync(`${folder}/other.json.new`, "");
await T.lookAround();
eq("one started in a terminal is noticed, without a command", [T.transfers().map((t) => t.id), ran.length], [["own", "other"], 0]);
kept["dactyl.transfers"] = T.transfers().map((t) => (t.id === "other" ? { ...t, state: "done" } : t));
rmSync(`${folder}/other.json`);
await T.lookAround();
eq("and so is one taken off the list there", T.transfers().map((t) => t.id), ["own"]);
keep({ ...record, id: "off", state: "lost", stage: "/srv/.rex-cp.0", dismissed: true });
await T.lookAround();
eq("one that was dismissed is not listed again", T.transfers().map((t) => t.id), ["own"]);
rmSync(folder, { recursive: true });
await T.lookAround();
eq("a folder that cannot be read changes nothing", T.transfers().map((t) => t.id), ["own"]);

const D = await load("dactyl-drops.js");
const H = await load("dactyl-heads.js");
const at = (x, y, button = "left") => ({ pressed_button: button, position: { x, y } });
const head = (id, x, y, width) => H.headAt(id, { pressed_button: "left", bounds: { x, y, width, height: 32 } });
let due = [];
const cx = { timer: { after: (_ms, run) => due.push(run) } };
const wait = () => { for (const run of due.splice(0)) run(cx); };
opened.length = closed.length = 0;
const drops = new D.Drops();
drops.move(at(100, 200), false, cx);
wait();
check("no cover until every header has said where it is", !opened.length);
head("a", 0, 50, 496); head("b", 504, 50, 496); head("c", 504, 458, 496);
drops.move(at(700, 200), false, cx);
eq("the cover lies over the pane below its header", [opened[0].at, opened[0].width, opened[0].height, opened[0].props.target.pane], [{ x: 504, y: 82 }, 496, 368, "b"]);
drops.move(at(710, 210), false, cx);
check("and stays while the pointer is on it", opened.length === 1);
drops.move(at(100, 700), false, cx);
check("it goes along to the next pane", opened.length === 2 && opened[1].height === 768 && closed.join() === "o1");
drops.move(at(700, 700), false, cx);
check("a pane of this computer has none", opened.length === 2 && closed.length === 2);
drops.move(at(100, 700), false, cx);
const heads = kept["dactyl.heads"];
delete kept["dactyl.heads"];
const passing = { timer: cx.timer };
drops.move(at(105, 700), false, passing);
passing.timer = null;
wait();
check("the cover stays while a header has not said its place again", opened.length === 3 && closed.length === 2 && drops.overlay === "o3");
head("a", 40, 50, 456); head("b", 504, 50, 496); head("c", 504, 458, 496);
wait();
eq("and then lies where the pane is now", [opened.length, opened[3]?.at, opened[3]?.props.target.pane, closed.length], [4, { x: 40, y: 82 }, "a", 3]);
kept["dactyl.heads"] = heads;
opened.pop(); closed.pop();
drops.move(at(100, 700, null), false, cx);
check("the end of the drag takes it away", closed.length === 3 && drops.overlay === null);
drops.move(at(100, 200), true, cx);
wait();
check("a drag that began in the window opens none", opened.length === 3);
drops.move(at(100, 200), false, cx);
drops.move(at(100, 200, null), false, cx);
wait();
check("nor does one that ended at once", opened.length === 3);
tab = { ...tab, zoomed: true };
list = list.map((p) => ({ ...p, zoomed: p.pane === "b" }));
head("b", 0, 50, 1000);
eq("a zoomed pane is the only one", D.boxAt({ x: 10, y: 300 }), { pane: "b", x: 0, y: 82, w: 1000, h: 768 });
kept["dactyl.popup.dactyl-files"] = { id: "x" };
eq("an open popup is left alone", D.boxAt({ x: 10, y: 300 }), null);

globalThis.H.window = () => ({ platform: "linux" });
const keyboard = [];
const fieldCx = { spawn() {}, notify() {}, stop_propagation() {}, bind_keys() {}, timer: { after() {}, every() {} }, focus_handle: () => ({ focus() { keyboard.push("panel"); }, is_focused: () => true }) };
const view = new (await load("files.js")).default();
view.init({}, fieldCx);
opened.length = 0;
view.to.set_value("docs");
view.send(false);
eq("the folder is seen from the pane's own", JSON.parse(opened[0][0].slice("dactyl-topbar.transfer:".length)), { kind: "pick", folder: false, machine: "box", terminal: "box/t1", to: "/srv/app/docs" });
const text = (el) => (typeof el === "string" ? el : Array.isArray(el) ? el.map(text).join(" ") : el?.kids ? text(el.kids) : "");
kept["dactyl.transfers"] = [{ ...record, state: "failed", error: "x", stage: "/srv/.rex-cp.0" }];
opened.length = 0;
view.init({}, fieldCx);
eq("opening the panel reads the list, which tries to remove it", opened.map((o) => o[0]), ['dactyl-topbar.transfer:{"kind":"list"}']);
kept["dactyl.transfers"] = [{ ...record, done: 50, total: 209720000, size: 209715200 }, { ...done, id: "2", total: 1029, size: 5 }, { ...record, id: "4", kind: "get", done: 1, total: 10 }, { ...record, id: "3", kind: "get", state: "failed", error: "gone" }];
const drawn = text(view.panel());
check("an archive's size is not shown for the files'", !drawn.includes("1.0 KB") && !drawn.includes("10% of"), drawn);
check("the panel lists them", ["0% of 200 MB", "5 B", "10%", "Stop", "Copy path", "Dismiss", "gone", "Downloaded from box"].every((x) => drawn.includes(x)), drawn);
view.render();
const walked = [1, 1, 1, 1, 1].map((by) => { view.tab(by); view.render(); return view.on ?? "fl-to"; });
eq("Tab goes through fields and buttons", walked, ["fl-files", "fl-folder", "fl-path", "fl-go", "fl-2-copy"]);
let shown = null;
view.elastic.handle.scroll_to_item = (row) => { shown = row; };
const rows = [1, 1, 1, 1].map((by) => { view.tab(by); view.render(); return [view.on, shown]; });
const edges = () => { const t = { select: "#0000FF", border: "#333333" }; globalThis.H.theme = () => t; return [view.to, view.path].map((f) => fieldBox(t, f).calls.find((c) => c[0] === "border_color")[1]); };
const { fieldBox } = await load("dactyl-field.js");
const edge = { on: "#0000FF", off: "#333333" };
view.to.fire("focus", fieldCx);
const first = edges();
view.to.fire("blur", fieldCx);
view.path.fire("focus", fieldCx);
eq("the field that has the keyboard has the accent on its edge", [first, edges()], [[edge.on, edge.off], [edge.off, edge.on]]);
eq("the list scrolls to the button Tab is on", rows, [["fl-2-stop", 6], ["fl-1-stop", 7], ["fl-3-stop", 10], ["fl-4-stop", 12]]);
finish();
