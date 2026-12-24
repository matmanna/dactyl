// run: node clients/linux/tools/test-notify.mjs
// a notification's title comes from whatever a terminal program sent
import { register } from "node:module";

const shared = new URL("../shared/", import.meta.url).href;
const stub = (source) => `data:text/javascript,${encodeURIComponent(source)}`;
const herdr = `export const props = () => globalThis.shown, window = () => ({ active: false, visible: false }),
  exec = async (cmd, args) => { globalThis.ran.push([cmd, args]); }, appHome = () => "/app", checking = () => false,
  closeOverlay = () => {}, run = () => {}, layout = () => ({}), theme = () => ({}), nextCommand = () => {}, terminals = () => [],
  settings = () => ({}), spaces = () => [], panes = () => [], agents = () => [], shared = () => null, setShared = () => {}, layoutOptions = () => ({});`;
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
process.exit(ok ? 0 : 1);
