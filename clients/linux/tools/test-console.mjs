// run: node clients/linux/tools/test-console.mjs
// omp says "blocked, question" for a command in its bash tool that seems to wait for keys. that is no question
import { register } from "node:module";
import { spawnSync } from "node:child_process";

const shared = new URL("../shared/", import.meta.url).href;
const stub = (source) => `data:text/javascript,${encodeURIComponent(source)}`;
const herdr = `export const props = () => globalThis.shown, window = () => ({ active: globalThis.front, visible: globalThis.front }),
  exec = async (cmd, args) => { globalThis.ran.push([cmd, args]); return { code: 0 }; }, appHome = () => "/app", home = () => "/h", checking = () => false,
  readTextFile = async () => null, writeTextFile = async () => {},
  closeOverlay = () => { globalThis.closed++; }, notify = (n) => { globalThis.told.push(n); }, run = () => {}, theme = () => ({}), layout = () => ({}), nextCommand = () => {},
  terminals = () => globalThis.list, settings = () => ({}), spaces = () => [], panes = () => [], agents = () => [],
  shared = (k) => globalThis.kept[k], setShared = (k, v) => { globalThis.kept[k] = v; }, layoutOptions = () => ({});`;
const stubs = {
  herdr: stub(herdr),
  "gpui-kit": stub("export class View {} export const div = () => {}, image = () => {}, svg = () => {};"),
  "gpui-base": stub("export const v_flex = () => {}, h_flex = () => {};"),
  "./dactyl-welcome.js": stub(`export const WELCOME = "dactyl-welcome";`),
  "./dactyl-icons.js": stub("export const deck = () => {}, paneProgram = () => {}, tabLabel = () => {}, watchUserPrograms = () => {};"),
};
register(stub(`const stubs = ${JSON.stringify(stubs)}, shared = ${JSON.stringify(shared)};
export const resolve = (name, context, next) => {
  if (stubs[name]) return { url: stubs[name], shortCircuit: true };
  const mine = context.parentURL?.endsWith("/dactyl-toast/main.js") && name.startsWith("./dactyl-");
  return mine ? { url: shared + name.slice(2), shortCircuit: true } : next(name, context);
};`));

Object.assign(globalThis, { kept: {}, told: [], ran: [], closed: 0, front: false, list: [] });
let clock = 1_000_000;
Date.now = () => clock;

const status = await import("../shared/dactyl-status.js");
const { lineOf, stateOf, consoleOf, runsAgent, holdNotice, releaseHeld, watchHeld, LASTS } = status;
const { default: Toast } = await import("../mods/dactyl-toast/main.js");

let bad = 0;
const check = (name, got) => { console.log(`${name.padEnd(62)}${got ? "yes" : "NO"}`); if (!got) bad++; };
const waits = (command) => ({ state: "blocked", kind: "question", app: "omp", msg: `Console: ${command}` });
// reports are read again only after a moment
const report = (r) => { globalThis.list = r ? [{ address: "t1", report: r }] : []; clock += 200; };

const sudo = waits("sudo apt upgrade");
check("a waiting command is not called a question", lineOf("blocked", sudo) === "Command waits for input: sudo apt upgrade");
check("it still needs the person", stateOf("blocked", sudo) === "blocked");
check("a question stays a question", [{ ...sudo, msg: "Which one?" }, { ...sudo, app: "pi" }, { ...sudo, kind: "permission" }, { ...sudo, msg: "Console says: x" }]
  .every((r) => consoleOf(r) === null && lineOf("blocked", r).endsWith(r.msg)));

const nested = waits("omp --goal 'count the files; then stop'");
check("an agent run in that terminal counts as work", stateOf("blocked", nested) === "working" && lineOf("working", nested) === `In a console: omp --goal 'count the files; then stop'`);
const cases = {
  "omp": true, "claude 'fix it'": true, "cd /tmp/x && omp --goal x": true, "PI_X=1 /usr/bin/pi": true,
  "omp auth login": false, "claude login": false, "sudo omp": false, "omp -p x && sudo reboot": false, "omp; read x": false, "ompx": false,
};
const got = Object.fromEntries(Object.keys(cases).map((c) => [c, runsAgent(waits(c))]));
check("only an agent alone in the line counts as one", JSON.stringify(got) === JSON.stringify(cases));

const python = spawnSync("python3", ["-B", "-c", `import json, sys; sys.path[:0] = [sys.argv[1] + '/rex-cli', sys.argv[1] + '/rex-lua']; import agentprompts as a
print(json.dumps({c: a.runs_in_console(c) for c in json.loads(sys.argv[2])}))`, new URL("../../../compat", import.meta.url).pathname, JSON.stringify(Object.keys(cases))], { encoding: "utf8" });
check("dactyl prompts reads them the same way", python.status === 0 && JSON.stringify(JSON.parse(python.stdout)) === JSON.stringify(cases));

const notice = { title: "omp needs you", body: "shop / 1", level: "warning", action: { name: "agent.focus", args: { terminal: "t1" } } };
const post = (n = notice) => { globalThis.shown = n; new Toast().init({}, {}); };
const reset = () => Object.assign(globalThis, { kept: {}, told: [], ran: [], closed: 0 });

report(sudo);
post();
check("a new wait is not told about yet", globalThis.closed === 1 && !globalThis.ran.length);
clock += LASTS - 1000;
releaseHeld();
check("nor just before it has lasted", !globalThis.told.length);
clock += 1000;
let turn;
watchHeld({ spawn: (work) => { turn = work; } });
turn({ sleep: () => new Promise(() => {}), spawn: () => {} });
await null;
check("once it has lasted the watcher posts it again", globalThis.told.length === 1 && globalThis.told[0].action === notice.action);
releaseHeld();
check("and only once", globalThis.told.length === 1);
post(globalThis.told[0]);
const said = globalThis.ran[0]?.[1] ?? [];
check("and the desktop gets those words", said.at(-1) === "shop / 1\nCommand waits for input: sudo apt upgrade");

reset();
report(sudo);
post();
report({ state: "working", app: "omp" });
releaseHeld();
clock += LASTS;
report(sudo);
releaseHeld();
check("a wait that takes itself back stays silent", !globalThis.told.length && !globalThis.ran.length);

reset();
report(nested);
post();
clock += LASTS * 3;
releaseHeld();
check("an agent in a console is never told about", !globalThis.told.length && !globalThis.ran.length);

reset();
for (const r of [{ state: "blocked", kind: "question", app: "omp", msg: "Which one?" }, { state: "blocked", kind: "permission", app: "claude-code", msg: "Bash" }]) {
  report(r);
  check(`a question from ${r.app} is told about at once`, holdNotice(notice) === false);
}
process.exit(bad ? 1 : 0);
