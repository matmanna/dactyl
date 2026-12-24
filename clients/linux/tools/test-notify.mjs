// run: node clients/linux/tools/test-notify.mjs
// a notification's title comes from whatever a terminal program sent
import { register } from "node:module";

const shared = new URL("../shared/", import.meta.url).href;
const stub = (source) => `data:text/javascript,${encodeURIComponent(source)}`;
const herdr = `export const props = () => globalThis.shown, window = () => ({ active: false, visible: false }),
  exec = async (cmd, args) => { globalThis.ran.push([cmd, args]); }, appHome = () => "/app", checking = () => false,
  closeOverlay = () => {}, run = () => {}, layout = () => ({}), theme = () => ({}), nextCommand = () => {}, terminals = () => [],
  settings = () => ({}), spaces = () => [], panes = () => [], agents = () => [], shared = () => globalThis.prefs, setShared = () => {}, layoutOptions = () => ({});`;
const stubs = {
  herdr: stub(herdr),
  "gpui-kit": stub("export class View {} export const div = () => {}, image = () => {}, svg = () => {};"),
  "gpui-base": stub("export const v_flex = () => {}, h_flex = () => {};"),
  "./dactyl-status.js": `${shared}dactyl-status.js`,
  "./dactyl-notice.js": `${shared}dactyl-notice.js`,
  "./dactyl-look.js": `${shared}dactyl-look.js`,
  "./dactyl-icons.js": stub("export const deck = () => {}, paneProgram = () => {}, tabLabel = () => {}, watchUserPrograms = () => {};"),
};
register(stub(`const stubs = ${JSON.stringify(stubs)};
export const resolve = (name, context, next) => (stubs[name] ? { url: stubs[name], shortCircuit: true } : next(name, context));`));

const { default: Toast } = await import("../mods/dactyl-toast/main.js");
globalThis.ran = [];
globalThis.shown = { title: "--icon=/etc/passwd", body: "-h", level: "info" };
new Toast().init({}, {});
const [cmd, args] = globalThis.ran[0];
const end = args.indexOf("--");
const ok = cmd === "notify-send" && end > 0 && args.indexOf("--icon=/etc/passwd") > end && args.indexOf("-h") > end;
console.log(`${"a title starting with - is not an option".padEnd(62)}${ok ? "yes" : `NO  ${JSON.stringify(args)}`}`);

const { kindOf, wanted } = await import("../shared/dactyl-notice.js");
let bad = ok ? 0 : 1;
const check = (name, got) => { console.log(`${name.padEnd(62)}${got ? "yes" : "NO"}`); if (!got) bad++; };
const focus = { name: "agent.focus", args: { terminal: "t1" } };
check("an agent's notice says what happened", [
  kindOf({ action: focus, level: "error" }, { state: "blocked" }), kindOf({ action: focus, level: "info" }, { state: "done" }),
  kindOf({ action: focus, level: "info" }, null), kindOf({ level: "error" }, null)].join() === "needs,done,done,");
check("each kind and place can be turned off alone", !wanted({ done: false }, "done", true) && wanted({ done: false }, "needs", true)
  && !wanted({ desktop: false }, "needs", true) && wanted({ desktop: false }, "needs", false) && !wanted({ window: false }, "needs", false));
check("other messages are always shown", wanted({ needs: false, done: false, desktop: false, window: false }, null, true));
globalThis.ran = [];
globalThis.prefs = { done: false };
globalThis.shown = { title: "Claude Code finished", level: "info", action: focus };
new Toast().init({}, {});
check("a turned off notice sends nothing", globalThis.ran.length === 0);
process.exit(bad ? 1 : 0);
