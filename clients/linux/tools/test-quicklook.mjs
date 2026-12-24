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
export const ScrollHandle = { new: () => ({ scroll_to_item: (i) => revealed.push(i) }) };
export const readTextFile = async (path) => "text of " + path;
export const checking = () => true;
export const theme = () => ({}), exec = async () => ({ stdout: "" }), home = () => "/h", settings = () => ({}), focused = () => null;
export const panes = () => [], terminalRows = () => null, closeOverlay = () => {}, props = () => ({});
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
    end() { live = false; },
  };
  return cx;
};

const Quicklook = (await import(join(out, "main.js"))).default;
const { revealed } = await import(join(out, "host.js"));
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

process.exit(bad ? 1 : 0);
