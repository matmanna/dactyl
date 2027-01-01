// run: node clients/linux/tools/test-quicklook.mjs
// moves through quick look with a cx that stops working once its call returns, as in the app
import { readFileSync, writeFileSync, readdirSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const here = new URL("..", import.meta.url).pathname;
const out = mkdtempSync(join(tmpdir(), "quicklook-"));
writeFileSync(join(out, "package.json"), '{"type":"module"}');
const copy = (from, to) => writeFileSync(join(out, to), readFileSync(from, "utf8").replace(/from "(herdr|gpui-kit|gpui-base)"/g, 'from "./host.js"'));
for (const f of readdirSync(`${here}shared`)) copy(`${here}shared/${f}`, f);
for (const f of ["main.js", "scan.js"]) copy(`${here}mods/dactyl-quicklook/${f}`, f);
writeFileSync(join(out, "host.js"), `
export const div = () => null, h_flex = div, v_flex = div;
export class View {}
export const revealed = [];
export const Scrollbar = {}, ScrollHandle = { new: () => ({ scroll_to_item: (i) => revealed.push(i) }) };
export const at = { checking: true, space: null, ran: [], fail: false };
export const readTextFile = async (path, o) => { at.ran.push(["read", path, o?.on ?? null]); return "text of " + path; };
export const writeTextFile = async () => {};
export const checking = () => at.checking, appHome = () => "/app";
export const theme = () => ({}), home = () => "/h", settings = () => ({});
export const exec = async (cmd, args, o) => {
  at.ran.push([cmd, args.at(-1), o?.on ?? null, o?.cwd ?? null]);
  if (at.fail) throw new Error("unreachable");
  return { stdout: args[1]?.startsWith("printf") ? "/remote" : args.slice(3).map(() => "f").join("\\n") };
};
const text = "see ~/notes.txt and https://example.com/x";
export const spaces = () => (at.space ? [at.space] : []), focused = () => (at.space ? { space: at.space.id, terminal: "t", pane: "p", cwd: "/srv" } : null);
export const notify = () => {}, keys = () => [], panes = () => [], terminals = () => [], terminalRows = () => ({ total: 1, rows: [{ cells: [...text].map((c, col) => ({ col, text: c, width: 1 })) }] }), closeOverlay = () => {}, openOverlay = () => "o", props = () => ({});
export const layoutOptions = () => ({ reduce_motion: "on" }), shared = () => null, setShared = () => {}, window = () => null, layout = {}, run = () => {};
`);

const tasks = [];
const context = () => {
  let live = true;
  const use = () => { if (!live) throw new TypeError("cx is no longer valid"); };
  const cx = {
    notified: 0,
    notify() { use(); cx.notified++; },
    spawn(fn) { use(); const own = context(); own.notify = () => own.notified++; tasks.push(Promise.resolve(fn(own)).then(() => own)); },
    focus_handle: () => ({ focus() {} }),
    bind_keys() {},
    timer: { after() {}, every() {} },
    end() { live = false; },
  };
  return cx;
};

const Quicklook = (await import(join(out, "main.js"))).default;
const { revealed, at } = await import(join(out, "host.js"));
let bad = 0;
const check = (name, ok) => { console.log(`${ok ? "ok  " : "FAIL"} ${name}`); if (!ok) bad++; };

const view = new Quicklook();
view.init({}, context());
view.items = ["a", "b", "c"].map((n) => ({ kind: "file", label: n, target: `/h/${n}` }));
const press = (by) => { const cx = context(); view.move(by, cx); cx.end(); return cx; };

let cx = press(1);
check("the selection moves at once", view.at === 1 && cx.notified === 1);
check("and is scrolled into view", revealed.at(-1) === 1);
const drawn = await tasks.at(-1);
check("then the preview is drawn", view.preview === "text of /h/b" && drawn.notified === 1);
press(1);
press(1);
await Promise.all(tasks);
check("it wraps, and a slow earlier file does not replace the preview", view.at === 0 && view.preview === "text of /h/a");

at.checking = false;
const look = async (space, fail = false) => {
  Object.assign(at, { space, fail, ran: [] });
  const v = new Quicklook();
  const n = tasks.length;
  v.init({}, context());
  await Promise.all(tasks.slice(n));
  return v;
};
const machines = () => [...new Set(at.ran.map((r) => r[2]))].join();
const targets = (v) => v.items.map((i) => i.target).sort().join();
let v = await look({ id: "s1", machine: null });
check("a local session's files are read here", machines() === "" && targets(v) === "/h/notes.txt,https://example.com/x");
v = await look({ id: "s2", machine: "box" });
check("a remote session's files are checked and read on its machine", machines() === "box" && targets(v) === "/remote/notes.txt,https://example.com/x");
at.ran = [];
v.at = v.items.findIndex((i) => i.kind === "file");
v.open();
check("a remote file is not opened on this computer", at.ran.length === 0);
v.at = v.items.findIndex((i) => i.kind === "url");
v.open();
// the browser pane is asked first, which takes a turn
await new Promise((done) => setTimeout(done));
check("a link still is", at.ran[0]?.[0] === "xdg-open");
v = await look({ id: "s2", machine: "box" }, true);
check("a machine that does not answer is named", v.problem === "Could not reach box" && targets(v) === "https://example.com/x");
v = await look({ id: "rx0123abcd-1", machine: null });
check("a Rex session's paths are not looked up here", !at.ran.length && v.problem !== null && targets(v) === "https://example.com/x");

process.exit(bad ? 1 : 0);
